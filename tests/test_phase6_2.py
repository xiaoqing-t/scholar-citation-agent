"""Phase 6.2 同判定器对比测试：报告数字=证据计数、同选样、冻结证据不变。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase6_2 as phase62  # noqa: E402

FROZEN_SHA256 = {
    "out/phase2b1/evidence.json": "9796b67512d2484bf4574b715fdb3c121cd9d1148d523ec604fa3e3a28793145",
    "out/phase2b1/prestige_supplement.json": "c9b6122465dac076debfdbbd927d7df0948f310bdb38a5542169ab042f687fb6",
    "out/phase2a1/screen_rows.json": "76f3ca61952a13af5269384b6b8874bf0c7988dcceccc1041ce09e39db0cc044",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase62Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.payload = json.loads(
            (phase62.OUT_DIR / "compare.json").read_text(encoding="utf-8")
        )
        cls.compare_md = (phase62.OUT_DIR / "compare.md").read_text(encoding="utf-8")
        cls.docs = {}
        for scholar, item in phase62.SCHOLARS.items():
            cls.docs[scholar] = {
                "marker": json.loads(
                    (Path(item["out"]) / "evidence_marker.json").read_text(
                        encoding="utf-8"
                    )
                ),
                "alias": json.loads(
                    (Path(item["out"]) / "evidence_alias.json").read_text(
                        encoding="utf-8"
                    )
                ),
            }
        cls.works = phase62.work_meta()

    def test_evidence_files_exist(self):
        for scholar, item in phase62.SCHOLARS.items():
            for mode in ("marker", "alias"):
                path = Path(item["out"]) / f"evidence_{mode}.json"
                self.assertTrue(path.exists(), str(path))
        self.assertTrue((phase62.OUT_DIR / "compare.md").exists())
        self.assertTrue((phase62.OUT_DIR / "compare.json").exists())

    def test_same_rule_judge_counts_match_report(self):
        # Phase 6.2 是 SPEC v1.0 的历史产物。v1.0.1 改了规则判定器后，
        # 不能再用当前 classifier 重判历史 quote（那会把 6.2 改写成 6.3）。
        # 本测试固定 Phase 6.2 的口径：报告数字必须与存档 payload、
        # 存档 evidence 行数/positive_stored 一致；positive_same_judge
        # 用 6.2 当时的快照校验。v1.0.1 的重判结果看 test_phase6_3.py。
        expected_same_judge = {
            ("chenlu", "marker"): 14,
            ("chenlu", "alias"): 14,
            ("kaiyu", "marker"): 7,
            ("kaiyu", "alias"): 6,
        }
        for scholar, docs in self.docs.items():
            for mode in ("marker", "alias"):
                rows = phase62.evidence_rows(docs[mode])
                stored = self.payload["scholars"][scholar][mode]
                self.assertEqual(stored["evidence_rows"], len(rows))
                self.assertEqual(
                    stored["located"],
                    sum(
                        1
                        for row in rows
                        if row.get("text_status") == phase62.FULLTEXT_STATUS
                    ),
                )
                self.assertEqual(
                    stored["positive_stored"],
                    sum(1 for row in rows if row.get("polarity") == "positive"),
                )
                self.assertEqual(
                    stored["positive_same_judge"],
                    expected_same_judge[(scholar, mode)],
                )
        all_marker = []
        all_alias = []
        for docs in self.docs.values():
            all_marker.extend(phase62.evidence_rows(docs["marker"]))
            all_alias.extend(phase62.evidence_rows(docs["alias"]))
        self.assertEqual(
            self.payload["combined"]["marker"]["positive_same_judge"], 21
        )
        self.assertEqual(
            self.payload["combined"]["alias"]["positive_same_judge"], 20
        )
        self.assertEqual(
            self.payload["combined"]["marker"]["evidence_rows"], len(all_marker)
        )
        self.assertEqual(
            self.payload["combined"]["alias"]["evidence_rows"], len(all_alias)
        )

    def test_report_table_uses_same_numbers(self):
        combined = self.payload["combined"]
        self.assertIn(
            f"| positive_same_judge | {combined['alias']['positive_same_judge']} | "
            f"{combined['marker']['positive_same_judge']} |",
            self.compare_md,
        )
        self.assertIn(
            f"| located | {combined['alias']['located']} | "
            f"{combined['marker']['located']} |",
            self.compare_md,
        )

    def test_same_selection_for_both_paths(self):
        for scholar, docs in self.docs.items():
            marker_pgids = {
                str(r.get("citing_ref", {}).get("paper_group_id"))
                for r in phase62.deep_read_rows(docs["marker"])
            }
            alias_pgids = {
                str(r.get("citing_ref", {}).get("paper_group_id"))
                for r in phase62.deep_read_rows(docs["alias"])
            }
            self.assertEqual(marker_pgids, alias_pgids, scholar)
            self.assertTrue(self.payload["scholars"][scholar]["same_sample"], scholar)

    def test_six_known_cases_are_fixed(self):
        self.assertEqual(len(self.payload["cases"]), 6)
        for row in self.payload["cases"]:
            self.assertTrue(row.get("fixed"), row)
            self.assertTrue(row.get("marker_anchor", {}).get("has_anchor"), row)
            self.assertTrue(row.get("marker_valid"), row)
        f027 = next(
            row for row in self.payload["cases"] if row["evidence_id"] == "F027"
        )
        self.assertEqual(f027["new_marker"], "Chen et al. 2021")
        self.assertEqual(f027["marker_rejected_value"], "Learning et al. 2008")

    def test_weak_context_is_never_positive(self):
        for docs in self.docs.values():
            for row in phase62.evidence_rows(docs["marker"]):
                if not row.get("weak_context"):
                    continue
                self.assertNotEqual(row.get("polarity"), "positive")
                judgment = phase62._rule_for(row, self.works)
                self.assertNotEqual(judgment.get("polarity"), "positive")
                if row.get("polarity") != "positive":
                    self.assertTrue(
                        judgment.get("weak_context")
                        or judgment.get("polarity") != "positive"
                    )

    def test_frozen_evidence_sha256_unchanged(self):
        for relative, expected in FROZEN_SHA256.items():
            path = ROOT / relative
            self.assertEqual(_sha(path), expected, relative)

    def test_no_marker_negative_numbers_in_conclusion(self):
        marker = self.payload["combined"]["marker"]
        alias = self.payload["combined"]["alias"]
        # 结论必须与数字一致：positive/located 没下降才允许默认。
        can_default = (
            marker["located"] >= alias["located"]
            and marker["positive_same_judge"] >= alias["positive_same_judge"]
        )
        self.assertEqual("可以默认" in self.payload["conclusion"], can_default)


if __name__ == "__main__":
    unittest.main()
