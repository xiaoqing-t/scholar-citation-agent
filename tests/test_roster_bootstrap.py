"""Phase B roster_bootstrap 单元测试：抽取/去重/身份门/分层/0 命中/溯源。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import roster_bootstrap as rb

ROOT = Path(__file__).resolve().parent.parent


def _write(path: Path, obj: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")


class TestCandidateExtraction(unittest.TestCase):
    def test_extract_dedup_roles_and_traceability(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            frames = Path(tmp)
            _write(
                frames / "frames.json",
                {
                    "scholar": {
                        "name": "陈露",
                        "name_en": "Lu Chen",
                        "institution": "上海交通大学",
                        "author_ids": ["A1"],
                    },
                    "frames": [],
                },
            )
            _write(
                frames / "evidence_finding.json",
                {
                    "evidence_rows": [
                        {
                            "evidence_id": "F001",
                            "citing_ref": {
                                "paper_group_id": "PG1",
                                "title": "Paper One",
                                "year": 2024,
                                "authors": ["Alice Smith", "Bob Jones", "Carol Lee"],
                            },
                            "selection_context": {"frame_id": "F_X"},
                        }
                    ]
                },
            )
            _write(frames / "evidence_estimation.json", {"evidence_rows": []})
            _write(
                frames / "screen_rows.json",
                {
                    "rows": [
                        {
                            "paper_group_id": "PG2",
                            "title": "Paper Two",
                            "year": 2025,
                            "frame_id": "F_X",
                            "cue_score": 4,
                            "first_author": "Alice Smith",
                            "last_author": "Dave Kim",
                            "corresponding_authors": ["Alice Smith"],
                            "cue_hits": ["use"],
                        },
                        {
                            "paper_group_id": "PG3",
                            "title": "Low cue",
                            "year": 2025,
                            "cue_score": 1,
                            "first_author": "Low Cue",
                            "last_author": "Low Cue",
                        },
                    ]
                },
            )
            result = rb.extract_candidate_authors(frames, cue_min_score=3)
            names = {c["name"]: c for c in result["candidates"]}
            self.assertIn("Alice Smith", names)
            self.assertIn("Bob Jones", names)
            self.assertNotIn("Low Cue", names)
            alice = names["Alice Smith"]
            self.assertEqual(len(alice["matched_citing_papers"]), 3)
            self.assertIn("first_author", alice["roles"])
            self.assertIn("corresponding", alice["roles"])
            self.assertTrue(all(p.get("title") for p in alice["matched_citing_papers"]))

    def test_clean_author_name_strips_institution_tail(self) -> None:
        self.assertEqual(
            rb.clean_author_name("Yuanjian Xu Harbin Institute of Technology"),
            "Yuanjian Xu",
        )
        self.assertEqual(
            rb.clean_author_name("Hongqiu Wang The Hong Kong University of Science"),
            "Hongqiu Wang",
        )
        self.assertIsNone(rb.clean_author_name("Technology"))
        self.assertIsNone(rb.clean_author_name("Auden"))


class TestIdentityGate(unittest.TestCase):
    def _candidate(self, name: str) -> dict:
        return {"name": name, "name_norm": rb.normalize_name(name), "aliases": [name]}

    def test_same_name_different_institution_is_false(self) -> None:
        candidate = self._candidate("Min Zhang")
        official: list = []
        records = [
            {
                "id": "A1",
                "display_name": "Min Zhang",
                "orcid": "",
                "institutions": ["Harbin Institute of Technology"],
                "topics": ["Natural Language Processing Techniques"],
                "works_count": 100,
                "cited_by_count": 1000,
            },
            {
                "id": "A2",
                "display_name": "Min Zhang",
                "orcid": "",
                "institutions": ["Soochow University"],
                "topics": ["Natural Language Processing Techniques"],
                "works_count": 80,
                "cited_by_count": 800,
            },
        ]
        result = rb.resolve_identity(
            candidate, records, official, ["NLP"], {"name": "陈露", "name_en": "Lu Chen"}
        )
        self.assertFalse(result["candidate"])
        self.assertEqual(result["identity_status"], "ambiguous_identity")

    def test_unique_name_passes(self) -> None:
        candidate = self._candidate("Hanna Hajishirzi")
        records = [
            {
                "id": "A1",
                "display_name": "Hanna Hajishirzi",
                "orcid": "0000-0000-0000-0000",
                "institutions": ["University of Washington"],
                "topics": ["Natural Language Processing Techniques"],
                "works_count": 100,
                "cited_by_count": 1000,
            }
        ]
        official = [
            {
                "list_id": "acl_fellows",
                "honor_type": "ACL Fellow",
                "tier": "T2",
                "year": 2025,
                "affiliation": "University of Washington and Allen Institute for AI",
                "source_url": "https://example.org/acl",
            }
        ]
        result = rb.resolve_identity(
            candidate, records, official, ["NLP"], {"name": "陈露", "name_en": "Lu Chen"}
        )
        self.assertTrue(result["candidate"])
        self.assertEqual(result["identity_status"], "official_affiliation_match")


class TestTierRules(unittest.TestCase):
    def test_t2_requires_source_url_and_year(self) -> None:
        hit = {
            "list_id": "acl_fellows",
            "honor_type": "ACL Fellow",
            "tier": "T2",
            "year": 2025,
            "affiliation": "University of Washington",
            "source_url": "https://example.org/acl",
        }
        ok = rb.assign_tier(official_hits=[hit], homepage={}, candidate_ok=True)
        self.assertEqual(ok["tier"], "T2")
        self.assertTrue(ok["source_url"])
        self.assertEqual(ok["year"], 2025)

        no_year = rb.assign_tier(
            official_hits=[{**hit, "year": None}], homepage={}, candidate_ok=True
        )
        self.assertEqual(no_year["tier"], "candidate")

        no_url = rb.assign_tier(
            official_hits=[{**hit, "source_url": ""}], homepage={}, candidate_ok=True
        )
        self.assertEqual(no_url["tier"], "candidate")

    def test_t3_never_writes_fellow_or_academician(self) -> None:
        homepage = {
            "tier": "T3",
            "honor_type": "IEEE Fellow",
            "url": "https://example.org/home",
            "year": None,
        }
        result = rb.assign_tier(
            official_hits=[], homepage=homepage, candidate_ok=True
        )
        self.assertEqual(result["tier"], "T3")
        self.assertNotIn("Fellow", result["honor_type"])
        self.assertNotIn("院士", result["honor_type"])

    def test_rejected_identity_never_t1_t2(self) -> None:
        result = rb.assign_tier(official_hits=[], homepage={}, candidate_ok=False)
        self.assertEqual(result["tier"], "candidate")
        self.assertEqual(result["verification_status"], "rejected")


class TestOfficialListParsers(unittest.TestCase):
    def test_acl_parser(self) -> None:
        html = """
        <h2><span class="mw-headline" id="2025_Fellows">2025 Fellows</span></h2>
        <ul><li>Jane Doe
        <ul><li>Example University</li>
        <li>For significant contributions to NLP.</li></ul></li></ul>
        """
        entries = rb.parse_acl_fellows(html, "https://example.org/acl")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["name"], "Jane Doe")
        self.assertEqual(entries[0]["affiliation"], "Example University")
        self.assertEqual(entries[0]["year"], 2025)

    def test_aaai_parser_extracts_affiliation(self) -> None:
        html = """
        <h2>Elected in 2023</h2>
        <p class="wp-block-paragraph">Jie Tang <em>Tsinghua University</em><br>
        For significant contributions to information and social network mining.</p>
        """
        entries = rb.parse_aaai_fellows(html, "https://example.org/aaai")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["name"], "Jie Tang")
        self.assertEqual(entries[0]["affiliation"], "Tsinghua University")
        self.assertEqual(entries[0]["year"], 2023)

    def test_cas_and_cae_parsers(self) -> None:
        cas_html = (
            '<a href="http://example.org/xxjs/1.html" target="_blank">张钹</a>'
        )
        cae_html = (
            '<li class="name_list"><a href="/colys/1.html" target="_blank">高文</a></li>'
        )
        cas = rb.parse_cas_list(cas_html, "http://example.org/cas/")
        cae = rb.parse_cae_list(cae_html, "https://example.org/cae/")
        self.assertEqual(cas[0]["name"], "张钹")
        self.assertIn("xxjs", cas[0]["source_url"])
        self.assertEqual(cae[0]["name"], "高文")

    def test_official_match_aaai_prefix(self) -> None:
        entries = [
            {
                "name": "Jie Tang",
                "affiliation": "Tsinghua University",
                "year": 2023,
                "source_url": "https://example.org/aaai",
                "raw_text": "Jie Tang Tsinghua University For significant contributions.",
                "honor_type": "AAAI Fellow",
                "tier": "T2",
                "list_id": "aaai_fellows",
            }
        ]
        hits = rb.match_official("Jie Tang", [], entries)
        self.assertEqual(len(hits), 1)


class TestHomepageContext(unittest.TestCase):
    def test_advisor_fellow_is_not_candidate_honor(self) -> None:
        text = (
            "Hi! My name is Xuming Hu. I received my Ph.D. at Tsinghua University, "
            "where I am advised by Prof. Philip S. Yu (ACM/IEEE Fellow). "
            "I'm an assistant professor at HKUST."
        )
        ok, year, _ = rb._honor_in_context(
            text, "Xuming Hu", "ieee fellow", page_has_name=True
        )
        self.assertFalse(ok)

    def test_name_with_fellow_is_accepted(self) -> None:
        text = "Jane Doe is an IEEE Fellow (2020)."
        ok, year, sentence = rb._honor_in_context(
            text, "Jane Doe", "ieee fellow", page_has_name=True
        )
        self.assertTrue(ok)
        self.assertEqual(year, 2020)
        self.assertIn("Jane Doe", sentence)


class TestZeroHitReview(unittest.TestCase):
    def test_zero_hits_uses_not_found_language(self) -> None:
        result = {
            "generated_at": "2026-12-10T00:00:00+00:00",
            "scholar": {"name": "测试学者"},
            "field_keywords": ["NLP"],
            "source_frames_dir": "out/phaseA2/test",
            "candidate_count": 3,
            "tier_counts": {"T1": 0, "T2": 0, "T3": 0, "candidate": 3},
            "evidence_rows": {"finding": 0, "estimation": 0},
            "evidence_rows_with_roster_hit": 0,
            "candidates": [],
            "official_list_probes": [
                {
                    "id": "acm_fellows",
                    "name": "ACM Fellows",
                    "url": "https://example.org/acm",
                    "status": 403,
                    "entries": 0,
                    "ok": False,
                    "note": "403，已跳过",
                }
            ],
        }
        review = rb.render_review(result)
        self.assertIn("本次未检索到", review)
        self.assertIn("0 命中 **不等于**「不存在高声望引用」", review)
        self.assertIn("403", review)


if __name__ == "__main__":
    unittest.main()
