# EvidenceOps

**A source-grounded, human-supervised agent workflow prototype for enterprise knowledge.**

EvidenceOps turns policies and uploaded documents into an inspectable workflow: a planner chooses a task path, a knowledge agent retrieves passages, an evidence agent selects citations, and a grounding agent checks every selected quote against its source. For review requests, a separate agent drafts a local human-approval record.

The included procurement, finance, privacy, security and legal policies are **entirely synthetic**. This project is a local portfolio prototype, not a production deployment or a legal/policy decision system.

## Quick start

Python 3.11+ recommended. No API key, GPU, paid service or vector database is needed for the default demo.

```bash
python -m venv .venv
```

Activate the environment:

- Windows PowerShell: `.\.venv\Scripts\Activate.ps1`
- macOS/Linux: `source .venv/bin/activate`

```bash
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. API documentation is at **http://127.0.0.1:8000/docs**. A SQLite database is created at `runtime/evidenceops.sqlite3` on first launch. The five demo policies are seeded automatically. To reset your local demo, stop the server and remove that database.

Docker alternative:

```bash
docker build -t evidenceops .
docker run --rm -p 127.0.0.1:8000:8000 -v evidenceops-data:/app/runtime evidenceops
```

## Try the full workflow

1. Open **Agent workspace** and choose **Purchase approvals**. Run the agents.
2. Inspect the cited passages and exact source line numbers; open a document.
3. Choose **Vendor onboarding**, which selects Prepare review mode. Run it and visit **Human review**.
4. Record a reviewer name and approve or reject the local review with a rationale. No external action is executed.
5. Open **Knowledge base** and upload an original TXT, Markdown or text-based PDF.
6. Inspect the category-to-document **Knowledge map**, **Run history**, and **Audit trail**.
7. Open **Evaluation lab**, click Run benchmark, and inspect the expected evidence and abstention case.

## Architecture

```mermaid
flowchart TD
    U[Web dashboard / REST API] --> P[Planner: route and decompose task]
    P --> R[Knowledge agent: BM25 retrieval]
    D[PDF / TXT / Markdown ingestion] --> I[(SQLite documents and chunks)]
    I --> R
    R --> S[Evidence agent]
    S --> V[Grounding agent: exact excerpt and source-ID checks]
    V -->|Sufficient evidence| A[Source-grounded result]
    V -->|Insufficient evidence| X[Abstain]
    V -->|Review requested and grounded| H[Pending local human review]
    H --> J[Reviewer decision + rationale]
    P --> L[(Audit events)]
    R --> L
    V --> L
    J --> L
    B[Fixed synthetic benchmark] --> R
```

| Component | Design |
| --- | --- |
| Planner | Bounded rule-based routing in auto mode, or explicit answer/review mode. Splits compound tasks into up to three search queries. |
| Retrieval | Explainable BM25 lexical ranking, matched terms, top-k and weak-match rejection. |
| Evidence agent | Local extractive selection by default; optional OpenAI-compatible model can select exact excerpt candidates. |
| Grounding agent | Validates evidence IDs and exact quote substrings, drops malformed, duplicate and fabricated excerpts. |
| Human review | Persistent pending/approved/rejected states; decision requires reviewer name and rationale. A second decision is rejected. |
| Knowledge map | Category-to-document relationships in the corpus. This is an explicit taxonomy, not a learned semantic graph. |
| Observability | Persistent runs, agent stage durations, source citations, audit event history and API documentation. |
| Evaluation | Repeatable fixed synthetic benchmark, expected-source-and-quote checks, abstention test. |

### Optional model provider

Copy `.env.example` to `.env`, set `OPENAI_API_KEY` and `EVIDENCEOPS_MODEL`, and restart. The provider must expose an OpenAI-compatible `/chat/completions` endpoint. Change `OPENAI_BASE_URL` if required.

The provider receives the user question and retrieved source excerpts. Enable it **only when those documents may be shared with the chosen provider**. It is not a tool executor, and no key is placed in client JavaScript. The app defaults to local extractive mode if no provider is configured, and falls back if the provider errors. Do not commit `.env`.

## API examples

```bash
curl -X POST http://127.0.0.1:8000/api/runs \
  -H "Content-Type: application/json" \
  -d '{"question":"What approvals are required for purchases above EUR 25,000?","mode":"auto"}'

curl -X POST http://127.0.0.1:8000/api/evaluations
```

On Windows, the dashboard or OpenAPI docs are often easier than escaping JSON in PowerShell.

| Endpoint | Purpose |
|---|---|
| GET /api/status | Provider mode and agent list |
| GET /api/dashboard | Aggregate counts |
| GET, POST /api/documents | List or ingest sources |
| GET /api/documents/{id} | Read original source |
| POST /api/runs | Execute an answer, review or auto plan |
| GET /api/runs, /api/runs/{id} | History and run details |
| GET /api/actions | List local review records |
| POST /api/actions/{id}/decision | Record approval/rejection |
| GET /api/graph | Knowledge taxonomy nodes/edges |
| GET /api/audit | Filterable execution history |
| POST /api/evaluations | Execute fixed evaluation |
| GET /api/evaluations/latest | Last evaluation result |

## Tests

```bash
python -m unittest discover -s tests -v
node --check app/static/app.js
```

The API test suite exercises grounding, abstention, fake citations, duplicate documents, review transitions, automatic planning, graph integrity and evaluation. The included GitHub Actions workflow runs the Python tests.

### Recorded local result

- 9/9 automated integration tests passed.
- 7/7 synthetic benchmark cases passed.
- Expected evidence recall: 100% on the same seven synthetic cases.
- The root and static asset endpoints returned HTTP 200; JavaScript syntax check passed.

These are **small, in-domain demo results**, not enterprise accuracy, real-world generalization, safety certification or a comparison against another model. The optional LLM provider and full browser interaction have not been tested in the build environment.

## Project structure

```text
app/
  main.py            FastAPI routes and lifecycle
  store.py           SQLite persistence and document chunking
  agents.py          Bounded workflow orchestration
  retrieval.py       BM25 search and relevance filtering
  llm.py             Optional model provider adapter
  evaluation.py      Synthetic benchmark evaluator
  data/              Original synthetic policies and benchmark
  static/            Responsive HTML/CSS/JavaScript dashboard
tests/               Automated API/workflow tests
docs/                Turkish demo and interview guide
.github/workflows/   CI workflow
```

## Limitations and next steps

This is deliberately a local single-user proof of concept. It lacks authentication, authorization, tenant isolation, encrypted storage, rate limits, hardened file parsing, tamper-evident audit storage and production deployment controls. Reviewer names are self-entered, not verified identities. Uploads are limited to 2 MB, up to 50 PDF pages or 120,000 extractable characters; scanned PDFs need OCR outside this app.

The local mode selects source excerpts rather than generating a new natural-language conclusion. Exact-quote validation establishes that a quote exists in a source, not that the source is valid, complete or sufficient for a decision. The auto planner is rule-based, not an unconstrained general-purpose agent. The knowledge map is a taxonomy, not a semantic knowledge graph. Real external task execution is intentionally disabled.

Potential next steps: semantic embeddings and hybrid retrieval, versioned policy authority, role-based reviewer permissions, larger blind evaluation datasets, structured action tools with least privilege and sandboxing.
