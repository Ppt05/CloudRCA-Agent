"""Handwritten synthetic fixtures only; no cloud, credentials or research labels."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pydantic import ValidationError

from shared.correlation import compute_self_times, correlate_logs, correlate_snapshot
from shared.logs import LogRecord, load_log_snapshot
from shared.service_graph import build_service_graph
from shared.snapshot import load_jaeger_snapshot
from shared.telemetry import JaegerSnapshot
from shared.trace_stats import analyze_snapshot


ROOT = Path(__file__).resolve().parents[1]
TRACES = ROOT / "tests/fixtures/synthetic_correlation.json"
LOGS = ROOT / "tests/fixtures/synthetic_logs.ndjson"
W, B = (10000000, 11000000), (1000000, 2000000)


class CorrelationTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(TRACES.read_text(encoding="utf-8"))
        self.logs = load_log_snapshot(LOGS)

    def snapshot(self):
        return JaegerSnapshot.model_validate(self.payload)

    def log(self, **changes):
        return LogRecord.model_validate({
            "index": "synthetic-logs", "doc_id": "test", "timestamp_us": 10002500,
            "service": "payment", "pod": "payment-0", "body": "synthetic", **changes,
        })

    def test_fixture_joins_all_three_levels_and_preserves_unmatched(self):
        result = correlate_logs(self.snapshot(), self.logs)
        matches = {row["log_evidence_id"].rsplit("/", 1)[1]: row for row in result["matches"]}
        self.assertEqual(matches["l1"]["level"], "L1")
        self.assertEqual(matches["l2"]["level"], "L2")
        self.assertEqual(matches["l2"]["span_evidence_ids"], [f"ev:span:{'a' * 32}/{'2' * 16}"])
        self.assertEqual(matches["l3"]["level"], "L3")
        self.assertEqual(matches["l3"]["basis"], "time_only_hint")
        self.assertEqual(matches["l3"]["confidence"], "low")
        self.assertEqual(matches["l3"]["span_evidence_ids"],
                         [f"ev:span:{'a' * 32}/{value * 16}" for value in ("2", "3")])
        self.assertEqual(result["unmatched_by_service"]["payment"], [{
            "log_evidence_id": "ev:log:synthetic-logs/missing-span", "reason": "span_not_found",
        }])
        self.assertEqual(set(result["unmatched_by_service"]), {"checkout", "other", "payment"})

    def test_explicit_unresolved_ids_never_fall_back_to_time_matching(self):
        for changes, reason in (({"trace_id": "c" * 32, "span_id": "2" * 16}, "span_not_found"),
                                ({"span_id": "2" * 16}, "span_id_without_trace_id"),
                                ({"trace_id": "a" * 32, "span_id": "1" * 16}, "service_mismatch")):
            with self.subTest(reason=reason):
                result = correlate_logs(self.snapshot(), [self.log(**changes)])
                self.assertEqual(result["matches"], [])
                self.assertEqual(result["unmatched_by_service"]["payment"][0]["reason"], reason)

    def test_trace_only_requires_unique_known_service_root(self):
        trace = self.payload["data"][0]
        log = self.log(trace_id=trace["traceID"])
        for refs, reason in (([], "ambiguous_service_root"),
                             (None, "incomplete_service_parentage"),
                             ([{"refType": "CHILD_OF", "traceID": trace["traceID"], "spanID": "f" * 16}],
                              "incomplete_service_parentage")):
            with self.subTest(reason=reason, refs=refs):
                trace["spans"][2]["references"] = refs
                result = correlate_logs(self.snapshot(), [log])
                self.assertEqual(result["matches"], [])
                self.assertEqual(result["unmatched_by_service"]["payment"][0]["reason"], reason)

    def test_time_only_requires_same_service_pod_and_two_second_boundary(self):
        snapshot = self.snapshot()
        start = 10001000
        for timestamp, matched in ((start - 2000000, True), (start - 2000001, False),
                                   (10005000 + 2000000, True), (10005000 + 2000001, False)):
            with self.subTest(timestamp=timestamp):
                result = correlate_logs(snapshot, [self.log(timestamp_us=timestamp)])
                self.assertEqual(bool(result["matches"]), matched)
        for changes in ({"pod": "other-pod"}, {"pod": None}, {"service": "other"}):
            with self.subTest(changes=changes):
                self.assertEqual(correlate_logs(snapshot, [self.log(**changes)])["matches"], [])

    def test_missing_or_conflicting_process_pod_metadata_is_not_guessed(self):
        process = self.payload["data"][0]["processes"]["p2"]
        for tags in (None, [], [{"key": "k8s.pod.name", "type": "string", "value": "payment-0"},
                               {"key": "k8s.pod.name", "type": "string", "value": "other"}]):
            with self.subTest(tags=tags):
                process["tags"] = tags
                self.assertEqual(correlate_logs(self.snapshot(), [self.log()])["matches"], [])

    def test_self_time_unions_overlapping_direct_children_including_internal_spans(self):
        rows = {row["evidence_id"]: row for row in compute_self_times(self.snapshot())["spans"]}
        root = rows[f"ev:span:{'a' * 32}/{'1' * 16}"]
        self.assertEqual(root["self_time_us"], 5000)
        self.assertEqual(root["child_evidence_ids"], [f"ev:span:{'a' * 32}/{value * 16}" for value in ("2", "4")])
        self.assertEqual(rows[f"ev:span:{'a' * 32}/{'2' * 16}"]["self_time_us"], 3000)
        self.assertEqual(rows[f"ev:span:{'b' * 32}/{'2' * 16}"]["self_time_us"], 1500)
        self.assertEqual(compute_self_times(self.snapshot())["gaps"], [])

    def test_zero_duration_leaf_and_duplicate_reference(self):
        trace = self.payload["data"][0]
        trace["spans"][1]["references"] *= 2
        self.assertEqual(compute_self_times(self.snapshot())["spans"][0]["self_time_us"], 5000)
        trace["spans"] = [trace["spans"][0]]
        trace["spans"][0]["duration"] = 0
        self.assertEqual(compute_self_times(self.snapshot())["spans"][0]["self_time_us"], 0)

    def test_child_outside_parent_yields_null_not_negative_or_precise_estimate(self):
        # Was 20000 (11 ms past the parent); now beyond the 15 ms clock-skew tolerance.
        self.payload["data"][0]["spans"][1]["duration"] = 30000
        result = compute_self_times(self.snapshot())
        self.assertIsNone(result["spans"][0]["self_time_us"])
        self.assertEqual(result["spans"][0]["self_time_invalid_reason"], "child_outside_parent_interval")
        self.assertEqual(result["gaps"][0]["reason"], "child_outside_parent_interval")
        self.assertEqual(result["gaps"][0]["child_span_id"], "2" * 16)
        self.assertEqual(result["gaps"][0]["excess_us"], 21000)

    def test_small_clock_skew_is_clamped_without_gap(self):
        # Child ends 0.2 ms after its parent: clamp to the parent, no gap.
        self.payload["data"][0]["spans"][1]["duration"] = 9200
        result = compute_self_times(self.snapshot())
        root = result["spans"][0]
        self.assertEqual(result["gaps"], [])
        self.assertIsNone(root["self_time_invalid_reason"])
        self.assertEqual(root["self_time_us"], 1000)

    def test_cycles_disable_self_time_and_trace_only_root_selection(self):
        trace = self.payload["data"][0]
        trace["spans"][0]["references"] = [{
            "refType": "CHILD_OF", "traceID": trace["traceID"], "spanID": "3" * 16,
        }]
        result = compute_self_times(self.snapshot())
        self.assertTrue(all(row["self_time_us"] is None for row in result["spans"] if row["trace_id"] == trace["traceID"]))
        self.assertIn({"trace_id": trace["traceID"], "reason": "cyclic_span_parentage"}, result["gaps"])
        self.assertEqual(correlate_logs(self.snapshot(), [self.log(trace_id=trace["traceID"])])["matches"], [])
        trace["spans"][0]["references"][0]["spanID"] = "1" * 16
        self.assertIsNone(compute_self_times(self.snapshot())["spans"][0]["self_time_us"])

    def test_integrated_report_reuses_statistics_graph_and_resolves_evidence_ids(self):
        snapshot = self.snapshot()
        result = correlate_snapshot(snapshot, W, B, self.logs)
        self.assertEqual(result["statistics"], analyze_snapshot(snapshot, W, B))
        self.assertEqual(result["graph"], {"scope": "whole_snapshot_context", **build_service_graph(snapshot)})
        self.assertEqual(result["logs"]["selected_count"], 7)
        self.assertEqual(result["logs"]["outside_window_count"], 1)
        self.assertEqual(len(result["logs"]["matches"]), 4)
        for match in result["logs"]["matches"]:
            self.assertIn(match["log_evidence_id"], result["evidence"])
            for span_id in match["span_evidence_ids"]:
                self.assertIn(span_id, result["evidence"])
        for item in result["evidence"].values():
            for child in item.get("child_evidence_ids", []):
                self.assertIn(child, result["evidence"])
        self.assertEqual(result["self_time"]["statistics"]["W"][1]["p95_self_time_us"], 3000)
        self.assertEqual(result["status"], "partial")
        self.assertIn({"reason": "metrics_not_provided"}, result["gaps"])
        self.assertIn({"reason": "kubernetes_events_not_provided"}, result["gaps"])
        self.assertEqual(result["evidence"]["ev:log:synthetic-logs/l1"]["body"], "synthetic payment failure")
        self.assertNotIn("root_cause", result)

    def test_evidence_keeps_verifiable_content_and_redacts_sensitive_values(self):
        span = self.payload["data"][0]["spans"][1]
        span["operationName"] = "POST /checkout?token=synthetic-operation-secret"
        span["tags"] += [
            {"key": "http.status_code", "type": "int64", "value": 503},
            {"key": "http.request.header.authorization", "type": "string", "value": "Bearer synthetic-auth-secret"},
            {"key": "details", "type": "string", "value": 'password="synthetic password secret"'},
        ]
        log = self.log(body='cart timeout peer=10.20.30.40 password=synthetic-log-secret email=person@example.com',
                       severity="ERROR", exception_type="ConnectionError")
        result = correlate_snapshot(self.snapshot(), W, B, [log])
        evidence = result["evidence"]
        logged = evidence[log.evidence_id]
        self.assertEqual(logged["body"], "cart timeout peer=[REDACTED] password=[REDACTED] email=[REDACTED]")
        self.assertEqual(logged["exception_type"], "ConnectionError")
        self.assertEqual(logged["timestamp_us"], log.timestamp_us)
        self.assertEqual(logged["scope"], "W")
        self.assertEqual(logged["source"], "normalized_log_snapshot")
        self.assertEqual((logged["trace_id"], logged["span_id"]), (log.trace_id, log.span_id))
        saved = evidence[f"ev:span:{span['traceID']}/{span['spanID']}"]
        self.assertEqual(saved["operation_name"], "POST /checkout?token=[REDACTED]")
        self.assertEqual(saved["tags"][0], {"key": "error", "type": "bool", "value": True})
        self.assertEqual(saved["tags"][1]["value"], 503)
        self.assertEqual(saved["tags"][2]["value"], "[REDACTED]")
        self.assertEqual(saved["start_time_us"], span["startTime"])
        self.assertEqual(saved["source"], "jaeger_snapshot")
        for secret in ("synthetic-operation-secret", "synthetic-auth-secret", "synthetic password secret",
                       "synthetic-log-secret", "person@example.com"):
            self.assertNotIn(secret, json.dumps(result))
        self.assertIn("synthetic-operation-secret", span["operationName"])

    def test_missing_logs_are_different_from_explicit_empty_and_empty_traces(self):
        snapshot = self.snapshot()
        missing = correlate_snapshot(snapshot, W, logs=None)
        empty = correlate_snapshot(snapshot, W, logs=[])
        self.assertEqual(missing["logs"]["source_status"], "not_provided")
        self.assertEqual(empty["logs"]["source_status"], "provided")
        self.assertIn({"reason": "logs_not_provided"}, missing["gaps"])
        self.assertIn({"reason": "no_logs_in_windows"}, empty["gaps"])
        self.assertIn({"reason": "baseline_not_provided"}, missing["gaps"])
        result = correlate_snapshot(JaegerSnapshot.model_validate({"data": []}), W, B, self.logs)
        self.assertIn({"reason": "no_spans_in_analysis_window"}, result["gaps"])
        self.assertEqual(result["logs"]["matches"], [])

    def test_log_time_selection_is_half_open_and_id_match_can_reference_context(self):
        logs = [self.log(doc_id=str(t), timestamp_us=t, trace_id="b" * 32,
                         span_id="2" * 16) for t in (W[0] - 1, W[0], W[1] - 1, W[1])]
        result = correlate_snapshot(self.snapshot(), W, B, logs)
        self.assertEqual(result["logs"]["selected_count"], 2)
        self.assertEqual(result["logs"]["outside_window_count"], 2)
        self.assertEqual(result["evidence"][f"ev:span:{'b' * 32}/{'2' * 16}"]["scope"], "B")
        self.assertTrue(all(row["level"] == "L1" for row in result["logs"]["matches"]))

    def test_missing_parent_remains_gap_without_inventing_edges(self):
        self.payload["data"][0]["spans"][1]["references"][0]["spanID"] = "f" * 16
        result = correlate_snapshot(self.snapshot(), W, B, self.logs)
        self.assertTrue(any(gap["reason"] == "missing_parent" for gap in result["gaps"]))
        self.assertFalse(any(edge["evidence"][0]["trace_id"] == "a" * 32 for edge in result["graph"]["edges"]))

    def test_order_is_deterministic_and_inputs_are_unchanged(self):
        saved = deepcopy(self.payload)
        report = correlate_snapshot(self.snapshot(), W, B, self.logs)
        self.assertEqual(self.payload, saved)
        self.payload["data"].reverse()
        for trace in self.payload["data"]:
            trace["spans"].reverse()
        self.assertEqual(correlate_snapshot(self.snapshot(), W, B, list(reversed(self.logs))), report)

    def test_log_reader_preserves_fields_and_supports_bom_blank_lines(self):
        payload = {"index": "synthetic/a", "doc_id": "x/y", "timestamp_us": 1,
                   "service": "checkout", "body": "synthetic", "custom": {"x": 1}}
        with TemporaryDirectory() as directory:
            path = Path(directory) / "logs.ndjson"
            text = "\n" + json.dumps(payload) + "\n\n"
            path.write_text(text, encoding="utf-8-sig")
            log = load_log_snapshot(path)[0]
            self.assertEqual(log.model_dump(exclude_unset=True), payload)
            self.assertEqual(log.evidence_id, "ev:log:synthetic%2Fa/x%2Fy")
            self.assertEqual(path.read_text(encoding="utf-8-sig"), text)
            path.write_text("", encoding="utf-8")
            self.assertEqual(load_log_snapshot(path), [])

    def test_invalid_logs_and_duplicate_ids_fail(self):
        valid = self.log().model_dump()
        for changes in ({"timestamp_us": -1}, {"timestamp_us": True}, {"timestamp_us": "1"},
                        {"trace_id": "x"}, {"span_id": "0" * 16}, {"body": 1}, {"service": " "}):
            with self.subTest(changes=changes), self.assertRaises(ValidationError):
                LogRecord.model_validate({**valid, **changes})
        with self.assertRaises(ValueError):
            correlate_logs(self.snapshot(), [self.log(), self.log()])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.ndjson"
            for text in ("{", '{"index":"x","index":"y"}', '{"x":NaN}',
                         json.dumps(valid) + "\n" + json.dumps(valid)):
                with self.subTest(text=text):
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_log_snapshot(path)
            with self.assertRaises(OSError):
                load_log_snapshot(Path(directory) / "missing")

    def test_cli_correlates_or_reports_safe_input_errors(self):
        def run(*args):
            return subprocess.run([sys.executable, "-m", "shared.snapshot", str(TRACES), *args],
                                  cwd=ROOT, capture_output=True, text=True, check=False)

        flags = ("--correlate", "--window", *map(str, W), "--baseline", *map(str, B))
        result = run(*flags, "--logs", str(LOGS))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), correlate_snapshot(load_jaeger_snapshot(TRACES), W, B, self.logs))
        self.assertEqual(result.stderr, "")
        for args in (("--correlate",), ("--logs", str(LOGS)), (*flags, "--graph"),
                     (*flags, "--logs", str(LOGS.parent / "missing"))):
            with self.subTest(args=args):
                result = run(*args)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual(result.stdout, "")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.ndjson"
            path.write_text(json.dumps({**self.log().model_dump(), "timestamp_us": "synthetic-private"}), encoding="utf-8")
            result = run(*flags, "--logs", str(path))
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("synthetic-private", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
