"""FastAPI API and local dashboard for EvidenceOps."""
import json
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, File, UploadFile, Form
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
from pypdf import PdfReader

from . import store, agents, llm
from .evaluation import evaluate

load_dotenv()
STATIC = Path(__file__).parent / "static"
MAX_FILE_BYTES=2*1024*1024

@asynccontextmanager
async def lifespan(app):
    store.init_db()
    yield

app=FastAPI(title="EvidenceOps",version="0.1.0",lifespan=lifespan,description="Source-grounded enterprise agent workflow prototype.")
app.mount("/static",StaticFiles(directory=STATIC),name="static")

class RunRequest(BaseModel):
    question:str=Field(min_length=3,max_length=500)
    mode:Literal["auto","answer","review"]="answer"

class Decision(BaseModel):
    decision:Literal["approved","rejected"]
    reviewer:str=Field(min_length=2,max_length=80)
    note:str=Field(min_length=3,max_length=500)

@app.get("/",include_in_schema=False)
def home():
    return FileResponse(STATIC/"index.html")

@app.get("/api/status")
def status():
    return {"provider":"LLM excerpt selection enabled" if llm.enabled() else "Local extractive mode","agents":agents.AGENTS,"version":"0.1.0"}

@app.get("/api/dashboard")
def dashboard():
    with store.connect() as c:
        summary={}
        for name,table,where in [("documents","documents",""),("chunks","chunks",""),("runs","runs",""),("pending","actions"," WHERE status='pending'")]:
            summary[name]=c.execute(f"SELECT COUNT(*) FROM {table}{where}").fetchone()[0]
        e=c.execute("SELECT report,created FROM evaluations ORDER BY created DESC LIMIT 1").fetchone()
        summary["evaluation"]=json.loads(e["report"]) if e else None
        return summary

@app.get("/api/documents")
def documents():
    with store.connect() as c:
        return store.documents(c)

@app.get("/api/documents/{doc_id}")
def document(doc_id:str):
    with store.connect() as c:
        doc=c.execute("SELECT * FROM documents WHERE id=?",(doc_id,)).fetchone()
        if not doc:
            raise HTTPException(404,"Document not found")
        return dict(doc)

@app.post("/api/documents",status_code=201)
async def upload(file:UploadFile=File(...),category:str=Form("Uploaded")):
    path=Path(file.filename or "document")
    if len(category)>50 or not category.strip():
        raise HTTPException(400,"Category must contain 1–50 characters.")
    data=await file.read(MAX_FILE_BYTES+1)
    if len(data)>MAX_FILE_BYTES:
        raise HTTPException(413,"File must be under 2 MB.")
    try:
        if path.suffix.lower() in (".md",".txt"):
            text=data.decode("utf-8")
        elif path.suffix.lower()==".pdf":
            reader=PdfReader(BytesIO(data))
            if reader.is_encrypted or len(reader.pages)>50:
                raise HTTPException(400,"PDF must be unencrypted with no more than 50 pages.")
            text="\n\n".join(p.extract_text() or "" for p in reader.pages)
        else:
            raise HTTPException(400,"Only PDF, Markdown and TXT are supported.")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400,"Could not extract text from this file.")
    if not text.strip() or len(text)>120000:
        raise HTTPException(400,"Document must contain extractable text (120,000 character limit).")
    with store.connect() as c:
        did,created=store.add_document(c,path.stem[:120],category.strip(),text,"uploaded")
        if created:
            store.log(c,None,"document.ingested",{"document_id":did,"title":path.stem[:120]})
        return {"id":did,"created":created}

@app.post("/api/runs",status_code=201)
def run(request:RunRequest):
    question=request.question.strip()
    if len(question)<3:
        raise HTTPException(422,"Enter a meaningful question.")
    rid="run-"+uuid4().hex[:12]
    # Snapshot the corpus and compute outside a write transaction, then atomically persist events.
    with store.connect() as c:
        chunks=store.corpus(c)
    entries=[]
    result=agents.run(question,request.mode,chunks,emit=lambda name,payload:entries.append((name,payload)))
    with store.connect() as c:
        c.execute("INSERT INTO runs VALUES (?,?,?,?,?,?)",(rid,question,request.mode,result["status"],json.dumps(result),store.now()))
        store.log(c,rid,"run.created",{"mode":request.mode})
        for name,p in entries:
            store.log(c,rid,"agent."+name,p)
        if result["action"]:
            aid="act-"+uuid4().hex[:12]
            c.execute("INSERT INTO actions(id,run_id,summary,status,created) VALUES (?,?,?,?,?)",(aid,rid,result["action"]["summary"],"pending",store.now()))
            result["action"]["id"]=aid
            c.execute("UPDATE runs SET result=? WHERE id=?",(json.dumps(result),rid))
            store.log(c,rid,"action.queued",{"action_id":aid})
        store.log(c,rid,"run.completed",{"status":result["status"],"engine":result["engine"]})
    return {"id":rid,"question":question,"mode":request.mode,**result}

@app.get("/api/runs")
def runs():
    with store.connect() as c:
        return store.rows(c,"SELECT id,question,mode,status,created FROM runs ORDER BY created DESC LIMIT 100")

@app.get("/api/runs/{rid}")
def get_run(rid:str):
    with store.connect() as c:
        row=c.execute("SELECT * FROM runs WHERE id=?",(rid,)).fetchone()
        if not row:
            raise HTTPException(404,"Run not found")
        result=json.loads(row["result"])
        if result["action"]:
            action=c.execute("SELECT * FROM actions WHERE run_id=?",(rid,)).fetchone()
            if action:
                result["action"].update(dict(action))
        return {"id":rid,"question":row["question"],"mode":row["mode"],**result}

@app.get("/api/actions")
def actions():
    with store.connect() as c:
        return store.rows(c,"SELECT * FROM actions ORDER BY created DESC LIMIT 100")

@app.post("/api/actions/{aid}/decision")
def decide(aid:str,decision:Decision):
    reviewer,note=decision.reviewer.strip(),decision.note.strip()
    if len(reviewer)<2 or len(note)<3:
        raise HTTPException(422,"Reviewer and decision note are required.")
    with store.connect() as c:
        action=c.execute("SELECT * FROM actions WHERE id=?",(aid,)).fetchone()
        if not action:
            raise HTTPException(404,"Action not found")
        updated=c.execute("UPDATE actions SET status=?,reviewer=?,decision_note=?,decided=? WHERE id=? AND status='pending'",
                          (decision.decision,reviewer,note,store.now(),aid))
        if updated.rowcount!=1:
            raise HTTPException(409,"Action has already been reviewed.")
        store.log(c,action["run_id"],"action."+decision.decision,{"id":aid,"reviewer":reviewer,"note":note})
        return {"id":aid,"status":decision.decision,"executed":False}

@app.get("/api/audit")
def audit(run_id:str|None=None):
    with store.connect() as c:
        if run_id:
            rows=store.rows(c,"SELECT * FROM audit WHERE run_id=? ORDER BY seq DESC LIMIT 200",(run_id,))
        else:
            rows=store.rows(c,"SELECT * FROM audit ORDER BY seq DESC LIMIT 200")
        for row in rows:
            row["payload"]=json.loads(row["payload"])
        return rows

@app.get("/api/graph")
def graph():
    with store.connect() as c:
        docs=store.documents(c)
    categories=sorted(set(d["category"] for d in docs))
    return {"nodes":[{"id":"cat:"+cat,"label":cat,"type":"category"} for cat in categories]+[
        {"id":d["id"],"label":d["title"],"type":"document","chunks":d["chunks"]} for d in docs],
        "edges":[{"source":"cat:"+d["category"],"target":d["id"],"relation":"contains"} for d in docs]}

@app.post("/api/evaluations",status_code=201)
def benchmark():
    with store.connect() as c:
        result=evaluate(store.corpus(c))
        eid="eval-"+uuid4().hex[:10]
        c.execute("INSERT INTO evaluations VALUES (?,?,?)",(eid,json.dumps(result),store.now()))
        store.log(c,None,"evaluation.completed",{"id":eid,"pass_rate":result["pass_rate"]})
    return {"id":eid,**result}

@app.get("/api/evaluations/latest")
def latest():
    with store.connect() as c:
        row=c.execute("SELECT * FROM evaluations ORDER BY created DESC LIMIT 1").fetchone()
        return {"id":row["id"],"created":row["created"],**json.loads(row["report"])} if row else None
