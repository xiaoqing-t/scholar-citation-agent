"""Phase 2b.1 prestige supplement 测试：Bansal + WebSRC、quote 可回查、last author → L2、非个人评价。"""

import json
import unittest
from pathlib import Path

from extract.classify import classify

ROOT = Path(__file__).resolve().parents[1]
SUPPLEMENT = ROOT / "out" / "phase2b1" / "prestige_supplement.json"
EVIDENCE = ROOT / "out" / "phase2b1" / "evidence.json"

TARGET_QUOTE = (
    "We use WebSRC [ 3 ] , VisualMRC [ 45 ] , DocVQA [ 33 ] , "
    "InfographicsVQA [ 32 ] , and WTQ (WikiTableQuestions) [ 35 ] ."
)


class TestPrestigeSupplement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(SUPPLEMENT.read_text(encoding="utf-8"))
        cls.rows = cls.doc["evidence_rows"]
        cls.row = cls.rows[0] if cls.rows else {}
        cls.frozen = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_supplement_has_bansal_websrc_l2(self):
        self.assertTrue(self.doc["triggered"])
        self.assertEqual(self.doc["counts"]["evidence_count"], 1)
        self.assertEqual(self.doc["counts"]["L1_count"], 1)
        self.assertEqual(self.doc["counts"]["L2_count"], 1)
        self.assertEqual(self.doc["counts"]["L3_count"], 0)
        self.assertEqual(self.doc["counts"]["t1_t2_match_evidence_count"], 1)

        self.assertEqual(self.row["work_key"], "WebSRC")
        self.assertEqual(self.row["citing_ref"]["paper_group_id"], "PG_7bfbf8da07f9")
        self.assertIn("Unifying Vision", self.row["citing_ref"]["title"])
        self.assertEqual(self.row["prestige_level"], "L2")
        self.assertIn("L2", self.row["prestige"]["levels"])

    def test_quote_is_we_use_websrc_and_located(self):
        quote = self.row["quotes"][0]
        self.assertIn("We use WebSRC", quote["text"])
        self.assertEqual(quote["text"], TARGET_QUOTE)
        self.assertEqual(
            quote["canonical_text"],
            "We use WebSRC [3], VisualMRC [45], DocVQA [33], "
            "InfographicsVQA [32], and WTQ (WikiTableQuestions) [35].",
        )
        self.assertIn(quote["location_status"], ("fulltext_exact", "fulltext_fuzzy"))
        self.assertEqual(quote["location_status"], "fulltext_exact")
        self.assertIn("4.2", quote["section"])
        self.assertEqual(self.row["text_status"], "fulltext_located")

    def test_identity_is_bansal_t2_last_verified(self):
        identity = self.row["primary_identity"]
        self.assertEqual(identity["author"], "Mohit Bansal")
        self.assertEqual(identity["tier"], "T2")
        self.assertEqual(identity["role"], "last")
        self.assertEqual(identity["status"], "verified_manual")
        self.assertEqual(identity["orcid"], "0000-0001-5522-1351")

        match = self.row["roster_matches"][0]
        self.assertEqual(match["roster_id"], "R031")
        self.assertEqual(match["tier"], "T2")
        self.assertEqual(match["role"], "last")
        self.assertEqual(match["match_basis"], "orcid_exact")
        self.assertEqual(match["confidence"], "high")
        self.assertFalse(match["candidate"])

    def test_last_author_yields_l2_not_personal(self):
        claim = self.row["claim"]
        self.assertIn("该团队", claim)
        self.assertIn("WebSRC", claim)
        self.assertNotIn("个人评价", claim)
        self.assertIn("不表示", self.row["non_claim"])
        self.assertIn("个人", self.row["non_claim"])
        self.assertFalse(self.row["prestige"].get("notes") and any(
            "个人评价" in n for n in self.row["prestige"]["notes"]
        ))

    def test_classifier_is_dataset_reuse_not_copied_from_demo(self):
        verification = self.row["verification"]
        self.assertEqual(
            verification["classifier"]["impact_type"], "dataset_or_resource_reuse"
        )
        self.assertEqual(verification["classifier"]["polarity"], "positive")
        self.assertIn("v3", verification["locate"]["matched_by"])
        self.assertTrue(verification["demo_comparison"]["quote_matches_demo"])
        # demo 只读对照，不是标签来源。
        self.assertIn("不抄 demo", verification["demo_comparison"]["note"])

    def test_quote_classifier_v041(self):
        result = classify(
            TARGET_QUOTE,
            work_aliases=["WebSRC"],
            work_kind="dataset",
            citing_title="Unifying Vision, Text, and Layout for Universal Document Processing",
            field_keywords=["web", "document", "reading comprehension", "dataset"],
        )
        self.assertEqual(result["impact_type"].value, "dataset_or_resource_reuse")
        self.assertEqual(result["polarity"].value, "positive")
        self.assertIn("dataset_reuse_verb", result["signal_refs"])

    def test_supplement_is_separate_from_frozen_21(self):
        frozen_rows = self.frozen["evidence_rows"]
        self.assertEqual(len(frozen_rows), 21)
        self.assertNotIn("PS001", {r.get("evidence_id") for r in frozen_rows})
        self.assertTrue(self.frozen["frozen_integrity"]["frozen_fields_unchanged"])
        self.assertEqual(self.frozen["prestige_supplement"]["evidence_ids"], ["PS001"])
        self.assertTrue(self.doc["does_not_modify_frozen_21"])

    def test_scan_contains_websrc_bansal_hit(self):
        hits = self.doc["scan"]["hits"]
        bansal_hits = [
            h
            for h in hits
            if h.get("roster_name") == "Mohit Bansal"
            and h.get("paper_group_id") == "PG_7bfbf8da07f9"
        ]
        self.assertEqual(len(bansal_hits), 1)
        self.assertEqual(bansal_hits[0]["frame_id"], "F_WebSRC")
        self.assertEqual(bansal_hits[0]["author_slot"], "last")
        self.assertTrue(bansal_hits[0]["deep_read"])


if __name__ == "__main__":
    unittest.main()
