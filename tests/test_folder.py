import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fastapi.testclient import TestClient
from evidencelens.api import make_app


class FolderTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.client = TestClient(make_app(self.root / "results", self.root / "absent"))
        self.headers = {"Origin": "http://testserver", "X-EvidenceLens-Import": "1",
                        "Content-Type": "application/octet-stream"}

    def post(self, files, headers=None):
        manifest = json.dumps([{"path": k, "size": len(v)} for k, v in files]).encode()
        payload = str(len(manifest)).encode() + b"\n" + manifest + b"".join(v for k, v in files)
        return self.client.post("/api/folder/review", headers=self.headers if headers is None else headers, content=payload)

    def test_empty_then_review_nested(self):
        self.assertEqual(self.client.get("/api/collection").status_code, 404)
        files = [("Colección/Nivel 1/archivo.txt", b"Total participants: 120"),
                 ("Colección/Nivel 2/archivo.txt", b"Total participants: 112")]
        r = self.post(files)
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual(data["paper_count"], 2)
        for item, (path, _) in zip(data["dossiers"], files):
            self.assertEqual(item["paper_id"], path)
            dossier = self.client.get("/api/dossiers/" + item["dossier"], params={"run": data["run"]}).json()
            self.assertEqual(dossier["claims"][0]["claim_source"]["file"], path)

    def test_rejects_invalid_path_and_origin(self):
        self.assertEqual(self.post([("folder/../x.txt", b"x")]).status_code, 422)
        self.assertEqual(self.post([("folder/x.txt", b"x")], {}).status_code, 403)

    def test_truncated_body_not_published(self):
        manifest = b'[{"path":"folder/doc.txt","size":100}]'
        data = str(len(manifest)).encode() + b"\n" + manifest + b"hello"
        r = self.client.post("/api/folder/review", headers=self.headers, content=data)
        self.assertEqual(r.status_code, 422)
        self.assertFalse((self.root / "results" / "imports").exists())
