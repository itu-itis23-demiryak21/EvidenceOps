"""Explicit agent orchestration with evidence validation and human review."""
from time import perf_counter
import re
from . import llm
from .retrieval import search

AGENTS = [
    {"id":"planner","name":"Planner","description":"Classifies intent and plans retrieval and review."},
    {"id":"retriever","name":"Knowledge Agent","description":"Searches indexed source passages with BM25."},
    {"id":"synthesizer","name":"Evidence Agent","description":"Selects relevant source excerpts; optional LLM."},
    {"id":"verifier","name":"Grounding Agent","description":"Validates exact quotations and citation IDs."},
    {"id":"review","name":"Review Agent","description":"Creates a local pending task, never an external action."}
]

def verify(claims,evidence):
    lookup={e["id"]:e for e in evidence}
    valid=[]
    seen=set()
    for item in claims if isinstance(claims,list) else []:
        if not isinstance(item,dict):
            continue
        cid,quote=item.get("evidence_id"),item.get("quote")
        if not isinstance(cid,str) or not isinstance(quote,str):
            continue
        quote=quote.strip()
        if cid in lookup and len(quote)>=12 and quote in lookup[cid]["text"] and (cid,quote) not in seen:
            valid.append({"evidence_id":cid,"quote":quote})
            seen.add((cid,quote))
    return valid[:5]

def run(question, mode, chunks, emit=lambda *a:None, use_llm=True):
    trace=[]
    engine="local extractive"
    def stage(agent, fn):
        t=perf_counter()
        value,note=fn()
        entry={"agent":agent,"status":"complete","detail":note,"duration_ms":round((perf_counter()-t)*1000,2)}
        trace.append(entry)
        emit(agent,entry)
        return value
    def make_plan():
        # Automatic routing only drafts a local review when the task explicitly requests one.
        intent = mode if mode != "auto" else ("review" if re.search(r"\b(prepare|create|draft|queue)\s+(?:an?\s+)?(?:internal\s+)?(?:review|task|approval)", question, re.I) else "answer")
        queries=[question]
        # For compound requests, search at most two extra subquestions. Each remains independently traceable.
        parts=re.split(r"[?;]\s+|\band\s+(?=what|how|who|when|which)",question,flags=re.I)
        if len(parts)>1:
            queries += [p.strip() for p in parts if len(p.strip())>12][:2]
        result={"intent":intent,"queries":queries,"steps":["retrieve source passages","select evidence","verify citations"]+(["queue human review"] if intent=="review" else [])}
        return result,f"Selected {intent} workflow; planned {len(queries)} search query(s)."
    plan=stage("planner",make_plan)
    def retrieve():
        combined={}
        for query in plan["queries"]:
            for source in search(query,chunks):
                previous=combined.get(source["id"])
                if not previous or source["score"]>previous["score"]:
                    combined[source["id"]]=source
        r=sorted(combined.values(),key=lambda x:(-x["score"],x["id"]))[:6]
        return r,f"Retrieved {len(r)} passages from {len(set(x['doc_id'] for x in r))} documents using {len(plan['queries'])} query(s)."
    evidence=stage("retriever",retrieve)
    def compose():
        nonlocal engine
        if not evidence:
            return [],"No relevant source passages; abstaining."
        if use_llm and llm.enabled():
            try:
                proposed=llm.synthesize(question,evidence)
                if not isinstance(proposed,list):
                    raise ValueError("Invalid output")
                engine="optional LLM excerpt selection"
                return proposed,"Provider selected source excerpts; validation required."
            except Exception:
                engine="local extractive (provider fallback)"
        return [{"evidence_id":e["id"],"quote":e["text"]} for e in evidence[:4]],"Selected verbatim passages without a generative provider."
    claims=stage("synthesizer",compose)
    def check():
        valid=verify(claims,evidence)
        return valid,f"{len(valid)} exact source excerpts accepted; {max(0,len(claims)-len(valid))} omitted."
    verified=stage("verifier",check)
    action=None
    if plan["intent"]=="review":
        def draft():
            if not verified:
                return None,"No grounded evidence; task not created."
            return {"summary":"Human review requested: "+question,"status":"pending","evidence_ids":[v["evidence_id"] for v in verified]},"Prepared a local review record. No external action executed."
        action=stage("review",draft)
    return {"plan":plan,"engine":engine,"status":"grounded" if verified else "insufficient_evidence","claims":verified,
            "sources":evidence,"trace":trace,"action":action,"metrics":{"validated_excerpt_count":len(verified),"retrieved_count":len(evidence),"citation_validity":len(verified)/len(claims) if claims else None},
            "notice":"Source excerpts are not a final policy determination. A human reviewer remains responsible for decisions." if verified else "No sufficient source evidence was found. Add relevant documents or clarify your question."}
