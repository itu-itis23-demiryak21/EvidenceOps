"""SQLite state and immutable-by-application audit records."""
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

DATA = Path(__file__).parent / "data"

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def db_path():
    return os.getenv("EVIDENCEOPS_DB", "runtime/evidenceops.sqlite3")

def connect():
    path = db_path()
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS documents (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, category TEXT NOT NULL,
            text TEXT NOT NULL, digest TEXT UNIQUE NOT NULL, origin TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
            id TEXT PRIMARY KEY, doc_id TEXT NOT NULL REFERENCES documents(id),
            start_line INTEGER NOT NULL, end_line INTEGER NOT NULL, text TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, question TEXT NOT NULL, mode TEXT NOT NULL,
            status TEXT NOT NULL, result TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT,
            event TEXT NOT NULL, payload TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS actions (
            id TEXT PRIMARY KEY, run_id TEXT UNIQUE NOT NULL REFERENCES runs(id),
            summary TEXT NOT NULL, status TEXT NOT NULL, reviewer TEXT,
            decision_note TEXT, created TEXT NOT NULL, decided TEXT
        );
        CREATE TABLE IF NOT EXISTS evaluations (
            id TEXT PRIMARY KEY, report TEXT NOT NULL, created TEXT NOT NULL
        );
        """)
        for doc in json.loads((DATA/"policies.json").read_text()):
            add_document(c, doc["title"], doc["category"], doc["text"], "synthetic")
        
def add_document(c, title, category, text, origin):
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    digest = hashlib.sha256(text.encode()).hexdigest()
    existing = c.execute("SELECT id FROM documents WHERE digest=?", (digest,)).fetchone()
    if existing:
        return existing["id"], False
    did = "doc-" + uuid4().hex[:10]
    c.execute("INSERT INTO documents VALUES (?,?,?,?,?,?,?)", (did,title,category,text,digest,origin,now()))
    # Preserve exact original line positions, and cap long paragraphs without losing text.
    lines = text.splitlines()
    batch, first = [], None
    chunk_index = 0
    def flush(last):
        nonlocal batch, first, chunk_index
        if not batch:
            return
        raw = "\n".join(batch).strip()
        if raw:
            for offset in range(0, len(raw), 1500):
                chunk_index += 1
                c.execute("INSERT INTO chunks VALUES (?,?,?,?,?)", (f"{did}-c{chunk_index}", did, first, last, raw[offset:offset+1500]))
        batch, first = [], None
    for i,line in enumerate(lines,1):
        if not line.strip():
            flush(i-1)
        else:
            if first is None:
                first = i
            batch.append(line)
            if sum(len(x) for x in batch) >= 1000:
                flush(i)
    flush(len(lines))
    return did, True

def log(c, run_id, event, payload):
    c.execute("INSERT INTO audit(run_id,event,payload,created) VALUES (?,?,?,?)", (run_id,event,json.dumps(payload,ensure_ascii=False),now()))

def documents(c):
    return [dict(x) for x in c.execute("""SELECT d.id,d.title,d.category,d.origin,d.created,d.digest,
        (SELECT count(*) FROM chunks WHERE doc_id=d.id) AS chunks
        FROM documents d ORDER BY d.created,d.title""")]

def corpus(c):
    return [dict(x) for x in c.execute("""SELECT ch.*,d.title,d.category,d.origin FROM chunks ch
    JOIN documents d ON d.id=ch.doc_id ORDER BY ch.id""")]

def rows(c, sql, params=()):
    return [dict(r) for r in c.execute(sql,params)]
