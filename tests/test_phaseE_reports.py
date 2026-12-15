"""Phase E：4 份标准报告存在，且冻结证据 sha256 未变。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = ROOT / "out" / "phaseE"
SCHOLARS = ("chenlu", "kaiyu", "wangrui", "zhengweilong")
FROZEN = ROOT / "tests" / "frozen_sha256.json"


class TestPhaseEReports(unittest.TestCase):
    def test_four_reports_exist_and_are_non_empty(self):
        for scholar in SCHOLARS:
            for name in ("report.md", "report.html", "report_legacy.md", "report_pipeline.md"):
                path = OUT / scholar / name
                self.assertTrue(path.exists(), f"{scholar}/{name}")
                self.assertGreater(path.stat().st_size, 0, f"{scholar}/{name}")

    def test_four_report_contract_artifacts_exist(self):
        for scholar in SCHOLARS:
            for name in (
                "report.md",
                "report.html",
                "evidence_finding.json",
                "evidence_estimation.json",
                "run_manifest.json",
                "run_log.jsonl",
                "fulltext_sources.json",
            ):
                self.assertTrue((OUT / scholar / name).exists(), f"{scholar}/{name}")

    def test_manifest_has_report_metadata(self):
        for scholar in SCHOLARS:
            manifest = json.loads(
                (OUT / scholar / "run_manifest.json").read_text(encoding="utf-8")
            )
            self.assertTrue(manifest.get("run_id"), scholar)
            self.assertEqual(manifest.get("report_spec_version"), "2.8.1", scholar)
            self.assertTrue(manifest.get("input_path"), scholar)
            self.assertTrue(manifest.get("data_sources"), scholar)

    def test_frozen_evidence_unchanged(self):
        frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
        for rel, expected in frozen.items():
            path = (ROOT / rel).resolve()
            self.assertTrue(path.exists(), rel)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, expected, rel)


if __name__ == "__main__":
    unittest.main()
