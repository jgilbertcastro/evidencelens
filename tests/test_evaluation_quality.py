import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from openpyxl import Workbook
from evidencelens.audit import table_blocks
from evidencelens.grouping import grouping
from evidencelens.inference import grounded_claims

class EvaluationQualityTest(unittest.TestCase):
    def test_grouping_keeps_second_explicit_article_and_attaches_supplement(self):
        files = ["p1/paper.pdf", "p1/supplementary/extra-results.pdf",
                 "p1/supplementary/nested/paper.pdf", "p2/paper.pdf",
                 "p2/supplementary/appendix.pdf"]
        papers, warnings, unassigned = grouping(files)
        mapped = {p.article:p.support for p in papers}
        self.assertIn("p1/supplementary/nested/paper.pdf", mapped)
        self.assertNotIn("p1/supplementary/extra-results.pdf", mapped)
        self.assertIn("p2/supplementary/appendix.pdf", mapped["p2/paper.pdf"])

    def test_csv_multiline_and_xlsx_anchors(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            p=root/"a.csv"
            p.write_text('group,value\n"A\nB",14\nC,22\n',encoding="utf-8")
            rows=list(table_blocks(p,root))
            self.assertEqual([(r["line"],r["line_end"]) for r in rows],[(2,3),(4,4)])
            x=root/"a.xlsx"
            w=Workbook(); w.active.title="Measurements"
            w.active.append(["group","value"])
            w.active.append(["A",14]); w.save(x); w.close()
            row=list(table_blocks(x,root))[0]
            self.assertEqual((row["sheet_name"],row["cell_range"]),("Measurements","A2:B2"))
            self.assertIn("value = 14",row["excerpt"])

    def test_model_scope_and_repeated_passage(self):
        claim="The primary independent analysis included 120 participants with repeat measurements at two time points."
        blocks={1:{"role":"article","file":"p.pdf","excerpt":claim},
                2:{"role":"article","file":"p.pdf","excerpt":"Results. "+claim},
                3:{"role":"support","file":"data.csv","excerpt":"group = total | count = 120","table_anchor":True},
                4:{"role":"article","file":"p.pdf","excerpt":"Table 1 shows 60 in each arm."}}
        def judge(ids):
            return grounded_claims(blocks,{"claims":[None,{"claim_id":1,"statement":claim,
                                                      "verdict":"Supported","evidence_ids":ids}]})[0]
        self.assertEqual(judge([2])["verdict"],"Cannot be assessed")
        self.assertEqual(judge([3])["evidence_scope"],"supplementary_table")
        self.assertEqual(judge([4])["evidence_scope"],"article_only")
