"""Repeatable, synthetic retrieval and grounding benchmark."""
import json
from .store import DATA
from .agents import run

def evaluate(chunks):
    cases=json.loads((DATA/"benchmark.json").read_text())
    results=[]
    for c in cases:
        result=run(c["question"],"answer",chunks,use_llm=False)
        citations={v["evidence_id"]:v["quote"] for v in result["claims"]}
        match=any(s["title"]==c["expected"] and c["quote"].lower() in citations.get(s["id"],"").lower() for s in result["sources"]) if c["expected"] else result["status"]=="insufficient_evidence"
        retrieved=any(s["title"]==c["expected"] and c["quote"].lower() in s["text"].lower() for s in result["sources"]) if c["expected"] else result["status"]=="insufficient_evidence"
        results.append({"question":c["question"],"expected_document":c["expected"],"expected_quote":c["quote"],"retrieved":retrieved,"passed":match,"grounded_claims":len(citations),"status":result["status"]})
    return {"cases":results,"pass_rate":sum(x["passed"] for x in results)/len(results),"retrieval_recall":sum(x["retrieved"] for x in results)/len(results),"count":len(results),"method":"Fixed synthetic benchmark; local extractive pipeline, no LLM. Pass requires expected quote and source in validated excerpts, or abstention for the unanswerable question."}
