"""Phase 3.2 报告计数测试：finding/estimation 分开、G3 分母 10。"""

from __future__ import annotations

import unittest

import run_phase3_2


def _evidence(eid: str, work_key: str, *, polarity: str = "positive",
              impact: str = "method_adoption", vs_rule: str = "agree"):
    return {
        "evidence_id": eid,
        "work_key": work_key,
        "polarity": polarity,
        "primary_impact_type": impact,
        "llm_vs_rule": vs_rule,
        "quotes": [
            {"is_primary": True, "location_type": "body", "text": "We use X."}
        ],
    }


class TestFindingSummary(unittest.TestCase):
    def test_finding_counts_are_separate(self):
        selections = [
            {"selection_set": "finding", "work_key": "W1", "selection_stratum": "cue_context"},
            {"selection_set": "finding", "work_key": "W1", "selection_stratum": "cue_context"},
            {"selection_set": "finding", "work_key": "W1", "selection_stratum": "coverage_fill"},
        ]
        deep_reads = [
            {"source_set": "finding", "evidence_row": _evidence("F001", "W1")},
            {"source_set": "finding", "evidence_row": _evidence(
                "F002", "W1", polarity="neutral", impact="baseline_comparison",
                vs_rule="disagree")},
        ]
        summary = run_phase3_2.summarize_finding(deep_reads, selections)
        bucket = summary["by_work"]["W1"]
        self.assertEqual(bucket["selected"], 3)
        self.assertEqual(bucket["cue_context"], 2)
        self.assertEqual(bucket["coverage_fill"], 1)
        self.assertEqual(bucket["positive"], 1)
        self.assertEqual(bucket["evidence_ids"], ["F001", "F002"])
        self.assertEqual(summary["totals"]["located"], 2)
        self.assertEqual(summary["totals"]["llm_vs_rule"]["disagree"], 1)


class TestEstimationSummary(unittest.TestCase):
    def test_layer_rates_use_n_h_denominator(self):
        selections = [
            {"selection_set": "estimation", "paper_group_id": "P1", "selection_stratum": "coverage"},
            {"selection_set": "estimation", "paper_group_id": "P2", "selection_stratum": "coverage"},
            {"selection_set": "estimation", "paper_group_id": "P3", "selection_stratum": "random"},
        ]
        deep_reads = [
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P1"},
             "evidence_row": _evidence("C001", "W1")},
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P2"},
             "evidence_row": _evidence("C002", "W1", polarity="unclear",
                                       impact="unclear", vs_rule="fallback")},
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P3"},
             "evidence_row": None},
        ]
        info = {"W1": {"N_h": {"coverage": 10, "random": 5},
                       "n_h": {"coverage": 2, "random": 1}}}
        summary = run_phase3_2.summarize_estimation(deep_reads, selections, info)
        cov = summary["by_layer"]["coverage"]
        rnd = summary["by_layer"]["random"]
        self.assertEqual((cov["N_h"], cov["n_h"]), (10, 2))
        self.assertEqual((rnd["N_h"], rnd["n_h"]), (5, 1))
        self.assertEqual(cov["located"], 2)
        self.assertEqual(cov["positive"], 1)
        self.assertEqual(cov["unknown"], 1)
        self.assertAlmostEqual(cov["positive_rate"], 0.5)
        self.assertEqual(rnd["unknown"], 1)
        self.assertAlmostEqual(rnd["unknown_rate"], 1.0)


class TestG3Section(unittest.TestCase):
    def test_denominator_is_ten_and_metrics_are_separate(self):
        g3_rows = [
            {"work": "W", "title": f"T{i}", "paper_group_id": f"PG{i:02d}",
             "frame_id": f"F{i % 3}"}
            for i in range(10)
        ]
        selected = {f"PG{i:02d}" for i in range(4)}
        frozen = {"PG00"}
        ps001 = {"PG01"}
        with_priority = selected | {"PG04", "PG05"}
        frame = {f"PG{i:02d}" for i in range(10)}
        row_by_pgid = {
            f"PG{i:02d}": {"stratum": "cue_context", "stratum_v32": "cue_context",
                          "stratum_reason_v32": "positive_cue"}
            for i in range(10)
        }
        section = run_phase3_2._g3_section(
            g3={"rows": g3_rows},
            selected_pgids=selected,
            frozen_pgids=frozen,
            ps_pgids=ps001,
            with_priority_pgids=with_priority,
            frame_pgids=frame,
            row_by_pgid=row_by_pgid,
            cue_rank_by_pgid={f"PG{i:02d}": i + 1 for i in range(10)},
            ablation={"cap_per_frame": 2},
        )
        self.assertEqual(section["denominator"], 10)
        self.assertEqual(section["frozen_21_strict"], "1/10")
        self.assertEqual(section["frozen_21_incl_ps001"], "2/10")
        self.assertEqual(section["prior_free_v32"], "4/10")
        self.assertEqual(section["with_priority"], "6/10")
        self.assertEqual(section["frame"], "10/10")
        self.assertEqual(section["main_metric"], "prior_free_v32")
        self.assertTrue(section["ablation"]["not_mixed_into_main_metric"])


if __name__ == "__main__":
    unittest.main()
