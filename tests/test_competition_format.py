import unittest
from evidencelens.competition import finalize, associate_unread
from evidencelens.grouping import Paper

class FormatTest(unittest.TestCase):
    def test_textual_support_is_not_labeled_reproduced(self):
        ref={"file":"paper.pdf","page":3,"sha256":"a"*64}
        doc={"paper_id":"paper","support_files":["supp/table.csv"],"reporting_gaps":["PDF parsing note"],
             "claims":[{"id":"C1","statement":" ".join(["word"]*400),"claim_source":ref,
                        "verdict":"Supported","evidence":[{**ref,"page":5}],"verification":"model_judgment"}]}
        result=finalize(doc,["supp/raw-data.rds","supp/analysis.R"])
        self.assertEqual(result["claims"][0]["verdict"],"Cannot be assessed")
        self.assertEqual(result["summary_sources"],[ref])
        self.assertLessEqual(len(result["summary"].split()),150)
        self.assertEqual(result["reporting_gaps"],[])
        self.assertEqual(result["processing_limitations"],["PDF parsing note"])
        self.assertEqual(result["data_and_code_check"]["code_status"],"not_run")
        self.assertEqual(result["recommendation"]["decision"],"Major revision")

    def test_extra_files_are_not_guessed_across_papers(self):
        one=Paper("a","group/a/paper.pdf",[])
        two=Paper("b","group/b/paper.pdf",[])
        mapped,unassigned=associate_unread(["group/top.R","group/a/data/raw.rds"],[one,two])
        self.assertEqual(mapped[one.article],["group/a/data/raw.rds"])
        self.assertEqual(unassigned,["group/top.R"])
