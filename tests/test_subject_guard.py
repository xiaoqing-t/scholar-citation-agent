"""Phase 6.3 主语守卫与两个模式：固定案例。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.classify import classify, subject_of_cue  # noqa: E402
from llm.classify import rule_fallback  # noqa: E402

C001_QUOTE = (
    "Le et al. (2023) use flow matching for versatile speech infilling, and "
    "Peng et al. (2024) show that a neural-codec language model with token "
    "infilling can concurrently handle editing and synthesis. F5-TTS ( Chen et "
    "al., 2024b ) and MaskGCT ( Wang et al., 2024 ) extend this idea with "
    "flow-matching or diffusion, respectively."
)
F025_QUOTE = (
    "We evaluate AXE on two primary benchmarks: SWDE Hao et al. (2011) and "
    "WebSRC Chen et al. (2021) ."
)
F004_KAIYU_QUOTE = (
    "To train our TTS models, We selected F5-TTS Chen et al. (2024) , a "
    "diffusion transformer model integrated with ConvNeXt V2, a fully "
    "convolutional masked autoencoder network with global response "
    "normalization. F5-TTS delivers superior performance and enhanced "
    "efficiency with a real time factor of 0.15."
)
F020_QUOTE = (
    "Two example images from WebSRC are shown in Appendix C.3 . Following the "
    "original paper [ 14 ] , we use exact match (EM) and F1 scores as our "
    "evaluation metrics."
)
C007_QUOTE = (
    "Existing sequence modeling methods either directly model the text "
    "sequence from web document ( Lin et al., 2020 ; Wang et al., 2020 ) or "
    "serialize the HTML with the text in a certain order ( Chen et al., 2021 ; "
    "Zhou et al., 2021 ) to perform the span based text extraction."
)
F001_CHENLU_QUOTE = (
    "In the experiments, we choose LGESQL Cao et al. (2021) as our base model "
    "given its superior performance. Since LGESQL is originally developed for "
    "single-turn setting, we extend LGESQL to context-dependent setting by "
    "taking as input the concatenation of historical and current utterances."
)
F003_KAIYU_QUOTE = (
    "The backbone contains approximately 1.5 1.5 billion parameters and adopts "
    "the RoPE and convolutional positional embedding design used in F5-TTS "
    "[ 6 ] ."
)


def _judge(quote, aliases, kind):
    return rule_fallback(
        quote,
        quote_id="T",
        work_aliases=aliases,
        work_kind=kind,
    )


class TestSubjectOfCue(unittest.TestCase):
    def test_target_itself_is_subject(self):
        self.assertEqual(subject_of_cue(C001_QUOTE, ["F5-TTS"]), "target_subject")

    def test_first_person_evaluate_and_select(self):
        self.assertEqual(subject_of_cue(F025_QUOTE, ["WebSRC"]), "first_person")
        self.assertEqual(
            subject_of_cue(F004_KAIYU_QUOTE, ["F5-TTS"]), "first_person"
        )

    def test_third_party_adopts_design_used_in_target(self):
        self.assertEqual(
            subject_of_cue(F003_KAIYU_QUOTE, ["F5-TTS"]), "third_party"
        )

    def test_passive_target(self):
        self.assertEqual(
            subject_of_cue("LGESQL ( Cao et al., 2021 ) is used as the encoder.", ["LGESQL"]),
            "passive",
        )

    def test_no_cue_returns_none(self):
        self.assertEqual(
            subject_of_cue("Two example images from WebSRC are shown.", ["WebSRC"]),
            "none",
        )


class TestSubjectGuardCases(unittest.TestCase):
    def test_c001_is_background_not_positive(self):
        raw = classify(C001_QUOTE, work_aliases=["F5-TTS"], work_kind="method")
        self.assertEqual(raw["impact_type"].value, "background_mention")
        self.assertEqual(raw["polarity"].value, "neutral")
        self.assertIn("target_subject_extension", raw["signal_refs"])
        judged = _judge(C001_QUOTE, ["F5-TTS"], "method")
        self.assertEqual(judged["impact_type"], "background_mention")
        self.assertEqual(judged["polarity"], "neutral")

    def test_f025_evaluate_on_websrc_is_dataset_positive(self):
        raw = classify(F025_QUOTE, work_aliases=["WebSRC"], work_kind="dataset")
        self.assertEqual(raw["impact_type"].value, "dataset_or_resource_reuse")
        self.assertEqual(raw["polarity"].value, "positive")
        self.assertIn("dataset_use_pattern", raw["signal_refs"])
        judged = _judge(F025_QUOTE, ["WebSRC"], "dataset")
        self.assertEqual(judged["impact_type"], "dataset_or_resource_reuse")
        self.assertEqual(judged["polarity"], "positive")

    def test_f004_kaiyu_selected_f5_tts_is_adoption_positive(self):
        raw = classify(
            F004_KAIYU_QUOTE, work_aliases=["F5-TTS"], work_kind="method"
        )
        self.assertEqual(raw["impact_type"].value, "method_adoption")
        self.assertEqual(raw["polarity"].value, "positive")
        self.assertIn("adopt_alias_pattern", raw["signal_refs"])
        judged = _judge(F004_KAIYU_QUOTE, ["F5-TTS"], "method")
        self.assertEqual(judged["impact_type"], "method_adoption")
        self.assertEqual(judged["polarity"], "positive")

    def test_f020_example_images_stays_background(self):
        judged = _judge(F020_QUOTE, ["WebSRC"], "dataset")
        self.assertEqual(judged["impact_type"], "background_mention")
        self.assertEqual(judged["polarity"], "neutral")

    def test_c007_sequence_modeling_not_positive(self):
        judged = _judge(C007_QUOTE, ["WebSRC"], "dataset")
        self.assertNotEqual(judged["polarity"], "positive")

    def test_f001_we_choose_lgesql_regression(self):
        judged = _judge(F001_CHENLU_QUOTE, ["LGESQL"], "method")
        self.assertEqual(judged["impact_type"], "method_adoption")
        self.assertEqual(judged["polarity"], "positive")

    def test_f003_adopts_design_used_in_f5_tts_regression(self):
        judged = _judge(F003_KAIYU_QUOTE, ["F5-TTS"], "method")
        self.assertEqual(judged["impact_type"], "method_adoption")
        self.assertEqual(judged["polarity"], "positive")


if __name__ == "__main__":
    unittest.main()
