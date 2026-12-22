import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.agents import verify
from app.retrieval import search

class EvidenceOpsTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{"EVIDENCEOPS_DB":str(Path(self.temp.name)/"test.sqlite"),"OPENAI_API_KEY":"","EVIDENCEOPS_MODEL":""})
        self.env.start()
        self.client=TestClient(app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.env.stop()
        self.temp.cleanup()

    def test_demo_ingestion(self):
        self.assertEqual(len(self.client.get("/api/documents").json()),5)
        self.assertGreater(self.client.get("/api/dashboard").json()["chunks"],10)

    def test_grounded_answer(self):
        r=self.client.post("/api/runs",json={"question":"Which approval is needed for purchases above EUR 25,000?"}).json()
        self.assertEqual(r["status"],"grounded")
        self.assertTrue(any("CFO approval" in x["quote"] for x in r["claims"]))
        by_id={x["id"]:x for x in r["sources"]}
        self.assertTrue(all(x["quote"] in by_id[x["evidence_id"]]["text"] for x in r["claims"]))
        self.assertEqual(r["metrics"]["citation_validity"],1.0)
        self.assertEqual(self.client.get("/api/runs/"+r["id"]).status_code,200)
        self.assertGreaterEqual(len(self.client.get("/api/audit",params={"run_id":r["id"]}).json()),6)

    def test_abstain(self):
        r=self.client.post("/api/runs",json={"question":"How do I make sourdough bread?","mode":"review"}).json()
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertIsNone(r["action"])

    def test_forged_source_rejected(self):
        self.assertEqual(verify([{"evidence_id":"bad","quote":"This is a fake quote."}],[{"id":"good","text":"This is true evidence."}]),[])
        self.assertEqual(verify([{"evidence_id":"good","quote":"This is a fake quote."}],[{"id":"good","text":"This is true evidence."}]),[])

    def test_human_approval_and_duplicate_decision(self):
        run=self.client.post("/api/runs",json={"question":"Review security questionnaire and DPA for new vendors","mode":"review"}).json()
        self.assertEqual(run["action"]["status"],"pending")
        aid=run["action"]["id"]
        body={"decision":"approved","reviewer":"Test reviewer","note":"Review recorded"}
        response=self.client.post("/api/actions/"+aid+"/decision",json=body)
        self.assertEqual(response.status_code,200)
        self.assertFalse(response.json()["executed"])
        self.assertEqual(self.client.post("/api/actions/"+aid+"/decision",json=body).status_code,409)
        self.assertEqual(self.client.get("/api/runs/"+run["id"]).json()["action"]["status"],"approved")

    def test_upload_and_duplicate_detection(self):
        files={"file":("example.txt",b"Company bicycle storage is in building Delta.","text/plain")}
        one=self.client.post("/api/documents",files=files,data={"category":"Facilities"})
        two=self.client.post("/api/documents",files=files,data={"category":"Facilities"})
        self.assertEqual(one.status_code,201)
        self.assertTrue(one.json()["created"])
        self.assertFalse(two.json()["created"])
        self.assertEqual(one.json()["id"],two.json()["id"])
        self.assertEqual(self.client.post("/api/documents",files={"file":("bad.exe",b"data")}).status_code,400)
        r=self.client.post("/api/runs",json={"question":"Where is bicycle storage?"}).json()
        self.assertTrue(any("building Delta" in x["quote"] for x in r["claims"]))

    def test_evaluation(self):
        r=self.client.post("/api/evaluations").json()
        self.assertEqual(r["count"],7)
        self.assertGreaterEqual(r["pass_rate"],.85)
        self.assertEqual(self.client.get("/api/evaluations/latest").json()["id"],r["id"])

    def test_auto_planner_and_compound_query(self):
        r=self.client.post("/api/runs",json={"question":"Prepare a review for vendor onboarding; who approves the DPA?","mode":"auto"}).json()
        self.assertEqual(r["plan"]["intent"],"review")
        self.assertGreaterEqual(len(r["plan"]["queries"]),2)
        self.assertEqual(r["action"]["status"],"pending")

    def test_graph(self):
        r=self.client.get("/api/graph").json()
        ids={n["id"] for n in r["nodes"]}
        self.assertTrue(all(e["source"] in ids and e["target"] in ids for e in r["edges"]))
        self.assertEqual(len(r["edges"]),5)

if __name__=="__main__":
    unittest.main()
