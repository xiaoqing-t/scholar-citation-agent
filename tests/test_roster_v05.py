"""Phase 2b.1 roster v0.5 测试：规模、Bansal T2、T1/T2 来源硬规则、T3 不升级。"""

import unittest
from pathlib import Path

from prestige.roster import (
    FORBIDDEN_T3_WORDS,
    ROSTER_FIELDS,
    RosterError,
    load_roster,
    roster_counts,
    validate_roster_entry,
)

ROOT = Path(__file__).resolve().parents[1]
ROSTER_PATH = ROOT / "configs" / "roster_v0.5.json"


def entry(**overrides):
    base = {
        "roster_id": "R999",
        "name": "Test Person",
        "aliases": [],
        "orcid": "",
        "institution": "Test University",
        "honor_type": "ACL Fellow (2024)",
        "tier": "T2",
        "source_url": "https://example.org/profile",
        "year": 2024,
        "verification_status": "verified_manual",
        "field_keywords": ["natural language processing"],
    }
    base.update(overrides)
    return base


class TestRosterV05(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.roster = load_roster(ROSTER_PATH)
        cls.by_name = {e["name"]: e for e in cls.roster}

    def test_size_in_40_45(self):
        self.assertGreaterEqual(len(self.roster), 40)
        self.assertLessEqual(len(self.roster), 45)
        self.assertEqual(len({e["roster_id"] for e in self.roster}), len(self.roster))

    def test_every_entry_has_source_and_status(self):
        for item in self.roster:
            for key in ROSTER_FIELDS:
                self.assertIn(key, item)
            self.assertTrue(str(item["source_url"]).startswith(("http://", "https://")))
            self.assertIn(
                item["verification_status"],
                {"verified_manual", "verified", "candidate"},
            )

    def test_bansal_is_t2_with_source_and_orcid(self):
        bansal = self.by_name["Mohit Bansal"]
        self.assertEqual(bansal["tier"], "T2")
        self.assertEqual(bansal["orcid"], "0000-0001-5522-1351")
        self.assertTrue(bansal["source_url"].startswith("https://"))
        self.assertIn("ACL Fellow", bansal["honor_type"])
        self.assertIn("AAAI Fellow", bansal["honor_type"])
        self.assertGreater(bansal["year"], 0)
        self.assertNotEqual(bansal["verification_status"], "candidate")

    def test_t1_t2_have_source_year_and_non_candidate(self):
        for item in self.roster:
            if item["tier"] in ("T1", "T2"):
                self.assertTrue(str(item["source_url"]).strip())
                self.assertGreater(item["year"], 0)
                self.assertNotEqual(item["verification_status"], "candidate")
                self.assertTrue(str(item["honor_type"]).strip())

    def test_t3_never_claims_fellow_or_academician(self):
        for item in self.roster:
            if item["tier"] != "T3":
                continue
            lowered = str(item["honor_type"]).lower()
            for word in FORBIDDEN_T3_WORDS:
                self.assertNotIn(word, lowered, f"{item['name']} 的 T3 honor_type 不得写 {word}")
            # 实际校验器也必须接受。
            validate_roster_entry(item, ctx=item["roster_id"])

    def test_t2_without_source_rejected(self):
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(source_url=""), ctx="test")
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(year=0), ctx="test")
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(verification_status="candidate"), ctx="test")

    def test_candidate_t3_entries_do_not_write_fellow(self):
        for name in ("Christopher Manning", "Yoav Goldberg"):
            item = self.by_name[name]
            self.assertEqual(item["tier"], "T3")
            self.assertEqual(item["verification_status"], "candidate")
            lowered = item["honor_type"].lower()
            for word in FORBIDDEN_T3_WORDS:
                self.assertNotIn(word, lowered)

    def test_tier_distribution(self):
        stats = roster_counts(self.roster)
        self.assertEqual(stats["size"], len(self.roster))
        self.assertEqual(sum(stats["tier_counts"].values()), len(self.roster))
        self.assertGreaterEqual(stats["tier_counts"]["T2"], 10)
        self.assertEqual(stats["tier_counts"]["T1"], 20)


if __name__ == "__main__":
    unittest.main()
