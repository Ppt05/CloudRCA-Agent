import tempfile
import unittest
from pathlib import Path
from unittest import mock

from eval import run as run_module


def _row(case, config, run, top, truth="payment"):
    return {"case": case, "split": "dev", "difficulty": "easy", "config": config, "run": run, "truth": truth,
            "ranking": [top, "x", "y"], "hit_rank": 1 if top == truth else None, "citation_validity": None,
            "llm_calls": 1, "total_tokens": 100, "seconds": 1.0, "partial": False}


class RepeatedRunTests(unittest.TestCase):
    def test_spread_is_computed_per_run_across_cases(self):
        rows = [_row("a", "B2", 1, "payment"), _row("b", "B2", 1, "payment"),
                _row("a", "B2", 2, "payment"), _row("b", "B2", 2, "cart")]
        item = run_module.summarize(rows, {})["by_config_split"][0]
        self.assertEqual((item["n"], item["runs"], item["n_cases"]), (4, 2, 2))
        self.assertAlmostEqual(item["AC@1"], 0.75)
        self.assertAlmostEqual(item["AC@1_sd"], 0.3536, places=3)  # per-run AC@1 = 1.0 and 0.5
        self.assertIn("0.75 ± 0.35", run_module._markdown(run_module.summarize(rows, {})))

    def test_single_run_has_no_spread_and_old_rows_count_as_run_one(self):
        old = _row("a", "B1", 1, "payment")
        del old["run"]
        item = run_module.summarize([old], {})["by_config_split"][0]
        self.assertEqual(item["runs"], 1)
        self.assertIsNone(item["AC@1_sd"])
        self.assertIn("mỗi ca chạy 1 lần", run_module.summarize([old], {})["note"])

    def test_deterministic_configs_run_once_llm_configs_repeat(self):
        seen = []

        def fake_b2(payload, correlation, calls):
            seen.append("B2")
            return None, ["payment"], None
        from tests.test_eval import _write_case
        with tempfile.TemporaryDirectory() as tmp, mock.patch("eval.b2.run_b2", fake_b2), \
                mock.patch.object(run_module, "_llm", lambda settings, log: (None, None)):
            out = Path(tmp)
            _write_case(out, "paymentFailure")
            result = run_module.run_case("paymentFailure", ["B1", "B2"], settings=None, root=out, runs=3)
            self.assertEqual([(r["config"], r["run"]) for r in result["rows"]],
                             [("B1", 1), ("B2", 1), ("B2", 2), ("B2", 3)])
            self.assertEqual(len(seen), 3)
            self.assertTrue((out / "runs" / "paymentFailure" / "B2-calls.json").exists())
            self.assertTrue((out / "runs" / "paymentFailure" / "B2-run3-calls.json").exists())


if __name__ == "__main__":
    unittest.main()
