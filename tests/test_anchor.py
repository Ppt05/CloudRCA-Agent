import unittest

from eval.anchor import anchor_to_b1


def _report(root, steps, hypotheses=()):
    return {"root_cause": {"service": root} if root else None,
            "budget": {"router_decisions": steps},
            "investigation": {"hypotheses": [{"hypothesis_id": h, "service": s} for h, s in hypotheses]}}


def _step(service, verdict, hypothesis="H1"):
    return {"action": "trace", "hypothesis_id": hypothesis, "service": service, "findings": [{"verdict": verdict}]}


B1 = ["checkout", "shipping", "frontend-proxy", "payment"]


class AnchorToB1Tests(unittest.TestCase):
    def test_keeps_b1_top_when_it_was_supported(self):
        # paymentUnreachable: checkout supported by the trace agent, synthesizer still named payment.
        report = _report("payment", [_step("checkout", "supports"), _step("frontend-proxy", "refutes", "H3"),
                                     {"action": "synthesize", "forced": True}], [("H1", "checkout")])
        ranking, decision = anchor_to_b1(B1, report, ["payment", "checkout"])
        self.assertEqual(ranking[:3], ["checkout", "payment", "shipping"])
        self.assertEqual(decision["reason"], "agent_override_rejected")

    def test_agreement_keeps_b1_order(self):
        ranking, decision = anchor_to_b1(B1, _report("checkout", [_step("checkout", "supports")]), ["checkout"])
        self.assertEqual(ranking, B1)
        self.assertEqual(decision["reason"], "agent_agrees")

    def test_confirmed_other_service_may_override_unsupported_b1_top(self):
        report = _report("payment", [_step("checkout", "inconclusive"), _step("payment", "supports", "H2"),
                                     {"action": "synthesize", "confirmed": "H2"}], [("H1", "checkout"), ("H2", "payment")])
        ranking, decision = anchor_to_b1(B1, report, ["payment"])
        self.assertEqual(ranking[:2], ["payment", "checkout"])
        self.assertEqual(decision["reason"], "agent_override_allowed")

    def test_refuted_b1_top_lets_agent_root_win(self):
        report = _report("payment", [_step("checkout", "refutes")], [("H1", "checkout")])
        ranking, _ = anchor_to_b1(B1, report, ["payment"])
        self.assertEqual(ranking[0], "payment")

    def test_unconfirmed_other_service_cannot_override(self):
        report = _report("payment", [_step("checkout", "inconclusive"), _step("payment", "supports", "H2")],
                         [("H1", "checkout"), ("H2", "payment")])
        ranking, _ = anchor_to_b1(B1, report, ["payment"])
        self.assertEqual(ranking[:2], ["checkout", "payment"])

    def test_no_root_or_no_report_falls_back_to_b1(self):
        self.assertEqual(anchor_to_b1(B1, None, B1)[0], B1)
        self.assertEqual(anchor_to_b1(B1, _report(None, []), B1)[1]["reason"], "agent_no_root")

    def test_no_b1_ranking_keeps_agent_ranking(self):
        self.assertEqual(anchor_to_b1([], _report("cart", []), ["cart", "x"])[0], ["cart", "x"])


class DeriveV2RowsTests(unittest.TestCase):
    def test_derived_row_shares_session_cost_and_reranks(self):
        import json
        import tempfile
        from pathlib import Path
        from eval.run import derive_v2_rows
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp) / "runs" / "c"
            runs.mkdir(parents=True)
            report = _report("payment", [_step("checkout", "supports")], [("H1", "checkout")])
            (runs / "Full-Routed-report.json").write_text(json.dumps(report), encoding="utf-8")
            rows = [{"case": "c", "config": "B1", "ranking": B1, "truth": "checkout"},
                    {"case": "c", "split": "test2", "config": "Full-Routed", "ranking": ["payment", "checkout"], "truth": "checkout",
                     "total_tokens": 100, "seconds": 5.0, "hit_rank": 2}]
            out = derive_v2_rows(rows, root=Path(tmp))
            out = derive_v2_rows(out, root=Path(tmp))  # idempotent: replaces, never duplicates
        v2 = [r for r in out if r["config"] == "Full-Routed-v2"]
        self.assertEqual(len(v2), 1)
        self.assertEqual((v2[0]["hit_rank"], v2[0]["total_tokens"], v2[0]["seconds"]), (1, 100, 5.0))

    def test_cases_seen_before_v2_are_reported_as_v2_dev(self):
        from eval.run import derive_v2
        row = {"case": "paymentUnreachable", "split": "test", "config": "Full-Routed", "ranking": ["payment"], "truth": "checkout"}
        self.assertEqual(derive_v2(row, B1, None)["split"], "v2-dev")
        self.assertEqual(derive_v2({**row, "case": "emailMemoryLeak", "split": "test2"}, B1, None)["split"], "test2")


if __name__ == "__main__":
    unittest.main()
