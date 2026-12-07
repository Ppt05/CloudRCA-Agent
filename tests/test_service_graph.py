"""Offline call-graph checks derived only from the synthetic Jaeger fixture."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from pydantic import ValidationError

from shared.service_graph import build_service_graph
from shared.snapshot import load_jaeger_snapshot
from shared.telemetry import JaegerSnapshot


ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "synthetic_jaeger.json"


class ServiceGraphTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.trace = self.payload["data"][0]
        self.parent, self.child = self.trace["spans"]

    def graph(self):
        return build_service_graph(JaegerSnapshot.model_validate(self.payload))

    def test_fixture_has_directed_call_with_both_span_ids(self):
        self.assertEqual(build_service_graph(load_jaeger_snapshot(FIXTURE)), {
            "nodes": ["checkout", "payment"],
            "edges": [{
                "caller": "checkout", "callee": "payment",
                "evidence": [{
                    "trace_id": self.trace["traceID"],
                    "span_id": self.child["spanID"],
                    "parent_span_id": self.parent["spanID"],
                }],
            }],
            "gaps": [],
        })

    def test_same_service_different_process_has_no_edge(self):
        self.trace["processes"]["p2"]["serviceName"] = "checkout"
        self.trace["processes"]["unused"] = {"serviceName": "unobserved"}
        self.assertEqual(self.graph(), {"nodes": ["checkout"], "edges": [], "gaps": []})

    def test_internal_span_does_not_hide_or_replace_direct_external_parent(self):
        internal = deepcopy(self.child)
        internal["spanID"] = "3333333333333333"
        internal["processID"] = "p1"
        self.child["references"][0]["spanID"] = internal["spanID"]
        self.trace["spans"].append(internal)
        graph = self.graph()
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["edges"][0]["evidence"][0]["parent_span_id"], internal["spanID"])
        self.assertEqual(graph["gaps"], [])

    def test_missing_parent_is_a_gap_even_with_peer_service_hint(self):
        self.child["references"][0]["spanID"] = "ffffffffffffffff"
        self.child["tags"].append({"key": "peer.service", "type": "string", "value": "guessed"})
        graph = self.graph()
        self.assertEqual(graph["nodes"], ["checkout", "payment"])
        self.assertEqual(graph["edges"], [])
        self.assertEqual(graph["gaps"], [{
            "trace_id": self.trace["traceID"], "span_id": self.child["spanID"],
            "reason": "missing_parent", "parent_trace_id": self.trace["traceID"],
            "parent_span_id": "ffffffffffffffff",
        }])

    def test_missing_or_null_references_are_gaps_but_empty_is_root(self):
        for state in ("missing", "null", "empty"):
            with self.subTest(state=state):
                self.child.pop("references", None)
                if state != "missing":
                    self.child["references"] = None if state == "null" else []
                parsed = JaegerSnapshot.model_validate(self.payload)
                self.assertEqual(parsed.model_dump(by_alias=True, exclude_unset=True), self.payload)
                graph = build_service_graph(parsed)
                self.assertEqual(graph["edges"], [])
                expected = [] if state == "empty" else [{
                    "trace_id": self.trace["traceID"], "span_id": self.child["spanID"],
                    "reason": "missing_references",
                }]
                self.assertEqual(graph["gaps"], expected)

    def test_only_child_of_references_create_calls(self):
        for ref_type in ("FOLLOWS_FROM", "unknown"):
            with self.subTest(ref_type=ref_type):
                self.child["references"][0]["refType"] = ref_type
                self.assertEqual(self.graph(), {
                    "nodes": ["checkout", "payment"], "edges": [], "gaps": [],
                })

    def test_other_trace_cannot_supply_parent_even_when_span_id_matches(self):
        other = deepcopy(self.trace)
        other["traceID"] = "b" * 32
        other["spans"] = [other["spans"][0]]
        other["spans"][0]["traceID"] = other["traceID"]
        self.payload["data"].append(other)
        for parent_trace_id, reason in ((other["traceID"], "cross_trace_parent"),
                                        (self.trace["traceID"], "missing_parent")):
            with self.subTest(reason=reason):
                self.trace["spans"] = [self.child]
                self.child["references"][0]["traceID"] = parent_trace_id
                graph = self.graph()
                self.assertEqual(graph["edges"], [])
                self.assertEqual(graph["gaps"], [{
                    "trace_id": self.trace["traceID"], "span_id": self.child["spanID"],
                    "reason": reason, "parent_trace_id": parent_trace_id,
                    "parent_span_id": self.parent["spanID"],
                }])

    def test_aggregate_calls_keep_all_evidence_and_are_order_independent(self):
        second_child = deepcopy(self.child)
        second_child["spanID"] = "3333333333333333"
        self.trace["spans"].append(second_child)
        other = deepcopy(self.trace)
        other["traceID"] = "b" * 32
        for span in other["spans"]:
            span["traceID"] = other["traceID"]
            for reference in span["references"]:
                reference["traceID"] = other["traceID"]
        other["processes"]["p1"]["serviceName"] = "frontend"
        self.payload["data"].append(other)
        graph = self.graph()
        self.assertEqual(graph["nodes"], ["checkout", "frontend", "payment"])
        self.assertEqual([(edge["caller"], edge["callee"]) for edge in graph["edges"]],
                         [("checkout", "payment"), ("frontend", "payment")])
        for edge, trace in zip(graph["edges"], self.payload["data"]):
            self.assertEqual(edge["evidence"], [{
                "trace_id": trace["traceID"], "span_id": span_id,
                "parent_span_id": self.parent["spanID"],
            } for span_id in (self.child["spanID"], second_child["spanID"])])
        # Both traces also contribute to the same service pair.
        other["processes"]["p1"]["serviceName"] = "checkout"
        graph = self.graph()
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(len(graph["edges"][0]["evidence"]), 4)
        original = deepcopy(self.payload)
        self.payload["data"].reverse()
        for trace in self.payload["data"]:
            trace["spans"].reverse()
        reordered = deepcopy(self.payload)
        self.assertEqual(self.graph(), graph)
        self.assertEqual(self.payload, reordered)
        self.assertEqual(build_service_graph(JaegerSnapshot.model_validate(original)), graph)

    def test_duplicate_references_do_not_duplicate_evidence_and_keep_multiple_parents(self):
        second_parent = deepcopy(self.parent)
        second_parent["spanID"] = "3333333333333333"
        self.trace["spans"].append(second_parent)
        self.child["references"] *= 2
        self.child["references"].append({
            "refType": "CHILD_OF", "traceID": self.trace["traceID"],
            "spanID": second_parent["spanID"],
        })
        graph = self.graph()
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual([item["parent_span_id"] for item in graph["edges"][0]["evidence"]],
                         [self.parent["spanID"], second_parent["spanID"]])
        self.child["references"].reverse()
        self.assertEqual(self.graph(), graph)

    def test_self_parent_is_a_gap(self):
        self.child["references"][0]["spanID"] = self.child["spanID"]
        self.assertEqual(self.graph()["edges"], [])
        self.assertEqual(self.graph()["gaps"], [{
            "trace_id": self.trace["traceID"], "span_id": self.child["spanID"],
            "reason": "self_parent", "parent_trace_id": self.trace["traceID"],
            "parent_span_id": self.child["spanID"],
        }])

    def test_error_tags_do_not_change_call_graph_or_prove_propagation(self):
        graph = self.graph()
        for span in self.trace["spans"]:
            span["tags"] = [{"key": "error", "type": "bool", "value": True}]
        self.assertEqual(self.graph(), graph)
        for span in self.trace["spans"]:
            span["tags"] = []
        self.assertEqual(self.graph(), graph)

    def test_empty_snapshot(self):
        self.assertEqual(build_service_graph(JaegerSnapshot.model_validate({"data": []})),
                         {"nodes": [], "edges": [], "gaps": []})

    def test_reference_schema_rejects_bad_fields_and_preserves_extras(self):
        valid = deepcopy(self.child["references"][0])
        invalid_values = {
            "refType": [None, "", " ", 1],
            "traceID": [None, "invalid", "0" * 32, 1],
            "spanID": [None, "invalid", "0" * 16, 1],
        }
        for field, values in invalid_values.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.child["references"] = [{**valid, field: value}]
                    with self.assertRaises(ValidationError):
                        self.graph()
            with self.subTest(missing=field):
                self.child["references"] = [deepcopy(valid)]
                del self.child["references"][0][field]
                with self.assertRaises(ValidationError):
                    self.graph()
        for references in ({}, "invalid", [None]):
            with self.subTest(references=references):
                self.child["references"] = references
                with self.assertRaises(ValidationError):
                    self.graph()
        self.child["references"] = [{**valid, "custom": {"preserved": True}}]
        self.assertEqual(JaegerSnapshot.model_validate(self.payload).model_dump(by_alias=True),
                         self.payload)

    def test_graph_cli_outputs_json_and_reports_invalid_input_without_payload(self):
        def run(path):
            return subprocess.run(
                [sys.executable, "-m", "shared.snapshot", str(path), "--graph"],
                cwd=ROOT, capture_output=True, text=True, check=False,
            )

        result = run(FIXTURE)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), self.graph())
        self.assertEqual(result.stderr, "")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.json"
            self.trace["processes"]["p2"]["serviceName"] = "thanh toán"
            text = json.dumps(self.payload, ensure_ascii=True)
            path.write_text(text, encoding="utf-8")
            result = run(path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), self.graph())
            self.assertEqual(path.read_text(encoding="utf-8"), text)
            self.child["references"][0]["spanID"] = "synthetic-private-input"
            path.write_text(json.dumps(self.payload), encoding="utf-8")
            result = run(path)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("references.0.spanID", result.stderr)
            self.assertNotIn("synthetic-private-input", result.stderr)
            self.assertNotIn("Traceback", result.stderr)
            result = run(Path(directory) / "missing.json")
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
