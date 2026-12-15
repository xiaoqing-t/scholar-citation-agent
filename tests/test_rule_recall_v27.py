"""Phase E：规则召回的四个新句式。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.classify import classify  # noqa: E402


def _impact(result) -> str:
    return getattr(result["impact_type"], "value", result["impact_type"])


def _polarity(result) -> str:
    return getattr(result["polarity"], "value", result["polarity"])


class TestRuleRecallV27(unittest.TestCase):
    def test_fine_tune_target_is_method_adoption(self):
        quote = (
            "We fine-tune CosyVoice 3.0 [ 6 ] (CV3-2512 version) and F5-TTS "
            "[ 13 ] (Base_v1) with 8 GPUs."
        )
        result = classify(quote, work_aliases=["F5-TTS"], work_kind="method")
        self.assertEqual(_impact(result), "method_adoption")
        self.assertEqual(_polarity(result), "positive")
        self.assertIn("finetune_alias_pattern", result["signal_refs"])

    def test_selected_target_is_method_adoption(self):
        result = classify(
            "We selected F5-TTS as the generator.",
            work_aliases=["F5-TTS"],
            work_kind="method",
        )
        self.assertEqual(_impact(result), "method_adoption")
        self.assertEqual(_polarity(result), "positive")

    def test_prompts_from_target_is_dataset_reuse(self):
        quote = (
            "Our second training set is a domain-labeled post-training dataset "
            "comprising 25K mathematics prompts from DeepMath-103K ( He et al., 2025 )."
        )
        result = classify(
            quote, work_aliases=["DeepMath-103K"], work_kind="dataset"
        )
        self.assertEqual(_impact(result), "dataset_or_resource_reuse")
        self.assertEqual(_polarity(result), "positive")
        self.assertIn("dataset_from_pattern", result["signal_refs"])

    def test_incorporates_target_is_dataset_reuse(self):
        quote = (
            "To address this fragmentation, our study systematically incorporates "
            "10 prominent scientific benchmarks, GPQA, MMLU-Pro, SuperGPQA, "
            "OlympiadBench, SciBench, UGPhysics, SciEval ( Sun et al., 2024 ), "
            "and SciKnowEval."
        )
        result = classify(quote, work_aliases=["SciEval"], work_kind="benchmark")
        self.assertEqual(_impact(result), "dataset_or_resource_reuse")
        self.assertEqual(_polarity(result), "positive")
        self.assertIn("dataset_incorporate_pattern", result["signal_refs"])

    def test_target_as_subject_uses_is_not_reuse(self):
        quote = (
            "SciEval ( Sun et al., 2024 ) uses the 10,704 multiple-choice items "
            "of its locally released test set."
        )
        result = classify(quote, work_aliases=["SciEval"], work_kind="benchmark")
        self.assertNotEqual(_polarity(result), "positive")

    def test_good_performance_is_not_qualitative_evaluation(self):
        quote = "The method has shown good performance on the benchmark [9, 10]."
        result = classify(
            quote,
            work_aliases=["ICFBAC"],
            work_kind="model",
            target_ref_id="10",
            marker="[10]",
            anchor_source="marker",
        )
        self.assertNotEqual(_polarity(result), "positive")


if __name__ == "__main__":
    unittest.main()
