"""Full-Routed (ablation): an LLM router picks each step; Full keeps its fixed order."""

import json
import unittest
from contextlib import nullcontext

from backend.agents import ROUTED_STEPS, SnapshotTools, investigate
from backend.analysis import analyze_input
from backend.llm import LLM_CALL_CAP, TOOL_CALL_CAP, Budget
from scripts.demo_request import demo_request

EMPTY_REPORT = {"summary": {"text": "s", "evidence_ids": []}, "root_cause": None, "propagation": [],
                "alternatives": [], "gaps": [], "next_steps": []}


class RoutedTests(unittest.TestCase):
    def setUp(self):
        self.payload = demo_request()
        self.data = analyze_input(self.payload)
        self.names = [row["service"] for row in self.data["b1"]["ranking"]][:2]

    def run_with(self, router_replies, routed=True):
        budget, seen, replies = Budget(), [], list(router_replies)
        names = self.names

        class Calls:
            def __init__(self):
                self.budget = budget

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({"messages": messages})
                seen.append((role, json.loads(messages[1]["content"]), messages[0]["content"]))
                if role == "coordinator":
                    return {"content": json.dumps({"hypotheses": [{"service": n, "mechanism": "errors"} for n in names]})}
                if role == "router":
                    return {"content": json.dumps(replies.pop(0) if replies else {"action": "synthesize"})}
                if role.startswith("synthesizer"):
                    return {"content": json.dumps(EMPTY_REPORT)}
                return {"content": json.dumps({"findings": []})}

        tools = SnapshotTools(self.data, self.payload, budget, nullcontext, lambda *args: None)
        report = investigate(self.payload, self.data, Calls(), tools, lambda *args: None, routed=routed)
        return report, seen, budget

    def test_router_chooses_agent_and_hypothesis_then_stops(self):
        report, seen, _ = self.run_with([{"action": "trace", "hypothesis_id": "H2"},
                                         {"action": "context", "hypothesis_id": "H2"}, {"action": "synthesize"}])
        self.assertEqual([role for role, *_ in seen],
                         ["coordinator", "router", "trace", "router", "logs_context", "router", "synthesizer"])
        trace = next(body for role, body, _ in seen if role == "trace")
        self.assertEqual(trace["focus"], "H2")
        neighbors = trace["observations"]["neighbors"]
        self.assertEqual(neighbors["service"], self.names[1])
        self.assertTrue(all(self.names[1] in (edge["caller"], edge["callee"])
                            for edge in neighbors["upstream"] + neighbors["downstream"]))
        self.assertIsNone(report.get("incomplete_reason"))
        self.assertEqual([item["action"] for item in report["budget"]["router_decisions"]], ["trace", "context", "synthesize"])

    def test_router_sees_checked_steps_and_findings(self):
        _, seen, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1"}, {"action": "synthesize"}])
        second = [body for role, body, _ in seen if role == "router"][1]
        self.assertEqual(second["checked"], [["trace", "H1"]])
        self.assertIn("findings", second)
        self.assertEqual(second["steps_left"], ROUTED_STEPS - 1)

    def test_unusable_or_repeated_choice_falls_back_to_next_unchecked_step(self):
        report, seen, _ = self.run_with([{"action": "shell"}, {"action": "trace", "hypothesis_id": "H1"},
                                         {"action": "synthesize"}])
        self.assertEqual([item.get("hypothesis_id") for item in report["budget"]["router_decisions"]][:2], ["H1", "H1"])
        self.assertEqual([item["action"] for item in report["budget"]["router_decisions"]][:2], ["trace", "context"])
        self.assertIn("router_fallback", report["gaps"])

    def test_steps_and_budget_are_capped(self):
        report, seen, budget = self.run_with([{"action": "x"}] * 20)
        self.assertLessEqual(len([r for r, *_ in seen if r == "router"]), ROUTED_STEPS)
        self.assertLessEqual(budget.llm_calls, LLM_CALL_CAP)
        self.assertLessEqual(budget.tool_calls, TOOL_CALL_CAP)
        self.assertIsNone(report.get("incomplete_reason"))
        self.assertEqual(seen[-1][0], "synthesizer")

    def test_replan_runs_once_and_resets_checked_steps(self):
        report, seen, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1"}, {"action": "replan"},
                                         {"action": "replan"}, {"action": "synthesize"}])
        roles = [role for role, *_ in seen]
        self.assertEqual(roles.count("coordinator"), 2)
        replan = [body for role, body, _ in seen if role == "coordinator"][1]
        self.assertIn("previous_round", replan)
        third_router = [body for role, body, _ in seen if role == "router"][2]
        self.assertEqual(third_router["checked"], [])
        self.assertFalse(third_router["replan_available"])
        self.assertIn("router_fallback", report["gaps"])

    def test_full_keeps_fixed_order_without_router(self):
        _, seen, _ = self.run_with([], routed=False)
        roles = [role for role, *_ in seen]
        self.assertNotIn("router", roles)
        self.assertEqual(roles[:3], ["coordinator", "trace", "logs_context"])


class RoutedStopAndLeadsTests(unittest.TestCase):
    setUp, run_with = RoutedTests.setUp, RoutedTests.run_with

    def test_confirmed_hypothesis_stops_without_asking_the_router(self):
        registry = self.data["evidence"]
        target = self.names[0]
        span = next(eid for eid, row in registry.items() if row.get("source") == "jaeger_snapshot"
                    and row.get("scope") == "W" and row.get("service") == target)
        log = next(eid for eid, row in registry.items() if row.get("source") == "normalized_log_snapshot"
                   and row.get("scope") in {"W", "B"})
        finding = {"findings": [{"hypothesis_id": "H1", "verdict": "supports", "text": "t", "evidence_ids": [span, log]}]}
        budget, seen = Budget(), []
        names = self.names

        class Calls:
            def __init__(self):
                self.budget = budget

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({"messages": messages})
                seen.append(role)
                if role == "coordinator":
                    return {"content": json.dumps({"hypotheses": [{"service": n, "mechanism": "errors"} for n in names]})}
                if role == "router":
                    return {"content": json.dumps({"action": "trace", "hypothesis_id": "H1"})}
                if role.startswith("synthesizer"):
                    return {"content": json.dumps(EMPTY_REPORT)}
                return {"content": json.dumps(finding)}

        tools = SnapshotTools(self.data, self.payload, budget, nullcontext, lambda *args: None)
        report = investigate(self.payload, self.data, Calls(), tools, lambda *args: None, routed=True)
        self.assertEqual(seen[:4], ["coordinator", "router", "trace", "synthesizer"])
        self.assertEqual(report["budget"]["router_decisions"][-1], {"action": "synthesize", "confirmed": "H1"})
        self.assertIn("router_stopped_confirmed", report["gaps"])

    def test_router_input_carries_graph_leads(self):
        _, seen, _ = self.run_with([{"action": "synthesize"}])
        body, prompt = next((body, prompt) for role, body, prompt in seen if role == "router")
        self.assertIn("error_frontier", body)
        self.assertIn("growing_links", body)
        self.assertLessEqual(len(body["growing_links"]), 3)
        self.assertIn("leads, not proof", prompt)


class VerdictRuleTests(unittest.TestCase):
    setUp, run_with = RoutedTests.setUp, RoutedTests.run_with

    def test_routed_prompts_judge_one_service_own_fault(self):
        from backend.agents import PLAN_RULE, VERDICT_RULE
        _, seen, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1"}, {"action": "context", "hypothesis_id": "H1"},
                                    {"action": "synthesize"}])
        prompts = {role: prompt for role, _, prompt in seen}
        self.assertIn(PLAN_RULE, prompts["coordinator"])
        self.assertIn(VERDICT_RULE, prompts["trace"])
        self.assertIn(VERDICT_RULE, prompts["logs_context"])
        self.assertIn("even if downstream impact is not observed", VERDICT_RULE)

    def test_fixed_order_full_prompts_unchanged_for_old_replays(self):
        from backend.agents import PLAN_RULE, VERDICT_RULE
        _, seen, _ = self.run_with([], routed=False)
        for role, _, prompt in seen:
            self.assertNotIn(PLAN_RULE, prompt, role)
            self.assertNotIn(VERDICT_RULE, prompt, role)


    def test_trace_data_never_refutes_a_resource_hypothesis(self):
        from backend.agents import VERDICT_RULE
        self.assertIn('"refutes" only when your observations include the kind of data', VERDICT_RULE)
        self.assertIn("never refute a resource hypothesis", VERDICT_RULE)


class MissingReportListsTests(unittest.TestCase):
    setUp = RoutedTests.setUp

    def test_fill_missing_lists_keeps_given_values(self):
        from backend.agents import fill_missing_lists
        draft = {"summary": {"text": "s", "evidence_ids": []}, "root_cause": None, "gaps": ["g"], "propagation": None}
        filled = fill_missing_lists(draft)
        self.assertEqual((filled["propagation"], filled["alternatives"], filled["next_steps"], filled["gaps"]), ([], [], [], ["g"]))
        self.assertEqual(fill_missing_lists("not json object"), "not json object")

    def run_draft(self, draft, routed):
        budget, names = Budget(), self.names

        class Calls:
            def __init__(self):
                self.budget = budget

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({"messages": messages})
                if role == "coordinator":
                    return {"content": json.dumps({"hypotheses": [{"service": n, "mechanism": "errors"} for n in names]})}
                if role == "router":
                    return {"content": json.dumps({"action": "synthesize"})}
                if role.startswith("synthesizer"):
                    return {"content": json.dumps(draft)}
                return {"content": json.dumps({"findings": []})}

        tools = SnapshotTools(self.data, self.payload, budget, nullcontext, lambda *args: None)
        return investigate(self.payload, self.data, Calls(), tools, lambda *args: None, routed=routed)

    def test_routed_draft_without_empty_lists_is_still_a_report(self):
        draft = {"summary": {"text": "s", "evidence_ids": []}, "root_cause": None, "gaps": []}
        report = self.run_draft(draft, routed=True)
        self.assertIsNone(report.get("incomplete_reason"))
        self.assertNotIn("report_schema_invalid", report.get("gaps", []))
        self.assertEqual(report["propagation"], [])


class NoLabelsInAgentInputTests(unittest.TestCase):
    setUp, run_with = RoutedTests.setUp, RoutedTests.run_with

    def test_case_labels_never_reach_prompts_or_inputs(self):
        from eval.cases import CASES
        labels = set(CASES) | {spec.mechanism for spec in CASES.values()} | {"feature_flag"}
        _, seen, _ = self.run_with([{"action": "trace", "hypothesis_id": "H1"}, {"action": "context", "hypothesis_id": "H1"},
                                    {"action": "synthesize"}])
        text = json.dumps([[role, body, prompt] for role, body, prompt in seen])
        for label in labels:
            self.assertNotIn(label, text)


class EvalConfigTests(unittest.TestCase):
    def test_full_routed_is_the_main_method_and_in_the_default_run(self):
        import inspect

        import eval.run as run
        self.assertIn("Full-Routed", run.CONFIGS)
        self.assertIn('default=",".join(CONFIGS)', inspect.getsource(run.main))


if __name__ == "__main__":
    unittest.main()
