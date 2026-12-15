"""Phase B.1：同名消歧（citer-affiliation）与中文院士桥接单元测试。"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import roster_bootstrap as rb


def _candidate(name: str, papers=None, aliases=None, orcid: str = "") -> dict:
    return {
        "name": name,
        "name_norm": rb.normalize_name(name),
        "aliases": aliases or [name],
        "orcid": orcid,
        "matched_citing_papers": papers
        or [
            {
                "paper_group_id": "PG1",
                "title": "Paper One",
                "year": 2024,
                "doi": "10.1000/x",
                "arxiv": "",
                "source": "screen_rows",
                "role": "last_author",
            }
        ],
    }


def _official(
    name: str,
    affiliation: str,
    year: int = 2024,
    list_id: str = "acl_fellows",
    honor_type: str = "ACL Fellow",
    tier: str = "T2",
) -> dict:
    return {
        "name": name,
        "affiliation": affiliation,
        "year": year,
        "list_id": list_id,
        "honor_type": honor_type,
        "tier": tier,
        "source_url": "https://example.org/list",
    }


def _record(
    author_id: str, name: str, institutions, alternatives=None, orcid: str = ""
) -> dict:
    return {
        "id": author_id,
        "display_name": name,
        "orcid": orcid,
        "institutions": list(institutions),
        "topics": [],
        "works_count": 1,
        "cited_by_count": 1,
        "alternatives": list(alternatives or []),
    }


def _work(
    author_name: str,
    institutions,
    *,
    author_id: str = "A1",
    orcid: str = "",
    raw=None,
) -> dict:
    return {
        "id": "https://openalex.org/W1",
        "authorships": [
            {
                "author": {
                    "id": "https://openalex.org/" + author_id,
                    "display_name": author_name,
                    "orcid": orcid,
                },
                "institutions": [
                    {"display_name": item} for item in institutions
                ],
                "raw_affiliation_strings": list(raw or []),
            }
        ],
    }


class TestCiterAffiliationMatch(unittest.TestCase):
    def test_two_token_overlap_matches(self) -> None:
        result = rb.citer_affiliation_match(
            ["University of California, Berkeley"],
            ["University of California, Berkeley"],
            [],
        )
        self.assertTrue(result["matched"])
        self.assertIn("berkeley", result["basis"])

    def test_single_generic_token_does_not_match(self) -> None:
        # 只有 tsinghua 一个有效 token，按 >=2 规则不算对齐。
        result = rb.citer_affiliation_match(
            ["Tsinghua University"], ["Tsinghua University"], []
        )
        self.assertFalse(result["matched"])

    def test_orcid_exact_matches(self) -> None:
        result = rb.citer_affiliation_match(
            ["Tsinghua University"],
            [],
            [],
            author_orcid="https://orcid.org/0000-0001-8602-7754",
            official_orcids=["0000-0001-8602-7754"],
        )
        self.assertTrue(result["matched"])
        self.assertIn("ORCID", result["basis"])


class TestDisambiguateByCiter(unittest.TestCase):
    def _run(self, candidate, records, official, work):
        with mock.patch.object(
            rb.openalex_works,
            "work_for_citing",
            return_value=(work, {}, []),
        ):
            return rb.disambiguate_by_citers(
                candidate, records, official, store=None
            )

    def test_min_zhang_institution_match_upgrades(self) -> None:
        records = [
            _record("A_HIT", "Min Zhang", ["Harbin Institute of Technology"]),
            _record("A_SOO", "Min Zhang", ["Soochow University"]),
        ]
        official = [
            _official(
                "Min Zhang",
                "Harbin Institute of Technology (Shenzhen)",
                2024,
            )
        ]
        work = _work(
            "Min Zhang",
            ["Harbin Institute of Technology (Shenzhen)"],
            author_id="A_HIT",
        )
        result = self._run(_candidate("Min Zhang"), records, official, work)
        self.assertTrue(result["resolved"])
        self.assertEqual(result["selected"]["id"], "A_HIT")
        self.assertEqual(result["citer_author_id"], "A_HIT")

    def test_min_zhang_institution_mismatch_stays_rejected(self) -> None:
        records = [
            _record("A_HIT", "Min Zhang", ["Harbin Institute of Technology"]),
            _record("A_SOO", "Min Zhang", ["Soochow University"]),
        ]
        official = [
            _official(
                "Min Zhang",
                "Harbin Institute of Technology (Shenzhen)",
                2024,
            )
        ]
        work = _work("Min Zhang", ["Soochow University"], author_id="A_SOO")
        result = self._run(_candidate("Min Zhang"), records, official, work)
        self.assertFalse(result["resolved"])
        self.assertIn("不一致", result["reason"])
        self.assertEqual(
            result["evidence"][0]["citer_institutions"], ["Soochow University"]
        )

    def test_michael_jordan_berkeley_upgrades(self) -> None:
        records = [
            _record(
                "A_MJ",
                "Michael I. Jordan",
                ["University of California, Berkeley"],
            )
        ]
        official = [
            _official(
                "Michael I. Jordan",
                "University of California, Berkeley",
                2002,
                list_id="aaai_fellows",
                honor_type="AAAI Fellow",
            )
        ]
        work = _work(
            "Michael I. Jordan",
            ["University of California, Berkeley"],
            author_id="A_MJ",
            raw=["University of California , Berkeley"],
        )
        result = self._run(
            _candidate("Michael I. Jordan"), records, official, work
        )
        self.assertTrue(result["resolved"])
        self.assertEqual(result["selected"]["id"], "A_MJ")
        self.assertIn("berkeley", result["match_basis"])

    def test_jie_tang_no_institution_stays_rejected(self) -> None:
        records = [
            _record("A_JT", "Jie Tang", ["South China University of Technology"])
        ]
        official = [
            _official(
                "Jie Tang", "Tsinghua University", 2023, list_id="aaai_fellows"
            )
        ]
        work = _work("Jie Tang", [], author_id="A_JT")
        result = self._run(_candidate("Jie Tang"), records, official, work)
        self.assertFalse(result["resolved"])
        self.assertIn("未取到", result["reason"])

    def test_name_only_never_promotes(self) -> None:
        records = [_record("A_SOO", "Min Zhang", ["Soochow University"])]
        official = [
            _official("Min Zhang", "Harbin Institute of Technology (Shenzhen)")
        ]
        work = _work("Min Zhang", [], author_id="A_SOO")
        result = self._run(_candidate("Min Zhang"), records, official, work)
        self.assertFalse(result["resolved"])

    def test_orcid_exact_promotes_without_institution(self) -> None:
        records = [
            _record("A_JT", "Jie Tang", [], orcid="0000-0001-8602-7754")
        ]
        official = [
            _official("Jie Tang", "Tsinghua University", 2023, list_id="aaai_fellows")
        ]
        work = _work(
            "Jie Tang",
            [],
            author_id="A_JT",
            orcid="https://orcid.org/0000-0001-8602-7754",
        )
        result = self._run(
            _candidate("Jie Tang", orcid="0000-0001-8602-7754"),
            records,
            official,
            work,
        )
        self.assertTrue(result["resolved"])
        self.assertIn("ORCID", result["match_basis"])

    def test_multiple_aligned_author_ids_is_ambiguous(self) -> None:
        records = [
            _record("A1", "Min Zhang", ["Harbin Institute of Technology (Shenzhen)"]),
            _record("A2", "Min Zhang", ["Harbin Institute of Technology (Shenzhen)"]),
        ]
        official = [
            _official("Min Zhang", "Harbin Institute of Technology (Shenzhen)")
        ]
        papers = [
            {"paper_group_id": "PG1", "title": "P1", "year": 2024, "doi": "1"},
            {"paper_group_id": "PG2", "title": "P2", "year": 2024, "doi": "2"},
        ]
        candidate = _candidate("Min Zhang", papers=papers)
        works = [
            (
                _work(
                    "Min Zhang",
                    ["Harbin Institute of Technology (Shenzhen)"],
                    author_id="A1",
                ),
                {},
                [],
            ),
            (
                _work(
                    "Min Zhang",
                    ["Harbin Institute of Technology (Shenzhen)"],
                    author_id="A2",
                ),
                {},
                [],
            ),
        ]
        with mock.patch.object(
            rb.openalex_works, "work_for_citing", side_effect=works
        ):
            result = rb.disambiguate_by_citers(
                candidate, records, official, store=None
            )
        self.assertFalse(result["resolved"])
        self.assertIn("无法唯一确定", result["reason"])


class TestChineseBridge(unittest.TestCase):
    def _entry(self, **overrides) -> dict:
        entry = {
            "name": "周志华",
            "affiliation": "南京大学",
            "year": 2025,
            "list_id": "cas_academicians",
            "list_name": "CAS",
            "honor_type": "中国科学院院士",
            "tier": "T1",
            "source_url": "http://example.org/zzh",
        }
        entry.update(overrides)
        return entry

    def test_seed_institution_and_year_verifies_t1(self) -> None:
        entry = self._entry()
        cn_index = rb.build_chinese_name_index([entry])
        record = _record(
            "A_ZZH",
            "周志华",
            ["Nanjing University"],
            alternatives=["Zhihua Zhou", "周志华"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = rb.chinese_bridge_candidate(
                _candidate("Zhi-Hua Zhou"),
                [record],
                cn_index,
                store=None,
                cache_dir=Path(tmp),
                offline=True,
            )
        self.assertEqual(result["status"], "verified")
        self.assertEqual(result["synthetic_hit"]["tier"], "T1")
        self.assertEqual(result["synthetic_hit"]["year"], 2025)
        self.assertEqual(result["selected"]["id"], "A_ZZH")

    def test_institution_mismatch_does_not_upgrade(self) -> None:
        entry = self._entry(
            name="陈坚",
            affiliation="中国工程院",
            year=None,
            list_id="cae_academicians",
            honor_type="中国工程院院士",
            source_url="https://example.org/cj",
        )
        cn_index = rb.build_chinese_name_index([entry])
        record = _record(
            "A_JC",
            "Jian Chen",
            ["Fudan University"],
            alternatives=["陈坚"],
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = rb.chinese_bridge_candidate(
                _candidate("Jian Chen"),
                [record],
                cn_index,
                store=None,
                cache_dir=Path(tmp),
                offline=True,
            )
        self.assertNotEqual(result["status"], "verified")
        self.assertFalse(result.get("synthetic_hit"))

    def test_no_chinese_alias_is_not_hit(self) -> None:
        entry = self._entry()
        cn_index = rb.build_chinese_name_index([entry])
        record = _record("A1", "Someone Else", ["Nanjing University"])
        with tempfile.TemporaryDirectory() as tmp:
            result = rb.chinese_bridge_candidate(
                _candidate("Someone Else"),
                [record],
                cn_index,
                store=None,
                cache_dir=Path(tmp),
                offline=True,
            )
        self.assertEqual(result["status"], "not_hit")

    def test_extract_election_year(self) -> None:
        self.assertEqual(
            rb._extract_election_year("陈坚，2017年当选中国工程院院士。"),
            2017,
        )
        self.assertIsNone(rb._extract_election_year("没有任何年份。"))

    def test_index_only_contains_cas_cae(self) -> None:
        entries = [
            self._entry(),
            self._entry(name="Jane Doe", list_id="acl_fellows"),
        ]
        index = rb.build_chinese_name_index(entries)
        self.assertEqual(list(index), [rb.normalize_name("周志华")])

    def test_pypinyin_flag_is_bool(self) -> None:
        self.assertIsInstance(rb.pypinyin_available(), bool)


class TestMatchBasis(unittest.TestCase):
    def test_official_hit_writes_match_basis(self) -> None:
        hit = _official("Hanna Hajishirzi", "University of Washington", 2025)
        tier = rb.assign_tier(official_hits=[hit], homepage={}, candidate_ok=True)
        self.assertEqual(tier["tier"], "T2")
        self.assertTrue(tier["match_basis"])
        self.assertIn("acl_fellows", tier["match_basis"])


if __name__ == "__main__":
    unittest.main()
