"""Phase E 验收：4 位学者重跑、指标复算、冻结证据 sha256 不变。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import eval.phaseE_metrics as pE  # noqa: E402

OUT = ROOT / "out" / "phaseE"
SCHOLARS = ("chenlu", "kaiyu", "wangrui", "zhengweilong")
FROZEN = ROOT / "tests" / "frozen_sha256.json"


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class TestPhaseEOutputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.metrics = _load(OUT / "phaseE_metrics.json")
        cls.report = (OUT / "phaseD_after.md").read_text(encoding="utf-8")

    def test_all_scholars_rerun(self):
        for scholar in SCHOLARS:
            for name in (
                "config_auto.json",
                "evidence_finding.json",
                "evidence_estimation.json",
                "frames.json",
                "run_manifest.json",
                "run_log.jsonl",
            ):
                self.assertTrue((OUT / scholar / name).exists(), f"{scholar}/{name}")

    def test_zero_crashes_and_no_empty_frames(self):
        for scholar in SCHOLARS:
            item = self.metrics["scholars"][scholar]
            self.assertFalse(item["crashed"], scholar)
            self.assertEqual(item["frame_empty"], 0, scholar)
        self.assertFalse(self.metrics["robustness"]["crashed"])

    def test_bci_positive_is_no_longer_zero(self):
        self.assertGreaterEqual(self.metrics["scholars"]["zhengweilong"]["positive"], 3)
        for evidence_id in ("F002", "F003"):
            found = self._row("zhengweilong", evidence_id)
            self.assertEqual(found["polarity"], "positive", evidence_id)
            self.assertEqual(
                found["primary_impact_type"], "dataset_or_resource_reuse", evidence_id
            )
            self.assertEqual(found["anchor_source"], "marker", evidence_id)

    def _row(self, scholar: str, evidence_id: str):
        for name in ("evidence_finding.json", "evidence_estimation.json"):
            doc = _load(OUT / scholar / name)
            for row in doc.get("evidence_rows") or []:
                if row.get("evidence_id") == evidence_id:
                    return row
        self.fail(f"{scholar}:{evidence_id} not found")

    def test_alias_fallback_never_marks_reference_list_located(self):
        for scholar in SCHOLARS:
            for name in ("evidence_finding.json", "evidence_estimation.json"):
                doc = _load(OUT / scholar / name)
                for row in doc.get("evidence_rows") or []:
                    if row.get("reference_only"):
                        self.assertNotEqual(
                            row.get("text_status"), "fulltext_located", row["evidence_id"]
                        )
                        self.assertEqual(row.get("quotes") or [], [], row["evidence_id"])

    def test_reference_only_cases(self):
        for scholar, evidence_id in (
            ("chenlu", "C004"),
            ("zhengweilong", "C002"),
        ):
            row = self._row(scholar, evidence_id)
            self.assertTrue(row.get("reference_only"), evidence_id)
            self.assertEqual(row.get("text_status"), "reference_only", evidence_id)

    def test_recomputed_metrics_match_artifact(self):
        recomputed = pE.compute_metrics()
        self.assertEqual(
            recomputed["audit"]["phase_d_gold_fixed"],
            self.metrics["audit"]["phase_d_gold_fixed"],
        )
        self.assertEqual(
            recomputed["audit"]["phase_e_reaudited"],
            self.metrics["audit"]["phase_e_reaudited"],
        )
        self.assertIsNotNone(recomputed["audit"]["quote_fidelity"]["rate"])

    def test_recall_target_met(self):
        fixed = self.metrics["audit"]["phase_d_gold_fixed"]
        self.assertGreaterEqual(fixed["recall"], 0.80)
        self.assertGreaterEqual(fixed["tp"], 17)  # 14 + 至少 3 条 FN

    def test_report_mentions_bci_and_comparison(self):
        self.assertIn("BCI", self.report)
        self.assertIn("positive precision", self.report)
        self.assertIn("marker-aware", self.report)

    def test_frozen_evidence_unchanged(self):
        frozen = _load(FROZEN)
        for rel, expected in frozen.items():
            path = (ROOT / rel).resolve()
            self.assertTrue(path.exists(), rel)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, expected, rel)


if __name__ == "__main__":
    unittest.main()
