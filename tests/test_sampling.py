"""Phase 1 抽样测试：框、去重、分层、配额、可复现性与硬不变量。"""

import random
import unittest

from core.schema import validate
from sampling import (
    build_frame,
    build_frame_v2a,
    positive_cue,
    select_rows,
    select_rows_v2a,
    stratify,
    stratify_v2a,
)


ALIASES = ["TestModel"]


def make_entry(
    i,
    *,
    title=None,
    year=2024,
    doi="",
    arxiv="",
    contexts=None,
    pdf="https://example.org/paper.pdf",
    oa_status=None,
):
    return {
        "contexts": contexts if contexts is not None else [],
        "citingPaper": {
            "paperId": f"S2_{i}",
            "title": title if title is not None else f"Paper {i}",
            "year": year,
            "externalIds": {
                "DOI": doi or f"10.1000/test.{i}",
                "ArXiv": arxiv,
            },
            "authors": [{"name": f"Author {i}"}],
            "openAccessPdf": {
                "url": pdf,
                "status": oa_status or ("GOLD" if pdf else None),
            },
        },
    }


class TestFrame(unittest.TestCase):
    def test_cap_and_truncation(self):
        entries = [make_entry(i) for i in range(12)]
        frame, rows, meta, decisions = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=10,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        frame["retrieved_at"] = "2026-12-09T00:00:00+08:00"
        validate(frame)
        self.assertEqual(frame["N_source_reported"], 12)
        self.assertEqual(frame["N_frame"], 10)
        self.assertTrue(frame["truncated"])
        self.assertEqual(len(rows), 10)
        self.assertTrue(any(d["trigger"] == "source_total_exceeds_cap" for d in decisions))

    def test_dedup_by_doi(self):
        entries = [make_entry(1, doi="10.1/same"), make_entry(2, doi="10.1/same")]
        frame, rows, meta, _ = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        self.assertEqual(frame["N_frame"], 1)
        self.assertEqual(frame["dedup_removed"], 1)
        self.assertEqual(len(rows), 1)

    def test_screen_row_has_17_fields_and_validates(self):
        entries = [make_entry(1, contexts=["we use TestModel"])]
        _, rows, _, _ = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        row = rows[0]
        expected = {
            "frame_id",
            "paper_group_id",
            "title",
            "year",
            "doi",
            "arxiv",
            "first_author",
            "last_author",
            "corresponding_authors",
            "has_context",
            "alias_in_context",
            "roster_matches",
            "location_type",
            "oa_status",
            "stratum",
            "status",
            "exclusion_reason",
        }
        self.assertTrue(expected.issubset(row.keys()))
        self.assertIn("stratum_reason", row)
        validate(row)


class TestStratification(unittest.TestCase):
    def setUp(self):
        entries = [
            make_entry(1, contexts=["we use TestModel"]),
            make_entry(2, contexts=["a related survey"]),
            make_entry(3, contexts=[], pdf=""),
            make_entry(4, contexts=["a related survey"], year=2020, pdf="https://x/pdf"),
        ]
        _, self.rows, _, _ = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        self.info = stratify(self.rows)

    def test_strata_are_mutually_exclusive(self):
        self.assertEqual(
            sum(self.info["stratum_counts"].values()), len(self.rows)
        )
        self.assertEqual(self.info["stratum_counts"]["prestige"], 0)

    def test_context_and_coverage_reasons(self):
        by_title = {r["title"]: r for r in self.rows}
        self.assertEqual(by_title["Paper 1"]["stratum"], "context")
        self.assertEqual(by_title["Paper 1"]["stratum_reason"], "context")
        self.assertEqual(by_title["Paper 2"]["stratum"], "random")
        self.assertEqual(by_title["Paper 2"]["stratum_reason"], "random_control")
        self.assertEqual(by_title["Paper 3"]["stratum_reason"], "coverage")
        self.assertEqual(by_title["Paper 4"]["stratum_reason"], "coverage")


class TestSelection(unittest.TestCase):
    def _rows(self, n=20):
        entries = []
        for i in range(n):
            if i < 8:
                entries.append(make_entry(i, contexts=["we use TestModel"]))
            elif i < 14:
                entries.append(make_entry(i, contexts=[], pdf=""))
            else:
                entries.append(make_entry(i, contexts=["related work"]))
        _, rows, _, _ = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        stratify(rows)
        return rows

    def test_quota_and_reproducibility(self):
        rows = self._rows()
        quotas = {"prestige": 0, "context": 4, "coverage": 2, "random": 1}
        chosen1, info1, _ = select_rows(rows, quotas=quotas, seed=7, work_key="W")
        chosen2, info2, _ = select_rows(rows, quotas=quotas, seed=7, work_key="W")
        self.assertEqual(len(chosen1), 7)
        self.assertEqual(
            [r["paper_group_id"] for r in chosen1],
            [r["paper_group_id"] for r in chosen2],
        )
        self.assertEqual(info1["selected_by_pool"]["context"], 4)
        self.assertEqual(info1["selected_by_pool"]["coverage"], 2)
        self.assertEqual(info1["selected_by_pool"]["random"], 1)
        self.assertIn("prestige", info1["empty_stratum"])

    def test_empty_context_is_reallocated(self):
        entries = [
            make_entry(i, contexts=[], pdf="") for i in range(6)
        ]
        _, rows, _, _ = build_frame(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        stratify(rows)
        chosen, info, decisions = select_rows(
            rows,
            quotas={"prestige": 0, "context": 4, "coverage": 2, "random": 1},
            seed=3,
            work_key="W",
        )
        self.assertEqual(len(chosen), 6)
        self.assertIn("context", info["empty_stratum"])
        self.assertTrue(any(d["trigger"] == "stratum_deficit" for d in decisions))


class TestPositiveCue(unittest.TestCase):
    def test_alias_window_and_cue_hits(self):
        cue = positive_cue(
            ["We use TestModel to encode the schema and improve accuracy."],
            ALIASES,
        )
        self.assertTrue(cue["alias_in_context"])
        self.assertIn("use", cue["cue_hits"])
        self.assertIn("improve", cue["cue_hits"])
        self.assertGreaterEqual(cue["cue_score"], 1)
        self.assertFalse(cue["in_list_context"])
        self.assertFalse(cue["table_like"])

    def test_list_context_excluded(self):
        cue = positive_cue(
            ["Methods such as TestModel are used in this area."], ALIASES
        )
        self.assertTrue(cue["alias_in_context"])
        self.assertTrue(cue["in_list_context"])
        self.assertIn("use", cue["cue_hits"])

    def test_table_context_flagged(self):
        cue = positive_cue(["Table 1: TestModel and its variants."], ALIASES)
        self.assertTrue(cue["table_like"])

    def test_cue_outside_120_char_window_not_counted(self):
        far = "we use " + ("x " * 150) + "TestModel"
        cue = positive_cue([far], ALIASES)
        self.assertTrue(cue["alias_in_context"])
        self.assertEqual(cue["cue_hits"], [])
        self.assertEqual(cue["cue_score"], 0)


class TestStrataV2a(unittest.TestCase):
    def _build(self, entries):
        _, rows, _, _ = build_frame_v2a(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        stratify_v2a(rows)
        return rows

    def test_four_mutually_exclusive_layers(self):
        entries = [
            make_entry(1, contexts=["We use TestModel to improve accuracy."]),
            make_entry(2, contexts=[]),
            make_entry(3, contexts=["A related survey."]),
            make_entry(4, contexts=["TestModel is a related approach."]),
            make_entry(5, contexts=["Methods such as TestModel are used."]),
            make_entry(6, contexts=["Table 1: TestModel variants."]),
            make_entry(
                7,
                contexts=["We use TestModel to improve."],
                pdf="",
                oa_status="CLOSED",
            ),
        ]
        rows = self._build(entries)
        by_title = {r["title"]: r for r in rows}
        self.assertEqual(by_title["Paper 1"]["stratum"], "cue_context")
        self.assertEqual(by_title["Paper 2"]["stratum"], "coverage")  # no_context
        self.assertEqual(by_title["Paper 3"]["stratum"], "coverage")  # no_alias
        self.assertEqual(by_title["Paper 4"]["stratum"], "random")
        self.assertEqual(by_title["Paper 5"]["stratum"], "coverage")  # list_context
        self.assertEqual(by_title["Paper 6"]["stratum"], "coverage")  # table_like
        self.assertEqual(by_title["Paper 7"]["stratum"], "coverage")  # paywall
        counts = {}
        for row in rows:
            counts[row["stratum"]] = counts.get(row["stratum"], 0) + 1
        self.assertEqual(sum(counts.values()), len(rows))
        self.assertEqual(counts.get("prestige", 0), 0)
        for row in rows:
            self.assertGreaterEqual(row["pool_size"], 1)

    def test_old_paper_goes_to_coverage(self):
        rows = self._build(
            [make_entry(1, contexts=["TestModel is a related approach."], year=2019)]
        )
        self.assertEqual(rows[0]["stratum"], "coverage")


class TestSelectionV2a(unittest.TestCase):
    def _rows(self):
        entries = [
            make_entry(i, contexts=["We use TestModel to improve accuracy."])
            for i in range(1, 7)
        ]
        entries += [
            make_entry(i, contexts=[]) for i in range(7, 11)
        ]
        entries += [
            make_entry(
                i,
                contexts=["TestModel is a related approach."],
                pdf="" if i % 2 else "https://example.org/paper.pdf",
            )
            for i in range(11, 16)
        ]
        _, rows, _, _ = build_frame_v2a(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        stratify_v2a(rows)
        return rows

    def test_quota_4_2_1_and_reproducible(self):
        rows = self._rows()
        quotas = {"prestige": 0, "cue_context": 4, "coverage": 2, "random": 1}
        chosen1, info1, _ = select_rows_v2a(
            rows, quotas=quotas, seed=7, work_key="W"
        )
        chosen2, info2, _ = select_rows_v2a(
            rows, quotas=quotas, seed=7, work_key="W"
        )
        self.assertEqual(len(chosen1), 7)
        self.assertEqual(
            [r["paper_group_id"] for r in chosen1],
            [r["paper_group_id"] for r in chosen2],
        )
        self.assertEqual(info1["selected_by_pool"]["cue_context"], 4)
        self.assertEqual(info1["selected_by_pool"]["coverage"], 2)
        self.assertEqual(info1["selected_by_pool"]["random"], 1)
        self.assertIn("prestige", info1["empty_stratum"])

    def test_random_layer_is_uniform_rng_sample(self):
        rows = self._rows()
        quotas = {"prestige": 0, "cue_context": 4, "coverage": 2, "random": 1}
        _, info, decisions = select_rows_v2a(
            rows, quotas=quotas, seed=11, work_key="W"
        )
        pool_ids = [r["paper_group_id"] for r in rows if r["stratum"] == "random"]
        expected = random.Random("11|W|random").sample(pool_ids, len(pool_ids))
        self.assertEqual(info["random_pool"], pool_ids)
        self.assertEqual(info["random_draw"], expected)
        self.assertEqual(info["random_selected"], expected[:1])
        self.assertEqual(info["random_pool_size"], len(pool_ids))
        self.assertTrue(
            any(d["trigger"] == "random_layer_uniform" for d in decisions)
        )
        # 不允许可读性排序：random_draw 不是按 OA/arXiv 排好的顺序。
        oa_first = sorted(
            pool_ids,
            key=lambda pid: 0
            if next(
                r for r in rows if r["paper_group_id"] == pid
            ).get("oa_status")
            == "oa"
            else 1,
        )
        # 相同 seed 下若按 OA 排序，结果会不同；这里只要求不是该顺序。
        self.assertNotEqual(info["random_draw"], oa_first)

    def test_empty_cue_context_reallocated(self):
        entries = [make_entry(i, contexts=[]) for i in range(6)]
        _, rows, _, _ = build_frame_v2a(
            {"work_key": "W", "work_id": "W_TEST"},
            entries,
            frame_id="F1",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=ALIASES,
        )
        stratify_v2a(rows)
        chosen, info, decisions = select_rows_v2a(
            rows,
            quotas={"prestige": 0, "cue_context": 4, "coverage": 2, "random": 1},
            seed=3,
            work_key="W",
        )
        self.assertEqual(len(chosen), 6)
        self.assertIn("cue_context", info["empty_stratum"])
        self.assertTrue(any(d["trigger"] == "stratum_deficit" for d in decisions))


if __name__ == "__main__":
    unittest.main()
