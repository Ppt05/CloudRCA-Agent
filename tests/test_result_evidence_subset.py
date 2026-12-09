import unittest

from backend.database import _evidence_ids


class ResultEvidenceSubsetTests(unittest.TestCase):
    def test_collects_only_referenced_evidence_ids(self):
        payload = {"graph": {"nodes": ["cart"], "edges": [{"evidence_id": "ev:edge:a"}]},
                   "b1": {"services": [{"service": "cart", "evidence_ids": ["ev:span:1", "ev:metric:2"]}]},
                   "gaps": [{"reason": "no_logs", "service": "cart"}], "note": "evidence is not ev-prefixed"}
        self.assertEqual(_evidence_ids(payload), {"ev:edge:a", "ev:span:1", "ev:metric:2"})


if __name__ == "__main__":
    unittest.main()
