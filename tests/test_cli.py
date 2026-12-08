import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        sample = self.root / "input" / "sample"
        (sample / "data").mkdir(parents=True)
        (sample / "paper.txt").write_text("Study\nTotal participants: 120.\n",encoding="utf-8")
        (sample / "data" / "cohort_counts.csv").write_text("cohort,count\nA,52\nB,60\n",encoding="utf-8")

    def run_review(self):
        subprocess.run([sys.executable, "-m", "evidencelens.cli", "review",
                        str(self.root / "input"), "--out", str(self.root / "output")],
                       check=True, capture_output=True, text=True)
        return json.loads((self.root / "output/dossier-0001.json").read_text())

    def test_discrepancy_and_source(self):
        claim = self.run_review()["claims"][0]
        self.assertEqual((claim["reported"], claim["recalculated"]), (120, 112))
        self.assertEqual(claim["verdict"], "Not supported")
        self.assertEqual(claim["evidence"][0]["cells"][1]["line"], 3)

    def test_missing_source_is_not_fabricated(self):
        (self.root / "input/sample/data/cohort_counts.csv").unlink()
        claim = self.run_review()["claims"][0]
        self.assertEqual(claim["verdict"], "Cannot be assessed")
        self.assertEqual(claim["evidence"], [])

    def test_missing_article_still_gets_dossier(self):
        (self.root / "input/zmissing").mkdir()
        self.run_review()
        other = json.loads((self.root / "output/dossier-0002.json").read_text())
        self.assertTrue(other["reporting_gaps"])
