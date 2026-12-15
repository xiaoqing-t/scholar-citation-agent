"""报告 quote 选择测试：positive 行必须显示支撑该 positive 的 quote。

回归 E021：Q1 是背景定义句，Q3 才是 “We investigate ... WebSRC ...”。
"""

import json
import unittest
from pathlib import Path

from report.quote_select import positive_judgment, positive_quote
from report.render_phase2b import _positive_table
from run_phase2 import _build_audit


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "out" / "phase2a1" / "evidence.json"
POSITIVE_IDS = {"E009", "E011", "E015", "E016", "E017", "E021"}


def load_rows():
    doc = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    return {row["evidence_id"]: row for row in doc["evidence_rows"]}


class TestPositiveQuote(unittest.TestCase):
    def test_all_positives_select_supporting_quote(self):
        rows = load_rows()
        for eid in sorted(POSITIVE_IDS):
            row = rows[eid]
            self.assertEqual(row["polarity"], "positive")
            judgment = positive_judgment(row)
            self.assertIsNotNone(judgment, eid)
            self.assertEqual(judgment["polarity"], "positive", eid)
            expected = next(
                q["text"]
                for q in row["quotes"]
                if q["quote_id"] == judgment["quote_id"]
            )
            self.assertEqual(positive_quote(row), expected, eid)

    def test_e021_shows_q3_not_background_q1(self):
        row = load_rows()["E021"]
        selected = positive_quote(row)
        self.assertIn("We investigate these questions", selected)
        self.assertIn("WebSRC", selected)
        self.assertNotIn("is a collection of 360K", selected)
        judgment = positive_judgment(row)
        self.assertEqual(judgment["quote_id"], "E021-Q3")

    def test_e021_positive_table_does_not_show_q1(self):
        row = load_rows()["E021"]
        html = _positive_table([row])
        self.assertIn("We investigate these questions", html)
        self.assertNotIn("is a collection of 360K", html)

    def test_audit_positives_use_supporting_quote(self):
        rows = load_rows()
        for eid in sorted(POSITIVE_IDS):
            row = rows[eid]
            audit = _build_audit([], [row])
            self.assertEqual(len(audit["positives"]), 1, eid)
            self.assertEqual(
                audit["positives"][0]["quote"],
                positive_quote(row),
                eid,
            )


if __name__ == "__main__":
    unittest.main()
