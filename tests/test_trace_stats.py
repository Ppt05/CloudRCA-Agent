"""Software checks using handwritten synthetic_statistics.json, never research data."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from shared.snapshot import load_jaeger_snapshot
from shared.telemetry import JaegerSnapshot
from shared.trace_stats import analyze_snapshot


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "synthetic_statistics.json"
W = (3000000, 4000000)
B = (1000000, 2000000)


class TraceStatsTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.baseline, self.window = self.payload["data"]

    def report(self, window=W, baseline=B):
        return analyze_snapshot(JaegerSnapshot.model_validate(self.payload), window, baseline)

    def clear_errors(self):
        for span in self.window["spans"]:
            span["tags"] = []

    def test_statistics_and_b0_use_error_count_not_rate_or_latency(self):
        report = analyze_snapshot(load_jaeger_snapshot(FIXTURE), W, B)
        payment = report["statistics"]["window"][2]
        self.assertEqual(payment, {
            "service": "payment", "span_count": 2, "error_span_count": 2,
            "error_rate": 1.0, "p95_duration_us": 400,
            "error_spans": [{"trace_id": "d" * 32, "span_id": value * 16}
                            for value in ("2", "3")],
        })
        self.assertEqual(report["duration_unit"], "microseconds")
        self.assertEqual(report["p95_method"], "nearest_rank")
        self.assertEqual(report["b0"]["ranking"], [
            {"rank": 1, "service": "payment", "error_span_count": 2},
            {"rank": 2, "service": "checkout", "error_span_count": 1},
        ])
        self.assertEqual(self.report(baseline=None)["b0"]["ranking"], report["b0"]["ranking"])
        self.assertEqual(report["b0"]["status"], "ok")

    def test_error_rules_ignore_logs_http_codes_strings_and_other_tags(self):
        self.clear_errors()
        span = self.window["spans"][0]
        span["operationName"] = "error"
        span["logs"] = [{"fields": [{"key": "event", "value": "error"}]}]
        for tags in ([], None,
                     [{"key": "http.status_code", "type": "int64", "value": 404}],
                     [{"key": "http.status_code", "type": "int64", "value": 500}],
                     [{"key": "message", "type": "string", "value": "error"}],
                     [{"key": "error", "type": "bool", "value": False}],
                     [{"key": "otel.status_code", "type": "string", "value": "OK"}]):
            with self.subTest(tags=tags):
                span["tags"] = tags
                self.assertEqual(self.report()["b0"]["method"], "p95_increase_us")
        span.pop("tags")
        self.assertEqual(self.report()["b0"]["method"], "p95_increase_us")
        span["tags"] = [{"key": "otel.status_code", "type": "string", "value": "ERROR"}]
        self.assertEqual(self.report()["b0"]["ranking"][0]["service"], "checkout")
        span["tags"] += [{"key": "error", "type": "bool", "value": True}] * 2
        self.assertEqual(self.report()["b0"]["ranking"][0]["error_span_count"], 1)

    def test_malformed_consumed_error_tags_fail_without_guessing(self):
        for tags in ({}, [None], [{"key": "error", "type": "string", "value": "true"}],
                     [{"key": "error", "type": "bool", "value": 1}],
                     [{"key": "otel.status_code", "type": "string", "value": "error"}]):
            with self.subTest(tags=tags):
                self.window["spans"][0]["tags"] = tags
                with self.assertRaises(ValueError):
                    self.report()

    def test_latency_uses_absolute_increase_and_supports_zero_baseline(self):
        self.clear_errors()
        self.baseline["spans"][2]["duration"] = 0
        b0 = self.report()["b0"]
        self.assertEqual(b0["status"], "ok")
        self.assertEqual(b0["ranking"], [
            {"rank": 1, "service": "catalog", "p95_increase_us": 300},
            {"rank": 2, "service": "payment", "p95_increase_us": 200},
            {"rank": 3, "service": "checkout", "p95_increase_us": 100},
        ])
        self.assertEqual(b0["latency_changes"][0], {
            "service": "catalog", "window_p95_us": 300,
            "baseline_p95_us": 0, "p95_increase_us": 300,
        })

    def test_ties_share_rank_and_display_alphabetically_in_both_branches(self):
        self.window["spans"][2]["tags"] = []
        self.window["spans"][3]["tags"] = [{"key": "error", "type": "bool", "value": True}]
        rows = self.report()["b0"]["ranking"]
        self.assertEqual([row["service"] for row in rows], ["catalog", "checkout", "payment"])
        self.assertEqual([row["rank"] for row in rows], [1, 1, 1])
        self.clear_errors()
        rows = self.report()["b0"]["ranking"]
        self.assertEqual([row["service"] for row in rows], ["catalog", "payment", "checkout"])
        self.assertEqual([row["rank"] for row in rows], [1, 1, 3])

    def test_nearest_rank_p95_with_twenty_samples_and_one_sample(self):
        self.clear_errors()
        template = self.window["spans"][0]
        self.window["spans"] = [{**deepcopy(template), "spanID": f"{i:016x}", "duration": i}
                                for i in range(1, 21)]
        report = self.report()
        checkout = next(row for row in report["statistics"]["window"] if row["service"] == "checkout")
        self.assertEqual(checkout["span_count"], 20)
        self.assertEqual(checkout["p95_duration_us"], 19)
        prior = next(row for row in report["statistics"]["baseline"] if row["service"] == "checkout")
        self.assertEqual(prior["p95_duration_us"], 100)

    def test_windows_select_each_span_start_with_half_open_boundaries(self):
        original = self.window["spans"][0]
        times = (W[0] - 1, W[0], W[1] - 1, W[1])
        self.window["spans"] = [
            {**deepcopy(original), "spanID": f"{i:016x}", "startTime": start, "duration": 2000000}
            for i, start in enumerate(times, 1)
        ]
        self.baseline["spans"][0]["startTime"] = B[1]
        checkout = next(row for row in self.report()["statistics"]["window"] if row["service"] == "checkout")
        self.assertEqual(checkout["span_count"], 2)
        self.assertEqual([row["span_id"] for row in checkout["error_spans"]],
                         [f"{i:016x}" for i in (2, 3)])
        prior = next(row for row in self.report()["statistics"]["baseline"] if row["service"] == "checkout")
        self.assertEqual(prior["span_count"], 0)
        self.assertIsNone(prior["error_rate"])
        self.assertIsNone(prior["p95_duration_us"])

    def test_missing_baseline_window_or_service_samples_prevents_latency_ranking(self):
        self.clear_errors()
        b0 = self.report(baseline=None)["b0"]
        self.assertEqual(b0["status"], "insufficient_data")
        self.assertEqual(b0["ranking"], [])
        self.assertEqual(b0["gaps"], [{"reason": "missing_baseline_window"}])
        self.baseline["spans"] = self.baseline["spans"][:2]
        b0 = self.report()["b0"]
        self.assertEqual(b0["status"], "insufficient_data")
        self.assertEqual(b0["ranking"], [])
        self.assertEqual(b0["gaps"], [{"service": "catalog", "reason": "no_baseline_samples"}])
        self.assertEqual(len(b0["latency_changes"]), 2)
        b0 = self.report(baseline=(0, 1))["b0"]
        self.assertEqual(len(b0["gaps"]), 3)
        self.assertEqual(b0["ranking"], [])

    def test_empty_snapshot_and_empty_window_do_not_choose_a_service(self):
        empty = analyze_snapshot(JaegerSnapshot.model_validate({"data": []}), W, B)
        self.assertEqual(empty["statistics"], {"window": [], "baseline": []})
        for report in (empty, self.report(window=(5000000, 6000000))):
            self.assertEqual(report["b0"]["status"], "insufficient_data")
            self.assertEqual(report["b0"]["ranking"], [])

    def test_no_positive_latency_change_is_not_a_root_cause(self):
        self.clear_errors()
        for span in self.window["spans"]:
            span["duration"] = 1
        b0 = self.report()["b0"]
        self.assertEqual(b0["status"], "no_increase")
        self.assertEqual(b0["ranking"], [])
        self.assertEqual(b0["gaps"], [])

    def test_baseline_errors_warn_without_becoming_window_errors(self):
        self.clear_errors()
        self.baseline["spans"][0]["tags"] = [{"key": "error", "type": "bool", "value": True}]
        report = self.report()
        self.assertEqual(report["warnings"], [{"service": "checkout", "reason": "baseline_contains_error_spans"}])
        self.assertEqual(report["b0"]["method"], "p95_increase_us")

    def test_excluded_demo_services_stay_in_statistics_but_not_candidates(self):
        for service in ("flagd", "loadgenerator"):
            with self.subTest(service=service):
                for process in self.window["processes"].values():
                    process["serviceName"] = service
                report = self.report()
                self.assertIn(service, [row["service"] for row in report["statistics"]["window"]])
                self.assertEqual(report["b0"]["ranking"], [])
                self.assertEqual(report["b0"]["excluded_services"], [service])

    def test_input_order_and_process_id_reuse_do_not_change_results(self):
        original = self.report()
        saved = deepcopy(self.payload)
        self.report()
        self.assertEqual(self.payload, saved)
        self.payload["data"].reverse()
        for trace in self.payload["data"]:
            trace["spans"].reverse()
        self.assertEqual(self.report(), original)

    def test_invalid_windows_are_rejected(self):
        for window in ((1, 1), (2, 1), (-1, 1), (True, 2), (1.0, 2), (1,), (1, 2, 3)):
            with self.subTest(window=window), self.assertRaises(ValueError):
                self.report(window=window)
        for baseline in ((2, 1), (0, W[0] + 1), (W[1], W[1] + 1)):
            with self.subTest(baseline=baseline), self.assertRaises(ValueError):
                self.report(baseline=baseline)

    def test_stats_cli_json_and_invalid_arguments(self):
        def run(path, *args):
            return subprocess.run([sys.executable, "-m", "shared.snapshot", str(path), *args],
                                  cwd=ROOT, capture_output=True, text=True, check=False)

        args = ("--stats", "--window", *map(str, W), "--baseline", *map(str, B))
        result = run(FIXTURE, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(json.loads(result.stdout), self.report())
        for flags in (("--stats",), ("--window", "1", "2"),
                      ("--stats", "--graph"), ("--stats", "--window", "2", "1"),
                      ("--stats", "--window", "bad", "2")):
            with self.subTest(flags=flags):
                result = run(FIXTURE, *flags)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad_tags.json"
            self.window["spans"][0]["tags"][0]["value"] = "synthetic-private-input"
            path.write_text(json.dumps(self.payload), encoding="utf-8")
            result = run(path, *args)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("synthetic-private-input", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
