import json
import tempfile
import unittest
from pathlib import Path


class CasesTest(unittest.TestCase):
    def test_cases_have_two_dev_four_test_six_test2_four_test3(self):
        from eval.cases import CASES, FAULT_TYPES
        self.assertEqual(len(CASES), 16)
        self.assertEqual([sum(c.split == s for c in CASES.values()) for s in ("dev", "test", "test2", "test3")],
                         [2, 4, 6, 4])
        self.assertEqual(set(FAULT_TYPES), set(CASES))
        self.assertEqual(sorted(k for k, c in CASES.items() if c.split == "dev"), ["adHighCpu", "paymentFailure"])
        self.assertEqual(CASES["paymentUnreachable"].root_service, "checkout")
        self.assertEqual(CASES["paymentFailure"].on_variant, "100%")
        # On depgraph-lab, cartFailure has percentage variants only (no "on").
        self.assertEqual(CASES["cartFailure"].on_variant, "100%")

    def test_descriptions_do_not_leak_flags(self):
        from eval.cases import CASES
        flags = [c.flag.lower() for c in CASES.values()]
        for case in CASES.values():
            for flag in flags:
                self.assertNotIn(flag, case.description.lower())
            self.assertNotIn(case.root_service, case.description.lower())


class InjectTest(unittest.TestCase):
    DOC = {"flags": {"cartFailure": {"state": "ENABLED", "variants": {"on": True, "off": False},
                                     "defaultVariant": "off"},
                     "adFailure": {"state": "ENABLED", "variants": {"on": True, "off": False},
                                   "defaultVariant": "off"}}}

    def test_set_flag_variant_changes_only_target(self):
        from scripts.experiment.inject import set_flag_variant
        changed = set_flag_variant(self.DOC, "cartFailure", "on")
        self.assertEqual(changed["flags"]["cartFailure"]["defaultVariant"], "on")
        self.assertEqual(changed["flags"]["adFailure"], self.DOC["flags"]["adFailure"])
        self.assertEqual(self.DOC["flags"]["cartFailure"]["defaultVariant"], "off")

    def test_set_flag_variant_rejects_unknown_variant(self):
        from scripts.experiment.inject import set_flag_variant
        with self.assertRaises(ValueError):
            set_flag_variant(self.DOC, "cartFailure", "100%")
        with self.assertRaises(ValueError):
            set_flag_variant(self.DOC, "missingFlag", "on")

    def test_set_live_flag_writes_served_file_backs_up_and_verifies(self):
        from scripts.experiment.inject import set_live_flag
        files = {"/data/f.json": json.dumps(self.DOC)}
        calls = []

        def kubectl(args, stdin=None):
            calls.append(args)
            command = args[args.index("--") + 1:]
            if command[0] == "cat":
                return files[command[1]]
            files[command[2].split("> ")[1]] = stdin
            return ""

        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp) / "backup.json"
            set_live_flag(["-n", "ns"], "flagd-1", "flagd-ui", "/data/f.json", "cartFailure", "on",
                          kubectl=kubectl, backup=backup)
            self.assertEqual(json.loads(backup.read_text(encoding="utf-8")), self.DOC)
        self.assertEqual(json.loads(files["/data/f.json"])["flags"]["cartFailure"]["defaultVariant"], "on")
        self.assertEqual([call[2:4] for call in calls], [["exec", "flagd-1"], ["exec", "-i"], ["exec", "flagd-1"]])

    def test_set_live_flag_fails_when_read_back_differs(self):
        from scripts.experiment.inject import set_live_flag
        unchanged = json.dumps(self.DOC)
        with self.assertRaises(RuntimeError):
            set_live_flag([], "flagd-1", "flagd-ui", "/f", "cartFailure", "on",
                          kubectl=lambda args, stdin=None: unchanged if stdin is None else "")

    def test_write_label_merges_on_and_off(self):
        from scripts.experiment.inject import write_label
        with tempfile.TemporaryDirectory() as tmp:
            write_label("cartFailure", t_on=10, root=Path(tmp))
            path = write_label("cartFailure", t_off=20, root=Path(tmp))
            label = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((label["t_on"], label["t_off"], label["root_service"]), (10, 20, "cart"))


def _payload(w_spans, b_spans=()):
    from tests.test_capture import trace
    W = (1_800_000_000_000_000, 1_800_000_600_000_000)
    B = (1_799_998_800_000_000, 1_799_999_400_000_000)
    data = [trace(f"{i + 1:032x}", W[0] + 5, error=e, service=s) for i, (s, e) in enumerate(w_spans)]
    data += [trace(f"{i + 100:032x}", B[0] + 5, error=e, service=s) for i, (s, e) in enumerate(b_spans)]
    return {"data_origin": "gke_capture", "window": list(W), "baseline": list(B), "snapshot": {"data": data},
            "logs": None, "signals": None}


class ExportTest(unittest.TestCase):
    def test_windows_for(self):
        from scripts.experiment.export import windows_for
        window, baseline = windows_for(1_800_000_000_000_000)
        self.assertEqual(window, (1_800_000_000_000_000, 1_800_000_600_000_000))
        self.assertEqual(baseline, (1_799_998_800_000_000, 1_799_999_400_000_000))

    def test_validate_capture_rejects_no_w_traces(self):
        from scripts.experiment.export import validate_capture
        self.assertEqual(validate_capture(_payload([], [("cart", False)]), "cart"), (False, ["no_spans_in_W"]))

    # W needs >= 3 root error spans since the fault_observed check (was 1 before).
    def test_validate_capture_flags_dirty_baseline(self):
        from scripts.experiment.export import validate_capture
        valid, reasons = validate_capture(_payload([("cart", True)] * 3, [("cart", True)]), "cart")
        self.assertTrue(valid)
        self.assertEqual(reasons, ["baseline_contains_errors"])

    def test_validate_capture_clean(self):
        from scripts.experiment.export import validate_capture
        self.assertEqual(validate_capture(_payload([("cart", True)] * 3, [("cart", False)]), "cart"), (True, []))

    def test_validate_capture_rejects_flag_that_never_took_effect(self):
        from scripts.experiment.export import validate_capture
        # Root spans present but no errors (the 2026-12-08 run where flagd never saw the change).
        self.assertEqual(validate_capture(_payload([("payment", False)] * 5, [("payment", False)]), "payment"),
                         (False, ["no_fault_signal_in_W"]))
        # As many errors in W as in B is background noise, not the fault.
        self.assertEqual(validate_capture(_payload([("cart", True)] * 3, [("cart", True)] * 3), "cart"),
                         (False, ["no_fault_signal_in_W"]))

    def test_validate_capture_resource_case_uses_root_metric(self):
        from scripts.experiment.export import validate_capture
        payload = _payload([("ad", False)], [("ad", False)])
        w0, b0 = payload["window"][0], payload["baseline"][0]
        sample = lambda t, v: {"service": "ad", "resource": "cpu", "timestamp_us": t, "value": v}
        payload["signals"] = {"metrics": [sample(b0 + 1, 0.10), sample(b0 + 2, 0.10), sample(w0 + 1, 0.12)],
                              "events": []}
        self.assertEqual(validate_capture(payload, "ad", "cpu"), (False, ["no_fault_signal_in_W"]))
        payload["signals"]["metrics"].append(sample(w0 + 2, 0.60))
        self.assertEqual(validate_capture(payload, "ad", "cpu"), (True, []))


    def test_supplementary_cases_have_predefined_checks(self):
        from eval.cases import CASES
        from scripts.experiment.export import fault_check
        self.assertEqual({c for c, spec in CASES.items() if spec.split == "test2"},
                         {"emailMemoryLeak", "recommendationCacheFailure", "productCatalogLockContention",
                          "adScaleZero", "recommendationOOM", "cartCpuThrottle"})
        self.assertEqual(fault_check("emailMemoryLeak"), {"resource": "memory", "fallback_resource": None, "latency": False,
                                                          "absent": False, "events": False})
        self.assertTrue(fault_check("adScaleZero")["absent"])
        self.assertTrue(fault_check("recommendationOOM")["events"])
        self.assertTrue(fault_check("cartCpuThrottle")["latency"])
        self.assertEqual(fault_check("recommendationCacheFailure")["fallback_resource"], "memory")
        self.assertTrue(fault_check("productCatalogLockContention")["latency"])
        self.assertEqual(fault_check("cartFailure"), {"resource": None, "fallback_resource": None, "latency": False,
                                                      "absent": False, "events": False})

    def test_absent_root_needs_spans_to_drop_to_a_tenth(self):
        from scripts.experiment.export import MIN_LATENCY_SPANS, validate_capture
        n = MIN_LATENCY_SPANS
        gone = _payload([("frontend", True)] * 3 + [("ad", False)] * 1, [("ad", False)] * n)
        self.assertEqual(validate_capture(gone, "ad", absent=True), (True, []))
        still = _payload([("ad", False)] * (n // 2), [("ad", False)] * n)
        self.assertEqual(validate_capture(still, "ad", absent=True), (False, ["no_fault_signal_in_W"]))
        thin = _payload([("frontend", False)], [("ad", False)] * (n // 4))
        self.assertEqual(validate_capture(thin, "ad", absent=True), (False, ["no_fault_signal_in_W"]))

    def test_event_case_passes_on_a_root_warning_event(self):
        from scripts.experiment.export import validate_capture
        payload = _payload([("recommendation", False)] * 30, [("recommendation", False)] * 30)
        w0 = payload["window"][0]
        event = lambda kind, service="recommendation": {"uid": kind + service, "service": service, "timestamp_us": w0 + 1,
                                                         "event_type": kind, "reason": "BackOff"}
        payload["signals"] = {"metrics": [], "events": [event("Normal"), event("Warning", "cart")]}
        self.assertEqual(validate_capture(payload, "recommendation", events=True), (False, ["no_fault_signal_in_W"]))
        payload["signals"]["events"].append(event("Warning"))
        self.assertEqual(validate_capture(payload, "recommendation", events=True), (True, []))

    def test_errors_or_resource_falls_back_to_metric(self):
        from scripts.experiment.export import validate_capture
        payload = _payload([("recommendation", True)], [("recommendation", False)])
        w0, b0 = payload["window"][0], payload["baseline"][0]
        sample = lambda t, v: {"service": "recommendation", "resource": "memory", "timestamp_us": t, "value": v}
        payload["signals"] = {"metrics": [sample(b0 + 1, 100.0), sample(w0 + 1, 120.0)], "events": []}
        self.assertEqual(validate_capture(payload, "recommendation", fallback_resource="memory"),
                         (False, ["no_fault_signal_in_W"]))
        payload["signals"]["metrics"].append(sample(w0 + 2, 400.0))
        self.assertEqual(validate_capture(payload, "recommendation", fallback_resource="memory"), (True, []))
        # Enough root errors pass without any metric.
        many = _payload([("recommendation", True)] * 3, [("recommendation", False)])
        self.assertEqual(validate_capture(many, "recommendation", fallback_resource="memory"), (True, []))

    def test_latency_case_needs_p95_doubled_with_enough_spans(self):
        from scripts.experiment.export import MIN_LATENCY_SPANS, validate_capture

        def with_durations(payload, bounds_key, durations):
            spans = [span for t in payload["snapshot"]["data"] for span in t["spans"]
                     if payload[bounds_key][0] <= span["startTime"] < payload[bounds_key][1]]
            for span, duration in zip(spans, durations):
                span["duration"] = duration
            return payload

        n = MIN_LATENCY_SPANS
        slow = _payload([("product-catalog", False)] * n, [("product-catalog", False)] * n)
        slow = with_durations(with_durations(slow, "window", [5000] * n), "baseline", [1000] * n)
        self.assertEqual(validate_capture(slow, "product-catalog", latency=True), (True, []))
        mild = with_durations(slow, "window", [1500] * n)
        self.assertEqual(validate_capture(mild, "product-catalog", latency=True), (False, ["no_fault_signal_in_W"]))
        few = _payload([("product-catalog", False)] * (n - 1), [("product-catalog", False)] * n)
        self.assertEqual(validate_capture(few, "product-catalog", latency=True), (False, ["no_fault_signal_in_W"]))

class MetricsTest(unittest.TestCase):
    def test_ac_and_avg_by_hand(self):
        from eval.metrics import ac_at_k, avg_at_k
        rankings, truths = [["a", "b", "c"], ["x", "y", "z"]], ["b", "q"]
        self.assertEqual(ac_at_k(rankings, truths, 1), 0.0)
        self.assertEqual(ac_at_k(rankings, truths, 3), 0.5)
        self.assertAlmostEqual(avg_at_k(rankings, truths, 5), 0.4)

    def test_rank_full_puts_root_first_and_dedups(self):
        from eval.metrics import rank_full
        report = {"root_cause": {"service": "cart"}}
        b1 = [{"service": "checkout"}, {"service": "cart"}, {"service": "frontend"}]
        self.assertEqual(rank_full(report, b1), (["cart", "checkout", "frontend"], False))

    def test_rank_full_fallback_when_root_null(self):
        from eval.metrics import rank_full
        self.assertEqual(rank_full({"root_cause": None}, [{"service": "a"}]), (["a"], True))

    def test_citation_validity(self):
        from eval.metrics import citation_validity
        registry = {"ev:1": {"scope": "W", "source": "jaeger_snapshot"},
                    "ev:2": {"scope": "outside", "source": "jaeger_snapshot"}}
        report = {"summary": {"evidence_ids": ["ev:1"]}, "root_cause": {"evidence_ids": ["ev:1", "ev:x"]},
                  "propagation": [{"evidence_ids": ["ev:2"]}], "alternatives": []}
        self.assertEqual(citation_validity(report, registry), 0.5)
        self.assertIsNone(citation_validity({"summary": {"evidence_ids": []}, "root_cause": None}, registry))


def _write_case(root, case, *, valid=True):
    from scripts.demo_request import demo_request
    folder = root / "snapshots" / case
    folder.mkdir(parents=True)
    payload = demo_request().model_dump(by_alias=True, exclude_none=True)
    payload["mode"] = "snapshot"
    (folder / "request.json").write_text(json.dumps(payload), encoding="utf-8")
    (folder / "manifest.json").write_text(json.dumps({"valid": valid, "invalid_reasons": [] if valid else ["no_spans_in_W"]}),
                                          encoding="utf-8")


class RunnerTest(unittest.TestCase):
    def test_run_case_skips_invalid_manifest(self):
        from eval.run import run_case
        with tempfile.TemporaryDirectory() as tmp:
            _write_case(Path(tmp), "cartFailure", valid=False)
            result = run_case("cartFailure", ["B0", "B1"], settings=None, root=Path(tmp))
        self.assertEqual(result["rows"], [])
        self.assertTrue(any("cartFailure" in w for w in result["warnings"]))

    def test_run_case_b0_b1_on_demo_snapshot(self):
        from backend.analysis import analyze_input
        from eval.run import run_case
        from scripts.demo_request import demo_request
        with tempfile.TemporaryDirectory() as tmp:
            _write_case(Path(tmp), "paymentFailure")
            result = run_case("paymentFailure", ["B0", "B1"], settings=None, root=Path(tmp))
        rows = {row["config"]: row for row in result["rows"]}
        expected = [item["service"] for item in analyze_input(demo_request())["b1"]["ranking"]]
        self.assertEqual(rows["B1"]["ranking"], expected)
        self.assertEqual(rows["B1"]["hit_rank"], expected.index("payment") + 1)
        self.assertEqual((rows["B0"]["split"], rows["B0"]["llm_calls"]), ("dev", 0))

    def test_rows_of_skipped_cases_are_dropped(self):
        from eval.run import merge_rows
        old = [{"case": "cartFailure", "config": "B1", "v": 1}, {"case": "cartFailure", "config": "B0", "v": 1},
               {"case": "adFailure", "config": "B1", "v": 1}]
        fresh = [{"case": "cartFailure", "config": "B1", "v": 2}]
        merged = merge_rows(old, fresh, ran={"cartFailure"}, skipped={"adFailure"})
        self.assertEqual(merged, [{"case": "cartFailure", "config": "B0", "v": 1}, fresh[0]])

    def test_summarize_groups_by_config_and_split(self):
        from eval.run import summarize
        rows = [{"case": "a", "split": "test", "difficulty": "easy", "config": "B1", "ranking": ["x"], "truth": "x",
                 "hit_rank": 1, "citation_validity": None, "total_tokens": 0, "seconds": 1.0, "partial": False},
                {"case": "b", "split": "test", "difficulty": "hard", "config": "B1", "ranking": ["y"], "truth": "x",
                 "hit_rank": None, "citation_validity": None, "total_tokens": 0, "seconds": 3.0, "partial": True}]
        summary = summarize(rows, manual_scores={})
        top = summary["by_config_split"][0]
        self.assertEqual((top["config"], top["split"], top["n"], top["AC@1"], top["partial_rate"]),
                         ("B1", "test", 2, 0.5, 0.5))
        self.assertEqual(len(summary["by_config_difficulty"]), 2)

    def test_csv_accepts_rows_with_columns_added_later(self):
        from tempfile import TemporaryDirectory
        from eval.run import write_results
        base = {"case": "a", "split": "dev", "difficulty": "easy", "config": "B1", "ranking": ["x"], "truth": "x",
                "hit_rank": 1, "citation_validity": None, "total_tokens": 0, "seconds": 1.0, "partial": False}
        with TemporaryDirectory() as directory:
            write_results([base, {**base, "config": "Full", "llm_fallbacks": 1}], [], root=Path(directory))
            header = (Path(directory) / "results" / "results.csv").read_text(encoding="utf-8").splitlines()[0]
        self.assertTrue(header.endswith("llm_fallbacks"))

    def test_mechanism_scores_per_config_and_legacy_full_only(self):
        from eval.run import summarize
        base = {"split": "dev", "difficulty": "easy", "ranking": ["x"], "truth": "x", "hit_rank": 1,
                "citation_validity": None, "total_tokens": 0, "seconds": 1.0, "partial": False}
        rows = [{**base, "case": c, "config": g} for c in ("a", "b") for g in ("B2", "Full")]
        items = {item["config"]: item for item in summarize(rows, {"a": {"B2": 2, "Full": 0}, "b": 1})["by_config_split"]}
        self.assertEqual(items["B2"]["mechanism_score"], 2)      # "b" scores Full only (legacy int)
        self.assertEqual(items["Full"]["mechanism_score"], 0.5)


class B2Test(unittest.TestCase):
    def setUp(self):
        from backend.analysis import analyze_input
        from scripts.demo_request import demo_request
        self.payload = demo_request()
        self.correlation = analyze_input(self.payload)

    def test_summary_has_no_b1_scores(self):
        from eval.b2 import build_summary
        wire = json.dumps(build_summary(self.correlation))
        for word in ('"score"', '"ranking"', '"partial_score"', "P_prop", "E_own"):
            self.assertNotIn(word, wire)
        self.assertIn("error_spans", wire)

    def test_summary_caps_20(self):
        from eval.b2 import build_summary
        correlation = json.loads(json.dumps(self.correlation))
        template = next(v for v in correlation["evidence"].values() if v["source"] == "jaeger_snapshot")
        for i in range(40):
            correlation["evidence"][f"ev:span:x/{i}"] = {**template, "error_marked": True, "service": f"s{i % 7}",
                                                         "start_time_us": template["start_time_us"] + i}
        summary = build_summary(correlation)
        self.assertEqual(len(summary["error_spans"]), 20)
        self.assertEqual(len({row["service"] for row in summary["error_spans"]}), 8)

    def _calls(self, reply):
        from backend.llm import Budget
        seen = []

        class FixtureCalls:
            budget = Budget()

            def ask(self, role, messages, **kwargs):
                seen.append(role)
                self.budget.reserve_llm({"messages": messages})
                return {"role": "assistant", "content": json.dumps(reply)}
        return FixtureCalls(), seen

    def test_b2_one_call_and_validated(self):
        from eval.b2 import run_b2
        eid = next(k for k, v in self.correlation["evidence"].items()
                   if v.get("scope") == "W" and v["source"] == "jaeger_snapshot")
        reply = {"summary": {"text": "s", "evidence_ids": [eid]}, "root_cause": {
            "text": "r", "evidence_ids": [eid], "service": "payment", "mechanism": "m", "confidence": "medium"},
            "propagation": [{"text": "p", "evidence_ids": ["ev:invented"]}], "alternatives": [], "gaps": [],
            "next_steps": [], "ranked_services": ["payment", "not-a-service", "checkout", "payment"]}
        calls, seen = self._calls(reply)
        report, ranked, draft = run_b2(self.payload, self.correlation, calls)
        self.assertEqual(seen, ["b2"])
        self.assertEqual(report["propagation"], [])
        self.assertEqual(ranked, ["payment", "checkout"])
        self.assertIn("ev:invented", json.dumps(draft))

    def test_b2_invalid_json_gives_empty_ranking(self):
        from eval.b2 import run_b2
        calls, _ = self._calls(["not", "an", "object"])
        self.assertEqual(run_b2(self.payload, self.correlation, calls)[:2], (None, []))

    def test_b2_routes_like_synthesizer(self):
        from unittest.mock import patch
        from backend.config import Settings
        from backend.llm import Budget, ModelCalls, ProviderUnavailable
        from contextlib import nullcontext
        calls = ModelCalls(Settings(), Budget(), nullcontext, lambda *args: None)
        with patch("backend.llm._request", side_effect=AssertionError("no network")):
            with self.assertRaises(ProviderUnavailable) as raised:
                calls.ask("b2", [{"role": "user", "content": "x"}])
        self.assertEqual(str(raised.exception), "openrouter_2_key_not_configured")

if __name__ == "__main__":
    unittest.main()
