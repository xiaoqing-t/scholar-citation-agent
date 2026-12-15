"""Phase 3.3 报告计数与冻结边界测试。"""

from __future__ import annotations

import hashlib
import unittest
from pathlib import Path

import run_phase3_3
import sampling_v33


ROOT = Path(__file__).resolve().parent.parent
FROZEN_21 = ROOT / "out" / "phase2b1" / "evidence.json"
FROZEN_21_SHA256 = "9796b67512d2484bf4574b715fdb3c121cd9d1148d523ec604fa3e3a28793145"
SCREEN_ROWS = ROOT / "out" / "phase2a1" / "screen_rows.json"
SCREEN_ROWS_SHA256 = "76f3ca61952a13af5269384b6b8874bf0c7988dcceccc1041ce09e39db0cc044"
PS001 = ROOT / "out" / "phase2b1" / "prestige_supplement.json"
PS001_SHA256 = "c9b6122465dac076debfdbbd927d7df0948f310bdb38a5542169ab042f687fb6"


def _evidence(eid: str, work_key: str, *, polarity: str = "positive",
              impact: str = "method_adoption", vs_rule: str = "agree",
              resource_kind: str = "na"):
    return {
        "evidence_id": eid,
        "work_key": work_key,
        "polarity": polarity,
        "primary_impact_type": impact,
        "resource_kind": resource_kind,
        "llm_vs_rule": vs_rule,
        "quotes": [
            {"is_primary": True, "location_type": "body", "text": "We use X."}
        ],
    }


class TestFrozenBoundary(unittest.TestCase):
    def test_frozen_21_unchanged(self):
        self.assertEqual(
            hashlib.sha256(FROZEN_21.read_bytes()).hexdigest(), FROZEN_21_SHA256
        )

    def test_screen_rows_unchanged(self):
        self.assertEqual(
            hashlib.sha256(SCREEN_ROWS.read_bytes()).hexdigest(), SCREEN_ROWS_SHA256
        )

    def test_ps001_unchanged(self):
        self.assertEqual(
            hashlib.sha256(PS001.read_bytes()).hexdigest(), PS001_SHA256
        )


class TestFindingEstimationSeparate(unittest.TestCase):
    def test_finding_counts_are_separate(self):
        selections = [
            {"selection_set": "finding", "work_key": "W1",
             "selection_stratum": "cue_context"},
            {"selection_set": "finding", "work_key": "W1",
             "selection_stratum": "cue_context"},
            {"selection_set": "finding", "work_key": "W1",
             "selection_stratum": "coverage_fill"},
        ]
        deep_reads = [
            {"source_set": "finding", "evidence_row": _evidence("F001", "W1")},
            {"source_set": "finding", "evidence_row": _evidence(
                "F002", "W1", polarity="neutral", impact="baseline_comparison",
                vs_rule="disagree")},
        ]
        summary = run_phase3_3.summarize_finding(deep_reads, selections)
        bucket = summary["by_work"]["W1"]
        self.assertEqual(bucket["selected"], 3)
        self.assertEqual(bucket["cue_context"], 2)
        self.assertEqual(bucket["coverage_fill"], 1)
        self.assertEqual(bucket["positive"], 1)
        self.assertEqual(summary["totals"]["located"], 2)
        self.assertEqual(summary["totals"]["llm_vs_rule"]["disagree"], 1)

    def test_estimation_uses_layer_denominator(self):
        selections = [
            {"selection_set": "estimation", "paper_group_id": "P1",
             "selection_stratum": "coverage"},
            {"selection_set": "estimation", "paper_group_id": "P2",
             "selection_stratum": "coverage"},
            {"selection_set": "estimation", "paper_group_id": "P3",
             "selection_stratum": "random"},
        ]
        deep_reads = [
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P1"},
             "evidence_row": _evidence("C001", "W1")},
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P2"},
             "evidence_row": _evidence(
                 "C002", "W1", polarity="unclear", impact="unclear",
                 vs_rule="fallback")},
            {"source_set": "estimation", "citing_ref": {"paper_group_id": "P3"},
             "evidence_row": None},
        ]
        info = {"W1": {"N_h": {"coverage": 10, "random": 5},
                       "n_h": {"coverage": 2, "random": 1}}}
        summary = run_phase3_3.summarize_estimation(deep_reads, selections, info)
        cov = summary["by_layer"]["coverage"]
        self.assertEqual((cov["N_h"], cov["n_h"]), (10, 2))
        self.assertAlmostEqual(cov["positive_rate"], 0.5)
        self.assertEqual(summary["by_layer"]["random"]["unknown"], 1)


class TestG3V33(unittest.TestCase):
    def test_denominator_ten_and_main_metric_is_prior_free_v33(self):
        g3_rows = [
            {"work": "W", "title": f"T{i}", "paper_group_id": f"PG{i:02d}",
             "frame_id": f"F{i % 3}"}
            for i in range(10)
        ]
        selected = {f"PG{i:02d}" for i in range(5)}
        frozen = {"PG00"}
        ps001 = {"PG01"}
        with_priority = selected | {"PG05", "PG06"}
        frame = {f"PG{i:02d}" for i in range(10)}
        row_by_pgid = {
            f"PG{i:02d}": {
                "stratum": "cue_context",
                "stratum_v32": "cue_context",
                "stratum_reason_v32": "positive_cue",
            }
            for i in range(10)
        }
        section = run_phase3_3._g3_section(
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
        self.assertEqual(section["prior_free_v33"], "5/10")
        self.assertEqual(section["with_priority"], "7/10")
        self.assertEqual(section["frozen_21_strict"], "1/10")
        self.assertEqual(section["frozen_21_incl_ps001"], "2/10")
        self.assertEqual(section["main_metric"], "prior_free_v33")
        self.assertTrue(section["ablation"]["not_mixed_into_main_metric"])
        self.assertNotIn("prior_free_v32", section)

    def test_budget_is_twelve_and_sets_disjoint(self):
        rows = []
        contexts = {}
        for i in range(14):
            pgid = f"PG_CUE{i:02d}"
            rows.append({
                "paper_group_id": pgid, "frame_id": "F1", "title": pgid,
                "year": 2024, "status": "in_frame", "alias_in_context": True,
                "cue_ok": True, "cue_score": 1, "table_like": False,
                "in_list_context": False, "oa_status": "oa",
                "roster_matches": [], "stratum": "cue_context",
                "stratum_reason": "positive_cue",
            })
            contexts[pgid] = ["We use TestModel in experiment."]
        for i in range(5):
            pgid = f"PG_COV{i:02d}"
            rows.append({
                "paper_group_id": pgid, "frame_id": "F1", "title": pgid,
                "year": 2024, "status": "in_frame", "alias_in_context": False,
                "cue_ok": False, "cue_score": 0, "table_like": False,
                "in_list_context": False, "oa_status": "oa",
                "roster_matches": [], "stratum": "coverage",
                "stratum_reason": "no_context",
            })
            contexts[pgid] = []
        for i in range(3):
            pgid = f"PG_RND{i:02d}"
            rows.append({
                "paper_group_id": pgid, "frame_id": "F1", "title": pgid,
                "year": 2024, "status": "in_frame", "alias_in_context": False,
                "cue_ok": False, "cue_score": 0, "table_like": False,
                "in_list_context": False, "oa_status": "oa",
                "roster_matches": [], "stratum": "random",
                "stratum_reason": "random_control",
            })
            contexts[pgid] = []
        finding, finfo = sampling_v33.select_finding_v33(
            rows, contexts_by_pgid=contexts, aliases=["TestModel"], work_key="W1"
        )
        estimation, einfo = sampling_v33.select_estimation_v33(
            rows, contexts_by_pgid=contexts, aliases=["TestModel"], work_key="W1",
            exclude_pgids=finfo["selected_paper_group_ids"],
        )
        self.assertEqual(len(finding), 9)
        self.assertEqual(len(estimation), 3)
        self.assertEqual(len(finding) + len(estimation), 12)
        self.assertFalse(
            set(finfo["selected_paper_group_ids"])
            & set(einfo["selected_paper_group_ids"])
        )


class TestPriorPositiveAudit(unittest.TestCase):
    def test_audit_downgrade_and_drop(self):
        prior = [
            {"evidence_id": "F003", "work_key": "W",
             "primary_impact_type": "dataset_or_resource_reuse",
             "polarity": "positive",
             "citing_ref": {"paper_group_id": "P1", "title": "T1"}},
            {"evidence_id": "F027", "work_key": "W",
             "primary_impact_type": "dataset_or_resource_reuse",
             "polarity": "positive",
             "citing_ref": {"paper_group_id": "P2", "title": "T2"}},
        ]
        new = [
            {**_evidence("F004", "W", impact="method_adoption", resource_kind="na"),
             "citing_ref": {"paper_group_id": "P1", "title": "T1"},
             "llm_mode": "llm", "evidence_confidence": "high",
             "llm_judgment": {"notes": []}},
        ]
        audit = run_phase3_3.audit_prior_positives(new, prior)
        self.assertEqual(audit["prior_positive_total"], 2)
        by_old = {row["old_evidence_id"]: row for row in audit["rows"]}
        self.assertEqual(by_old["F003"]["audit_class"], "solid")
        self.assertEqual(by_old["F027"]["audit_class"], "needs_review")
        self.assertEqual(by_old["F027"]["audit_reason"], "dropped_from_finding")


if __name__ == "__main__":
    unittest.main()
