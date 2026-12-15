"""Phase 3 评测测试：G1 指标、needs_human、PS001 分离、报告一致性、G3/G2。"""

from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "eval"))

import eval_metrics as metrics  # noqa: E402


class EvalTestBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = metrics.paths(ROOT)
        cls.paths = paths
        cls.evidence = metrics.load_json(paths["evidence"])
        cls.supplement = metrics.load_json(paths["supplement"])
        cls.labels_doc = metrics.load_json(paths["labels"])
        cls.labels = cls.labels_doc["rows"]
        cls.g3 = metrics.load_json(paths["g3"])
        cls.g2 = metrics.load_json(paths["g2"])

    def supplement_rows(self):
        return self.supplement["evidence_rows"]


class TestG1Labels(EvalTestBase):
    def test_label_schema_and_coverage(self):
        self.assertEqual(len(self.labels), 22)
        self.assertEqual(metrics.validate_labels(self.labels), [])
        ids = {row["evidence_id"] for row in self.labels}
        evidence_ids = {row["evidence_id"] for row in self.evidence["evidence_rows"]}
        self.assertTrue(evidence_ids.issubset(ids))
        self.assertIn("PS001", ids)

    def test_at_least_18_confirmed(self):
        confirmed = [row for row in self.labels if row["status"] == "confirmed"]
        needs_human = [row for row in self.labels if row["status"] == "needs_human"]
        self.assertGreaterEqual(len(confirmed), 18)
        self.assertEqual(len(confirmed) + len(needs_human), 22)

    def test_gold_enums(self):
        for row in self.labels:
            self.assertIn(row["gold_polarity"], metrics.POLARITIES)
            self.assertIn(row["gold_impact_type"], metrics.IMPACT_TYPES)


class TestG1Metrics(EvalTestBase):
    def test_precision_recall_confusion_matrix(self):
        result = metrics.g1_metrics(self.labels, "frozen_21")
        self.assertEqual(result["tp"], 6)
        self.assertEqual(result["fp"], 0)
        self.assertEqual(result["fn"], 1)
        self.assertEqual(result["tn"], 10)
        self.assertEqual(result["system_positive"], 6)
        self.assertEqual(result["gold_positive"], 7)
        self.assertAlmostEqual(result["precision"], 1.0)
        self.assertAlmostEqual(result["recall"], 6 / 7)
        self.assertAlmostEqual(result["accuracy"], 16 / 17)

    def test_needs_human_excluded_from_metrics(self):
        result = metrics.g1_metrics(self.labels, "frozen_21")
        self.assertEqual(result["n_confirmed"], 17)
        self.assertEqual(result["n_needs_human"], 4)
        self.assertEqual(result["excluded_ids"], ["E004", "E006", "E014", "E020"])
        for eid in result["excluded_ids"]:
            self.assertNotIn(eid, result["used_ids"])
        # 分母必须等于 confirmed 数，而不是 21。
        self.assertEqual(
            result["n_confirmed"], result["tp"] + result["fp"] + result["fn"] + result["tn"]
        )

    def test_ps001_not_merged_into_21(self):
        main = metrics.g1_metrics(self.labels, "frozen_21")
        supplement = metrics.g1_metrics(self.labels, "prestige_supplement")
        self.assertEqual(main["n_rows"], 21)
        self.assertEqual(supplement["n_rows"], 1)
        self.assertEqual(supplement["used_ids"], ["PS001"])
        self.assertNotIn("PS001", main["used_ids"])
        self.assertEqual(supplement["tp"], 1)
        self.assertAlmostEqual(supplement["precision"], 1.0)
        self.assertAlmostEqual(supplement["recall"], 1.0)
        # 不能出现 22 条合并计算的入口。
        with self.assertRaises(ValueError):
            metrics.g1_metrics(self.labels, "all")

    def test_quote_fidelity_positive_rows(self):
        result = metrics.quote_fidelity(self.labels, self.evidence["evidence_rows"], "frozen_21")
        self.assertEqual(result["n_positive"], 6)
        self.assertEqual(result["n_all_fulltext"], 6)
        self.assertAlmostEqual(result["rate"], 1.0)
        statuses = {
            detail["evidence_id"]: detail["location_statuses"] for detail in result["details"]
        }
        for eid in ("E009", "E011", "E015", "E016", "E017", "E021"):
            self.assertTrue(statuses[eid])
            self.assertTrue(
                all(status in metrics.FULLTEXT_STATUSES for status in statuses[eid]),
                msg=f"{eid} has non-fulltext quote",
            )

    def test_identity_precision_verified_rows(self):
        result = metrics.identity_precision(self.labels, "frozen_21")
        self.assertEqual(result["n_verified"], 4)
        self.assertEqual(result["n_identity_ok"], 4)
        self.assertAlmostEqual(result["precision"], 1.0)
        self.assertEqual(result["ids"], ["E004", "E005", "E008", "E013"])

    def test_ps001_quote_and_identity(self):
        ps = self.supplement_rows()[0]
        self.assertEqual(ps["evidence_id"], "PS001")
        self.assertEqual(ps["polarity"], "positive")
        self.assertEqual(ps["primary_impact_type"], "dataset_or_resource_reuse")
        self.assertTrue(ps["quotes"])
        self.assertTrue(
            all(q["location_status"] in metrics.FULLTEXT_STATUSES for q in ps["quotes"])
        )
        self.assertEqual(ps["primary_identity"]["status"], "verified_manual")
        self.assertEqual(ps["prestige_level"], "L2")


class TestReportConsistency(EvalTestBase):
    def test_counts_match_evidence(self):
        report = metrics.consistency_report(self.evidence)
        self.assertTrue(report["all_ok"], msg=report["checks"])
        self.assertEqual(self.evidence["counts"]["evidence_count"], 21)
        self.assertEqual(self.evidence["counts"]["quote_count"], 36)
        self.assertEqual(self.evidence["counts"]["positive_count"], 6)
        self.assertEqual(self.evidence["counts"]["fulltext_exact_count"], 18)
        self.assertEqual(self.evidence["counts"]["fulltext_fuzzy_count"], 13)

    def test_unique_work_paper_group_and_positive_quotes(self):
        report = metrics.consistency_report(self.evidence)
        self.assertTrue(report["unique_work_paper_group"])
        self.assertTrue(report["positive_no_quote_ok"])
        self.assertEqual(report["positive_without_quote"], [])

    def test_manifest_matches_evidence_counts(self):
        manifest = metrics.load_json(
            os.path.join(ROOT, "out", "phase2b1", "run_manifest.json")
        )
        for key in (
            "evidence_count",
            "quote_count",
            "positive_count",
            "fulltext_exact_count",
            "fulltext_fuzzy_count",
            "verified_count",
            "partial_count",
            "unverified_count",
        ):
            self.assertEqual(manifest["counts"][key], self.evidence["counts"][key], msg=key)


class TestG3(EvalTestBase):
    def test_known_high_value_recall_denominator_is_10(self):
        self.assertEqual(self.g3["denominator"], 10)
        self.assertEqual(len(self.g3["rows"]), 10)
        result = metrics.g3_recall(self.g3)
        self.assertEqual(result["denominator"], 10)
        self.assertEqual(result["n_rows"], 10)
        self.assertEqual(result["found"], 1)
        self.assertEqual(result["frame_only"], 9)
        self.assertAlmostEqual(result["recall"], 0.1)

    def test_priority_citer_work_distribution(self):
        counts = {}
        for row in self.g3["rows"]:
            counts[row["work"]] = counts.get(row["work"], 0) + 1
        self.assertEqual(counts, {"LGESQL": 4, "SciEval": 3, "WebSRC": 3})
        self.assertTrue(
            {row["found_in"] for row in self.g3["rows"]}.issubset(
                {"frozen_21", "prestige_supplement", "530_frame_only"}
            )
        )
        self.assertEqual(
            sum(1 for row in self.g3["rows"] if row["found_in"] == "prestige_supplement"), 1
        )


class TestG2(EvalTestBase):
    def test_sample_size_and_summary_consistency(self):
        self.assertEqual(self.g2["random_seed"], 20261209)
        self.assertEqual(self.g2["sample_size"], 10)
        self.assertEqual(len(self.g2["rows"]), 10)
        rows = self.g2["rows"]
        summary = self.g2["summary"]
        self.assertEqual(sum(1 for row in rows if row["has_context"]), summary["has_context"])
        self.assertEqual(sum(1 for row in rows if row["quick_label"] == "unknown"), summary["unknown"])
        self.assertEqual(
            sum(1 for row in rows if row["quick_label"] == "positive_candidate"),
            summary["positive_candidate"],
        )
        self.assertEqual(
            sum(1 for row in rows if row["quick_label"] == "background_candidate"),
            summary["background_candidate"],
        )
        self.assertEqual(summary["has_context"], 7)
        self.assertEqual(summary["unknown"], 6)
        self.assertEqual(summary["positive_candidate"], 1)

    def test_sample_excludes_frozen_21(self):
        frozen = {row["citing_ref"]["paper_group_id"] for row in self.evidence["evidence_rows"]}
        sampled = {row["paper_group_id"] for row in self.g2["rows"]}
        self.assertEqual(len(sampled), 10)
        self.assertFalse(frozen & sampled)

    def test_sample_ids_exist_in_frame(self):
        frame = metrics.load_json(os.path.join(ROOT, "out", "phase2a1", "screen_rows.json"))
        frame_ids = {row["paper_group_id"] for row in frame["rows"]}
        for row in self.g2["rows"]:
            self.assertIn(row["paper_group_id"], frame_ids)


if __name__ == "__main__":
    unittest.main()
