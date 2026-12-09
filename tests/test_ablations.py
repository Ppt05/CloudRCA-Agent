"""Ablations of the main method (Full-Routed), eval only: NoGraph, NoValidator and Single-Agent."""

import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest import mock

from backend.agents import CONTEXT_TOOLS, ROUTED_STEPS, TRACE_TOOLS, SnapshotTools, investigate
from backend.analysis import analyze_input
from backend.llm import LLM_CALL_CAP, TOOL_CALL_CAP, Budget
from eval.cases import CASES
from scripts.demo_request import demo_request
from tests.test_full_routed import EMPTY_REPORT

FAKE = "ev:span:" + "f" * 32 + "/" + "1" * 16


class AblationBase(unittest.TestCase):
    def setUp(self):
        self.payload = demo_request()
        self.data = analyze_input(self.payload)
        self.names = [row["service"] for row in self.data["b1"]["ranking"]][:2]
        registry = self.data["evidence"]
        self.span = next(eid for eid, row in registry.items() if row.get("source") == "jaeger_snapshot"
                         and row.get("scope") == "W" and row.get("service") == self.names[0])

    def run_with(self, replies=None, report=None, **kwargs):
        """Fake LLM: router/single replies are scripted; tool calls are recorded by name."""
        budget, seen, tools_used = Budget(), [], []
        replies, names = list(replies or []), self.names
        final = report or EMPTY_REPORT

        class Calls:
            def __init__(self):
                self.budget = budget

            def ask(self, role, messages, **_):
                self.budget.reserve_llm({"messages": messages})
                seen.append((role, json.loads(messages[1]["content"]), messages[0]["content"]))
                if role == "coordinator":
                    return {"content": json.dumps({"hypotheses": [{"service": n, "mechanism": "errors"} for n in names]})}
                if role in {"router", "single"}:
                    return {"content": json.dumps(replies.pop(0) if replies else
                                                  {"action": "synthesize"} if role == "router" else
                                                  {"action": "report", "report": final})}
                if role.startswith("synthesizer"):
                    return {"content": json.dumps(final)}
                return {"content": json.dumps({"findings": []})}

        tools = SnapshotTools(self.data, self.payload, budget, nullcontext, lambda *args: None)
        original = tools.call

        def call(name, args, allowed):
            tools_used.append((name, allowed))
            return original(name, args, allowed)
        tools.call = call
        result = investigate(self.payload, self.data, Calls(), tools, lambda *args: None, **kwargs)
        return result, seen, tools_used, budget


class NoGraphTests(AblationBase):
    def test_agents_see_no_graph_leads(self):
        report, seen, tools_used, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1"}, {"action": "synthesize"}],
                                                    routed=True, graph_leads=False)
        coordinator = next(body for role, body, _ in seen if role == "coordinator")
        router_body, router_prompt = next((body, prompt) for role, body, prompt in seen if role == "router")
        trace = next(body for role, body, _ in seen if role == "trace")
        self.assertNotIn("error_frontier", coordinator)
        self.assertNotIn("error_frontier", router_body)
        self.assertNotIn("growing_links", router_body)
        self.assertNotIn("error_frontier", router_prompt)
        self.assertNotIn("neighbors", trace["observations"])
        self.assertNotIn("get_neighbors", [name for name, _ in tools_used])
        self.assertFalse(report["investigation"]["graph_leads"])
        self.assertEqual(report["investigation"]["growing_links"], [])

    def test_validator_still_checks_citations(self):
        bad = {**EMPTY_REPORT, "root_cause": {"text": "t", "evidence_ids": [FAKE], "service": self.names[0],
                                              "mechanism": "m", "confidence": "high"}}
        report, *_ = self.run_with([{"action": "synthesize"}], report=bad, routed=True, graph_leads=False)
        self.assertIsNone(report["root_cause"])

    def test_only_defined_for_routed_and_single(self):
        with self.assertRaises(ValueError):
            self.run_with([], routed=False, graph_leads=False)


class NoValidatorTests(AblationBase):
    def bad_report(self):
        return {**EMPTY_REPORT, "root_cause": {"text": "t", "evidence_ids": [FAKE], "service": self.names[0],
                                               "mechanism": "m", "confidence": "high"}}

    def test_fabricated_citation_reaches_the_report(self):
        report, seen, _, _ = self.run_with([{"action": "synthesize"}], report=self.bad_report(), routed=True, validate=False)
        self.assertEqual(report["root_cause"]["evidence_ids"], [FAKE])
        self.assertFalse(report["validation"]["validator_enabled"])
        self.assertIn("validator_disabled", report["gaps"])
        self.assertNotIn("synthesizer_repair", [role for role, *_ in seen])

    def test_with_the_validator_the_same_draft_loses_its_root(self):
        report, *_ = self.run_with([{"action": "synthesize"}], report=self.bad_report(), routed=True)
        self.assertIsNone(report["root_cause"])
        self.assertTrue(report["validation"]["validator_enabled"])

    def test_invalid_schema_gets_one_schema_repair(self):
        report, seen, _, _ = self.run_with([{"action": "synthesize"}], report={"summary": "not a claim"},
                                           routed=True, validate=False)
        self.assertEqual([role for role, *_ in seen].count("synthesizer_repair"), 1)
        self.assertEqual(report["incomplete_reason"], "report_schema_invalid")


class SingleAgentTests(AblationBase):
    def test_one_role_reads_the_same_views_and_reports(self):
        good = {**EMPTY_REPORT, "root_cause": {"text": "t", "evidence_ids": [self.span], "service": self.names[0],
                                               "mechanism": "m", "confidence": "high"}}
        report, seen, tools_used, _ = self.run_with(
            [{"action": "trace", "service": self.names[0]}, {"action": "context", "service": self.names[0]},
             {"action": "report", "report": good}], single=True)
        self.assertEqual({role for role, *_ in seen}, {"single"})
        self.assertEqual(len(seen), 3)
        last = seen[-1][1]
        self.assertEqual([item["action"] for item in last["observations"]], ["trace", "context"])
        self.assertIn("neighbors", last["observations"][0]["observations"])
        self.assertTrue(all(allowed in (TRACE_TOOLS, CONTEXT_TOOLS) for _, allowed in tools_used))
        self.assertEqual(report["root_cause"]["service"], self.names[0])
        self.assertEqual(report["investigation"]["method"], "single_agent")
        self.assertEqual([step["action"] for step in report["budget"]["single_agent_steps"]], ["trace", "context", "report"])

    def test_same_validator_removes_fabricated_citations(self):
        bad = {**EMPTY_REPORT, "root_cause": {"text": "t", "evidence_ids": [FAKE], "service": self.names[0],
                                              "mechanism": "m", "confidence": "high"}}
        report, seen, _, _ = self.run_with([{"action": "report", "report": bad}], report=bad, single=True)
        self.assertIsNone(report["root_cause"])
        self.assertEqual(len(seen), 2)  # the report turn and one repair, both by the single role

    def test_steps_and_budget_are_capped(self):
        report, seen, _, budget = self.run_with([{"action": "trace", "service": "nope"}] * 30 + [{"action": "x"}] * 5,
                                                single=True)
        self.assertLessEqual(len(seen), ROUTED_STEPS + 1)
        self.assertLessEqual(budget.llm_calls, LLM_CALL_CAP)
        self.assertLessEqual(budget.tool_calls, TOOL_CALL_CAP)
        self.assertEqual(report["incomplete_reason"], "single_agent_no_report")
        self.assertIn("single_agent_invalid_step", report["gaps"])

    def test_no_graph_single_agent_sees_no_leads(self):
        _, seen, tools_used, _ = self.run_with([{"action": "trace", "service": self.names[0]}], single=True, graph_leads=False)
        self.assertNotIn("error_frontier", seen[0][1])
        self.assertNotIn("growing_links", seen[0][1])
        self.assertNotIn("get_neighbors", [name for name, _ in tools_used])


class NoLabelsInAgentInputTests(AblationBase):
    def test_case_labels_never_reach_prompts_or_inputs(self):
        labels = {name for name in CASES} | {spec.mechanism for spec in CASES.values()} | {"feature_flag"}
        for kwargs in ({"routed": True}, {"routed": True, "graph_leads": False}, {"routed": True, "validate": False},
                       {"single": True}, {"routed": False}):
            _, seen, _, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1", "service": self.names[0]}], **kwargs)
            text = json.dumps([[role, body, prompt] for role, body, prompt in seen])
            for label in labels:
                self.assertNotIn(label, text, f"{label} in agent input for {kwargs}")


class EvalAblationTests(unittest.TestCase):
    def test_all_configs_run_by_default_with_full_routed_last(self):
        import inspect

        import eval.run as run
        self.assertEqual(run.CONFIGS[-1], "Full-Routed")
        for name in ("Full-Routed-NoGraph", "Full-Routed-NoValidator", "Single-Agent"):
            self.assertIn(name, run.CONFIGS)
            self.assertIn(name, run.AGENT_CONFIGS)
        self.assertIn('default=",".join(CONFIGS)', inspect.getsource(run.main))

    def test_run_case_passes_each_config_to_investigate(self):
        import eval.run as run
        from tests.test_eval import _write_case
        seen = []

        def fake(payload, correlation, calls, tools, event, **kwargs):
            seen.append(kwargs)
            return {**EMPTY_REPORT, "validation": {}, "budget": {}}
        budget = Budget()
        with tempfile.TemporaryDirectory() as tmp, mock.patch("backend.agents.investigate", fake), \
                mock.patch.object(run, "_llm", lambda settings, log: (budget, None)):
            _write_case(Path(tmp), "paymentFailure")
            result = run.run_case("paymentFailure", ["Full-Routed-NoGraph", "Full-Routed-NoValidator", "Single-Agent"],
                                  settings=None, root=Path(tmp), runs=2)
        self.assertEqual(seen, [{"routed": True, "graph_leads": False}] * 2 + [{"routed": True, "validate": False}] * 2
                         + [{"single": True}] * 2)
        self.assertEqual([(r["config"], r["run"]) for r in result["rows"]][:2],
                         [("Full-Routed-NoGraph", 1), ("Full-Routed-NoGraph", 2)])

    def test_single_agent_draft_is_its_first_report_turn(self):
        from eval.run import _first_draft
        log = [{"role": "single", "message": {"content": json.dumps({"action": "trace", "service": "a"})}},
               {"role": "single", "message": {"content": json.dumps({"action": "report", "report": {"x": 1}})}},
               {"role": "single", "message": {"content": json.dumps({"action": "report", "report": {"x": 2}})}}]
        self.assertEqual(_first_draft(log, "single"), {"x": 1})

    def test_unsupported_final_rate_counts_claims_left_in_the_report(self):
        from eval.run import report_quality
        data = analyze_input(demo_request())
        service = data["b1"]["ranking"][0]["service"]
        bad = {**EMPTY_REPORT, "root_cause": {"text": "t", "evidence_ids": [FAKE], "service": service,
                                              "mechanism": "m", "confidence": "high"},
               "validation": {"validator_enabled": False}, "budget": {}}
        self.assertEqual(report_quality(bad, bad, data)["unsupported_final_rate"], 1.0)
        clean = {**EMPTY_REPORT, "validation": {}, "budget": {}}
        self.assertIsNone(report_quality(clean, clean, data)["unsupported_final_rate"])  # no claims


if __name__ == "__main__":
    unittest.main()
