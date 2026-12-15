"""Phase 6 对比实验可复算测试：20 条样本、指标、冻结证据不变。"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase6_marker as phase6  # noqa: E402


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase6Marker(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.before = {
            str(path): _sha(path) for path in phase6.FROZEN_FILES if path.exists()
        }
        cls.payload = phase6.build_payload()
        cls.after = {
            str(path): _sha(path) for path in phase6.FROZEN_FILES if path.exists()
        }

    def test_frozen_evidence_unchanged(self):
        self.assertEqual(self.before, self.after)

    def test_sample_size_is_twenty(self):
        self.assertEqual(len(self.payload["rows"]), 20)
        origins = [row["origin"] for row in self.payload["rows"]]
        self.assertEqual(origins.count("chenlu"), 13)
        self.assertEqual(origins.count("kaiyu"), 7)

    def test_overall_metrics(self):
        overall = self.payload["metrics"]["overall"]
        self.assertEqual(overall["n"], 20)
        self.assertEqual(overall["marker_found"], 20)
        self.assertEqual(overall["marker_correct"], 20)
        self.assertEqual(overall["alias_found"], 20)
        self.assertEqual(overall["alias_quote_with_target_marker"], 9)
        self.assertEqual(overall["fallback_to_alias"], 0)
        # 分格式统计必须覆盖全部样本。
        self.assertEqual(
            self.payload["metrics"]["html"]["n"] + self.payload["metrics"]["pdf"]["n"],
            20,
        )

    def test_every_marker_row_has_target_and_quote(self):
        for row in self.payload["rows"]:
            marker = row["marker"]
            self.assertNotEqual(marker["location_status"], "not_located", row["sample_id"])
            self.assertTrue(marker["target_ref_id"], row["sample_id"])
            self.assertTrue(marker["mentions"], row["sample_id"])
            mention = marker["mentions"][0]
            self.assertIn(mention["marker"], mention["quote"], row["sample_id"])

    def test_alias_failure_stress_recovers_three(self):
        stress = self.payload["alias_failure_stress"]
        self.assertEqual(stress["available_n"], 4)
        self.assertEqual(stress["alias_found_count"], 0)
        self.assertEqual(stress["marker_found_count"], 3)
        self.assertEqual(stress["extra_found_by_marker"], 3)
        failed = [r for r in stress["rows"] if not r["marker_found"]]
        self.assertEqual([r["evidence_id"] for r in failed], ["F006"])

    def test_vgg_controlled_shows_fallback_false_match(self):
        controlled = self.payload["vgg_controlled"]
        self.assertTrue(controlled["available"])
        self.assertEqual(controlled["marker_status"], "not_located")
        self.assertEqual(controlled["failed_stage"], "target_ref_match")
        self.assertTrue(controlled["fallback_quotes"])
        self.assertIn("VGG-16", controlled["fallback_quotes"][0]["text"])

    def test_alias_candidates_are_target_variants(self):
        candidates = self.payload["alias_candidates"]
        values = {(c["work_key"], c["candidate"].lower()) for c in candidates}
        self.assertIn(("F5-TTS", "f5‑tts"), values)
        self.assertIn(("SciEval", "bai-scieval"), values)
        # 不应把同句其它方法名当成目标别名。
        self.assertNotIn(("LGESQL", "rat-sql"), values)

    def test_output_directory_names(self):
        # 报告文件名固定，便于复算与引用。
        self.assertEqual(phase6.OUT_DIR.name, "phase6_marker")


if __name__ == "__main__":
    unittest.main()
