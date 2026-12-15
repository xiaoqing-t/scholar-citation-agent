"""Phase 3.3 LLM rubric 守卫：四个固定案例 + 评价词/数字 + work_type/resource_kind。"""

from __future__ import annotations

import json
import unittest

from llm.classify import build_prompt, parse_judgment, rule_fallback


def _raw(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


def _judge(quote: str, payload: dict, *, alias: str, work_kind: str,
           title: str = "", venue: str = ""):
    return parse_judgment(
        _raw(payload),
        quote=quote,
        context=quote,
        quote_id="Q1",
        aliases=[alias],
        work_kind=work_kind,
        citing_title=title,
        citing_venue=venue,
    )


class TestFixedFourCases(unittest.TestCase):
    F002 = (
        "Across all test utterances, T5 + PICARD and LGESQL achieve the highest "
        "accuracy with 94% and 91% respectively. They demonstrate this accuracy "
        "almost independently of a queries complexity levels making them ready "
        "for an integration into the daily work of SE experts."
    )
    F021 = (
        "We observe that XDoc trained from scratch performs worse on downstream "
        "tasks, e.g. the performance drops by 10.8% for MNLI-m, 7.6% for FUNSD, "
        "and 28.3% for WebSRC. Therefore, we choose to initialize XDoc with "
        "RoBERTa BASE for better pre-training."
    )
    F003 = (
        "To evaluate the quality and diversity of this dataset, we conducted "
        "experiments using three semantic parsing models: LGESQL [ 3 ] , "
        "SLSQL [ 9 ] , and SmBoP [ 17 ] . Our experimental findings indicate "
        "that the LGESQL model delivers the highest performance in structural "
        "accuracy"
    )
    F019 = (
        "H-PLM(RoBERTa) and MarkupLM are leveraged as context encoders. The "
        "implementation of TIE is based on the official code provided by WebSRC "
        "3 3 3 https://github.com/X-LANCE/WebSRC-Baseline and MarkupLM."
    )

    def test_f002_metric_result_is_not_positive_evaluation(self):
        judgment = _judge(
            self.F002,
            {
                "impact_type": "positive_evaluation",
                "polarity": "positive",
                "span": "LGESQL achieve the highest accuracy with 94% and 91%",
                "rationale": "highest accuracy",
                "confidence": "high",
            },
            alias="LGESQL",
            work_kind="method",
        )
        self.assertEqual(judgment["impact_type"], "baseline_comparison")
        self.assertEqual(judgment["polarity"], "neutral")
        self.assertIn(
            "positive_evaluation_without_evaluative_word", judgment["notes"]
        )

    def test_f021_dataset_negative_result_is_not_clean_positive(self):
        judgment = _judge(
            self.F021,
            {
                "impact_type": "dataset_or_resource_reuse",
                "polarity": "positive",
                "resource_kind": "dataset",
                "span": "28.3% for WebSRC",
                "rationale": "evaluated on WebSRC",
                "confidence": "high",
            },
            alias="WebSRC",
            work_kind="dataset",
        )
        self.assertEqual(judgment["impact_type"], "dataset_or_resource_reuse")
        self.assertIn(judgment["polarity"], ("neutral", "mixed"))
        self.assertEqual(judgment["resource_kind"], "dataset")
        self.assertIn("negative_result_on_target", judgment["notes"])

    def test_f003_method_work_is_not_dataset_reuse(self):
        judgment = _judge(
            self.F003,
            {
                "impact_type": "dataset_or_resource_reuse",
                "polarity": "positive",
                "resource_kind": "dataset",
                "span": "LGESQL model delivers the highest performance",
                "rationale": "uses LGESQL as an evaluation model",
                "confidence": "high",
            },
            alias="LGESQL",
            work_kind="method",
        )
        self.assertEqual(judgment["impact_type"], "method_adoption")
        self.assertEqual(judgment["resource_kind"], "na")
        self.assertIn("work_type_guard:method_not_dataset", judgment["notes"])

    def test_f019_code_reuse_keeps_positive_and_marks_code(self):
        judgment = _judge(
            self.F019,
            {
                "impact_type": "dataset_or_resource_reuse",
                "polarity": "neutral",
                "span": "The implementation of TIE is based on the official code "
                        "provided by WebSRC",
                "rationale": "official code reuse",
                "confidence": "high",
            },
            alias="WebSRC",
            work_kind="dataset",
        )
        self.assertEqual(judgment["impact_type"], "dataset_or_resource_reuse")
        self.assertEqual(judgment["polarity"], "positive")
        self.assertEqual(judgment["resource_kind"], "code")


class TestEvaluativeWordGuard(unittest.TestCase):
    def test_qualitative_evaluation_stays_positive(self):
        quote = "LGESQL is an effective and strong encoder for schema linking."
        judgment = _judge(
            quote,
            {
                "impact_type": "positive_evaluation",
                "polarity": "positive",
                "span": "LGESQL is an effective and strong encoder",
                "rationale": "qualitative evaluation",
                "confidence": "high",
            },
            alias="LGESQL",
            work_kind="method",
        )
        self.assertEqual(judgment["impact_type"], "positive_evaluation")
        self.assertEqual(judgment["polarity"], "positive")

    def test_sota_only_is_not_qualitative_evaluation(self):
        quote = "LGESQL is the state-of-the-art model on this benchmark."
        judgment = _judge(
            quote,
            {
                "impact_type": "positive_evaluation",
                "polarity": "positive",
                "span": "LGESQL is the state-of-the-art model",
                "rationale": "SOTA",
                "confidence": "high",
            },
            alias="LGESQL",
            work_kind="method",
        )
        self.assertEqual(judgment["impact_type"], "baseline_comparison")
        self.assertEqual(judgment["polarity"], "neutral")


class TestResourceKindAndRule(unittest.TestCase):
    def test_resource_kind_model_is_inferred(self):
        quote = "We fine-tune the released checkpoint of WebSRC on our data."
        judgment = _judge(
            quote,
            {
                "impact_type": "dataset_or_resource_reuse",
                "polarity": "positive",
                "span": "the released checkpoint of WebSRC",
                "rationale": "checkpoint reuse",
                "confidence": "high",
            },
            alias="WebSRC",
            work_kind="dataset",
        )
        self.assertEqual(judgment["resource_kind"], "model")

    def test_rule_fallback_marks_code_reuse(self):
        rule = rule_fallback(
            TestFixedFourCases.F019,
            quote_id="Q1",
            work_aliases=["WebSRC"],
            work_kind="dataset",
        )
        self.assertEqual(rule["impact_type"], "dataset_or_resource_reuse")
        self.assertEqual(rule["resource_kind"], "code")
        self.assertEqual(rule["polarity"], "positive")

    def test_rule_fallback_dataset_negative_result_not_positive(self):
        rule = rule_fallback(
            TestFixedFourCases.F021,
            quote_id="Q1",
            work_aliases=["WebSRC"],
            work_kind="dataset",
        )
        self.assertEqual(rule["impact_type"], "dataset_or_resource_reuse")
        self.assertIn(rule["polarity"], ("neutral", "mixed"))

    def test_prompt_includes_title_venue_and_resource_kind(self):
        prompt = build_prompt(
            "We use WebSRC.",
            "We use WebSRC.",
            quote_id="Q1",
            work_type="dataset",
            aliases=["WebSRC"],
            citing_title="A Web Paper",
            citing_venue="ACL",
        )
        self.assertIn("citing_title: A Web Paper", prompt)
        self.assertIn("venue: ACL", prompt)
        self.assertIn("resource_kind", prompt)


if __name__ == "__main__":
    unittest.main()
