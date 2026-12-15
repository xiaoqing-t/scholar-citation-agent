"""SPEC v2.8.1：4 份标准报告存在、数字=证据、冻结 sha256 不变。"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = ROOT / "out" / "phaseE"
SCHOLARS = ("chenlu", "kaiyu", "wangrui", "zhengweilong")
FROZEN = ROOT / "tests" / "frozen_sha256.json"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(scholar: str):
    rows = []
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        rows.extend(_load(OUT / scholar / name).get("evidence_rows") or [])
    return rows


class TestPhaseEReportsV281(unittest.TestCase):
    def test_four_reports_exist(self):
        for scholar in SCHOLARS:
            for name in ("report.md", "report.html"):
                path = OUT / scholar / name
                self.assertTrue(path.exists(), f"{scholar}/{name}")
                self.assertGreater(path.stat().st_size, 0, f"{scholar}/{name}")

    def test_report_spec_version(self):
        for scholar in SCHOLARS:
            manifest = _load(OUT / scholar / "run_manifest.json")
            self.assertEqual(manifest.get("report_spec_version"), "2.8.1", scholar)
            text = (OUT / scholar / "report.md").read_text(encoding="utf-8")
            self.assertIn("spec：2.8.1", text, scholar)

    def test_numbers_match_evidence(self):
        for scholar in SCHOLARS:
            rows = _rows(scholar)
            located = sum(1 for row in rows if row.get("text_status") == "fulltext_located")
            positive = sum(1 for row in rows if row.get("polarity") == "positive")
            finding = _load(OUT / scholar / "evidence_finding.json")["evidence_rows"]
            estimation = _load(OUT / scholar / "evidence_estimation.json")["evidence_rows"]
            text = (OUT / scholar / "report.md").read_text(encoding="utf-8")
            for expected in (
                f"| evidence（证据行） | {len(rows)} |",
                f"| located（全文定位） | {located} |",
                f"| positive | {positive} |",
                f"| finding（发现层） | {len(finding)} |",
                f"| estimation（覆盖层） | {len(estimation)} |",
            ):
                self.assertIn(expected, text, f"{scholar}: {expected}")

    def test_fulltext_rows_match_selected(self):
        for scholar in SCHOLARS:
            selected = _load(OUT / scholar / "run_manifest.json")["summary"]["totals"]["selected"]
            doc = _load(OUT / scholar / "fulltext_sources.json")
            self.assertEqual(len(doc["citing_papers"]), selected, scholar)
            self.assertEqual(selected, 21, scholar)

    def test_frozen_evidence_unchanged(self):
        frozen = _load(FROZEN)
        for rel, expected in frozen.items():
            path = (ROOT / rel).resolve()
            self.assertTrue(path.exists(), rel)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, expected, rel)


if __name__ == "__main__":
    unittest.main()
