from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from fastapi.testclient import TestClient
from evidencelens.api import make_app


class StorageTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "results"
        self.root.mkdir()
        self.client = TestClient(make_app(self.root, self.base / "assets"))
        self.headers = {"Origin": "http://testserver", "X-EvidenceLens-Import": "1",
                        "X-EvidenceLens-Confirm": "clear"}
        self.record = "a" * 32

    def clear(self, headers=None):
        return self.client.post("/api/storage/clear", headers=self.headers if headers is None else headers)

    def test_only_managed_records_removed(self):
        for name in ("archives", "imports"):
            directory = self.root / name / self.record
            directory.mkdir(parents=True)
            (directory / "data").write_text("temporary")
            (directory.parent / "keep.txt").write_text("retain")
        for name in ("collection.json", "dossier-0001.json", "dossier-0001.tmp"):
            (self.root / name).write_text("{}")
        external = self.base / "original.txt"
        external.write_text("original")
        self.assertEqual(self.clear().status_code, 200)
        self.assertEqual(self.clear().status_code, 200)
        self.assertEqual(list(self.root.glob("*.json")), [])
        for name in ("archives", "imports"):
            self.assertFalse((self.root / name / self.record).exists())
            self.assertTrue((self.root / name / "keep.txt").exists())
        self.assertEqual(external.read_text(), "original")

    def test_explicit_confirmation_and_same_origin_required(self):
        report = self.root / "collection.json"
        report.write_text("{}")
        self.assertEqual(self.clear({**self.headers, "Origin": "http://other"}).status_code, 403)
        self.assertEqual(self.clear({**self.headers, "X-EvidenceLens-Confirm": "no"}).status_code, 400)
        self.assertTrue(report.exists())

    def test_redirected_directory_is_not_traversed(self):
        unrelated = self.base / "backup"
        unrelated.mkdir()
        saved = unrelated / self.record
        saved.mkdir()
        (self.root / "imports").symlink_to(unrelated, target_is_directory=True)
        self.assertEqual(self.clear().status_code, 409)
        self.assertTrue(saved.exists())
