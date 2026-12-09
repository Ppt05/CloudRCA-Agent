"""Metric citations must be above the baseline peak; removed propagation steps do not make a report partial."""

import unittest

from backend.agents import _metric_not_elevated, _baseline_peaks, confirmed_hypotheses, validate_report
from backend.analysis import analyze_input
from scripts.demo_request import demo_request

FLAT = "ev:metric:payment_cpu@10001500-10001501"      # W 1.0, baseline peak 1.5
RAISED = "ev:metric:checkout_cpu@10001500-10001501"   # W 4.0, baseline peak 3.0


class MetricDirectionTests(unittest.TestCase):
    def setUp(self):
        self.data = analyze_input(demo_request())
        self.registry = self.data["evidence"]
        self.services = {row["service"] for row in self.data["b1"]["services"]}
        self.error_span = next(k for k, v in self.registry.items() if v["source"] == "jaeger_snapshot"
                               and v.get("scope") == "W" and v["service"] == "payment" and v.get("error_marked"))
        self.log = next(k for k, v in self.registry.items() if v["source"] == "normalized_log_snapshot"
                        and v.get("scope") == "W" and v["service"] == "payment")

    def draft(self, root_ids, propagation=()):
        return {"summary": {"text": "s", "evidence_ids": []},
                "root_cause": {"text": "payment fails", "evidence_ids": root_ids, "service": "payment",
                               "mechanism": "errors", "confidence": "high"},
                "propagation": list(propagation), "alternatives": [], "gaps": [], "next_steps": []}

    def test_peaks_and_direction(self):
        peaks = _baseline_peaks(self.registry)
        self.assertEqual(peaks["payment_cpu"], 1.5)
        self.assertTrue(_metric_not_elevated(FLAT, self.registry, peaks))
        self.assertFalse(_metric_not_elevated(RAISED, self.registry, peaks))
        self.assertFalse(_metric_not_elevated(self.error_span, self.registry, peaks))

    def test_flat_metric_citation_is_dropped_but_claim_kept(self):
        report, problems = validate_report(self.draft([self.error_span, self.log, FLAT]), self.registry, self.services)
        self.assertEqual(report["root_cause"]["evidence_ids"], [self.error_span, self.log])
        self.assertTrue(any(gap.startswith("metric citation removed") for gap in report["gaps"]))
        self.assertEqual(problems, [])
        self.assertFalse(report["claims_removed"])

    def test_claim_resting_only_on_a_flat_metric_is_removed(self):
        report, problems = validate_report(self.draft([FLAT]), self.registry, self.services)
        self.assertIsNone(report["root_cause"])
        self.assertTrue(report["claims_removed"])

    def test_raised_metric_is_kept(self):
        report, _ = validate_report(self.draft([self.error_span, RAISED]), self.registry, self.services)
        self.assertIn(RAISED, report["root_cause"]["evidence_ids"])

    def test_flat_metric_does_not_confirm_a_hypothesis(self):
        state = {"hypotheses": {"hypotheses": [{"hypothesis_id": "H1", "service": "payment", "mechanism": "cpu"}]},
                 "context": {"findings": [{"hypothesis_id": "H1", "verdict": "supports", "text": "x",
                                           "evidence_ids": [self.log, FLAT]}]}}
        self.assertEqual(confirmed_hypotheses(state, self.registry, self.services), [])
        state["context"]["findings"][0]["evidence_ids"] = [self.log, self.error_span]
        self.assertEqual(len(confirmed_hypotheses(state, self.registry, self.services)), 1)

    def test_removed_propagation_step_is_counted_but_not_partial(self):
        # checkout's spans carry no error in W: the graph check removes this step.
        checkout = next(k for k, v in self.registry.items() if v["source"] == "jaeger_snapshot"
                        and v.get("scope") == "W" and v["service"] == "checkout")
        step = {"text": "payment errors reach checkout", "evidence_ids": [checkout]}
        edges = self.data["graph"]["edges"]
        report, problems = validate_report(self.draft([self.error_span, self.log], [step]), self.registry,
                                           self.services, edges)
        self.assertEqual(report["propagation"], [])
        self.assertEqual(report["propagation_removed"], 1)
        self.assertFalse(report["claims_removed"])
        self.assertTrue(problems)  # still offered to the one repair round

    def test_fabricated_citation_still_makes_it_partial(self):
        step = {"text": "invented", "evidence_ids": ["ev:missing"]}
        report, _ = validate_report(self.draft([self.error_span, self.log], [step]), self.registry, self.services)
        self.assertTrue(report["claims_removed"])


if __name__ == "__main__":
    unittest.main()
