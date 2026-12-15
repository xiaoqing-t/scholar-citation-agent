"""Phase 3.2 LLM rubric 解析与硬规则测试（不真实调用 LLM）。"""

from __future__ import annotations

import json
import unittest

from llm.classify import classify_quote, parse_judgment, rule_fallback
from llm.client import LLMResponse


class FakeClient:
    model = "fake-model"

    def __init__(self, text: str):
        self.text = text
        self.fallbacks = 0

    def complete(self, prompt: str) -> LLMResponse:
        return LLMResponse(
            text=self.text,
            model=self.model,
            prompt_sha256="deadbeef",
            usage={"input_tokens": 1, "output_tokens": 1},
        )

    def record_fallback(self) -> None:
        self.fallbacks += 1


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


class TestLLMRubricParsing(unittest.TestCase):
    def test_json_response_is_parsed(self):
        quote = "We use LGESQL as the downstream parser."
        raw = _json(
            {
                "impact_type": "method_adoption",
                "polarity": "positive",
                "quote_id": "F001-Q1",
                "span": "We use LGESQL",
                "rationale": "first-person use",
                "confidence": "high",
            }
        )
        judgment = parse_judgment(
            raw,
            quote=quote,
            context="Method. " + quote,
            quote_id="F001-Q1",
            aliases=["LGESQL"],
        )
        self.assertEqual(judgment["impact_type"], "method_adoption")
        self.assertEqual(judgment["polarity"], "positive")
        self.assertEqual(judgment["span"], "We use LGESQL")
        self.assertEqual(judgment["notes"], [])

    def test_missing_span_becomes_unclear(self):
        raw = _json(
            {
                "impact_type": "method_adoption",
                "polarity": "positive",
                "quote_id": "F001-Q1",
                "span": "",
                "rationale": "no exact span",
                "confidence": "high",
            }
        )
        judgment = parse_judgment(
            raw,
            quote="We use LGESQL.",
            context="",
            quote_id="F001-Q1",
            aliases=["LGESQL"],
        )
        self.assertEqual(judgment["impact_type"], "unclear")
        self.assertEqual(judgment["polarity"], "unclear")
        self.assertIn("no_span", judgment["notes"])

    def test_span_not_in_quote_becomes_unclear(self):
        raw = _json(
            {
                "impact_type": "positive_evaluation",
                "polarity": "positive",
                "quote_id": "Q1",
                "span": "a span that is absent",
                "rationale": "",
                "confidence": "medium",
            }
        )
        judgment = parse_judgment(
            raw,
            quote="LGESQL is effective.",
            context="",
            quote_id="Q1",
            aliases=["LGESQL"],
        )
        self.assertEqual(judgment["impact_type"], "unclear")
        self.assertIn("span_not_in_quote", judgment["notes"])

    def test_baseline_overrides_sota(self):
        quote = (
            "We compare our model with LGESQL as the baseline, while a SOTA model "
            "is also reported."
        )
        raw = _json(
            {
                "impact_type": "positive_evaluation",
                "polarity": "positive",
                "quote_id": "Q1",
                "span": "LGESQL as the baseline",
                "rationale": "SOTA",
                "confidence": "high",
            }
        )
        judgment = parse_judgment(
            raw,
            quote=quote,
            context=quote,
            quote_id="Q1",
            aliases=["LGESQL"],
        )
        self.assertEqual(judgment["impact_type"], "baseline_comparison")
        self.assertEqual(judgment["polarity"], "neutral")
        self.assertIn("baseline_overrides_positive", judgment["notes"])

    def test_non_json_falls_back_to_rule(self):
        client = FakeClient("this is not json")
        result = classify_quote(
            "We use LGESQL as the downstream parser.",
            "Method. We use LGESQL.",
            quote_id="Q1",
            work_aliases=["LGESQL"],
            work_kind="method",
            client=client,
        )
        self.assertEqual(result["llm_mode"], "fallback")
        self.assertEqual(result["llm_vs_rule"], "fallback")
        self.assertIsNone(result["llm"])
        self.assertTrue(result["llm_error"].startswith("parse_error"))
        self.assertEqual(client.fallbacks, 1)

    def test_success_compares_against_rule(self):
        quote = "We use LGESQL as the downstream parser."
        client = FakeClient(
            _json(
                {
                    "impact_type": "method_adoption",
                    "polarity": "positive",
                    "quote_id": "Q1",
                    "span": "We use LGESQL",
                    "rationale": "first-person use",
                    "confidence": "high",
                }
            )
        )
        result = classify_quote(
            quote,
            "Method. " + quote,
            quote_id="Q1",
            work_aliases=["LGESQL"],
            work_kind="method",
            client=client,
        )
        self.assertEqual(result["llm_mode"], "llm")
        self.assertEqual(result["primary"]["impact_type"], "method_adoption")
        self.assertIn(result["llm_vs_rule"], ("agree", "disagree"))

    def test_rule_fallback_shape(self):
        judgment = rule_fallback(
            "We use LGESQL as the downstream parser.",
            quote_id="Q1",
            work_aliases=["LGESQL"],
            work_kind="method",
        )
        self.assertIn(judgment["impact_type"], {
            "method_adoption", "method_extension", "dataset_or_resource_reuse",
            "positive_evaluation", "baseline_comparison", "background_mention",
            "negative_critique", "off_topic", "unclear",
        })
        self.assertEqual(judgment["judged_by"], "rule")


if __name__ == "__main__":
    unittest.main()
