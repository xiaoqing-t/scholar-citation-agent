"""Phase 4 config：俞凯 3 篇代表作、7 条/篇、prior-free。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from pipeline_config import assert_prior_free, load_pipeline_config

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "configs" / "kaiyu_v3.json"


class TestKaiyuConfig(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        cls.config = load_pipeline_config(CONFIG_PATH)

    def test_scholar_identity(self) -> None:
        scholar = self.config["scholar"]
        self.assertEqual(scholar["name"], "俞凯")
        self.assertEqual(scholar["name_en"], "Kai Yu")
        self.assertEqual(scholar["institution"], "上海交通大学")
        self.assertIn("A5043098653", scholar["author_ids"])

    def test_three_seed_works(self) -> None:
        works = self.config["seed_works"]
        self.assertEqual(len(works), 3)
        by_key = {w["work_key"]: w for w in works}
        self.assertEqual(set(by_key), {"F5-TTS", "VGG", "LGESQL"})
        self.assertEqual(
            by_key["F5-TTS"]["doi"], "10.18653/v1/2025.acl-long.313"
        )
        self.assertEqual(
            by_key["VGG"]["doi"], "10.1109/taslp.2016.2602884"
        )
        self.assertEqual(
            by_key["LGESQL"]["doi"], "10.18653/v1/2021.acl-long.198"
        )
        for work in works:
            self.assertTrue(work["aliases"])
            self.assertTrue(work["contribution"])
            self.assertTrue(work["field_keywords"])
            self.assertIn(work["kind"], ("method", "model", "方法", "模型"))

    def test_budget_is_seven_per_work(self) -> None:
        self.assertEqual(self.config["budget_per_work"], 7)
        quotas = self.config["budget"]
        self.assertEqual(quotas["finding_cue_context"], 4)
        self.assertEqual(quotas["estimation_coverage"], 2)
        self.assertEqual(quotas["estimation_random"], 1)
        self.assertEqual(
            quotas["finding_cue_context"]
            + quotas["estimation_coverage"]
            + quotas["estimation_random"],
            7,
        )

    def test_prior_free(self) -> None:
        self.assertNotIn("priority_citers", self.raw)
        self.assertNotIn("identity_overrides", self.raw)
        for work in self.raw["seed_works"]:
            self.assertNotIn("priority_citers", work)
            self.assertNotIn("identity_overrides", work)
        assert_prior_free(self.config)

    def test_llm_and_roster(self) -> None:
        self.assertTrue(self.config["llm"]["enabled"])
        self.assertEqual(self.config["llm"]["rubric"], "v0.6.1")
        self.assertEqual(self.config["llm"]["fallback"], "rule")
        self.assertTrue(Path(self.config["roster_path"]).exists())

    def test_output_dir_is_phase4(self) -> None:
        self.assertEqual(Path(self.config["output_dir"]).name, "phase4_kaiyu")


if __name__ == "__main__":
    unittest.main()
