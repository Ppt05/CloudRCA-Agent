"""Stale result rows are listed in the summary but never aggregated."""

import unittest

from eval.run import _markdown, summarize


def row(config, stale=None):
    r = {"case": "paymentFailure", "config": config, "split": "dev", "difficulty": "easy", "truth": "payment",
         "ranking": ["payment"], "hit_rank": 1, "citation_validity": None, "total_tokens": 0, "seconds": 1.0,
         "partial": False}
    return {**r, "stale": stale} if stale else r


class StaleTests(unittest.TestCase):
    def test_stale_rows_are_listed_not_counted(self):
        summary = summarize([row("B1"), row("Full", "chạy bằng pipeline cũ")], {})
        self.assertEqual([item["config"] for item in summary["by_config_split"]], ["B1"])
        self.assertEqual(summary["stale"][0]["config"], "Full")
        text = _markdown({**summary, "warnings": []})
        self.assertIn("Kết quả cũ", text)
        self.assertIn("paymentFailure (dev) · Full", text)

    def test_no_stale_section_without_stale_rows(self):
        self.assertNotIn("Kết quả cũ", _markdown({**summarize([row("B1")], {}), "warnings": []}))


if __name__ == "__main__":
    unittest.main()
