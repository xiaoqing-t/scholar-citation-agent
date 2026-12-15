"""SPEC v2.8：标准报告合同（report.md / report.html 同源、数字=证据计数）。"""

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
    "chenlu": ("陈露", "Lu Chen"),
    "kaiyu": ("俞凯", "Kai Yu"),
    "wangrui": ("王瑞", "Rui Wang"),
    "zhengweilong": ("郑伟龙", "Wei-Long Zheng"),
}
FORBIDDEN = (
    "Phase A",
    "Phase C",
    "历史遗留",
    "模板标题",
    "附：run_phase4 原始报告",
    "## 1. 数据源与框",
)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(scholar: str):
    rows = []
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        rows.extend(_load(OUT / scholar / name).get("evidence_rows") or [])
    return rows


def _primary_quote(row):
    quotes = row.get("quotes") or []
    for quote in quotes:
        if quote.get("is_primary"):
            return quote
    return quotes[0] if quotes else {}


def _version(row):
    for item in row.get("version_reads") or []:
        if item.get("url"):
            return item["url"]
    deep = row.get("deep_read") or {}
    value = row.get("fulltext_url") or deep.get("fulltext_url") or row.get("fulltext_source") or ""
    return "" if value in ("", "none") else value


class TestReportContract(unittest.TestCase):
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

    def test_header_has_run_fields(self):
        for scholar, (name, name_en) in SCHOLARS.items():
            text = self.md[scholar]
            self.assertTrue(
                text.startswith(f"# {name}（{name_en}）引用影响力调研报告"),
                f"{scholar} 标题不是 run 数据生成",
            )
            for field in ("生成时间：", "run_id：", "spec：", "输入：", "数据源：", "人工配置项："):
                self.assertIn(f"- {field}", text, f"{scholar} 缺头部字段 {field}")
            self.assertIn("人工配置项：0", text)

    def test_no_template_residue(self):
        for scholar in SCHOLARS:
            for term in FORBIDDEN:
                self.assertNotIn(term, self.md[scholar], f"{scholar}/report.md 残留 {term}")
                self.assertNotIn(term, self.html[scholar], f"{scholar}/report.html 残留 {term}")

    def test_non_kaiyu_reports_do_not_mention_yukai(self):
        for scholar in SCHOLARS:
            if scholar == "kaiyu":
                continue
            self.assertNotIn("俞凯", self.md[scholar], f"{scholar}/report.md 含俞凯")
            self.assertNotIn("俞凯", self.html[scholar], f"{scholar}/report.html 含俞凯")

    def test_required_sections_0_to_9(self):
        for scholar in SCHOLARS:
            text = self.md[scholar]
            for index in range(10):
                self.assertIn(f"## {index}.", text, f"{scholar} 缺第 {index} 节")
            self.assertIn("0. 输入与范围", self.html[scholar])
            self.assertIn("9. 复现", self.html[scholar])

    def test_counts_match_evidence_json(self):
        for scholar in SCHOLARS:
            rows = _rows(scholar)
            located = sum(1 for row in rows if row.get("text_status") == "fulltext_located")
            positive = sum(1 for row in rows if row.get("polarity") == "positive")
            text = self.md[scholar]
            self.assertIn(f"| evidence（证据行） | {len(rows)} |", text)
            self.assertIn(f"| located（全文定位） | {located} |", text)
            self.assertIn(f"| positive | {positive} |", text)
            self.assertIn(f"| finding（发现层） | {len(_load(OUT / scholar / 'evidence_finding.json')['evidence_rows'])} |", text)

    def test_every_positive_has_quote_section_version(self):
        for scholar in SCHOLARS:
            text = self.md[scholar]
            for row in _rows(scholar):
                if row.get("polarity") != "positive":
                    continue
                evidence_id = str(row.get("evidence_id"))
                quote = _primary_quote(row)
                section = str(quote.get("section") or "")
                version = _version(row)
                self.assertIn(evidence_id, text, f"{scholar}:{evidence_id} 未渲染")
                self.assertTrue(section, f"{scholar}:{evidence_id} positive 无 section")
                self.assertTrue(version, f"{scholar}:{evidence_id} positive 无 version")
                self.assertIn(str(quote.get("text") or "").strip(), text,
                              f"{scholar}:{evidence_id} quote 未逐字渲染")
                self.assertIn(section, text, f"{scholar}:{evidence_id} section 未渲染")
                self.assertIn(version, text, f"{scholar}:{evidence_id} version 未渲染")

    def test_html_matches_markdown_key_fields(self):
        for scholar, (name, name_en) in SCHOLARS.items():
            md = self.md[scholar]
            html = self.html[scholar]
            for value in (name, name_en):
                self.assertIn(value, html, f"{scholar} HTML 缺 {value}")
            for line in md.splitlines():
                if line.startswith("- run_id：") or line.startswith("- spec："):
                    value = line.split("：", 1)[1]
                    self.assertIn(value, html, f"{scholar} HTML 缺 {value}")
            # 关键计数（evidence 行数、positive）在 HTML 中同样出现。
            rows = _rows(scholar)
            positive = sum(1 for row in rows if row.get("polarity") == "positive")
            self.assertIn(str(len(rows)), html)
            self.assertIn(str(positive), html)

    def test_html_is_standalone(self):
        for scholar in SCHOLARS:
            html = self.html[scholar]
            self.assertIn("<style>", html)
            self.assertNotIn("<link", html.lower())
            self.assertNotIn("<script", html.lower())
            self.assertNotIn('src="http', html.lower())


if __name__ == "__main__":
    unittest.main()
