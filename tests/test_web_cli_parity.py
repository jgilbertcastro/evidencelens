import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile
from fastapi.testclient import TestClient

from evidencelens.api import make_app
from evidencelens.audit import audit_collection
from evidencelens.inference import grounded_claims


class WebCliParityTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.client = TestClient(make_app(self.base / "results", self.base / "assets"))
        self.headers = {"Origin":"http://testserver", "X-EvidenceLens-Import":"1"}

    def test_whole_zip_uses_same_policy_and_preserves_table_evidence(self):
        zipped = self.base / "sample.zip"
        with ZipFile(zipped, "w") as z:
            z.writestr("sample/paper.txt", "Analizamos 120 pacientes.")
            z.writestr("sample/supplementary/table.csv", "Total participants\n120\n")
        def proposed(blocks, *_):
            return grounded_claims(blocks, {"claims":[{
                "statement":"Analizamos 120 pacientes.","claim_id":1,"verdict":"Supported",
                "evidence_ids":[i for i,r in blocks.items() if r.get("table_anchor")],
            }]})
        upload = self.client.post("/api/import?filename=sample.zip", content=zipped.read_bytes(), headers=self.headers)
        self.assertEqual(upload.status_code,200,upload.text)
        endpoint = f"/api/archives/{upload.json()['archive']}/audit"
        self.assertEqual(self.client.post(endpoint,headers={**self.headers,"Origin":"http://other"}).status_code,403)
        with patch("evidencelens.audit.require_model"), patch("evidencelens.audit.discover",proposed):
            expected = self.base / "cli"
            audit_collection(zipped,expected,"fixture")
            with patch.dict("os.environ", {"EVIDENCELENS_WEB_MODEL":"fixture"}):
                r = self.client.post(endpoint,headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        run = r.json()["run"]
        coll = self.client.get("/api/collection",params={"run":run}).json()
        self.assertEqual(coll["analysis_mode"],"collection")
        self.assertEqual(coll["model"],"fixture")
        result = self.client.get("/api/dossiers/dossier-0001.json",params={"run":run}).json()
        cli = json.loads((expected/"dossier-0001.json").read_text(encoding="utf-8"))
        self.assertEqual(result["claims"],cli["claims"])
        claim = result["claims"][0]
        self.assertEqual(claim["verdict"],"Verified")
        self.assertEqual(claim["verification_basis"],"direct_table_match")
        self.assertEqual(claim["direct_confirmation"]["line"],2)
        self.assertTrue((self.base/"results"/"imports"/run/"informe.html").is_file())

    def test_individual_document_does_not_present_model_support_as_final_verification(self):
        def result(*_):
            ref={"file":"paper.txt","section":1,"sha256":"a"*64}
            return [{"statement":"Cifra no cotejada", "verdict":"Supported",
                     "claim_source":ref,"evidence":[{**ref,"section":2}],"verification":"model_judgment"}]
        with patch.dict("os.environ", {"EVIDENCELENS_WEB_MODEL":"fixture"}),patch("evidencelens.engine.discover",result):
            r=self.client.post("/api/import?filename=paper.txt",content=b"Texto de prueba",headers=self.headers)
        self.assertEqual(r.status_code,200,r.text)
        c=self.client.get("/api/dossiers/dossier-0001.json",params={"run":r.json()["run"]}).json()["claims"][0]
        self.assertEqual(c["preliminary_assessment"],"Supported")
        self.assertEqual(c["verdict"],"Cannot be assessed")
        self.assertEqual(c["verification_basis"],"reported_support_not_reproduced")
