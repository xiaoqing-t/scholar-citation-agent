"""Phase 3.1 G3 selection-level 对比与 E018 算术测试。"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import eval_metrics as metrics  # noqa: E402
import run_phase3_1  # noqa: E402


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class G3SelectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        out_dir = ROOT / "out" / "phase3.1"
        required = [
            out_dir / "selection_v31.json",
            out_dir / "g3_selection_compare.json",
            out_dir / "priority_free_supplement.json",
        ]
        if not all(path.exists() for path in required):
            run_phase3_1.main()
        cls.out_dir = out_dir
        cls.selection = load_json(out_dir / "selection_v31.json")
        cls.compare = load_json(out_dir / "g3_selection_compare.json")
        cls.supplement = load_json(out_dir / "priority_free_supplement.json")
        cls.g3 = load_json(ROOT / "eval" / "g3_known_high_value.json")
        cls.screen_rows = load_json(ROOT / "out" / "phase2a1" / "screen_rows.json")[
            "rows"
        ]
        cls.evidence = load_json(ROOT / "out" / "phase2b1" / "evidence.json")
        cls.ps001 = load_json(ROOT / "out" / "phase2b1" / "prestige_supplement.json")
        cls.labels = load_json(ROOT / "eval" / "g1_labels.json")["rows"]

    def _selected_pgids(self):
        return {
            row["paper_group_id"]
            for work in self.selection["works"]
            for row in work["selected"]
        }

    def test_counts(self):
        self.assertEqual(self.compare["frozen_21_strict"], "0/10")
        self.assertEqual(self.compare["frozen_21_incl_ps001"], "1/10")
        self.assertEqual(self.compare["frozen_21"], "1/10")
        self.assertEqual(self.compare["prior_free_v31"], "2/10")
        self.assertEqual(self.compare["with_priority"], "6/10")
        self.assertEqual(self.compare["frame"], "10/10")
        self.assertEqual(self.compare["main_metric"], "prior_free_v31")

    def test_frame_hits_are_ten(self):
        frame_pgids = {row["paper_group_id"] for row in self.screen_rows}
        hits = [
            row["paper_group_id"]
            for row in self.g3["rows"]
            if row["paper_group_id"] in frame_pgids
        ]
        self.assertEqual(len(hits), 10)
        self.assertEqual(self.compare["frame"], "10/10")

    def test_frozen_strict_is_zero_ps001_is_one(self):
        frozen_pgids = {
            row["citing_ref"]["paper_group_id"]
            for row in self.evidence["evidence_rows"]
        }
        ps_pgids = {
            row["citing_ref"]["paper_group_id"]
            for row in self.ps001["evidence_rows"]
        }
        frozen_hits = [
            row["paper_group_id"]
            for row in self.g3["rows"]
            if row["paper_group_id"] in frozen_pgids
        ]
        ps_hits = [
            row["paper_group_id"]
            for row in self.g3["rows"]
            if row["paper_group_id"] in ps_pgids
        ]
        self.assertEqual(frozen_hits, [])
        self.assertEqual(len(ps_hits), 1)
        self.assertEqual(self.compare["frozen_hits"], frozen_hits)

    def test_prior_free_recomputable(self):
        selected = self._selected_pgids()
        hits = [
            row["paper_group_id"]
            for row in self.g3["rows"]
            if row["paper_group_id"] in selected
        ]
        self.assertEqual(len(hits), 2)
        self.assertEqual(hits, self.compare["prior_free_hits"])
        self.assertEqual(self.compare["prior_free_v31"], f"{len(hits)}/10")

    def test_selection_has_21_rows_and_top4(self):
        works = self.selection["works"]
        self.assertEqual(len(works), 3)
        total = 0
        for work in works:
            selected = work["selected"]
            total += len(selected)
            self.assertEqual(len(selected), 7)
            pools = {
                row["selection_stratum"] for row in selected
            }
            self.assertIn("cue_context", pools)
            cue_scores = [
                row["cue_rank_score"]
                for row in selected
                if row["selection_stratum"] == "cue_context"
            ]
            self.assertEqual(len(cue_scores), 4)
            self.assertEqual(
                cue_scores, sorted(cue_scores, reverse=True)
            )
        self.assertEqual(total, 21)

    def test_with_priority_is_ablation_not_main(self):
        self.assertEqual(self.compare["main_metric"], "prior_free_v31")
        self.assertTrue(
            self.compare["ablation"]["not_mixed_into_main_metric"]
        )
        self.assertNotEqual(
            self.compare["with_priority"], self.compare["prior_free_v31"]
        )
        prior = set(self.compare["prior_free_hits"])
        with_priority = set(self.compare["with_priority_hits"])
        self.assertTrue(prior.issubset(with_priority))
        for frame, chosen in self.compare["ablation"]["chosen_by_frame"].items():
            self.assertLessEqual(len(chosen), 2, frame)

    def test_supplement_is_separate_and_quotes_located(self):
        rows = self.supplement["evidence_rows"]
        self.assertGreaterEqual(len(rows), 1)
        self.assertLessEqual(len(rows), 2)
        frozen_pgids = {
            row["citing_ref"]["paper_group_id"]
            for row in self.evidence["evidence_rows"]
        }
        for row in rows:
            self.assertEqual(row["source_set"], "prior_free_supplement")
            self.assertNotIn(row["citing_ref"]["paper_group_id"], frozen_pgids)
            self.assertTrue(row["quotes"])
            for quote in row["quotes"]:
                self.assertIn(
                    quote["location_status"], ("fulltext_exact", "fulltext_fuzzy")
                )

    def test_e018_arithmetic(self):
        current = metrics.g1_metrics(self.labels, "frozen_21")
        self.assertEqual(current["tp"], 6)
        self.assertEqual(current["fn"], 1)
        self.assertEqual(current["gold_positive"], 7)
        self.assertAlmostEqual(current["recall"], 6 / 7, places=6)
        self.assertFalse(
            abs(current["recall"] - 0.75) < 1e-9,
            "E018 不能被写成 6/8=0.75",
        )

        relabeled = []
        for row in self.labels:
            copied = dict(row)
            if copied.get("evidence_id") == "E018":
                copied["system_polarity"] = "positive"
            relabeled.append(copied)
        changed = metrics.g1_metrics(relabeled, "frozen_21")
        self.assertEqual(changed["tp"], 7)
        self.assertEqual(changed["fn"], 0)
        self.assertEqual(changed["gold_positive"], 7)
        self.assertAlmostEqual(changed["recall"], 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
