"""SPEC v2.8.1：fulltext_sources.json 每篇选中施引论文一行，报告 §6 可追溯。"""

from __future__ import annotations

import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = ROOT / "out" / "phaseE"
SCHOLARS = ("chenlu", "kaiyu", "wangrui", "zhengweilong")
STATUSES = {
    "located",
    "context_only",
    "not_cited",
    "reference_only",
    "paywalled",
    "crossref_only",
    "other",
}
SOURCES = {"BCMI", "arXiv", "IOP", "OA", "Crossref", "publisher_paywall", "none"}
SOURCE_LABELS = {
    "BCMI": "BCMI",
    "arXiv": "arXiv",
    "IOP": "IOP",
    "OA": "OA",
    "Crossref": "Crossref-only",
    "publisher_paywall": "paywalled（出版社付费墙）",
    "none": "其他/未知",
}


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _section(text: str, index: int) -> str:
    match = re.search(
        rf"^## {index}\..*?$.*?(?=^## \d+\.|\Z)", text, re.M | re.S
    )
    return match.group(0) if match else ""


class TestFulltextSourcesContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = {
            scholar: _load(OUT / scholar / "fulltext_sources.json")
            for scholar in SCHOLARS
        }
        cls.reports = {
            scholar: (OUT / scholar / "report.md").read_text(encoding="utf-8")
            for scholar in SCHOLARS
        }

    def test_one_row_per_selected_paper(self):
        for scholar in SCHOLARS:
            manifest = _load(OUT / scholar / "run_manifest.json")
            selected = int(manifest["summary"]["totals"]["selected"])
            rows = self.docs[scholar]["citing_papers"]
            self.assertEqual(len(rows), selected, f"{scholar}: 行数 != selected")
            self.assertEqual(len(rows), 21, f"{scholar}: 预期 21 条选中施引论文")
            self.assertEqual(
                self.docs[scholar]["summary"]["selected"], selected, scholar
            )

    def test_every_row_has_status_and_source(self):
        for scholar in SCHOLARS:
            for row in self.docs[scholar]["citing_papers"]:
                self.assertIn(row.get("status"), STATUSES, f"{scholar}: {row}")
                self.assertIn(row.get("source"), SOURCES, f"{scholar}: {row}")
                self.assertTrue(row.get("selected"), f"{scholar}: {row}")
                for key in ("paper_group_id", "work_key", "title"):
                    self.assertIn(key, row, f"{scholar}: {row}")
                self.assertIn(row.get("format"), ("pdf", "html", ""), f"{scholar}: {row}")
                self.assertIn("url", row, f"{scholar}: {row}")
                self.assertIn("fulltext_error", row, f"{scholar}: {row}")

    def test_report_section6_matches_file_counts(self):
        for scholar in SCHOLARS:
            rows = self.docs[scholar]["citing_papers"]
            source_counts = Counter(row["source"] for row in rows)
            status_counts = Counter(row["status"] for row in rows)
            section = _section(self.reports[scholar], 6)
            self.assertTrue(section, f"{scholar}: 缺 §6")

            for source, label in SOURCE_LABELS.items():
                expected = source_counts.get(source, 0)
                self.assertRegex(
                    section,
                    rf"\|\s*{re.escape(label)}\s*\|\s*{expected}\s*\|",
                    f"{scholar}: §6 {label} != {expected}",
                )
            self.assertIn(
                f"located={status_counts.get('located', 0)}", section, scholar
            )
            self.assertIn(
                f"paywalled={source_counts.get('publisher_paywall', 0)}",
                section,
                scholar,
            )
            self.assertIn(
                f"Crossref-only={source_counts.get('Crossref', 0)}",
                section,
                scholar,
            )
            for status in STATUSES:
                self.assertIn(
                    f"{status} {status_counts.get(status, 0)}", section, scholar
                )

    def test_source_counts_sum_to_selected(self):
        for scholar in SCHOLARS:
            rows = self.docs[scholar]["citing_papers"]
            self.assertEqual(
                len(rows),
                sum(Counter(row["source"] for row in rows).values()),
                scholar,
            )


if __name__ == "__main__":
    unittest.main()
