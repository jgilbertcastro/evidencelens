import unittest
from evidencelens.inference import grounded_claims

class EvidenceTest(unittest.TestCase):
    def test_fake_citation_downgrades_verdict(self):
        blocks = {1: {"page": 1}, 2: {"page": 7}}
        result = {"claims": [{"claim_id": 1, "evidence_ids": [2, 99],
                              "statement": "Synthetic claim", "verdict": "Supported"}]}
        claim = grounded_claims(blocks, result)[0]
        self.assertEqual(claim["verdict"], "Cannot be assessed")
        self.assertEqual(claim["evidence"], [])

    def test_reference_composed_from_original_pages(self):
        blocks = {1: {"page": 1}, 2: {"page": 7}}
        result = {"claims": [{"claim_id": 1, "evidence_ids": [2],
                              "statement": "Synthetic claim", "verdict": "Not supported"}]}
        self.assertEqual(grounded_claims(blocks, result)[0]["evidence"], [{"page": 7}])
