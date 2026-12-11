import unittest

from eval.ablation import summarize


class AblationSummaryTests(unittest.TestCase):
    def test_summary_counts_draft_without_root(self):
        rows = [{"draft_root": None, "final_root": "a", "draft_hit_rank": 1, "final_hit_rank": 2,
                 "draft_citation_validity": 1.0, "final_citation_validity": 1.0, "claims_removed_rate": 0.5,
                 "draft_propagation_validity": 0.0, "final_propagation_validity": None},
                {"draft_root": "b", "final_root": "b", "draft_hit_rank": None, "final_hit_rank": None,
                 "draft_citation_validity": 1.0, "final_citation_validity": 1.0, "claims_removed_rate": 0.0,
                 "draft_propagation_validity": None, "final_propagation_validity": None}]
        s = summarize(rows)
        self.assertEqual((s["AC@1_draft"], s["AC@1_final"], s["root_changed"], s["draft_no_root"]), (0.5, 0.0, 1, 1))
        self.assertEqual((s["claims_removed"], s["reports_with_removed_claims"]), (0.25, 1))


if __name__ == "__main__":
    unittest.main()
