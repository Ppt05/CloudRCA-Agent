"""Parser tests using synthetic data only, never experimental ground truth."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pydantic import ValidationError

from shared.snapshot import load_jaeger_snapshot
from shared.telemetry import JaegerSnapshot


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "synthetic_jaeger.json"


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_load_preserves_fields_and_native_microseconds(self):
        snapshot = load_jaeger_snapshot(FIXTURE)
        self.assertEqual(snapshot.model_dump(by_alias=True), self.payload)
        trace = snapshot.data[0]
        self.assertEqual(trace.processes[trace.spans[0].process_id].service_name, "checkout")
        self.assertEqual(trace.spans[0].start_time, 1796083200000000)
        self.assertEqual(trace.spans[1].duration, 4000)
        self.assertEqual(load_jaeger_snapshot(FIXTURE), snapshot)

    def test_empty_data_is_valid_but_missing_data_is_not(self):
        self.assertEqual(JaegerSnapshot.model_validate({"data": []}).data, [])
        for payload in ({}, {"data": None}, {"data": {}}, [], None):
            with self.subTest(payload=payload), self.assertRaises(ValidationError):
                JaegerSnapshot.model_validate(payload)

    def test_invalid_required_span_fields_are_rejected(self):
        invalid_values = {
            "traceID": [None, "xyz", "0" * 32],
            "spanID": [None, "123", "0" * 16],
            "operationName": ["", "  ", 1],
            "processID": ["", "missing", None],
            "startTime": [-1, "1796083200000000", 1.5, True, None],
            "duration": [-1, "4000", 1.5, False, None],
        }
        for field, values in invalid_values.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    payload = deepcopy(self.payload)
                    payload["data"][0]["spans"][0][field] = value
                    with self.assertRaises(ValidationError):
                        JaegerSnapshot.model_validate(payload)
            with self.subTest(missing=field):
                payload = deepcopy(self.payload)
                del payload["data"][0]["spans"][0][field]
                with self.assertRaises(ValidationError):
                    JaegerSnapshot.model_validate(payload)

    def test_unknown_fields_survive_at_every_level(self):
        self.payload["custom"] = {"nested": ["synthetic", 1]}
        self.payload["data"][0]["custom"] = 2
        self.payload["data"][0]["spans"][0]["custom"] = 3
        self.payload["data"][0]["processes"]["p1"]["custom"] = 4
        parsed = JaegerSnapshot.model_validate(self.payload)
        self.assertEqual(parsed.model_dump(by_alias=True), self.payload)

    def test_trace_consistency_errors_are_rejected(self):
        for change in ("trace_mismatch", "duplicate_span", "duplicate_trace", "no_spans",
                       "missing_processes", "blank_service", "missing_service", "source_error"):
            with self.subTest(change=change):
                payload = deepcopy(self.payload)
                trace = payload["data"][0]
                if change == "trace_mismatch":
                    trace["spans"][0]["traceID"] = "b" * 32
                elif change == "duplicate_span":
                    trace["spans"].append(deepcopy(trace["spans"][0]))
                elif change == "duplicate_trace":
                    payload["data"].append(deepcopy(trace))
                elif change == "no_spans":
                    trace["spans"] = []
                elif change == "missing_processes":
                    del trace["processes"]
                elif change == "blank_service":
                    trace["processes"]["p1"]["serviceName"] = " "
                elif change == "missing_service":
                    del trace["processes"]["p1"]["serviceName"]
                else:
                    payload["errors"] = [{"msg": "synthetic source failure"}]
                with self.assertRaises(ValidationError):
                    JaegerSnapshot.model_validate(payload)

    def test_64_bit_trace_and_zero_duration_are_supported(self):
        trace = self.payload["data"][0]
        trace["traceID"] = "a" * 16
        for span in trace["spans"]:
            span["traceID"] = trace["traceID"]
        trace["spans"][0]["duration"] = 0
        parsed = JaegerSnapshot.model_validate(self.payload)
        self.assertEqual(parsed.data[0].trace_id, "a" * 16)
        self.assertEqual(parsed.data[0].spans[0].duration, 0)

    def test_invalid_files_fail_without_changing_input(self):
        invalid_texts = [
            "{", "", '{"data": [], "data": []}',
            '{"data": [], "metadata": {"x": 1, "x": 2}}',
            '{"data": [], "extra": NaN}',
            '{"data": [], "extra": Infinity}',
            '{"data": [], "extra": -Infinity}',
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            for text in invalid_texts:
                with self.subTest(text=text):
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_jaeger_snapshot(path)
                    self.assertEqual(path.read_text(encoding="utf-8"), text)
            path.write_bytes(b"\xff\xfe")
            with self.assertRaises(UnicodeError):
                load_jaeger_snapshot(path)
            with self.assertRaises(OSError):
                load_jaeger_snapshot(Path(directory) / "missing.json")

    def test_utf8_bom_is_supported(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bom.json"
            path.write_text('{"data": []}', encoding="utf-8-sig")
            self.assertEqual(load_jaeger_snapshot(path).data, [])

    def test_cli_returns_counts_or_nonzero_exit_without_raw_input(self):
        def run(path):
            return subprocess.run(
                [sys.executable, "-m", "shared.snapshot", str(path)],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )

        result = run(FIXTURE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "trace_count": 1, "span_count": 2, "services": ["checkout", "payment"],
        })
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.json"
            self.payload["data"][0]["spans"][0]["duration"] = "synthetic-private-input"
            path.write_text(json.dumps(self.payload), encoding="utf-8")
            result = run(path)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("duration", result.stderr)
            self.assertNotIn("synthetic-private-input", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            result = run(Path(directory) / "missing.json")
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
