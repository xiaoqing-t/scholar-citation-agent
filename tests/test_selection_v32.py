"""Phase 3.2 选样测试：table_like 降权、compare 入动词表、12/篇、集合不重叠。"""

from __future__ import annotations

import unittest

import sampling
import sampling_v32


def make_row(
    pgid: str,
    *,
    frame_id: str = "F1",
    stratum: str = "coverage",
    stratum_reason: str = "coverage",
    title: str = "",
    cue_ok: bool = True,
    alias_in_context: bool = True,
    cue_score: int = 1,
    table_like: bool = False,
    in_list_context: bool = False,
    oa_status: str = "oa",
    year: int = 2024,
    status: str = "in_frame",
    roster_matches=None,
):
    return {
        "paper_group_id": pgid,
        "frame_id": frame_id,
        "stratum": stratum,
        "stratum_reason": stratum_reason,
        "title": title or pgid,
        "year": year,
        "status": status,
        "alias_in_context": alias_in_context,
        "cue_ok": cue_ok,
        "cue_score": cue_score,
        "table_like": table_like,
        "in_list_context": in_list_context,
        "oa_status": oa_status,
        "roster_matches": list(roster_matches or []),
    }


class TestV32Stratum(unittest.TestCase):
    def test_table_like_is_no_longer_a_veto(self):
        row = make_row("PG_TABLE", table_like=True, stratum="coverage",
                       stratum_reason="table_like")
        stratum, reason = sampling_v32.stratum_v32(row)
        self.assertEqual(stratum, "cue_context")
        self.assertIn("table_like_downweighted", reason)

    def test_list_context_still_blocks_cue_context(self):
        row = make_row("PG_LIST", in_list_context=True)
        stratum, _ = sampling_v32.stratum_v32(row)
        self.assertEqual(stratum, "coverage")

    def test_table_like_still_gets_minus_two(self):
        plain = sampling_v32.score_cue_context_v32(
            ["We use TestModel."], ["TestModel"]
        )
        tabled = sampling_v32.score_cue_context_v32(
            ["We use TestModel."], ["TestModel"], table_like=True
        )
        self.assertEqual(tabled["cue_rank_components"]["list_table_penalty"], -2.0)
        self.assertAlmostEqual(
            plain["cue_rank_score"] - tabled["cue_rank_score"], 2.0, places=4
        )


class TestV32CompareVerb(unittest.TestCase):
    def test_compare_is_weighted_in_v32(self):
        quote = ["We compare the performance on the TestModel dataset."]
        v31 = sampling.score_cue_context_v31(quote, ["TestModel"])
        v32 = sampling_v32.score_cue_context_v32(quote, ["TestModel"])
        self.assertEqual(v31["cue_rank_components"]["first_person_near_alias"], 0.0)
        self.assertEqual(v32["cue_rank_components"]["first_person_near_alias"], 5.0)
        self.assertGreater(v32["cue_rank_score"], v31["cue_rank_score"])

    def test_comparison_noun_is_weighted(self):
        scored = sampling_v32.score_cue_context_v32(
            ["We do a comparison with TestModel."], ["TestModel"]
        )
        self.assertEqual(scored["cue_rank_components"]["first_person_near_alias"], 5.0)

    def test_v31_compare_diagnostic_still_default(self):
        scored = sampling.score_cue_context_v31(
            ["We compare TestModel."], ["TestModel"]
        )
        self.assertEqual(scored["cue_rank_components"]["first_person_near_alias"], 0.0)
        self.assertTrue(
            any("diagnostic:first_person_compare_near_alias" in r
                for r in scored["cue_rank_reasons"])
        )


class TestV32BudgetAndDisjoint(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.contexts = {}
        for i in range(14):
            pgid = f"PG_CUE{i:02d}"
            self.rows.append(make_row(pgid, stratum="cue_context",
                                      stratum_reason="positive_cue"))
            self.contexts[pgid] = [f"We use TestModel in experiment {i}."]
        for i in range(6):
            pgid = f"PG_COV{i:02d}"
            self.rows.append(make_row(pgid, stratum="coverage", cue_ok=False,
                                      alias_in_context=False, cue_score=0,
                                      stratum_reason="no_context"))
            self.contexts[pgid] = []
        for i in range(4):
            pgid = f"PG_RND{i:02d}"
            self.rows.append(make_row(pgid, stratum="random", cue_ok=False,
                                      alias_in_context=False, cue_score=0,
                                      stratum_reason="random_control"))
            self.contexts[pgid] = []

    def test_twelve_per_work_and_disjoint(self):
        finding, finfo = sampling_v32.select_finding_v32(
            self.rows,
            contexts_by_pgid=self.contexts,
            work_key="W1",
            aliases=["TestModel"],
        )
        estimation, einfo = sampling_v32.select_estimation_v32(
            self.rows,
            contexts_by_pgid=self.contexts,
            exclude_pgids=finfo["selected_paper_group_ids"],
            work_key="W1",
            aliases=["TestModel"],
        )
        self.assertEqual(len(finding), 9)
        self.assertEqual(len(estimation), 3)
        self.assertEqual(len(finding) + len(estimation), 12)
        self.assertEqual(einfo["n_h"], {"coverage": 2, "random": 1})
        self.assertFalse(
            set(finfo["selected_paper_group_ids"])
            & set(einfo["selected_paper_group_ids"])
        )

    def test_shortfall_fills_from_coverage_then_random(self):
        rows = [r for r in self.rows if r["stratum"] == "cue_context"][:5]
        rows += [r for r in self.rows if r["stratum"] in ("coverage", "random")]
        finding, info = sampling_v32.select_finding_v32(
            rows,
            contexts_by_pgid=self.contexts,
            work_key="W1",
            aliases=["TestModel"],
        )
        self.assertEqual(len(finding), 9)
        self.assertGreater(info["n_h"]["coverage_fill"] + info["n_h"]["random_fill"], 0)

    def test_reproducible(self):
        kwargs = dict(
            contexts_by_pgid=self.contexts,
            work_key="W1",
            aliases=["TestModel"],
        )
        first, info1 = sampling_v32.select_finding_v32(self.rows, **kwargs)
        second, info2 = sampling_v32.select_finding_v32(self.rows, **kwargs)
        self.assertEqual(
            [r["paper_group_id"] for r in first],
            [r["paper_group_id"] for r in second],
        )
        self.assertEqual(info1["selected_paper_group_ids"], info2["selected_paper_group_ids"])


if __name__ == "__main__":
    unittest.main()
