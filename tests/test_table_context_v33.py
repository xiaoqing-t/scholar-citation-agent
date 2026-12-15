"""Phase 3.3：`table_like` 改为 context 级。

关键口径：只有“贡献 cue 的那个 context”是表格/数字串时才 −2.0；
同一论文另一条干净 context 命中同一别名时不扣。
"""

from __future__ import annotations

import unittest

import sampling_v32
import sampling_v33


CLEAN = "Furthermore, we use TestModel as the downstream encoder in all experiments."
TABLE = "Table 3: Results. We use TestModel with 75.1 72.0 61.9 88.2 90.1 91.3 92.4."


def make_row(pgid: str, *, frame_id: str = "F1", table_like: bool = False,
             in_list_context: bool = False):
    return {
        "paper_group_id": pgid,
        "frame_id": frame_id,
        "title": pgid,
        "year": 2024,
        "status": "in_frame",
        "alias_in_context": True,
        "cue_ok": True,
        "cue_score": 2,
        "table_like": table_like,
        "in_list_context": in_list_context,
        "oa_status": "oa",
        "roster_matches": [],
        "stratum": "coverage",
        "stratum_reason": "table_like" if table_like else "positive_cue",
    }


class TestContextLevelTableLike(unittest.TestCase):
    def test_clean_context_hit_is_not_penalized(self):
        scored = sampling_v33.score_cue_context_v33(
            [TABLE, CLEAN], ["TestModel"]
        )
        self.assertTrue(scored["cue_rank_meta"]["clean_context_has_cue"])
        self.assertFalse(scored["cue_rank_meta"]["cue_in_table_like_context"])
        self.assertEqual(scored["cue_rank_components"]["list_table_penalty"], 0.0)
        self.assertIn(0, scored["cue_rank_meta"]["table_like_contexts"])

    def test_only_table_context_with_cue_is_penalized(self):
        scored = sampling_v33.score_cue_context_v33([TABLE], ["TestModel"])
        self.assertFalse(scored["cue_rank_meta"]["clean_context_has_cue"])
        self.assertTrue(scored["cue_rank_meta"]["cue_in_table_like_context"])
        self.assertEqual(scored["cue_rank_components"]["list_table_penalty"], -2.0)

    def test_clean_alias_without_cue_does_not_cancel_table_penalty(self):
        clean_alias_only = "TestModel is discussed in related work."
        scored = sampling_v33.score_cue_context_v33(
            [TABLE, clean_alias_only], ["TestModel"]
        )
        self.assertFalse(scored["cue_rank_meta"]["clean_context_has_cue"])
        self.assertTrue(scored["cue_rank_meta"]["cue_in_table_like_context"])
        self.assertEqual(scored["cue_rank_components"]["list_table_penalty"], -2.0)

    def test_in_list_context_still_penalizes(self):
        scored = sampling_v33.score_cue_context_v33(
            [CLEAN], ["TestModel"], in_list_context=True
        )
        self.assertEqual(scored["cue_rank_components"]["list_table_penalty"], -2.0)

    def test_v33_equals_v32_when_all_contexts_clean(self):
        v32 = sampling_v32.score_cue_context_v32([CLEAN], ["TestModel"])
        v33 = sampling_v33.score_cue_context_v33([CLEAN], ["TestModel"])
        self.assertAlmostEqual(v32["cue_rank_score"], v33["cue_rank_score"], places=4)


class TestContextLevelRanking(unittest.TestCase):
    def test_clean_context_row_outranks_pure_table_row(self):
        rows = [
            make_row("PG_CLEAN", table_like=True),
            make_row("PG_TABLE", table_like=True),
        ]
        contexts = {
            "PG_CLEAN": [TABLE, CLEAN],
            "PG_TABLE": [TABLE],
        }
        ranked = sampling_v33.rank_cue_context_v33(
            rows, contexts_by_pgid=contexts, aliases=["TestModel"]
        )
        self.assertEqual(ranked[0]["paper_group_id"], "PG_CLEAN")
        self.assertFalse(ranked[0]["table_like_penalized"])
        self.assertTrue(ranked[1]["table_like_penalized"])
        self.assertGreater(
            ranked[0]["cue_rank_score"], ranked[1]["cue_rank_score"]
        )

    def test_clean_context_row_can_enter_top9(self):
        rows = []
        contexts = {}
        # 9 个纯表格 cue 候选 + 1 个“表格行但干净 context”候选。
        for i in range(9):
            pgid = f"PG_T{i:02d}"
            rows.append(make_row(pgid, table_like=True))
            contexts[pgid] = [TABLE]
        rows.append(make_row("PG_RESCUE", table_like=True))
        contexts["PG_RESCUE"] = [TABLE, CLEAN]
        finding, info = sampling_v33.select_finding_v33(
            rows, contexts_by_pgid=contexts, aliases=["TestModel"]
        )
        ids = [r["paper_group_id"] for r in finding]
        self.assertIn("PG_RESCUE", ids)
        self.assertEqual(len(finding), 9)
        self.assertEqual(info["table_like_mode"], "context_level")


if __name__ == "__main__":
    unittest.main()
