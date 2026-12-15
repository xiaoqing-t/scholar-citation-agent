"""Phase 3.1 prior-free cue_context 排序与选样测试。"""

from __future__ import annotations

import unittest

import sampling


def make_row(
    pgid: str,
    *,
    frame_id: str = "F1",
    stratum: str = "cue_context",
    title: str = "",
    in_list_context: bool = False,
    table_like: bool = False,
    status: str = "in_frame",
):
    return {
        "paper_group_id": pgid,
        "frame_id": frame_id,
        "stratum": stratum,
        "stratum_reason": "test",
        "title": title or pgid,
        "year": 2024,
        "status": status,
        "in_list_context": in_list_context,
        "table_like": table_like,
    }


class TestCueRankV31(unittest.TestCase):
    def test_first_person_beats_passive_and_no_cue(self):
        high = sampling.score_cue_context_v31(
            ["We use TestModel as the backbone."], ["TestModel"]
        )
        mid = sampling.score_cue_context_v31(
            ["TestModel is evaluated on three benchmarks."], ["TestModel"]
        )
        low = sampling.score_cue_context_v31(
            ["TestModel is a strong model."], ["TestModel"]
        )
        self.assertGreater(high["cue_rank_score"], mid["cue_rank_score"])
        self.assertGreater(mid["cue_rank_score"], low["cue_rank_score"])
        self.assertEqual(
            high["cue_rank_components"]["first_person_near_alias"], 5.0
        )
        self.assertEqual(mid["cue_rank_components"]["passive_near_alias"], 3.0)
        self.assertEqual(low["cue_rank_components"]["first_person_near_alias"], 0.0)
        self.assertEqual(low["cue_rank_components"]["passive_near_alias"], 0.0)

    def test_section_bonus(self):
        plain = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"]
        )
        method = sampling.score_cue_context_v31(
            ["3 Experiments We use TestModel."], ["TestModel"]
        )
        intro = sampling.score_cue_context_v31(
            ["2 Introduction We use TestModel."], ["TestModel"]
        )
        self.assertGreater(method["cue_rank_score"], plain["cue_rank_score"])
        self.assertLess(intro["cue_rank_score"], plain["cue_rank_score"])
        self.assertEqual(method["cue_rank_meta"]["section_signal"], "preferred")
        self.assertEqual(intro["cue_rank_meta"]["section_signal"], "discouraged")

    def test_list_and_table_downweight(self):
        base = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"]
        )
        listed = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"], in_list_context=True
        )
        tabled = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"], table_like=True
        )
        self.assertEqual(listed["cue_rank_components"]["list_table_penalty"], -2.0)
        self.assertEqual(tabled["cue_rank_components"]["list_table_penalty"], -2.0)
        self.assertAlmostEqual(
            base["cue_rank_score"] - listed["cue_rank_score"], 2.0, places=4
        )

    def test_is_influential_is_weak_tiebreaker(self):
        plain = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"]
        )
        influential = sampling.score_cue_context_v31(
            ["We use TestModel."], ["TestModel"], is_influential=True
        )
        self.assertAlmostEqual(
            influential["cue_rank_score"] - plain["cue_rank_score"], 0.25, places=4
        )
        self.assertLess(
            influential["cue_rank_components"]["s2_is_influential"],
            influential["cue_rank_components"]["first_person_near_alias"],
        )

    def test_compare_is_diagnostic_not_weighted(self):
        scored = sampling.score_cue_context_v31(
            ["We compare the performance on the TestModel dataset."], ["TestModel"]
        )
        self.assertEqual(scored["cue_rank_components"]["first_person_near_alias"], 0.0)
        self.assertIsNotNone(scored["cue_rank_meta"]["best_compare_distance"])
        self.assertTrue(
            any("diagnostic:first_person_compare_near_alias" in r
                for r in scored["cue_rank_reasons"])
        )

    def test_score_is_reproducible(self):
        args = (["We use TestModel and evaluate it."], ["TestModel"])
        first = sampling.score_cue_context_v31(*args)
        second = sampling.score_cue_context_v31(*args)
        self.assertEqual(first, second)


class TestSelectRowsV31(unittest.TestCase):
    def setUp(self):
        self.rows = [
            make_row("PG_STRONG", title="Strong first-person use"),
            make_row("PG_MID", title="Passive only"),
            make_row("PG_LOW", title="No cue"),
            make_row("PG_LIST", title="List context", in_list_context=True),
            make_row("PG_TABLE", title="Table context", table_like=True),
            make_row("PG_EXTRA", title="Extra cue candidate"),
            make_row("PG_COV1", stratum="coverage", title="Coverage 1"),
            make_row("PG_COV2", stratum="coverage", title="Coverage 2"),
            make_row("PG_COV3", stratum="coverage", title="Coverage 3"),
            make_row("PG_RND1", stratum="random", title="Random 1"),
            make_row("PG_RND2", stratum="random", title="Random 2"),
        ]
        self.contexts = {
            "PG_STRONG": ["We use TestModel as the main backbone."],
            "PG_MID": ["TestModel is evaluated on three benchmarks."],
            "PG_LOW": ["TestModel is a strong model."],
            "PG_LIST": ["We use TestModel in the list of baselines."],
            "PG_TABLE": ["We use TestModel in the table."],
            "PG_EXTRA": ["In this paper, we adopt TestModel as our base model."],
            "PG_COV1": [],
            "PG_COV2": [],
            "PG_COV3": [],
            "PG_RND1": [],
            "PG_RND2": [],
        }

    def test_rank_is_sorted_and_deterministic(self):
        ranked = sampling.rank_cue_context_v31(
            self.rows,
            contexts_by_pgid=self.contexts,
            aliases=["TestModel"],
        )
        scores = [r["cue_rank_score"] for r in ranked]
        self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(ranked[0]["paper_group_id"], "PG_STRONG")
        # 同分时按最近距离，再按 pgid；重复调用完全一致。
        again = sampling.rank_cue_context_v31(
            self.rows,
            contexts_by_pgid=self.contexts,
            aliases=["TestModel"],
        )
        self.assertEqual(
            [r["paper_group_id"] for r in ranked],
            [r["paper_group_id"] for r in again],
        )

    def test_top4_plus_coverage2_random1(self):
        chosen, info, _ = sampling.select_rows_v31(
            self.rows,
            quotas={"prestige": 0, "cue_context": 4, "coverage": 2, "random": 1},
            seed=20261209,
            work_key="W_TEST",
            contexts_by_pgid=self.contexts,
            aliases=["TestModel"],
        )
        self.assertEqual(len(chosen), 7)
        self.assertEqual(info["selected_by_pool"]["cue_context"], 4)
        self.assertEqual(info["selected_by_pool"]["coverage"], 2)
        self.assertEqual(info["selected_by_pool"]["random"], 1)
        cue_selected = [
            r["paper_group_id"]
            for r in chosen
            if r["selection_stratum"] == "cue_context"
        ]
        expected_top4 = [r["paper_group_id"] for r in info["cue_candidates"][:4]]
        self.assertEqual(cue_selected, expected_top4)

    def test_selection_reproducible_and_inputs_unmodified(self):
        kwargs = dict(
            quotas={"prestige": 0, "cue_context": 4, "coverage": 2, "random": 1},
            seed=20261209,
            work_key="W_TEST",
            contexts_by_pgid=self.contexts,
            aliases=["TestModel"],
        )
        first, info1, _ = sampling.select_rows_v31(self.rows, **kwargs)
        second, info2, _ = sampling.select_rows_v31(self.rows, **kwargs)
        self.assertEqual(
            [r["paper_group_id"] for r in first],
            [r["paper_group_id"] for r in second],
        )
        self.assertEqual(
            info1["selected_paper_group_ids"], info2["selected_paper_group_ids"]
        )
        # 选样只返回副本；传入 rows 的 status 不应被改成 selected。
        self.assertTrue(all(row["status"] == "in_frame" for row in self.rows))

    def test_priority_ablation_caps_two_per_frame(self):
        known = {
            "F1": ["PG_STRONG", "PG_MID", "PG_LOW", "PG_EXTRA"],
        }
        result = sampling.priority_ablation_v31(
            self.rows,
            known_pgids_by_frame=known,
            contexts_by_pgid=self.contexts,
            aliases=["TestModel"],
            cap_per_frame=2,
        )
        chosen = result["chosen_by_frame"]["F1"]
        self.assertEqual(len(chosen), 2)
        self.assertTrue(result["not_mixed_into_main_metric"])
        # 分数最高的两条已知候选应被强制加入。
        self.assertEqual(
            {item["paper_group_id"] for item in chosen},
            {"PG_STRONG", "PG_EXTRA"},
        )


if __name__ == "__main__":
    unittest.main()
