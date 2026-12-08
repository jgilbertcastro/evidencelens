import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from evidencelens.audit import audit_collection
from evidencelens.grouping import grouping

class AuditTest(unittest.TestCase):
    def setup_collection(self, root):
        for name, reported, backing in (("A",120,True),("B",112,True),("C",120,False)):
            folder = root / "wrapped" / name
            folder.mkdir(parents=True)
            (folder/"paper.txt").write_text(f"Study {name}\nTotal participants: {reported}.",encoding="utf-8")
            if backing:
                (folder/"tables").mkdir()
                (folder/"tables"/"cohort_counts.csv").write_text("cohort,count\nX,52\nY,60\n",encoding="utf-8")

    def test_directory_and_zip_group_with_exact_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            fixture=root/"source"
            self.setup_collection(fixture)
            archive=root/"collection.zip"
            with ZipFile(archive,"w") as z:
                for f in fixture.rglob("*"):
                    if f.is_file():
                        z.write(f,f.relative_to(fixture).as_posix())
            for incoming in (fixture,archive):
                output=root/(incoming.name+"-result")
                result=audit_collection(incoming,output,None)
                self.assertEqual(result["paper_count"],3)
                self.assertEqual(len(result["synthesis"]["reused_datasets"]),1)
                self.assertEqual(len(result["synthesis"]["contradictions"]),1)
                reports=[json.loads((output/x["dossier"]).read_text()) for x in result["dossiers"]]
                self.assertEqual([r["claims"][0]["verdict"] for r in reports],["Contradicted","Verified","Cannot be assessed"])
                self.assertEqual(reports[0]["claims"][0]["claim_source"]["line"],2)
                self.assertEqual(reports[0]["claims"][0]["evidence"][0]["cells"][1],{"line":3,"column":2,"value":60})
                self.assertFalse(reports[2]["claims"][0]["evidence"])

    def test_ambiguous_tables_are_not_guessed(self):
        files=["folder/a.pdf","folder/b.pdf","folder/data/cohort_counts.csv"]
        papers,warnings,unassigned=grouping(files)
        self.assertEqual(len(papers),2)
        self.assertTrue(warnings)
        self.assertEqual(unassigned,[files[-1]])
        self.assertTrue(all(not p.support for p in papers))

    def test_explicit_group_with_shared_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest=Path(tmp)/"m.json"
            files=["a.pdf","b.pdf","counts.csv"]
            manifest.write_text(json.dumps({"papers":[{"article":name,"support":["counts.csv"]} for name in files[:2]]}))
            papers,_,unassigned=grouping(files,manifest)
            self.assertFalse(unassigned)
            self.assertEqual([p.support for p in papers],[["counts.csv"],["counts.csv"]])
