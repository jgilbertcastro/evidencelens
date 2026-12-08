import unittest

from evidencelens.synthesis import synthesize


HASH = "a1" * 32
OTHER = "b2" * 32


def paper(name, stated, digest=HASH, operation="sum", recalculated=112):
    ref = {"file": "data/count.csv", "sha256": digest, "operation": operation,
           "cells": [{"row": 2, "column": 2, "value": recalculated}]}
    return {"paper_id": name, "datasets": [ref], "claims": [
        {"id": "C1", "reported": stated, "recalculated": recalculated, "verdict": "Not supported",
         "claim_source": {"file": "paper.pdf", "sha256": OTHER, "page": 1},
         "evidence": [ref]}]}


class SynthesisTest(unittest.TestCase):
    def test_exact_reuse_and_count_conflict(self):
        result = synthesize([paper("B", 113, HASH.upper()), paper("A", 120)])
        self.assertEqual([row["paper_id"] for row in result["reused_datasets"][0]["papers"]], ["A", "B"])
        self.assertEqual(result["contradictions"][0]["kind"], "participant_count_disagreement")
        self.assertEqual([row["reported"] for row in result["contradictions"][0]["reports"]], [120, 113])
        self.assertEqual(result["coverage"]["claims_recalculated"], 2)
        self.assertEqual(result["coverage"]["claims_with_source"], 2)
        self.assertEqual(result["evidence_needed"], [])

    def test_noncomparable_claims_not_called_contradictions(self):
        for other in (paper("A", 119), paper("B", 119, OTHER), paper("B", 119, operation="unknown"),
                      paper("B", 119, recalculated=123), paper("B", 120),
                      paper("B", 119, digest="unhashed")):
            self.assertEqual(synthesize([paper("A", 120), other])["contradictions"], [])

    def test_gaps_and_coverage(self):
        result = synthesize([{"paper_id": "A", "claims": [
            {"id": "C1", "verdict": "Cannot be assessed", "evidence": [{"sha256": HASH, "file": "table.csv"}]}]},
            {"paper_id": "B", "reporting_gaps": ["PDF no legible"]}])
        self.assertEqual(result["coverage"]["paper_count"], 2)
        self.assertEqual(result["coverage"]["papers_with_claims"], 1)
        self.assertEqual(result["coverage"]["claims_with_evidence"], 0)
        self.assertEqual(len(result["evidence_needed"]), 4)


if __name__ == "__main__":
    unittest.main()
