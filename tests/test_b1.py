"""Hand-calculated synthetic cases; never research labels or model tuning."""

from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

from pydantic import ValidationError

from shared.b1 import COMPONENTS, analyze_b1, combine_components
from shared.logs import LogRecord, load_log_snapshot
from shared.signals import SignalSnapshot, load_signal_snapshot
from shared.telemetry import JaegerSnapshot


ROOT = Path(__file__).resolve().parents[1]
W, B = (10000000, 11000000), (1000000, 2000000)
DRAIN_AVAILABLE = importlib.util.find_spec("drain3") is not None


def component_rows(raw, propagation=0.0):
    return {"components": {name: {"raw_value": value, "evidence_ids": [], "calculation": {},
                                   "missing_reason": None if value is not None else "missing_source"}
                            for name, value in zip(COMPONENTS, raw)},
            "P_prop": {"raw_value": propagation, "evidence_ids": []}}


class B1Tests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads((ROOT / "tests/fixtures/synthetic_correlation.json").read_text(encoding="utf-8"))
        self.signals = json.loads((ROOT / "tests/fixtures/synthetic_signals.json").read_text(encoding="utf-8"))
        self.logs = load_log_snapshot(ROOT / "tests/fixtures/synthetic_logs.ndjson")

    def run_b1(self, baseline=B, signals=True):
        return analyze_b1(JaegerSnapshot.model_validate(self.payload), W, baseline,
                          signals=SignalSnapshot.model_validate(self.signals) if signals else None)

    def test_full_formula_normalization_fixed_weights_and_downstream_factor_by_hand(self):
        result = combine_components({
            "checkout": component_rows([0, 0, 1, 1, 2], 1.0),
            "payment": component_rows([0.5, 1500, 0, 0, 0], 0.0),
        })
        # checkout: (.2 + .2 + .2) * (1-.5) = .3; payment: .2+.2=.4.
        self.assertEqual(result["ranking"], [
            {"rank": 1, "service": "payment", "score": 0.4},
            {"rank": 2, "service": "checkout", "score": 0.3},
        ])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["normalization"]["M_res"]["maximum"], 2)
        self.assertEqual(result["weights"], dict.fromkeys(COMPONENTS, .2))
        self.assertEqual(result["lambda"], .5)

    def test_missing_component_is_not_zero_or_renormalized_or_full_b1(self):
        result = combine_components({"a": component_rows([1, 1, None, 1, 1]),
                                     "b": component_rows([1, 1, 1, 1, 1])})
        self.assertEqual(result["status"], "partial")
        # D-01: provisional ranking by partial_score; missing G_log is listed, not imputed.
        self.assertEqual(result["ranking_basis"], "available_components_only")
        self.assertEqual(result["ranking"], [
            {"rank": 1, "service": "b", "score": 1.0, "missing_components": []},
            {"rank": 2, "service": "a", "score": .8, "missing_components": ["G_log"]},
        ])
        self.assertEqual(result["services"][0]["partial_score"], .8)
        self.assertEqual(result["services"][0]["available_weight"], .8)
        self.assertIsNone(result["services"][0]["components"]["G_log"]["normalized_value"])
        self.assertTrue(all(row["score"] is None for row in result["services"]))
        self.assertFalse(result["normalization"]["G_log"]["population_complete"])
        result = combine_components({"a": component_rows([1, 1, 1, 1, 1], None)})
        self.assertIsNone(result["services"][0]["partial_score"])
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["unranked"][0]["service"], "a")

    def test_ties_zero_columns_and_top_five_boundary_are_explicit(self):
        result = combine_components({service: component_rows([0, 0, 0, 0, 0]) for service in ("b", "a")})
        self.assertEqual(result["ranking"], [{"rank": 1, "service": service, "score": 0.0} for service in ("a", "b")])
        result = combine_components({str(i): component_rows([1, 1, 1, 1, 1]) for i in range(6)})
        self.assertEqual(len(result["ranking"]), 5)
        self.assertTrue(result["tie_at_cutoff"])
        self.assertEqual({row["rank"] for row in result["ranking"]}, {1})
        self.assertEqual(len(result["services"]), 6)

    def test_own_error_latency_resource_zscore_and_events_are_hand_calculable(self):
        result = self.run_b1()
        checkout, payment = result["b1"]["services"]
        self.assertEqual(payment["components"]["E_own"]["raw_value"], .5)
        self.assertEqual(payment["components"]["E_own"]["calculation"]["numerator"], 1)
        self.assertEqual(payment["components"]["L_self"]["raw_value"], 1500)
        self.assertEqual(payment["P_prop"]["raw_value"], 0)
        self.assertEqual(checkout["components"]["M_res"]["raw_value"], 2)
        self.assertEqual(checkout["components"]["M_res"]["calculation"]["resources"]["memory"]["positive_z"], 1)
        self.assertEqual(checkout["components"]["K_k8s"]["raw_value"], 1)
        self.assertEqual(payment["components"]["K_k8s"]["raw_value"], 0)
        self.assertEqual(checkout["partial_score"], .4)
        self.assertEqual(payment["partial_score"], .4)
        self.assertIsNone(payment["score"])
        self.assertTrue(result["b1"]["warnings"])
        self.assertIn("heuristic", result["b1"]["interpretation"])

    def test_downstream_error_is_a_heuristic_ratio_not_a_causal_claim(self):
        self.payload["data"][0]["spans"][0]["tags"] = [{"key": "error", "type": "bool", "value": True}]
        result = self.run_b1()
        checkout, payment = result["b1"]["services"]
        self.assertEqual(checkout["P_prop"]["raw_value"], 1)
        self.assertEqual(checkout["components"]["E_own"]["raw_value"], 0)
        self.assertEqual(checkout["partial_score"], .2)
        self.assertEqual(payment["partial_score"], .4)
        self.assertNotIn("root_cause", result)
        self.assertNotIn("propagation", result)

    def test_missing_baseline_sources_and_empty_data_remain_partial(self):
        result = self.run_b1(baseline=None, signals=False)
        for row in result["b1"]["services"]:
            for name in ("L_self", "G_log", "M_res", "K_k8s"):
                self.assertIsNone(row["components"][name]["raw_value"])
            self.assertIsNone(row["score"])
        self.assertEqual(result["b1"]["ranking_basis"], "available_components_only")
        self.assertTrue(all(set(entry["missing_components"]) == {"L_self", "G_log", "K_k8s", "M_res"}
                            for entry in result["b1"]["ranking"]))
        empty = analyze_b1(JaegerSnapshot.model_validate({"data": []}), W, B)
        self.assertEqual(empty["b1"]["status"], "partial")
        self.assertEqual(empty["b1"]["services"], [])

    def test_services_without_spans_are_candidates_from_each_scoped_source(self):
        signals = SignalSnapshot.model_validate({
            "events": [{"uid": "cart-backoff", "service": "cart", "timestamp_us": W[0],
                        "event_type": "Warning", "reason": "BackOff"}],
            "metrics": [{"query_key": "cpu", "service": "metrics-only", "resource": "cpu",
                         "unit": "cores", "timestamp_us": W[0], "value": 1.0}],
        })
        logs = [LogRecord(index="synthetic", doc_id="only-log", service="logs-only",
                          timestamp_us=W[0], body="connection failed", severity="ERROR")]
        result = analyze_b1(JaegerSnapshot.model_validate({"data": []}), W, B, logs, signals)
        rows = {row["service"]: row for row in result["b1"]["services"]}
        self.assertEqual(set(rows), {"cart", "logs-only", "metrics-only"})
        self.assertEqual(rows["cart"]["components"]["K_k8s"]["raw_value"], 1)
        self.assertEqual(rows["cart"]["components"]["K_k8s"]["evidence_ids"], ["ev:k8s:cart-backoff"])
        for row in rows.values():
            for part in (row["components"]["E_own"], row["components"]["L_self"], row["P_prop"]):
                self.assertIsNone(part["raw_value"])
                self.assertIn("no_spans_in_analysis_window", part["missing_reason"])
            self.assertIsNone(row["score"])
            self.assertIsNone(row["partial_score"])
        self.assertEqual(result["b1"]["weights"], dict.fromkeys(COMPONENTS, .2))
        self.assertEqual(result["b1"]["lambda"], .5)
        self.assertEqual(result["b1"]["ranking"], [])
        mixed = analyze_b1(JaegerSnapshot.model_validate(self.payload), W, B, logs, signals)
        self.assertEqual({row["service"] for row in mixed["b1"]["services"]},
                         {"cart", "logs-only", "metrics-only", "checkout", "payment"})

    def test_candidate_scope_includes_baseline_but_excludes_context_and_demo_helpers(self):
        logs = [LogRecord(index="synthetic", doc_id=str(i), service=service,
                          timestamp_us=timestamp, body="synthetic")
                for i, (service, timestamp) in enumerate((
                    ("baseline-only", B[0]), ("before", B[0] - 1), ("gap", B[1]),
                    ("after", W[1]), ("flagd", W[0]), ("loadgenerator", W[0])))]
        signals = SignalSnapshot.model_validate({
            "events": [{"uid": "outside", "service": "outside-event", "timestamp_us": W[1],
                        "event_type": "Warning", "reason": "BackOff"}],
            "metrics": [{"query_key": "outside", "service": "outside-metric", "resource": "cpu",
                         "unit": "cores", "timestamp_us": B[1], "value": 1.0}],
        })
        result = analyze_b1(JaegerSnapshot.model_validate(self.payload), W, B, logs, signals)
        self.assertEqual([row["service"] for row in result["b1"]["services"]],
                         ["baseline-only", "checkout", "payment"])

    def test_metric_only_service_keeps_measured_resource_component_without_inventing_span_scores(self):
        signals = SignalSnapshot.model_validate({"metrics": [
            {"query_key": resource, "service": "cart", "resource": resource, "unit": unit,
             "timestamp_us": timestamp, "value": value}
            for resource, unit in (("cpu", "cores"), ("memory", "bytes"))
            for timestamp, value in ((B[0], 1.0), (B[0] + 1, 3.0), (W[0], 4.0))
        ]})
        report = analyze_b1(JaegerSnapshot.model_validate({"data": []}), W, B, signals=signals)
        row, = report["b1"]["services"]
        self.assertEqual(row["service"], "cart")
        self.assertEqual(row["components"]["M_res"]["raw_value"], 2.0)
        for component in (row["components"]["E_own"], row["components"]["L_self"], row["P_prop"]):
            self.assertIsNone(component["raw_value"])
            self.assertEqual(component["missing_reason"], "no_spans_in_analysis_window")
        self.assertIsNone(row["components"]["K_k8s"]["raw_value"])
        self.assertIsNone(row["components"]["G_log"]["raw_value"])
        self.assertIsNone(row["partial_score"])
        self.assertIsNone(row["score"])
        self.assertEqual(report["b1"]["ranking"], [])
        for eid in row["components"]["M_res"]["evidence_ids"]:
            self.assertEqual(report["evidence"][eid]["service"], "cart")

    def test_zero_error_denominator_and_zero_metric_variance_have_defined_handling(self):
        self.payload["data"][0]["spans"][1]["tags"] = []
        for sample in self.signals["metrics"]:
            sample["value"] = 1.0
        result = self.run_b1()
        for row in result["b1"]["services"]:
            self.assertEqual(row["P_prop"]["raw_value"], 0)
            self.assertEqual(row["components"]["E_own"]["raw_value"], 0)
            self.assertEqual(row["components"]["M_res"]["raw_value"], 0)
        self.signals["metrics"][2]["value"] = 2.0
        component = self.run_b1()["b1"]["services"][0]["components"]["M_res"]
        self.assertIsNone(component["raw_value"])
        self.assertEqual(component["missing_reason"], "zero_baseline_variance_with_change")

    def test_insufficient_metric_samples_and_invalid_topology_are_not_scores(self):
        self.signals["metrics"].pop(0)
        self.payload["data"][0]["spans"][1]["references"][0]["spanID"] = "f" * 16
        result = self.run_b1()
        checkout, payment = result["b1"]["services"]
        self.assertEqual(checkout["components"]["M_res"]["missing_reason"], "insufficient_metric_samples")
        self.assertIsNone(payment["components"]["E_own"]["raw_value"])
        self.assertIsNone(payment["P_prop"]["raw_value"])
        self.assertIsNone(payment["partial_score"])

    def test_child_far_outside_parent_drops_one_span_not_the_service(self):
        # payment child ends 20 ms after the checkout root (beyond the 15 ms skew tolerance).
        self.payload["data"][0]["spans"][1]["duration"] = 29000
        result = self.run_b1()["b1"]
        checkout = next(row for row in result["services"] if row["service"] == "checkout")
        self.assertIsNotNone(checkout["components"]["E_own"]["raw_value"])
        self.assertIsNotNone(checkout["P_prop"]["raw_value"])
        latency = checkout["components"]["L_self"]
        self.assertEqual(latency["calculation"]["skipped_skewed_spans"], 1)
        self.assertEqual(latency["calculation"]["window_count"], 1)  # the internal span only
        self.assertIsNotNone(checkout["partial_score"])
        self.assertNotIn("checkout", [row["service"] for row in result.get("unranked", [])])

    def test_component_evidence_resolves_to_inputs_and_definitions_are_present(self):
        result = self.run_b1()
        for row in result["b1"]["services"]:
            for component in [*row["components"].values(), row["P_prop"]]:
                self.assertIn("calculation", component)
                for eid in component["evidence_ids"]:
                    self.assertIn(eid, result["evidence"])
                    self.assertNotEqual(result["evidence"][eid]["source"], "b1_score")
        self.assertEqual(result["evidence"][f"ev:span:{'a' * 32}/{'2' * 16}"]["error_marked"], True)

    def test_input_order_does_not_change_b1_or_source_evidence(self):
        result = self.run_b1()
        self.payload["data"].reverse()
        for trace in self.payload["data"]:
            trace["spans"].reverse()
        self.signals["metrics"].reverse()
        self.signals["events"].reverse()
        self.assertEqual(self.run_b1(), result)

    def test_invalid_signal_ids_units_and_nonfinite_values_are_rejected(self):
        for change in ("duplicate", "unit", "nonfinite"):
            payload = deepcopy(self.signals)
            if change == "duplicate":
                payload["metrics"].append(payload["metrics"][0])
            elif change == "unit":
                payload["metrics"][0]["unit"] = "bytes"
            else:
                payload["metrics"][0]["value"] = float("inf")
            with self.subTest(change=change), self.assertRaises(ValidationError):
                SignalSnapshot.model_validate(payload)
        for invalid in (float("nan"), 10 ** 1000):
            with self.subTest(invalid_type=type(invalid).__name__), self.assertRaises(ValueError):
                combine_components({"x": component_rows([invalid, 0, 0, 0, 0])})

    @unittest.skipUnless(DRAIN_AVAILABLE, "Drain3 is not installed; no synthetic replacement for the real miner")
    def test_real_drain3_new_error_template_count_and_lineage(self):
        logs = [LogRecord(index="synthetic", doc_id=str(i), timestamp_us=t, service="payment",
                          body=body, severity="ERROR")
                for i, (t, body) in enumerate(((1000100, "alpha"), (10001000, "alpha"), (10002000, "beta")))]
        result = analyze_b1(JaegerSnapshot.model_validate(self.payload), W, B, logs,
                            SignalSnapshot.model_validate(self.signals))
        checkout, payment = result["b1"]["services"]
        self.assertEqual(payment["components"]["G_log"]["raw_value"], 1)
        self.assertEqual(payment["score"], .6)
        self.assertEqual(checkout["score"], .4)
        self.assertEqual(result["b1"]["status"], "complete")
        for eid in payment["components"]["G_log"]["evidence_ids"]:
            for log_id in result["evidence"][eid]["lineage"]:
                self.assertIn(log_id, result["evidence"])

    def test_b1_cli_reuses_snapshot_and_does_not_require_cloud(self):
        args = [sys.executable, "-m", "shared.snapshot", "tests/fixtures/synthetic_correlation.json", "--b1",
                "--signals", "tests/fixtures/synthetic_signals.json", "--window", *map(str, W), "--baseline", *map(str, B)]
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["b1"]["status"], "partial")
        self.assertEqual([row["service"] for row in report["b1"]["ranking"]], ["checkout", "payment"])
        self.assertEqual(report["b1"]["services"][1]["partial_score"], .4)
        self.assertEqual(load_signal_snapshot(ROOT / "tests/fixtures/synthetic_signals.json").events[0].reason, "Unhealthy")

    def test_demo_request_produces_a_provisional_top_five(self):
        # Regression: one service without W spans used to empty the whole ranking.
        from backend.analysis import analyze_input
        from scripts.demo_request import demo_request
        result = analyze_input(demo_request())
        ranking = result["b1"]["ranking"]
        self.assertEqual([row["service"] for row in ranking][:1], ["payment"])
        self.assertIn("other", [row["service"] for row in result["b1"]["unranked"]])


if __name__ == "__main__":
    unittest.main()
