"""Phase E：marker-aware 分类。

BCI F002/F003：quote 里没有目标别名（ICFBAC），但 marker 指向目标参考文献。
marker 必须被当作 anchor；没有 marker 也没有别名时才是 weak_context。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.classify import classify  # noqa: E402

ICFBAC = ["ICFBAC", "Investigating Critical Frequency Bands and Channels"]

F002_QUOTE = (
    "All experiments were conducted on two publicly available EEG emotion "
    "datasets, SEED [ 21 ] and SEED-IV [ 20 ] ."
)
F003_QUOTE = (
    "To comprehensively evaluate our method, we conduct experiments on three "
    "representative EEG emotion datasets: FACED ( Chen et al. 2023 ) , "
    "SEED-V ( Liu et al. 2021 ) , and SEED ( Zheng and Lu 2015 ) ."
)


def _impact(result) -> str:
    return getattr(result["impact_type"], "value", result["impact_type"])


def _polarity(result) -> str:
    return getattr(result["polarity"], "value", result["polarity"])


class TestMarkerAwareClassify(unittest.TestCase):
    def test_f002_marker_anchor_without_alias_is_positive(self):
        result = classify(
            F002_QUOTE,
            work_aliases=ICFBAC,
            work_kind="model",
            target_ref_id="bib.bib14",
            marker="[21]",
            anchor_source="marker",
        )
        self.assertEqual(_impact(result), "dataset_or_resource_reuse")
        self.assertEqual(_polarity(result), "positive")
        self.assertEqual(result["anchor_source"], "marker")
        self.assertIn("marker_anchor", result["signal_refs"])

    def test_f003_author_year_marker_is_positive(self):
        result = classify(
            F003_QUOTE,
            work_aliases=ICFBAC,
            work_kind="model",
            target_ref_id="bib.bib37",
            marker="Zheng and Lu 2015",
            anchor_source="marker",
        )
        self.assertEqual(_impact(result), "dataset_or_resource_reuse")
        self.assertEqual(_polarity(result), "positive")
        self.assertEqual(result["anchor_source"], "marker")

    def test_marker_not_in_quote_falls_back_to_alias(self):
        result = classify(
            "We use ICFBAC as an encoder.",
            work_aliases=ICFBAC,
            work_kind="method",
            target_ref_id="bib.bib14",
            marker="[21]",
            anchor_source="marker",
        )
        self.assertEqual(result["anchor_source"], "alias")
        self.assertEqual(_polarity(result), "positive")

    def test_no_alias_and_no_marker_is_weak_context(self):
        result = classify(
            "Experiments on SEED [ 21 ] show improvements.",
            work_aliases=ICFBAC,
            work_kind="model",
        )
        self.assertEqual(result["anchor_source"], "weak_context")
        self.assertNotEqual(_polarity(result), "positive")
        self.assertTrue(result.get("needs_review"))

    def test_marker_without_target_ref_is_weak_context(self):
        # 只有 marker 字符串、没有 target_ref_id / anchor_source=marker 时不认。
        result = classify(
            F002_QUOTE,
            work_aliases=ICFBAC,
            work_kind="model",
            marker="[21]",
        )
        self.assertEqual(result["anchor_source"], "weak_context")
        self.assertNotEqual(_polarity(result), "positive")

    def test_f004_good_performance_not_hard_positive(self):
        quote = (
            "DE is often adopted to describe rhythm energy distributions and has "
            "shown good performance on benchmark emotion datasets [9, 10]."
        )
        result = classify(
            quote,
            work_aliases=ICFBAC,
            work_kind="model",
            target_ref_id="10",
            marker="[10]",
            anchor_source="marker",
        )
        self.assertNotEqual(_polarity(result), "positive")
        self.assertTrue(result.get("needs_review"))


if __name__ == "__main__":
    unittest.main()
