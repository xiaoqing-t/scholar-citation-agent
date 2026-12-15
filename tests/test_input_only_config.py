"""Phase A input-only 配置：只给 scholar+scope；通用词黑名单；多候选停止。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run_input_only as rio
from pipeline_config import load_pipeline_config

ROOT = Path(__file__).resolve().parent.parent
GENERIC = [
    "VGG", "CNN", "LLM", "BERT", "GPT", "AI", "NLP", "TTS", "ASR", "SQL",
    "model", "models", "dataset", "datasets", "benchmark", "benchmarks",
]


class TestInputContract(unittest.TestCase):
    def test_only_scholar_and_scope_are_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(
                json.dumps(
                    {
                        "scholar": {
                            "name": "俞凯",
                            "name_en": "Kai Yu",
                            "institution": "上海交通大学",
                            "author_ids": ["A5043098653"],
                        },
                        "scope": {
                            "year_from": 2015,
                            "year_to": 2026,
                            "max_works": 3,
                            "max_citing_per_work": 7,
                        },
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            doc, meta = rio.load_input(path)
            self.assertEqual(meta["manual_config_items"], 0)
            self.assertEqual(doc["scope"]["max_works"], 3)
            self.assertEqual(doc["scope"]["budget"]["max_fulltext_downloads"], 60)
            # 不要求这些字段存在
            raw = json.loads(path.read_text(encoding="utf-8"))
            for key in ("seed_works", "aliases", "field_keywords", "roster"):
                self.assertNotIn(key, raw)

    def test_unknown_field_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(
                json.dumps(
                    {
                        "scholar": {
                            "name": "Kai Yu",
                            "institution": "Shanghai Jiao Tong University",
                        },
                        "scope": {},
                        "seed_works": [],
                    }
                ),
                encoding="utf-8",
            )
            # seed_works 是允许的 optional override，不报错，但计入人工配置。
            _doc, meta = rio.load_input(path)
            self.assertEqual(meta["manual_config_items"], 1)
            self.assertEqual(meta["override_keys"], ["seed_works"])

            path.write_text(
                json.dumps(
                    {
                        "scholar": {
                            "name": "Kai Yu",
                            "institution": "Shanghai Jiao Tong University",
                        },
                        "scope": {},
                        "something_else": 1,
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(rio.InputContractError):
                rio.load_input(path)

    def test_missing_institution_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "input.json"
            path.write_text(
                json.dumps({"scholar": {"name": "Kai Yu"}, "scope": {}}),
                encoding="utf-8",
            )
            with self.assertRaises(rio.InputContractError):
                rio.load_input(path)


class TestAutoConfigOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "out"
        cls.code, cls.result = rio.generate(
            input_path=ROOT / "configs" / "input_kaiyu.json",
            out_dir=cls.out,
            offline=True,
        )
        cls.config_path = cls.out / "config_auto.json"
        cls.raw = (
            json.loads(cls.config_path.read_text(encoding="utf-8"))
            if cls.config_path.exists()
            else {}
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_config_generated_and_valid(self) -> None:
        self.assertEqual(self.code, 0)
        self.assertTrue(self.config_path.exists())
        loaded = load_pipeline_config(self.config_path)
        self.assertEqual(len(loaded["seed_works"]), 3)
        self.assertEqual(loaded["budget_per_work"], 12)
        self.assertEqual(sum(loaded["budget"].values()), 12)

    def test_no_manual_seed_alias_keywords_required(self) -> None:
        self.assertEqual(self.raw["input"]["manual_config_items"], 0)
        self.assertEqual(self.raw["input"]["override_keys"], [])
        self.assertEqual(self.raw["roster_path"], "")
        self.assertEqual(self.raw["llm"]["enabled"], False)

    def test_works_use_soft_diverse_rule(self) -> None:
        works = self.raw["seed_works"]
        self.assertEqual(len(works), 3)
        for work in works:
            self.assertEqual(work["selection_rule"], rio.SELECTION_RULE)
            self.assertEqual(work["selection_rule"], "auto_top_cited_soft_diverse")
            self.assertIn(work.get("type"), ("method", "dataset", "benchmark", "model", "survey"))
            self.assertIsInstance(work.get("selection_score"), (int, float))
            self.assertTrue(work["selection_reason"])
            self.assertTrue(work["aliases"])
            self.assertTrue(work["alias_meta"])
        categories = {work["kind"] for work in works}
        self.assertTrue(categories)
        self.assertLessEqual(len({work["work_key"] for work in works}), 3)
        audit = self.raw["bootstrap"]["selection_audit"]
        self.assertEqual(audit["rule"], "auto_top_cited_soft_diverse")
        self.assertEqual(audit["soft_replace_ratio"], 0.75)

    def test_aliases_have_auto_sources_and_no_generic(self) -> None:
        for work in self.raw["seed_works"]:
            for meta in work["alias_meta"]:
                self.assertIn(meta["alias_source"], rio.AUTO_ALIAS_SOURCES)
                self.assertIn(meta["alias_confidence"], ("high", "medium", "low"))
                if meta["alias_confidence"] == "low":
                    self.assertTrue(meta.get("low_confidence"))
                self.assertFalse(rio.is_generic_alias(meta["alias"]))

    def test_field_keywords_are_bounded(self) -> None:
        self.assertTrue(self.raw["field_keywords"])
        self.assertLessEqual(len(self.raw["field_keywords"]), 10)
        for work in self.raw["seed_works"]:
            self.assertLessEqual(len(work["field_keywords"]), 10)


class TestGenericBlacklist(unittest.TestCase):
    def test_common_words_are_blacklisted(self) -> None:
        for word in GENERIC:
            self.assertTrue(rio.is_generic_alias(word), word)

    def test_alias_derivation_drops_generic_words(self) -> None:
        aliases = rio.derive_aliases_auto(
            "Very Deep Convolutional Neural Networks for Noise Robust Speech Recognition",
            "We propose a very deep CNN architecture for noise robust speech recognition.",
        )
        keys = {meta["alias"].lower() for meta in aliases}
        self.assertNotIn("vgg", keys)
        self.assertNotIn("cnn", keys)
        self.assertTrue(keys)

    def test_description_phrase_is_dropped(self) -> None:
        aliases = rio.derive_aliases_auto(
            "WebSRC: A Dataset for Web-Based Structural Reading Comprehension",
            "We introduce the task of web-based structural reading comprehension.",
        )
        for meta in aliases:
            self.assertFalse(meta["alias"].lower().startswith("task"), meta)


class TestDiversityAndAmbiguity(unittest.TestCase):
    def _candidate(self, title: str, kind: str, cites: int) -> dict:
        return {
            "title": title,
            "kind": kind,
            "year": 2020,
            "cited_by_count": cites,
            "global_rank": 0,
        }

    def test_pure_citation_order_wins_when_constraints_met(self) -> None:
        candidates = [
            self._candidate("Model A", "model", 1000),
            self._candidate("Method B", "method", 900),
            self._candidate("Dataset C", "dataset", 10),
            self._candidate("Benchmark D", "benchmark", 9),
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        # 前 3 篇是 model/method/dataset：dataset+benchmark 只有 1 篇，
        # 且已有 method/model，不触发任何替换。
        self.assertEqual(
            {item["kind"] for item in selected},
            {"model", "method", "dataset"},
        )
        self.assertTrue(all(item["selection_rule"] == rio.SELECTION_RULE for item in selected))

    def test_multiple_credible_candidates_stop(self) -> None:
        candidates = [
            {
                "id": "A1",
                "name": "Kai Yu",
                "institutions": ["Shanghai Jiao Tong University"],
                "works_count": 500,
                "cited_by_count": 10000,
            },
            {
                "id": "A2",
                "name": "Kai Yu",
                "institutions": ["Shanghai Jiao Tong University"],
                "works_count": 300,
                "cited_by_count": 8000,
            },
        ]
        status, credible = rio.decide_identity(
            candidates, "Kai Yu", "Shanghai Jiao Tong University"
        )
        self.assertEqual(status, "ambiguous")
        self.assertEqual(len(credible), 2)

    def test_ambiguous_identity_stops_generation(self) -> None:
        candidates = [
            {
                "id": "https://openalex.org/A1",
                "display_name": "Kai Yu",
                "orcid": "",
                "works_count": 500,
                "cited_by_count": 10000,
                "last_known_institutions": [
                    {"display_name": "Shanghai Jiao Tong University"}
                ],
            },
            {
                "id": "https://openalex.org/A2",
                "display_name": "Kai Yu",
                "orcid": "",
                "works_count": 300,
                "cited_by_count": 8000,
                "last_known_institutions": [
                    {"display_name": "Shanghai Jiao Tong University"}
                ],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp) / "input.json"
            input_path.write_text(
                json.dumps(
                    {
                        "scholar": {
                            "name_en": "Kai Yu",
                            "institution": "Shanghai Jiao Tong University",
                        },
                        "scope": {"max_works": 3},
                    }
                ),
                encoding="utf-8",
            )
            out_dir = Path(tmp) / "out"
            with mock.patch.object(
                rio.bc, "_search_author_candidates", return_value=(candidates, {})
            ):
                code, result = rio.generate(
                    input_path=input_path, out_dir=out_dir, offline=True
                )
            self.assertEqual(code, 2)
            self.assertEqual(result["status"], "ambiguous")
            self.assertTrue((out_dir / "candidates.json").exists())
            self.assertFalse((out_dir / "config_auto.json").exists())

    def test_single_credible_candidate_is_selected(self) -> None:
        candidates = [
            {
                "id": "A1",
                "name": "Kai Yu",
                "institutions": ["Shanghai Jiao Tong University"],
                "works_count": 500,
                "cited_by_count": 10000,
            },
            {
                "id": "A2",
                "name": "Kai Yu",
                "institutions": ["Tsinghua University"],
                "works_count": 30,
                "cited_by_count": 100,
            },
        ]
        status, credible = rio.decide_identity(
            candidates, "Kai Yu", "Shanghai Jiao Tong University"
        )
        self.assertEqual(status, "selected")
        self.assertEqual(credible[0]["id"], "A1")


if __name__ == "__main__":
    unittest.main()
