"""Phase 6.3：同一选样重分类、报告数字=证据计数、冻结证据不变。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase6_2 as p62  # noqa: E402
import run_phase6_3 as p63  # noqa: E402

FROZEN_SHA256 = {
    "out/phase2b1/evidence.json": "9796b67512d2484bf4574b715fdb3c121cd9d1148d523ec604fa3e3a28793145",
    "out/phase2b1/prestige_supplement.json": "c9b6122465dac076debfdbbd927d7df0948f310bdb38a5542169ab042f687fb6",
    "out/phase2a1/screen_rows.json": "76f3ca61952a13af5269384b6b8874bf0c7988dcceccc1041ce09e39db0cc044",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _all_rows(doc):
    rows = []
    for block in ("finding", "estimation"):
        rows.extend((doc.get(block) or {}).get("evidence_rows") or [])
    return rows


def _row_key(row, scholar):
    return (scholar, str(row.get("evidence_id") or ""))


def _primary_text(row):
    return str(p62.primary_quote(row).get("text") or "")


class TestPhase63Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = p63.OUT_DIR
        cls.compare = json.loads(
            (cls.out / "compare.json").read_text(encoding="utf-8")
        )
        cls.compare_md = (cls.out / "compare.md").read_text(encoding="utf-8")
        cls.marker_doc = json.loads(
            (cls.out / "evidence_marker.json").read_text(encoding="utf-8")
        )
        cls.alias_doc = json.loads(
            (cls.out / "evidence_alias.json").read_text(encoding="utf-8")
        )
        cls.works = p62.work_meta()
        cls.docs62 = {}
        for scholar, item in p62.SCHOLARS.items():
            base = Path(item["out"])
            cls.docs62[scholar] = {
                mode: json.loads(
                    (base / f"evidence_{mode}.json").read_text(encoding="utf-8")
                )
                for mode in ("marker", "alias")
            }

    def test_outputs_exist(self):
        for name in ("evidence_marker.json", "evidence_alias.json", "compare.md", "compare.json"):
            self.assertTrue((self.out / name).exists(), name)

    def test_report_numbers_equal_evidence_counts(self):
        for mode, doc in (("marker", self.marker_doc), ("alias", self.alias_doc)):
            rows = _all_rows(doc)
            self.assertEqual(
                self.compare["combined"][mode], p62.metrics(rows, self.works)
            )
            for scholar in p62.SCHOLARS:
                scholar_rows = [r for r in rows if r.get("scholar") == scholar]
                self.assertEqual(
                    self.compare["scholars"][scholar][mode],
                    p62.metrics(scholar_rows, self.works),
                    (scholar, mode),
                )
        self.assertIn(
            f"| positive_same_judge | "
            f"{self.compare['combined']['alias']['positive_same_judge']} | "
            f"{self.compare['combined']['marker']['positive_same_judge']} |",
            self.compare_md,
        )

    def test_rebuild_matches_stored_report(self):
        rebuilt = p63.build_payload()
        self.assertEqual(rebuilt["combined"], self.compare["combined"])
        self.assertEqual(rebuilt["cases"], self.compare["cases"])
        self.assertEqual(rebuilt["stability"], self.compare["stability"])
        self.assertEqual(
            rebuilt["polarity_changes"], self.compare["polarity_changes"]
        )

    def test_same_selection_for_both_paths(self):
        for scholar in p62.SCHOLARS:
            marker_pgids = {
                str(r.get("citing_ref", {}).get("paper_group_id"))
                for r in self.marker_doc.get("deep_reads") or []
                if r.get("scholar") == scholar
            }
            alias_pgids = {
                str(r.get("citing_ref", {}).get("paper_group_id"))
                for r in self.alias_doc.get("deep_reads") or []
                if r.get("scholar") == scholar
            }
            self.assertEqual(marker_pgids, alias_pgids, scholar)
            self.assertTrue(self.compare["scholars"][scholar]["same_sample"], scholar)

    def test_evidence_set_and_location_are_unchanged(self):
        # 同一批 evidence_id、同一 primary quote、同一 marker：
        # 证明 Phase 6.3 没有重新选样或重新定位。
        for mode, doc in (("marker", self.marker_doc), ("alias", self.alias_doc)):
            new_rows = {
                _row_key(row, row.get("scholar")): row for row in _all_rows(doc)
            }
            old_rows = {}
            for scholar in p62.SCHOLARS:
                for row in _all_rows(self.docs62[scholar][mode]):
                    old_rows[_row_key(row, scholar)] = row
            self.assertEqual(set(new_rows), set(old_rows), mode)
            for key, new_row in new_rows.items():
                old_row = old_rows[key]
                self.assertEqual(_primary_text(new_row), _primary_text(old_row), key)
                self.assertEqual(new_row.get("marker"), old_row.get("marker"), key)
                self.assertEqual(
                    new_row.get("target_ref_id"), old_row.get("target_ref_id"), key
                )

    def test_five_known_cases(self):
        by_key = {
            (row["scholar"], row["evidence_id"]): row
            for row in self.compare["cases"]
        }
        self.assertEqual(
            set(by_key),
            {("kaiyu", "C001"), ("chenlu", "F025"), ("kaiyu", "F004"),
             ("chenlu", "F020"), ("chenlu", "C007")},
        )
        for key, row in by_key.items():
            self.assertTrue(row["passed"], row)
        self.assertNotEqual(by_key[("kaiyu", "C001")]["after_polarity"], "positive")
        self.assertEqual(by_key[("chenlu", "F025")]["after_polarity"], "positive")
        self.assertEqual(by_key[("kaiyu", "F004")]["after_polarity"], "positive")
        self.assertNotEqual(by_key[("chenlu", "F020")]["after_polarity"], "positive")
        self.assertNotEqual(by_key[("chenlu", "C007")]["after_polarity"], "positive")

    def test_phase62_flips_are_stable(self):
        by_key = {
            (row["group"], row["scholar"], row["evidence_id"]): row
            for row in self.compare["stability"]
        }
        for key in (
            ("gained_positive_in_6_2", "chenlu", "F021"),
            ("gained_positive_in_6_2", "chenlu", "F023"),
            ("gained_positive_in_6_2", "chenlu", "F027"),
            ("gained_positive_in_6_2", "kaiyu", "F002"),
        ):
            self.assertEqual(by_key[key]["marker_polarity"], "positive", key)
        self.assertNotEqual(
            by_key[("gained_positive_in_6_2", "kaiyu", "C001")]["marker_polarity"],
            "positive",
        )
        self.assertEqual(
            by_key[("lost_positive_in_6_2", "chenlu", "F025")]["marker_polarity"],
            "positive",
        )
        self.assertEqual(
            by_key[("lost_positive_in_6_2", "kaiyu", "F004")]["marker_polarity"],
            "positive",
        )
        for key in (
            ("lost_positive_in_6_2", "chenlu", "C007"),
            ("lost_positive_in_6_2", "chenlu", "F020"),
        ):
            self.assertNotEqual(by_key[key]["marker_polarity"], "positive", key)

    def test_no_unexplained_positive_flips(self):
        # 逐行变化必须带原因信号；不能出现无声的正负翻转。
        for row in self.compare["row_changes"]:
            self.assertTrue(row.get("signals"), row)

    def test_marker_first_default_matches_numbers(self):
        marker = self.compare["combined"]["marker"]
        alias = self.compare["combined"]["alias"]
        cases_ok = all(row["passed"] for row in self.compare["cases"])
        can_default = (
            marker["located"] >= alias["located"]
            and marker["positive_same_judge"] >= alias["positive_same_judge"]
            and cases_ok
        )
        self.assertEqual("可以默认" in self.compare["conclusion"], can_default)

    def test_frozen_evidence_sha256_unchanged(self):
        for relative, expected in FROZEN_SHA256.items():
            self.assertEqual(_sha(ROOT / relative), expected, relative)


if __name__ == "__main__":
    unittest.main()
