"""SPEC v2.8.1：领域文案按 run 字段生成，非 BCI 报告不得出现「BCI」。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = ROOT / "out" / "phaseE"
SCHOLARS = {
    "chenlu": "陈露",
    "kaiyu": "俞凯",
    "wangrui": "王瑞",
    "zhengweilong": "郑伟龙",
}
NON_BCI = ("chenlu", "kaiyu", "wangrui")
FORBIDDEN = (
    "Phase A",
    "Phase C",
    "历史遗留",
    "模板标题",
    "附：run_phase4 原始报告",
)


class TestReportDomainText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.md = {
            scholar: (OUT / scholar / "report.md").read_text(encoding="utf-8")
            for scholar in SCHOLARS
        }
        cls.html = {
            scholar: (OUT / scholar / "report.html").read_text(encoding="utf-8")
            for scholar in SCHOLARS
        }

    def test_non_bci_reports_have_no_bci_text(self):
        for scholar in NON_BCI:
            self.assertNotIn("BCI", self.md[scholar], f"{scholar}/report.md 含 BCI")
            self.assertNotIn("BCI", self.html[scholar], f"{scholar}/report.html 含 BCI")

    def test_bci_report_may_use_bci_wording(self):
        self.assertIn("BCI", self.md["zhengweilong"])
        self.assertIn("BCI 付费墙", self.md["zhengweilong"])
        self.assertIn("BCI", self.html["zhengweilong"])

    def test_no_template_residue(self):
        for scholar in SCHOLARS:
            for term in FORBIDDEN:
                self.assertNotIn(term, self.md[scholar], f"{scholar}: {term}")
                self.assertNotIn(term, self.html[scholar], f"{scholar}: {term}")

    def test_no_cross_scholar_name_crosstalk(self):
        for scholar, own_name in SCHOLARS.items():
            self.assertIn(own_name, self.md[scholar], scholar)
            for other, other_name in SCHOLARS.items():
                if other == scholar:
                    continue
                self.assertNotIn(
                    other_name, self.md[scholar], f"{scholar} 报告含 {other_name}"
                )

    def test_section8_uses_run_counts(self):
        for scholar in SCHOLARS:
            doc = json.loads(
                (OUT / scholar / "fulltext_sources.json").read_text(encoding="utf-8")
            )
            paywalled = sum(
                1 for row in doc["citing_papers"] if row["source"] == "publisher_paywall"
            )
            section8 = self.md[scholar].split("## 8.", 1)[1].split("## 9.", 1)[0]
            self.assertIn(f"paywalled {paywalled} 条", section8, scholar)


if __name__ == "__main__":
    unittest.main()
