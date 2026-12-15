"""Phase 2b roster 测试：字段、T1/T2 source_url、匹配顺序、同名拒绝。"""

import json
import unittest
from pathlib import Path

from prestige.matching import (
    AuthorRecord,
    match_roster_to_authors,
)
from prestige.roster import (
    ROSTER_FIELDS,
    RosterError,
    load_roster,
    roster_counts,
    validate_roster_entry,
)


ROOT = Path(__file__).resolve().parents[1]
ROSTER_PATH = ROOT / "configs" / "roster_v0.4.json"


def entry(**overrides):
    base = {
        "roster_id": "R999",
        "name": "Test Person",
        "aliases": [],
        "orcid": "",
        "institution": "Test University",
        "honor_type": "中国科学院院士",
        "tier": "T1",
        "source_url": "https://example.org/profile",
        "year": 2020,
        "verification_status": "verified_manual",
        "field_keywords": ["machine learning"],
    }
    base.update(overrides)
    return base


class TestRosterSchema(unittest.TestCase):
    def test_actual_roster_size_and_fields(self):
        roster = load_roster(ROSTER_PATH)
        self.assertGreaterEqual(len(roster), 20)
        self.assertEqual(len(roster), 30)
        self.assertEqual(len({e["roster_id"] for e in roster}), len(roster))
        for item in roster:
            for key in ROSTER_FIELDS:
                self.assertIn(key, item)
            self.assertTrue(str(item["source_url"]).startswith("http"))

    def test_t1_t2_require_source_and_year(self):
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(source_url=""))
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(year=0))
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(verification_status="candidate"))
        with self.assertRaises(RosterError):
            validate_roster_entry(entry(tier="T2", source_url=""))

    def test_t3_cannot_claim_fellow_or_academician(self):
        with self.assertRaises(RosterError):
            validate_roster_entry(
                entry(
                    tier="T3",
                    honor_type="IEEE Fellow",
                    year=0,
                    verification_status="verified_manual",
                )
            )
        with self.assertRaises(RosterError):
            validate_roster_entry(
                entry(
                    tier="T3",
                    honor_type="中国科学院院士",
                    year=0,
                )
            )

    def test_roster_counts(self):
        roster = load_roster(ROSTER_PATH)
        stats = roster_counts(roster)
        self.assertEqual(stats["size"], 30)
        self.assertEqual(sum(stats["tier_counts"].values()), 30)
        self.assertEqual(stats["tier_counts"]["T1"], 20)
        self.assertEqual(stats["tier_counts"]["T2"], 1)
        self.assertEqual(stats["tier_counts"]["T3"], 9)
        self.assertTrue(stats["source_domains"])


class TestMatchOrder(unittest.TestCase):
    def test_orcid_exact_wins(self):
        roster = [
            entry(
                name="Samuel Madden",
                aliases=[],
                orcid="0000-0002-7470-3265",
                institution="Massachusetts Institute of Technology",
            )
        ]
        authors = [
            AuthorRecord(
                name="S. R. Madden",
                orcid="https://orcid.org/0000-0002-7470-3265",
                position="middle",
                institutions=["MIT"],
            )
        ]
        matches = match_roster_to_authors(roster, authors, paper_text="database systems")
        self.assertEqual(len(matches), 1)
        self.assertEqual(matches[0].match_basis, "orcid_exact")
        self.assertEqual(matches[0].confidence, "high")
        self.assertFalse(matches[0].candidate)

    def test_name_institution_field(self):
        roster = [
            entry(
                name="Kathleen McKeown",
                institution="Columbia University",
                field_keywords=["natural language processing", "text summarization"],
                tier="T2",
                honor_type="ACM Fellow",
            )
        ]
        authors = [
            AuthorRecord(
                name="Kathleen McKeown",
                position="last",
                institutions=["Columbia University"],
            )
        ]
        matches = match_roster_to_authors(
            roster, authors, paper_text="Natural language processing for summarization"
        )
        self.assertEqual(matches[0].match_basis, "name_institution_field")
        self.assertEqual(matches[0].role, "last")

    def test_name_only_is_candidate(self):
        roster = [entry(name="Jiawei Han", aliases=[], institution="UIUC")]
        authors = [AuthorRecord(name="Jiawei Han", position="first")]
        matches = match_roster_to_authors(roster, authors, paper_text="unrelated paper")
        self.assertEqual(len(matches), 1)
        self.assertTrue(matches[0].candidate)
        self.assertEqual(matches[0].confidence, "low")

    def test_same_name_different_field_and_institution_rejected(self):
        roster = [entry(name="Wen Gao", institution="Peking University")]
        authors = [
            AuthorRecord(
                name="Wen Gao",
                position="first",
                institutions=["Some Other University"],
            )
        ]
        matches = match_roster_to_authors(
            roster, authors, paper_text="marine biology and coral reefs"
        )
        self.assertEqual(matches, [])

    def test_roles(self):
        roster = [entry(name="Alice Example", orcid="0000-0000-0000-0001")]
        for position, corresponding, expected in (
            ("first", False, "first"),
            ("last", False, "last"),
            ("middle", True, "corresponding"),
            ("middle", False, "coauthor"),
        ):
            authors = [
                AuthorRecord(
                    name="Alice Example",
                    orcid="0000-0000-0000-0001",
                    position=position,
                    is_corresponding=corresponding,
                )
            ]
            matches = match_roster_to_authors(roster, authors)
            self.assertEqual(matches[0].role, expected)


if __name__ == "__main__":
    unittest.main()
