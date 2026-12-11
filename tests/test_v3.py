import unittest

from backend.agents import v3_hypotheses
from backend.candidates import anomaly_candidates
from eval.anchor import v3_rank

EDGES = [{"caller": "frontend", "callee": "checkout"}, {"caller": "checkout", "callee": "email"},
         {"caller": "checkout", "callee": "payment"}]


def _correlation(spans, events=(), metrics=()):
    evidence = {}
    for i, (service, scope, self_time) in enumerate(spans):
        evidence[f"ev:span:{i}"] = {"source": "jaeger_snapshot", "service": service, "scope": scope,
                                     "self_time_us": self_time, "self_time_invalid_reason": None}
    for i, (service, scope, kind) in enumerate(events):
        evidence[f"ev:k8s:{i}"] = {"source": "kubernetes_event", "service": service, "scope": scope,
                                    "event_type": kind, "reason": "BackOff"}
    for i, (service, scope, resource, value) in enumerate(metrics):
        evidence[f"ev:metric:{i}"] = {"source": "metric_sample", "service": service, "scope": scope,
                                       "resource": resource, "value": value}
    return {"graph": {"edges": EDGES}, "evidence": evidence,
            "b1": {"ranking": [{"service": "checkout"}, {"service": "payment"}]}}


class CandidateTests(unittest.TestCase):
    def test_crashed_callee_is_silent_but_unreached_healthy_callee_is_not(self):
        spans = ([("checkout", "B", 10)] * 20 + [("checkout", "W", 10)] * 20 + [("email", "B", 10)] * 20
                 + [("payment", "B", 10)] * 20)
        metrics = ([("email", "B", "memory", 1.0)] * 5 + [("payment", "B", "memory", 1.0)] * 5
                   + [("payment", "W", "memory", 1.0)] * 5)
        found = anomaly_candidates(_correlation(spans, events=[("email", "W", "Warning")], metrics=metrics),
                                   exclude=["checkout"])
        self.assertEqual([item["service"] for item in found], ["email"])
        self.assertEqual({s["kind"] for s in found[0]["signals"]}, {"silent", "k8s_warning"})

    def test_own_latency_and_resource(self):
        spans = [("payment", "B", 10)] * 12 + [("payment", "W", 100)] * 12 + [("email", "B", 10)] * 12 \
            + [("email", "W", 10)] * 12
        metrics = [("email", "B", "cpu", 1.0)] * 3 + [("email", "W", "cpu", 2.0)] * 3
        found = anomaly_candidates(_correlation(spans, metrics=metrics), exclude=["checkout"])
        self.assertEqual([item["service"] for item in found], ["email", "payment"])  # resource tier before latency


class V3HypothesesTests(unittest.TestCase):
    def test_b1_top_and_candidates_are_forced(self):
        corr = {"b1": {"ranking": [{"service": "checkout"}]}}
        hyps = v3_hypotheses([{"service": "payment", "mechanism": "m"}, {"service": "frontend", "mechanism": "f"}],
                             corr, [{"service": "email", "signals": [{"kind": "silent", "value": 1.0}]}],
                             {"checkout", "email", "payment", "frontend"})
        self.assertEqual([h["service"] for h in hyps], ["checkout", "email", "payment"])
        self.assertIn("service unavailable", hyps[1]["mechanism"])
        self.assertEqual(hyps[2]["mechanism"], "m")


class V3RankTests(unittest.TestCase):
    def _report(self, candidates, verdicts):
        return {"investigation": {"anomaly_candidates": candidates},
                "budget": {"router_decisions": [{"service": s, "findings": [{"verdict": v}]} for s, v in verdicts]}}

    def test_strong_downstream_candidate_replaces_b1_top(self):
        report = self._report([{"service": "email", "signals": [{"kind": "silent"}]}], [("checkout", "supports")])
        ranking, decision = v3_rank(["checkout", "payment"], report, EDGES)
        self.assertEqual((ranking[0], decision["reason"]), ("email", "downstream_candidate"))

    def test_weak_upstream_candidate_does_not_replace_supported_b1_top(self):
        report = self._report([{"service": "frontend", "signals": [{"kind": "self_latency"}]}],
                              [("checkout", "supports"), ("frontend", "supports")])
        self.assertEqual(v3_rank(["checkout"], report, EDGES)[0][0], "checkout")

    def test_refuted_candidate_is_skipped(self):
        report = self._report([{"service": "email", "signals": [{"kind": "silent"}]}], [("email", "refutes")])
        self.assertEqual(v3_rank(["checkout"], report, EDGES)[1]["reason"], "b1_top")


if __name__ == "__main__":
    unittest.main()
