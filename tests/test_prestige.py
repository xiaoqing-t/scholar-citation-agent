"""Phase 2b L1/L2/L3 测试：条件、partial 不升级、0 命中不硬凑。"""

import json
import unittest
from pathlib import Path

from prestige.levels import assess_prestige, prestige_counts, team_first_person_use
from prestige.matching import RosterMatch
from run_phase2b import build_prestige_supplement


def match(**overrides):
    base = {
        "roster_id": "R001",
        "name": "Test Fellow",
        "tier": "T2",
        "role": "last",
        "match_basis": "orcid_exact",
        "confidence": "high",
        "source_url": "https://example.org/profile",
        "candidate": False,
        "honor_type": "ACM Fellow",
    }
    base.update(overrides)
    return RosterMatch(**base)


def row(*, quote="We use WebSRC in all experiments.", impact="dataset_or_resource_reuse",
        polarity="positive"):
    return {
        "evidence_id": "E_TEST",
        "quotes": [
            {
                "quote_id": "E_TEST-Q1",
                "text": quote,
                "location_status": "fulltext_exact",
                "location_type": "body",
            }
        ],
        "nature_judgments": [
            {
                "impact_type": impact,
                "polarity": polarity,
                "quote_id": "E_TEST-Q1",
                "status": "accepted",
            }
        ],
        "primary_impact_type": impact,
        "polarity": polarity,
    }


class TestLevels(unittest.TestCase):
    def test_l1_strong_match(self):
        result = assess_prestige(row(), [match(role="coauthor")])
        self.assertIn("L1", result["levels"])
        self.assertNotIn("L2", result["levels"])

    def test_candidate_only_is_not_l1(self):
        result = assess_prestige(row(), [match(candidate=True, confidence="low")])
        self.assertEqual(result["levels"], [])
        self.assertTrue(any("候选" in n for n in result["notes"]))

    def test_l2_requires_first_last_and_first_person_use(self):
        result = assess_prestige(row(), [match(role="last", confidence="high")])
        self.assertIn("L2", result["levels"])
        self.assertTrue(any("使用/肯定" in s for s in result["statements"]))

    def test_l2_partial_identity_not_upgraded(self):
        result = assess_prestige(row(), [match(role="last", confidence="medium")])
        self.assertNotIn("L2", result["levels"])
        self.assertTrue(any("L2 不成立" in n for n in result["notes"]))

    def test_l2_coauthor_rejected(self):
        result = assess_prestige(row(), [match(role="coauthor", confidence="high")])
        self.assertNotIn("L2", result["levels"])

    def test_l2_third_person_rejected(self):
        result = assess_prestige(
            row(quote="LGESQL was proposed by Cao et al. and later incorporated."),
            [match(role="last", confidence="high")],
        )
        self.assertNotIn("L2", result["levels"])

    def test_l3_requires_explicit_endorsement(self):
        plain = assess_prestige(row(), [match(role="last")])
        self.assertNotIn("L3", plain["levels"])
        endorsed = assess_prestige(
            row(quote="We thank Test Fellow for the endorsement of this benchmark."),
            [match(role="coauthor")],
        )
        self.assertIn("L3", endorsed["levels"])

    def test_l3_requires_verified_identity(self):
        result = assess_prestige(
            row(quote="We thank Test Fellow for the endorsement."),
            [match(role="coauthor", confidence="medium")],
        )
        self.assertNotIn("L3", result["levels"])

    def test_prestige_does_not_change_polarity(self):
        original = row()
        snapshot = (original["polarity"], original["primary_impact_type"])
        assess_prestige(original, [match(role="last")])
        self.assertEqual((original["polarity"], original["primary_impact_type"]), snapshot)

    def test_counts(self):
        rows = [
            {"prestige": {"levels": ["L1"], "roster_match_count": 1,
                          "verified_match_count": 1, "t1_t2_match_count": 1}},
            {"prestige": {"levels": [], "roster_match_count": 0,
                          "verified_match_count": 0, "t1_t2_match_count": 0}},
        ]
        self.assertEqual(prestige_counts(rows)["L1_count"], 1)
        self.assertEqual(prestige_counts(rows)["L2_count"], 0)

    def test_team_first_person_use(self):
        self.assertTrue(team_first_person_use("We evaluate on WebSRC."))
        self.assertTrue(
            team_first_person_use("WebSRC is used as a benchmark in our experiments.")
        )
        self.assertFalse(team_first_person_use("WebSRC is used as a benchmark."))
        self.assertFalse(team_first_person_use("LGESQL was proposed by Cao et al."))

    def test_actual_counts_recompute(self):
        root = Path(__file__).resolve().parents[1]
        doc = json.loads((root / "out" / "phase2b" / "evidence.json").read_text(encoding="utf-8"))
        rows = doc["evidence_rows"]
        self.assertTrue(all("roster_matches" in row for row in rows))
        counts = prestige_counts(rows)
        self.assertEqual(counts["evidence_count"], 21)
        self.assertEqual(counts["L1_count"], doc["counts"]["L1_count"])
        self.assertEqual(counts["L2_count"], doc["counts"]["L2_count"])
        self.assertEqual(counts["L3_count"], doc["counts"]["L3_count"])
        self.assertEqual(counts["L3_count"], 0)


class TestZeroHitNoFabrication(unittest.TestCase):
    def test_supplement_not_triggered_when_l1_positive(self):
        result = build_prestige_supplement({}, [], l1_count=2)
        self.assertFalse(result["triggered"])
        self.assertEqual(result["candidates"], [])
        self.assertEqual(result["evidence_rows"], [])

    def test_supplement_triggered_without_screen_returns_zero(self):
        result = build_prestige_supplement({}, [], l1_count=0)
        self.assertTrue(result["triggered"])
        self.assertEqual(result["candidates"], [])
        self.assertIn("0", result["note"])

    def test_supplement_does_not_create_evidence(self):
        result = build_prestige_supplement({}, [], l1_count=0)
        self.assertEqual(result["evidence_rows"], [])


if __name__ == "__main__":
    unittest.main()
