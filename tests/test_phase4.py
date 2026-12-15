"""Phase 4 离线/缓存 smoke：finding/estimation 分离、报告数字=证据计数。"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import run_phase4

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "configs" / "kaiyu_v3.json"
FROZEN = [
    ROOT / "out" / "phase2a1" / "screen_rows.json",
    ROOT / "out" / "phase2b1" / "evidence.json",
    ROOT / "out" / "phase2b1" / "prestige_supplement.json",
    ROOT / "docs" / "SPEC_v0.6.1.md",
]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase4Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.frozen_before = {str(p): _sha256(p) for p in FROZEN if p.exists()}
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        code = run_phase4.main(
            [
                "--config",
                str(CONFIG),
                "--offline",
                "--max-rows",
                "6",
                "--out-dir",
                str(cls.out),
            ]
        )
        cls.exit_code = code
        cls.finding = json.loads(
            (cls.out / "evidence_finding.json").read_text(encoding="utf-8")
        )
        cls.estimation = json.loads(
            (cls.out / "evidence_estimation.json").read_text(encoding="utf-8")
        )
        cls.evidence = json.loads(
            (cls.out / "evidence.json").read_text(encoding="utf-8")
        )
        cls.manifest = json.loads(
            (cls.out / "run_manifest.json").read_text(encoding="utf-8")
        )
        cls.metrics = json.loads(
            (cls.out / "llm_metrics.json").read_text(encoding="utf-8")
        )
        cls.report = (cls.out / "report.md").read_text(encoding="utf-8")
        cls.reusability = (cls.out / "reusability.md").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_exit_and_outputs(self) -> None:
        self.assertEqual(self.exit_code, 0)
        expected = [
            "report.md",
            "reusability.md",
            "evidence.json",
            "evidence_finding.json",
            "evidence_estimation.json",
            "screen_rows.json",
            "frames.json",
            "llm_metrics.json",
            "run_manifest.json",
            "run_log.jsonl",
        ]
        for name in expected:
            self.assertTrue((self.out / name).exists(), name)

    def test_finding_estimation_are_disjoint(self) -> None:
        finding_ids = {
            r["citing_ref"]["paper_group_id"] for r in self.finding["evidence_rows"]
        }
        estimation_ids = {
            r["citing_ref"]["paper_group_id"] for r in self.estimation["evidence_rows"]
        }
        self.assertFalse(finding_ids & estimation_ids)
        self.assertGreater(len(finding_ids), 0)
        sets = [r.get("source_set") for r in self.evidence["deep_reads"]]
        self.assertIn("finding", sets)
        self.assertIn("estimation", sets)

    def test_sets_are_labelled(self) -> None:
        for row in self.finding["evidence_rows"]:
            self.assertEqual(row["source_set"], "finding")
        for row in self.estimation["evidence_rows"]:
            self.assertEqual(row["source_set"], "estimation")

    def test_report_numbers_match_evidence(self) -> None:
        all_rows = self.finding["evidence_rows"] + self.estimation["evidence_rows"]
        self.assertEqual(
            self.manifest["counts"]["finding_evidence"],
            len(self.finding["evidence_rows"]),
        )
        self.assertEqual(
            self.manifest["counts"]["estimation_evidence"],
            len(self.estimation["evidence_rows"]),
        )
        self.assertEqual(
            self.manifest["summary"]["totals"]["evidence_rows"], len(all_rows)
        )
        self.assertEqual(
            self.manifest["summary"]["totals"]["located"],
            sum(1 for r in all_rows if r.get("text_status") == "fulltext_located"),
        )
        self.assertEqual(
            self.manifest["summary"]["totals"]["context_only"],
            sum(1 for r in all_rows if r.get("text_status") == "context_only"),
        )
        self.assertEqual(
            self.manifest["summary"]["totals"]["positive"],
            sum(1 for r in all_rows if r.get("polarity") == "positive"),
        )
        self.assertEqual(
            self.evidence["counts"]["needs_review"],
            self.manifest["counts"]["needs_review"],
        )
        # 报告里的汇总行必须能由证据复算。
        expected_line = (
            f"| **合计** | — | — | **{self.manifest['summary']['totals']['selected']}** | "
            f"**{len(all_rows)}** | **{self.manifest['summary']['totals']['located']}** | "
            f"**{self.manifest['summary']['totals']['context_only']}** | "
            f"**{self.manifest['summary']['totals']['positive']}** |"
        )
        self.assertIn(expected_line, self.report)
        self.assertIn("## 2. 发现（finding）", self.report)
        self.assertIn("## 3. 覆盖（estimation）", self.report)

    def test_context_only_never_positive(self) -> None:
        for row in self.finding["evidence_rows"] + self.estimation["evidence_rows"]:
            if row.get("text_status") == "context_only":
                self.assertNotEqual(row.get("polarity"), "positive")

    def test_offline_llm_is_recorded_without_key(self) -> None:
        self.assertFalse(self.metrics.get("enabled"))
        self.assertGreaterEqual(self.metrics.get("fallbacks", 0), 0)
        log = (self.out / "run_log.jsonl").read_text(encoding="utf-8")
        self.assertNotIn("ANTHROPIC_AUTH_TOKEN", log)
        self.assertNotIn("x-api-key", log)

    def test_frames_and_screen_rows(self) -> None:
        frames = json.loads((self.out / "frames.json").read_text(encoding="utf-8"))
        self.assertEqual(len(frames["frames"]), 3)
        screen = json.loads(
            (self.out / "screen_rows.json").read_text(encoding="utf-8")
        )
        self.assertGreater(len(screen["rows"]), 0)

    def test_reusability_answers_prior_free(self) -> None:
        self.assertIn("只换 config", self.reusability)
        self.assertIn("prior-free", self.reusability)
        self.assertIn("demo", self.reusability)

    def test_frozen_chenlu_artifacts_unchanged(self) -> None:
        for path, digest in self.frozen_before.items():
            self.assertEqual(_sha256(Path(path)), digest, path)


if __name__ == "__main__":
    unittest.main()
