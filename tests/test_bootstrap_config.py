"""bootstrap_config：从最小输入生成俞凯 config，别名不含通用词，config 通过校验。"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import bootstrap_config
from pipeline_config import load_pipeline_config

ROOT = Path(__file__).resolve().parent.parent
GENERIC = {
    "vgg", "cnn", "cnns", "llm", "llms", "bert", "gpt", "ai", "nlp", "tts",
    "asr", "sql", "model", "models", "method", "methods", "framework",
    "system", "systems", "dataset", "datasets", "benchmark", "benchmarks",
    "deep learning", "machine learning", "neural network", "neural networks",
    "artificial intelligence", "speech recognition", "text-to-speech",
    "natural language processing",
}


def _alias_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


class TestBootstrapConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out_config = Path(cls.tmp.name) / "kaiyu_auto.json"
        cls.review = Path(cls.tmp.name) / "kaiyu_auto_review.md"
        cls.exit_code = bootstrap_config.main(
            [
                "--scholar", "Kai Yu",
                "--institution", "Shanghai Jiao Tong University",
                "--author-id", "A5043098653",
                "--year-from", "2010",
                "--year-to", "2026",
                "--max-works", "3",
                "--out-config", str(cls.out_config),
                "--review-out", str(cls.review),
                "--offline",
            ]
        )
        cls.raw = json.loads(cls.out_config.read_text(encoding="utf-8"))
        cls.config = load_pipeline_config(cls.out_config)
        cls.review_text = cls.review.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_exit_and_outputs(self) -> None:
        self.assertEqual(self.exit_code, 0)
        self.assertTrue(self.out_config.exists())
        self.assertTrue(self.review.exists())

    def test_three_seed_works_from_minimal_input(self) -> None:
        works = self.config["seed_works"]
        self.assertEqual(len(works), 3)
        titles = [work["title"] for work in works]
        self.assertIn(
            "F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching",
            titles,
        )
        self.assertIn(
            "Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition",
            titles,
        )
        self.assertIn(
            "LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations",
            titles,
        )
        raw_works = {work["work_key"]: work for work in self.raw["seed_works"]}
        for work in works:
            raw = raw_works[work["work_key"]]
            self.assertTrue(work["aliases"], work["work_key"])
            self.assertEqual(raw["selection_rule"], "auto_top_cited")
            self.assertTrue(raw["selection_reason"])
            self.assertTrue(raw["alias_meta"])
            for meta in raw["alias_meta"]:
                self.assertIn(meta["alias_source"], bootstrap_config.ALIAS_SOURCE_LABEL)
                self.assertIn(meta["alias_confidence"], ("high", "medium", "low"))

    def test_aliases_exclude_generic_words(self) -> None:
        for work in self.config["seed_works"]:
            for alias in work["aliases"]:
                self.assertNotIn(
                    _alias_key(alias),
                    GENERIC,
                    f"{work['work_key']} 的别名 {alias!r} 是通用词",
                )

    def test_config_passes_pipeline_validation(self) -> None:
        self.assertEqual(self.config["budget_per_work"], 7)
        self.assertEqual(
            sum(self.config["budget"].values()),
            self.config["budget_per_work"],
        )
        self.assertEqual(self.config["scholar"]["name_en"], "Kai Yu")
        self.assertIn("A5043098653", self.config["scholar"]["author_ids"])
        self.assertEqual(len(self.config["field_keywords"]), 10)

    def test_non_research_comment_is_excluded_with_reason(self) -> None:
        excluded = self.raw["bootstrap"]["excluded"]
        titles = {item["title"] for item in excluded}
        self.assertIn("Towards a new generation of artificial intelligence in China", titles)
        target = next(
            item for item in excluded
            if item["title"] == "Towards a new generation of artificial intelligence in China"
        )
        self.assertIn("无摘要", target["reason"])
        # 2020 年评论 365 次被引；排除后才轮到 LGESQL（282）。
        lgesql = next(
            work for work in self.raw["seed_works"]
            if work["title"].startswith("LGESQL")
        )
        self.assertEqual(lgesql["citation_count"], 282)

    def test_review_marks_manual_confirmation(self) -> None:
        self.assertIn("需人工确认", self.review_text)
        self.assertIn("VGG", self.review_text)
        self.assertIn("通用词黑名单", self.review_text)
        self.assertIn("vdCNN".lower(), self.review_text.lower())
        self.assertIn("auto_top_cited", self.review_text)

    def test_no_secret_in_outputs(self) -> None:
        text = self.out_config.read_text(encoding="utf-8") + self.review_text
        for token in ("ANTHROPIC_AUTH_TOKEN", "x-api-key", "Authorization"):
            self.assertNotIn(token, text)

    def test_multiple_credible_authors_stop_instead_of_guessing(self) -> None:
        candidates = [
            {
                "id": "A1", "name": "Kai Yu", "orcid": "",
                "works_count": 500, "cited_by_count": 1000,
                "institutions": ["Shanghai Jiao Tong University"], "record": {"id": "A1"},
            },
            {
                "id": "A2", "name": "Kai Yu", "orcid": "",
                "works_count": 90, "cited_by_count": 200,
                "institutions": ["Shanghai Jiao Tong University"], "record": {"id": "A2"},
            },
        ]
        with mock.patch.object(
            bootstrap_config, "_search_author_candidates",
            return_value=(candidates, {"route": "test"}),
        ):
            record, resolution = bootstrap_config.resolve_scholar(
                None,
                scholar="Kai Yu",
                institution="Shanghai Jiao Tong University",
                author_ids=[],
                orcid="",
                homepage="",
                offline=False,
            )
        self.assertIsNone(record)
        self.assertTrue(resolution["needs_manual_choice"])
        self.assertIsNone(resolution["selected"])
        self.assertEqual(len(resolution["candidates"]), 2)


if __name__ == "__main__":
    unittest.main()
