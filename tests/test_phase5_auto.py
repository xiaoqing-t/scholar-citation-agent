"""Phase 5 零 seed：自动 config 跑通，至少 15 条证据，冻结陈露证据不变。"""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import run_phase4

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "configs" / "kaiyu_auto.json"
COMMITTED_OUT = ROOT / "out" / "phase5_auto"
FROZEN = {
    ROOT / "out" / "phase2b1" / "evidence.json":
        "9796b67512d2484bf4574b715fdb3c121cd9d1148d523ec604fa3e3a28793145",
    ROOT / "out" / "phase2b1" / "prestige_supplement.json":
        "c9b6122465dac076debfdbbd927d7df0948f310bdb38a5542169ab042f687fb6",
    ROOT / "out" / "phase2a1" / "screen_rows.json":
        "76f3ca61952a13af5269384b6b8874bf0c7988dcceccc1041ce09e39db0cc044",
    ROOT.parent / "scholar_cite_agent_v2" / "out" / "kaiyu" / "evidence.json":
        "0a89d054660d6235efc263a0c121aeb0ca8469c515d951da8e45f96f93b26df0",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase5Auto(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.exit_code = run_phase4.main(
            [
                "--config", str(CONFIG),
                "--offline",
                "--out-dir", str(cls.out),
            ]
        )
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

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_exit_and_three_works(self) -> None:
        self.assertEqual(self.exit_code, 0)
        self.assertEqual(len(self.manifest["summary"]["by_work"]), 3)
        self.assertEqual(
            {key for key in self.manifest["summary"]["by_work"]},
            {"F5-TTS", "VDCNN", "LGESQL"},
        )

    def test_at_least_fifteen_evidence_rows(self) -> None:
        rows = (
            self.finding["evidence_rows"] + self.estimation["evidence_rows"]
        )
        self.assertGreaterEqual(len(rows), 15)
        self.assertEqual(self.manifest["counts"]["deep_read_attempts"], 21)
        self.assertEqual(
            self.manifest["counts"]["finding_evidence"],
            len(self.finding["evidence_rows"]),
        )
        self.assertEqual(
            self.manifest["counts"]["estimation_evidence"],
            len(self.estimation["evidence_rows"]),
        )

    def test_finding_estimation_disjoint(self) -> None:
        finding_ids = {
            row["citing_ref"]["paper_group_id"] for row in self.finding["evidence_rows"]
        }
        estimation_ids = {
            row["citing_ref"]["paper_group_id"] for row in self.estimation["evidence_rows"]
        }
        self.assertFalse(finding_ids & estimation_ids)

    def test_at_least_one_positive(self) -> None:
        rows = (
            self.finding["evidence_rows"] + self.estimation["evidence_rows"]
        )
        positives = [row for row in rows if row.get("polarity") == "positive"]
        self.assertGreaterEqual(len(positives), 1)
        # context_only 永远不能 positive。
        for row in rows:
            if row.get("text_status") == "context_only":
                self.assertNotEqual(row.get("polarity"), "positive")

    def test_frozen_chenlu_and_demo_hashes_unchanged(self) -> None:
        for path, expected in FROZEN.items():
            self.assertTrue(path.exists(), path)
            self.assertEqual(_sha256(path), expected, path)

    def test_committed_phase5_output_matches_contract(self) -> None:
        if not (COMMITTED_OUT / "evidence.json").exists():
            self.skipTest("no committed out/phase5_auto")
        doc = json.loads(
            (COMMITTED_OUT / "evidence.json").read_text(encoding="utf-8")
        )
        self.assertGreaterEqual(
            doc["counts"]["finding_evidence"] + doc["counts"]["estimation_evidence"],
            15,
        )
        self.assertGreaterEqual(
            sum(
                1
                for item in doc["deep_reads"]
                if (item.get("evidence_row") or {}).get("polarity") == "positive"
            ),
            1,
        )
        # 自动选择如实记录，报告口径不能写成系统猜到 VGG。
        selection = (COMMITTED_OUT / "auto_selection.md").read_text(encoding="utf-8")
        self.assertIn("VGG", selection)
        self.assertIn("不是系统「知道」手填答案", selection)


if __name__ == "__main__":
    unittest.main()
