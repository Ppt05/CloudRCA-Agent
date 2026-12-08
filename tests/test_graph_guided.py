"""Graph-guided Full (Ý 1): per-link W/B counts, error frontier, propagation-path check."""

import unittest

from backend.agents import brief_dependencies, edge_stats, error_frontier, validate_report


def span(trace, span_id, service, scope, error=False):
    return f"ev:span:{trace}/{span_id}", {"source": "jaeger_snapshot", "trace_id": trace, "span_id": span_id,
                                         "service": service, "scope": scope, "error_marked": error}


def correlation():
    # frontend -> checkout -> payment; payment errors grow in W, checkout errors only echo them.
    rows = dict([span("t1", "a", "frontend", "W", True), span("t1", "b", "checkout", "W", True),
                 span("t1", "c", "payment", "W", True), span("t2", "c", "payment", "W", True),
                 span("t2", "b", "checkout", "W"), span("t3", "b", "checkout", "B"), span("t3", "c", "payment", "B"),
                 ("ev:log:1", {"source": "normalized_log_snapshot", "service": "payment", "scope": "W"})])
    edges = [{"caller": "frontend", "callee": "checkout", "evidence": [{"trace_id": "t1", "span_id": "b"}]},
             {"caller": "checkout", "callee": "payment", "evidence": [{"trace_id": "t1", "span_id": "c"},
                                                                       {"trace_id": "t2", "span_id": "c"},
                                                                       {"trace_id": "t3", "span_id": "c"}]}]
    return {"evidence": rows, "graph": {"edges": edges}}


def draft(propagation):
    return {"summary": {"text": "s", "evidence_ids": []}, "root_cause": None, "propagation": propagation,
            "alternatives": [], "gaps": [], "next_steps": []}


class EdgeStatsTests(unittest.TestCase):
    def test_counts_calls_and_errors_per_scope_with_a_w_error_example(self):
        stats = {(row["caller"], row["callee"]): row for row in edge_stats(correlation())}
        payment = stats[("checkout", "payment")]
        self.assertEqual(payment["calls"], {"W": 2, "B": 1})
        self.assertEqual(payment["errors"], {"W": 2, "B": 0})
        self.assertEqual(payment["error_increase"], 2)
        self.assertEqual(payment["evidence_ids"], ["ev:span:t1/c"])

    def test_spans_outside_w_and_b_are_ignored(self):
        data = correlation()
        data["evidence"]["ev:span:t3/c"]["scope"] = "outside"
        stats = {(row["caller"], row["callee"]): row for row in edge_stats(data)}
        self.assertEqual(stats[("checkout", "payment")]["calls"], {"W": 2, "B": 0})

    def test_missing_graph_gives_no_rows(self):
        self.assertEqual(edge_stats({"evidence": {}}), [])


class ErrorFrontierTests(unittest.TestCase):
    def test_chain_points_at_the_deepest_growing_service(self):
        self.assertEqual([row["service"] for row in error_frontier(correlation())], ["payment"])

    def test_two_independent_branches_are_both_listed(self):
        data = correlation()
        data["evidence"].update(dict([span("t4", "d", "ad", "W", True)]))
        self.assertEqual([row["service"] for row in error_frontier(data)], ["payment", "ad"])

    def test_no_error_growth_gives_empty_list(self):
        data = correlation()
        for row in data["evidence"].values():
            row["error_marked"] = False
        self.assertEqual(error_frontier(data), [])


class PropagationCheckTests(unittest.TestCase):
    def setUp(self):
        self.data = correlation()
        self.registry, self.edges = self.data["evidence"], self.data["graph"]["edges"]
        self.services = {"frontend", "checkout", "payment"}

    def check(self, ids):
        claim = {"text": "payment errors reach checkout", "evidence_ids": ids}
        return validate_report(draft([claim]), self.registry, self.services, self.edges)

    def test_claim_along_an_observed_link_with_w_error_is_kept(self):
        report, problems = self.check(["ev:span:t1/c", "ev:span:t1/b"])
        self.assertEqual(len(report["propagation"]), 1)
        self.assertEqual(problems, [])

    def test_services_without_a_link_are_removed(self):
        report, problems = self.check(["ev:span:t1/c", "ev:span:t1/a"])
        self.assertEqual(report["propagation"], [])
        self.assertIn("propagation claim removed: no_observed_call_link_between_cited_services", problems)

    def test_baseline_only_spans_are_removed(self):
        report, problems = self.check(["ev:span:t3/b", "ev:span:t3/c"])
        self.assertEqual(report["propagation"], [])
        self.assertIn("propagation claim removed: no_error_span_in_W", problems)

    def test_log_only_claim_is_removed(self):
        report, _ = self.check(["ev:log:1"])
        self.assertEqual(report["propagation"], [])

    def test_without_edges_the_check_is_skipped(self):
        claim = {"text": "x", "evidence_ids": ["ev:log:1"]}
        report, problems = validate_report(draft([claim]), self.registry, self.services)
        self.assertEqual(len(report["propagation"]), 1)
        self.assertEqual(problems, [])


class BriefDependenciesTests(unittest.TestCase):
    def test_links_with_growing_errors_come_first_and_keep_counts(self):
        items = [{"caller": "frontend", "callee": "checkout", "evidence": [], "calls": {"W": 1, "B": 0},
                  "errors": {"W": 0, "B": 0}, "error_increase": 0, "evidence_ids": ["ev:span:t1/b"]},
                 {"caller": "checkout", "callee": "payment", "evidence": [], "calls": {"W": 2, "B": 1},
                  "errors": {"W": 2, "B": 0}, "error_increase": 2, "evidence_ids": ["ev:span:t1/c"]}]
        view = brief_dependencies({"items": items, "total": 2}, ["checkout"])
        self.assertEqual(view["items"][0]["callee"], "payment")
        self.assertEqual(view["items"][0]["errors"], {"W": 2, "B": 0})
        self.assertEqual(view["items"][0]["evidence_ids"], ["ev:span:t1/c"])


if __name__ == "__main__":
    unittest.main()


class SecondHypothesisTests(unittest.TestCase):
    def test_trace_and_context_also_check_the_second_hypothesis_within_budget(self):
        import json
        from contextlib import nullcontext

        from backend.analysis import analyze_input
        from backend.agents import SnapshotTools, investigate
        from backend.llm import TOOL_CALL_CAP, Budget
        from scripts.demo_request import demo_request

        payload = demo_request()
        data = analyze_input(payload)
        names = [row["service"] for row in data["b1"]["ranking"]][:2]
        budget, seen = Budget(), []

        class Calls:
            def __init__(self):
                self.budget = budget

            def ask(self, role, messages, **kwargs):
                self.budget.reserve_llm({"messages": messages})
                seen.append((role, json.loads(messages[1]["content"])))
                if role == "coordinator":
                    return {"content": json.dumps({"hypotheses": [{"service": name, "mechanism": "errors"} for name in names]})}
                if role.startswith("synthesizer"):
                    return {"content": json.dumps(draft([]))}
                return {"content": json.dumps({"findings": []})}

        tools = SnapshotTools(data, payload, budget, nullcontext, lambda *args: None)
        report = investigate(payload, data, Calls(), tools, lambda *args: None)
        self.assertIsNone(report.get("incomplete_reason"))
        first = {role: body for role, body in reversed(seen)}
        self.assertEqual(first["trace"]["observations"]["second_hypothesis"]["service"], names[1])
        self.assertEqual(first["logs_context"]["observations"]["second_hypothesis"]["service"], names[1])
        dependencies = next(body for role, body in seen if role == "trace")["observations"]["dependencies"]["items"]
        self.assertTrue(dependencies and all("errors" in item for item in dependencies))
        self.assertIn("error_frontier", next(body for role, body in seen if role == "coordinator"))
        self.assertLessEqual(budget.tool_calls, TOOL_CALL_CAP)
