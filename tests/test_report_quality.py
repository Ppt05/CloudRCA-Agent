"""Report-quality metrics (Ý 3): removed claims, root source types, propagation validity, AC@1 per 1K tokens."""

import json
import tempfile
import unittest
from pathlib import Path

from eval.metrics import accuracy_per_1k_tokens, claims_removed_rate, propagation_validity, root_source_types
from tests.test_graph_guided import correlation, draft


class QualityMetricTests(unittest.TestCase):
    def setUp(self):
        data = correlation()
        self.registry, self.edges = data["evidence"], data["graph"]["edges"]
        self.services = {"frontend", "checkout", "payment"}
        self.root = {"text": "payment fails", "evidence_ids": ["ev:span:t1/c", "ev:log:1"], "service": "payment",
                     "mechanism": "errors", "confidence": "high"}
        self.good = {"text": "payment -> checkout", "evidence_ids": ["ev:span:t1/c", "ev:span:t1/b"]}
        self.bad = {"text": "payment -> frontend", "evidence_ids": ["ev:span:t1/c", "ev:span:t1/a"]}

    def test_claims_removed_rate_counts_root_propagation_and_alternatives(self):
        value = {**draft([self.good, self.bad]), "root_cause": self.root}
        self.assertAlmostEqual(claims_removed_rate(value, self.registry, self.services, self.edges), 1 / 3)
        self.assertIsNone(claims_removed_rate(draft([]), self.registry, self.services, self.edges))
        self.assertIsNone(claims_removed_rate(None, self.registry, self.services, self.edges))

    def test_b2_ranked_services_field_is_ignored(self):
        value = {**draft([self.good]), "ranked_services": ["payment"]}
        self.assertEqual(claims_removed_rate(value, self.registry, self.services, self.edges), 0.0)

    def test_root_source_types(self):
        self.assertEqual(root_source_types({"root_cause": self.root}, self.registry), 2)
        self.assertEqual(root_source_types({"root_cause": None}, self.registry), 0)

    def test_propagation_validity(self):
        self.assertEqual(propagation_validity(draft([self.good, self.bad]), self.registry, self.edges), 0.5)
        self.assertIsNone(propagation_validity(draft([]), self.registry, self.edges))

    def test_accuracy_per_1k_tokens(self):
        self.assertAlmostEqual(accuracy_per_1k_tokens(1.0, 20_000), 0.05)
        self.assertIsNone(accuracy_per_1k_tokens(1.0, 0))


class SummaryAndRescoreTests(unittest.TestCase):
    def test_summary_and_markdown_carry_new_columns(self):
        from eval.run import _markdown, summarize
        base = {"case": "a", "split": "dev", "difficulty": "easy", "ranking": ["x"], "truth": "x", "hit_rank": 1,
                "citation_validity": 1.0, "seconds": 1.0, "partial": False}
        rows = [{**base, "config": "B1", "total_tokens": 0},
                {**base, "config": "Full-Routed", "total_tokens": 20_000, "claims_removed_rate": 0.25,
                 "root_source_types": 2, "propagation_validity": 1.0}]
        items = {item["config"]: item for item in summarize(rows, {})["by_config_split"]}
        self.assertEqual(items["Full-Routed"]["AC@1_per_1k_tokens"], 0.05)
        self.assertIsNone(items["B1"]["AC@1_per_1k_tokens"])
        self.assertEqual(items["Full-Routed"]["claims_removed_rate"], 0.25)
        text = _markdown({**summarize(rows, {}), "warnings": []})
        self.assertIn("AC@1/1K tok", text)
        self.assertIn("| 0.25 | 2 | 1.00 | - | 0.05 |", text)

    def test_rescore_reads_saved_runs_without_llm(self):
        from eval.run import rescore
        from tests.test_eval import _write_case
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write_case(root, "paymentFailure")
            runs = root / "runs" / "paymentFailure"
            runs.mkdir(parents=True)
            saved = {**draft([]), "summary": {"text": "s", "evidence_ids": ["ev:missing"]}}
            (runs / "Full-Routed-calls.json").write_text(json.dumps(
                [{"role": "synthesizer", "message": {"content": json.dumps(saved)}}]), encoding="utf-8")
            (runs / "Full-Routed-report.json").write_text(json.dumps(draft([])), encoding="utf-8")
            rows = [{"case": "paymentFailure", "config": "Full-Routed", "citation_validity": None},
                    {"case": "paymentFailure", "config": "B1", "citation_validity": None}]
            out = rescore(rows, root=root)
        self.assertEqual(out[0]["citation_validity"], 0.0)
        self.assertEqual(out[0]["root_source_types"], 0)
        self.assertIsNone(out[0]["claims_removed_rate"])
        self.assertEqual(out[1], rows[1])


if __name__ == "__main__":
    unittest.main()


class SelfVersusFallbackTests(unittest.TestCase):
    def test_full_rows_split_own_conclusions_from_b1_fallback(self):
        from eval.run import _markdown, summarize
        base = {"split": "dev", "difficulty": "easy", "truth": "x", "hit_rank": 1, "citation_validity": None,
                "total_tokens": 1000, "seconds": 1.0, "partial": False}
        rows = [{**base, "case": "a", "config": "Full-Routed", "ranking": ["x"], "full_fallback": False},
                {**base, "case": "b", "config": "Full-Routed", "ranking": ["x"], "full_fallback": True},
                {**base, "case": "c", "config": "Full-Routed", "ranking": ["y"], "full_fallback": False},
                {**base, "case": "a", "config": "B1", "ranking": ["x"], "full_fallback": False}]
        items = {item["config"]: item for item in summarize(rows, {})["by_config_split"]}
        self.assertAlmostEqual(items["Full-Routed"]["fallback_rate"], 1 / 3, places=3)
        self.assertEqual((items["Full-Routed"]["AC@1_self"], items["Full-Routed"]["n_self"]), (0.5, 2))
        self.assertIsNone(items["B1"]["AC@1_self"])
        text = _markdown({**summarize(rows, {}), "warnings": []})
        self.assertIn("| 0.33 | 0.50 (2) |", text)
