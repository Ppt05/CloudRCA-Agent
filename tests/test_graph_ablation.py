"""get_neighbors tool, Full-Routed-NoGraph ablation, and the per-investigation method switch."""

import json
import unittest
from contextlib import nullcontext
from types import SimpleNamespace

from backend.agents import TRACE_TOOLS, SnapshotTools, brief_neighbors, investigate
from backend.analysis import analyze_input
from backend.llm import Budget
from backend.schemas import LiveAnalysisInput, SnapshotAnalysisInput
from scripts.demo_request import demo_request
from tests.test_full_routed import EMPTY_REPORT
from tests.test_graph_guided import correlation


def tools_for(data, services):
    tools = SnapshotTools.__new__(SnapshotTools)
    payload = SimpleNamespace(window=[0, 10], baseline=None)
    tools.correlation, tools.payload, tools.budget = data, payload, Budget()
    tools.gate, tools.event, tools.services = nullcontext, lambda *args: None, set(services)
    return tools


class NeighborsToolTests(unittest.TestCase):
    def setUp(self):
        self.tools = tools_for(correlation(), {"frontend", "checkout", "payment"})

    def test_one_hop_split_into_callers_and_callees(self):
        result = self.tools.call("get_neighbors", {"service": "checkout"}, TRACE_TOOLS)
        self.assertEqual([(r["caller"], r["callee"]) for r in result["upstream"]], [("frontend", "checkout")])
        self.assertEqual([(r["caller"], r["callee"]) for r in result["downstream"]], [("checkout", "payment")])
        self.assertEqual(result["downstream"][0]["error_increase"], 2)
        self.assertEqual(result["downstream"][0]["evidence_ids"], ["ev:span:t1/c"])

    def test_leaf_service_has_no_callees(self):
        result = self.tools.call("get_neighbors", {"service": "payment"}, TRACE_TOOLS)
        self.assertEqual(result["downstream"], [])
        self.assertEqual(len(result["upstream"]), 1)

    def test_service_required_and_scoped(self):
        self.assertEqual(self.tools.call("get_neighbors", {}, TRACE_TOOLS), {"error": "service_required"})
        self.assertEqual(self.tools.call("get_neighbors", {"service": "unknown"}, TRACE_TOOLS),
                         {"error": "service_out_of_scope"})

    def test_not_available_to_the_logs_agent(self):
        from backend.agents import CONTEXT_TOOLS
        self.assertEqual(self.tools.call("get_neighbors", {"service": "payment"}, CONTEXT_TOOLS),
                         {"error": "tool_not_allowed"})

    def test_brief_view_keeps_counts_and_ids(self):
        view = brief_neighbors(self.tools.call("get_neighbors", {"service": "checkout"}, TRACE_TOOLS))
        self.assertEqual(set(view["downstream"][0]), {"caller", "callee", "calls", "errors", "error_increase", "evidence_ids"})


class NoGraphAblationTests(unittest.TestCase):
    def setUp(self):
        self.payload = demo_request()
        self.data = analyze_input(self.payload)
        self.names = [row["service"] for row in self.data["b1"]["ranking"]][:2]

    def run_with(self, graph_leads):
        budget, seen, names = Budget(), [], self.names
        replies = [{"action": "trace", "hypothesis_id": "H1"}, {"action": "synthesize"}]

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
        report = investigate(self.payload, self.data, Calls(), tools, lambda *args: None, routed=True, graph_leads=graph_leads)
        return report, seen

    def test_no_graph_hides_every_graph_lead(self):
        report, seen = self.run_with(False)
        text = json.dumps([(body, prompt) for _, body, prompt in seen])
        for word in ("error_frontier", "growing_links", "neighbors", "\"dependencies\""):
            self.assertNotIn(word, text)
        self.assertFalse(report["budget"]["graph_leads"])

    def test_with_graph_the_router_and_trace_agent_see_leads(self):
        report, seen = self.run_with(True)
        router = next(body for role, body, _ in seen if role == "router")
        trace = next(body for role, body, _ in seen if role == "trace")
        self.assertIn("error_frontier", router)
        self.assertIn("neighbors", trace["observations"])
        self.assertTrue(report["budget"]["graph_leads"])

    def test_no_graph_only_for_routed(self):
        with self.assertRaises(ValueError):
            investigate(self.payload, self.data, None, SimpleNamespace(services=set()), lambda *a: None,
                        routed=False, graph_leads=False)


class MethodFieldTests(unittest.TestCase):
    def test_default_is_fixed_full_and_routed_is_accepted(self):
        body = demo_request().model_dump(mode="json", by_alias=True)
        self.assertEqual(SnapshotAnalysisInput.model_validate(body).method, "full")
        self.assertEqual(SnapshotAnalysisInput.model_validate({**body, "method": "full_routed"}).method, "full_routed")
        with self.assertRaises(ValueError):
            SnapshotAnalysisInput.model_validate({**body, "method": "react"})
        live = LiveAnalysisInput.model_validate({"source": "gke_live", "window": [1_000_000, 2_000_000],
                                                 "method": "full_routed"})
        self.assertEqual(live.method, "full_routed")


if __name__ == "__main__":
    unittest.main()


class InvestigationPathTests(unittest.TestCase):
    setUp, run_with = NoGraphAblationTests.setUp, NoGraphAblationTests.run_with

    def test_report_lists_steps_with_service_round_and_verdicts(self):
        report, _ = self.run_with(True)
        path = report["investigation"]
        self.assertEqual(path["method"], "full_routed")
        self.assertEqual([item["hypothesis_id"] for item in path["hypotheses"]], ["H1", "H2"])
        first = path["steps"][0]
        self.assertEqual((first["action"], first["service"], first["round"]), ("trace", self.names[0], 1))
        self.assertEqual(first["findings"], [])
        self.assertIsInstance(path["error_frontier"], list)

    def test_no_graph_path_has_no_leads(self):
        report, _ = self.run_with(False)
        self.assertEqual(report["investigation"]["error_frontier"], [])
        self.assertEqual(report["investigation"]["growing_links"], [])
