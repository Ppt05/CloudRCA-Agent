import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import eval.blind as blind
from eval.ablation import summarize


def _report(service, mechanism):
    return {"summary": {"text": "s", "evidence_ids": ["ev:1"]},
            "root_cause": {"service": service, "mechanism": mechanism, "text": "t", "evidence_ids": ["ev:2"],
                           "confidence": "high"},
            "propagation": [], "alternatives": [], "gaps": [], "next_steps": ["n"],
            "budget": {"secret": "router"}, "investigation": {"hypotheses": []}, "claims_removed": False}


class BlindSheetTests(unittest.TestCase):
    def test_export_hides_config_and_import_maps_scores_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "datasets"
            for config in blind.CONFIGS:
                folder = root / "runs" / "cartFailure"
                folder.mkdir(parents=True, exist_ok=True)
                (folder / f"{config}-report.json").write_text(json.dumps(_report("cart", "mech " + str(len(config)))),
                                                              encoding="utf-8")
            (root / "results").mkdir()
            (root / "results" / "manual_scores.json").write_text(json.dumps({"cartFailure": {"Full": 1}}),
                                                                 encoding="utf-8")
            sheet_dir = Path(tmp) / "docs" / "cham-tay"
            with mock.patch.multiple(blind, ROOT=root, SHEET_DIR=sheet_dir, SHEET=sheet_dir / "s.md",
                                     SCORES=sheet_dir / "d.csv", KEY=Path(tmp) / ".local" / "k.json"):
                codes = blind.export(seed=1)
                text = (sheet_dir / "s.md").read_text(encoding="utf-8")
                self.assertEqual(codes, ["R01", "R02"])
                for word in ("Full-Routed", "investigation", "budget", "router"):
                    self.assertNotIn(word, text)
                key = json.loads((Path(tmp) / ".local" / "k.json").read_text(encoding="utf-8"))
                with (sheet_dir / "d.csv").open("w", encoding="utf-8", newline="") as handle:
                    csv.writer(handle).writerows([["ma", "diem", "ly_do"], ["R01", "2", "ok"], ["R02", "0", "sai"]])
                scores = blind.import_scores()
            expected = {key["R01"]["config"]: 2, key["R02"]["config"]: 0}
            self.assertEqual(scores, {"cartFailure": expected})


class SystemGapTests(unittest.TestCase):
    def test_pipeline_gaps_are_hidden(self):
        for gap in ("router_stopped_budget", "span_not_found", "propagation claim removed: no_observed_call_link",
                    "Summary citations removed: missing evidence",
                    "Fewer than two telemetry source types support the root-cause hypothesis"):
            self.assertTrue(blind.system_gap(gap), gap)
        self.assertFalse(blind.system_gap("No latency metrics for email service are provided."))


class AblationSummaryTests(unittest.TestCase):
    def test_summary_counts_draft_without_root(self):
        rows = [{"draft_root": None, "final_root": "a", "draft_hit_rank": 1, "final_hit_rank": 2,
                 "draft_citation_validity": 1.0, "final_citation_validity": 1.0, "claims_removed_rate": 0.5,
                 "draft_propagation_validity": 0.0, "final_propagation_validity": None},
                {"draft_root": "b", "final_root": "b", "draft_hit_rank": None, "final_hit_rank": None,
                 "draft_citation_validity": 1.0, "final_citation_validity": 1.0, "claims_removed_rate": 0.0,
                 "draft_propagation_validity": None, "final_propagation_validity": None}]
        s = summarize(rows)
        self.assertEqual((s["AC@1_draft"], s["AC@1_final"], s["root_changed"], s["draft_no_root"]), (0.5, 0.0, 1, 1))
        self.assertEqual((s["claims_removed"], s["reports_with_removed_claims"]), (0.25, 1))


if __name__ == "__main__":
    unittest.main()
