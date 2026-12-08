import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from evidencelens.audit import table_blocks
from evidencelens.competition import finalize, finish_synthesis
from evidencelens.inference import grounded_claims
from evidencelens.report import finding


class DirectSupportTest(unittest.TestCase):
    def claim(self, statement, csv_text, article=None, verdict="Supported"):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            table = root / "table.csv"
            table.write_text(csv_text, encoding="utf-8")
            blocks = {1: {"page": 2, "file": "paper.pdf", "sha256": "1" * 64,
                          "role": "article", "excerpt": article or statement},
                      2: next(table_blocks(table, root))}
            claims = grounded_claims(blocks, {"claims": [{"claim_id": 1, "evidence_ids": [2],
                         "statement": statement, "verdict": verdict}]})
            claims[0]["id"] = "C1"
            return finalize({"paper_id":"test", "claims":claims, "support_files":["table.csv"]}, [])

    def test_exact_same_participant_total_is_positive_but_not_reproduced(self):
        d = self.claim("Analizamos 120 pacientes.", "Total participants\n120\n")
        c = d["claims"][0]
        self.assertEqual(c["verdict"], "Verified")
        self.assertEqual(c["verification_basis"], "direct_table_match")
        self.assertEqual(c["direct_confirmation"]["column"], 1)
        self.assertEqual(c["direct_confirmation"]["line"], 2)
        self.assertEqual(d["data_and_code_check"]["directly_confirmed_claim_ids"], ["C1"])
        self.assertEqual(d["data_and_code_check"]["reproduced_claim_ids"], [])
        self.assertIn("Respaldo directo", finding(c))
        s = finish_synthesis({"coverage": {}}, [d])
        self.assertEqual(s["coverage"]["verified_recalculations"], 0)

    def test_same_cause_and_reported_annual_average(self):
        d = self.claim("El cáncer mata 25 mil personas al año.",
                       "Cause,Mean annual deaths\nCancer,25000\n")
        self.assertEqual(d["claims"][0]["verdict"], "Verified")

    def test_same_number_is_not_enough(self):
        cases = [
            ("Analizamos 120 pacientes.", "Patient ID,Total participants\n120,180\n"),
            ("Analizamos 120 pacientes.", "Group,Total participants\nControl,120\n"),
            ("Analizamos 120 pacientes.", "Total deaths\n120\n"),
            ("Analizamos 120 pacientes.", "Total participants (%)\n120\n"),
            ("El cáncer mata 25 mil personas al año.", "Cause,Mean annual deaths\nInfluenza,25000\n"),
            ("El cáncer mata 25 mil personas al año.", "Cause,Total deaths\nCancer,25000\n"),
            ("El cáncer mata 25 mil personas cada año.", "Cause,Mean annual deaths\nCancer,25000\n"),
            ("Analizamos 120 pacientes.", ",Total participants\nControl,120\n"),
        ]
        for claim, csv in cases:
            with self.subTest(claim=claim, csv=csv):
                d = self.claim(claim, csv)
                self.assertEqual(d["claims"][0]["verdict"], "Cannot be assessed")
    def test_claim_not_grounded_in_article_is_not_upgraded(self):
        d = self.claim("Analizamos 120 pacientes.", "Total participants\n120\n",
                       article="Analizamos 180 pacientes. Apareció el número 120 en otra sección.")
        self.assertEqual(d["claims"][0]["verdict"], "Cannot be assessed")

    def test_metric_value_rows_are_supported(self):
        d = self.claim("Analizamos 120 pacientes.", "Metric,Value\nTotal participants,120\n")
        self.assertEqual(d["claims"][0]["verdict"], "Verified")
        self.assertEqual(d["claims"][0]["direct_confirmation"]["column"], 2)

    def test_total_is_not_a_mean(self):
        d = self.claim("Total de participantes: 120.", "Mean participants\n120\n")
        self.assertEqual(d["claims"][0]["verdict"], "Cannot be assessed")

    def test_conflicting_comparable_rows_do_not_upgrade(self):
        from evidencelens.direct_support import direct_table_match
        d = self.claim("Analizamos 120 pacientes.", "Total participants\n120\n")
        claim = d["claims"][0]
        row = claim["evidence"][0]
        claim["verdict"] = "Supported"
        claim["evidence"].append({**row, "line": 3, "line_end": 3, "excerpt":"Total participants = 130",
                                  "table_fields":[{**row["table_fields"][0], "value":"130"}]})
        self.assertIsNone(direct_table_match(claim))

    def test_cli_audit_preserves_direct_support_and_html(self):
        import json
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from zipfile import ZipFile
        from evidencelens.cli import main

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            incoming = root / "case.zip"
            out = root / "output"
            with ZipFile(incoming, "w") as archive:
                archive.writestr("case/paper.txt", "Analizamos 120 pacientes.")
                archive.writestr("case/supplementary/table.csv", "Total participants\n120\n")
            def proposed(blocks, *_):
                refs = [i for i, b in blocks.items() if b.get("table_anchor")]
                return grounded_claims(blocks, {"claims":[{"claim_id":1,"evidence_ids":refs,
                    "statement":"Analizamos 120 pacientes.","verdict":"Supported"}]})
            with patch("evidencelens.audit.require_model"), patch("evidencelens.audit.discover", proposed), \
                    redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                main(["audit",str(incoming),"--out",str(out),"--model","fixture"])
            c = json.loads((out/"dossier-0001.json").read_text())["claims"][0]
            self.assertEqual(c["verification_basis"], "direct_table_match")
            self.assertIn("Respaldo directo", (out/"informe.html").read_text())

    def test_model_doubt_stays_unassessed(self):
        d = self.claim("Analizamos 120 pacientes.", "Total participants\n120\n",
                       verdict="Cannot be assessed")
        self.assertEqual(d["claims"][0]["verdict"], "Cannot be assessed")
