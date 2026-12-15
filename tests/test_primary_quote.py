"""Phase 6.2 主 quote 选择测试：六个固定案例 + 评分/weak_context 单元测试。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_integration import (  # noqa: E402
    select_primary_quote,
    target_anchor,
)

CHENLU_DOC = ROOT / "out" / "phase6_2_chenlu" / "evidence_marker.json"
KAIYU_DOC = ROOT / "out" / "phase6_2_kaiyu" / "evidence_marker.json"
CASES = (
    ("chenlu", "F027"),
    ("chenlu", "F002"),
    ("chenlu", "F005"),
    ("chenlu", "F019"),
    ("kaiyu", "F003"),
    ("kaiyu", "F001"),
)


def _work_meta():
    works = {}
    for path in (
        ROOT / "configs" / "chenlu_phase2a1.json",
        ROOT / "configs" / "kaiyu_auto.json",
    ):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for item in doc.get("works") or doc.get("seed_works") or []:
            key = str(item.get("work_key") or "")
            if key and key not in works:
                works[key] = item
    return works


def _rows(doc):
    rows = []
    for key in ("finding", "estimation"):
        rows.extend((doc.get(key) or {}).get("evidence_rows") or [])
    return rows


def _primary(row):
    quotes = row.get("quotes") or []
    return next((q for q in quotes if q.get("is_primary")), quotes[0] if quotes else {})


class TestSixFixedCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.works = _work_meta()
        cls.docs = {
            "chenlu": json.loads(CHENLU_DOC.read_text(encoding="utf-8")),
            "kaiyu": json.loads(KAIYU_DOC.read_text(encoding="utf-8")),
        }
        cls.rows = {
            scholar: {str(r.get("evidence_id")): r for r in _rows(doc)}
            for scholar, doc in cls.docs.items()
        }

    def test_outputs_exist(self):
        self.assertTrue(CHENLU_DOC.exists(), str(CHENLU_DOC))
        self.assertTrue(KAIYU_DOC.exists(), str(KAIYU_DOC))

    def test_each_case_primary_quote_contains_target_anchor(self):
        for scholar, evidence_id in CASES:
            row = self.rows[scholar].get(evidence_id)
            self.assertIsNotNone(row, f"{scholar} {evidence_id}")
            work = self.works[str(row.get("work_key"))]
            quote = _primary(row)
            text = str(quote.get("text") or "")
            anchor = target_anchor(text, work)
            self.assertTrue(
                anchor.get("has_anchor"),
                f"{scholar} {evidence_id}: {text[:160]}",
            )

    def test_f027_rejects_learning_and_uses_chen_2021(self):
        row = self.rows["chenlu"]["F027"]
        self.assertEqual(row.get("marker"), "Chen et al. 2021")
        self.assertTrue(row.get("marker_rejected"))
        self.assertEqual(row.get("marker_rejected_value"), "Learning et al. 2008")
        self.assertFalse(row.get("weak_context"))
        self.assertIn("WebSRC", str(_primary(row).get("text") or ""))

    def test_primary_is_not_a_table_quote(self):
        for scholar, evidence_id in CASES:
            row = self.rows[scholar][evidence_id]
            quote = _primary(row)
            text = str(quote.get("text") or "")
            self.assertGreaterEqual(len(text), 40, f"{scholar} {evidence_id}")
            self.assertNotEqual(str(quote.get("location_type")), "table")
            # 表格型数字串不能当主 quote。
            self.assertFalse(
                text.count("\t") > 0,
                f"{scholar} {evidence_id}",
            )


class TestSelectPrimaryQuoteRules(unittest.TestCase):
    WORK = {
        "work_key": "LGESQL",
        "title": "LGESQL: Line Graph Enhanced Text-to-SQL Model",
        "year": 2021,
        "authors": ["Ruisheng Cao"],
        "aliases": ["LGESQL"],
    }

    def test_alias_anchor_wins_over_intro(self):
        quotes = [
            {
                "text": "Text-to-SQL is a challenging task that has attracted much attention over the years.",
                "section": "1. Introduction",
                "location_type": "body",
            },
            {
                "text": "In the experiments, we choose LGESQL (Cao et al., 2021) as our base model.",
                "section": "4. Experiments",
                "location_type": "body",
            },
        ]
        selection = select_primary_quote(quotes, self.WORK)
        self.assertFalse(selection["weak_context"])
        self.assertIn("LGESQL", selection["quote"]["text"])

    def test_no_anchor_is_weak_context(self):
        quotes = [
            {
                "text": "This sentence mentions no target alias and no valid author year at all.",
                "section": "2. Method",
                "location_type": "body",
            }
        ]
        selection = select_primary_quote(quotes, self.WORK)
        self.assertTrue(selection["weak_context"])
        self.assertFalse(
            selection["quote"]["target_anchor"]["has_anchor"]
            if selection["quote"]
            else False
        )

    def test_alias_quote_fallback_when_marker_quotes_lack_anchor(self):
        quotes = [
            {
                "text": "A generic sentence without the target name or a valid citation marker.",
                "section": "2. Method",
                "location_type": "body",
            }
        ]
        alias_quotes = [
            {
                "text": "We adopt LGESQL as the base model in all downstream experiments.",
                "section": "4. Experiments",
                "location_type": "body",
            }
        ]
        selection = select_primary_quote(quotes, self.WORK, alias_quotes)
        self.assertFalse(selection["weak_context"])
        self.assertTrue(selection["used_alias_quote"])
        self.assertIn("LGESQL", selection["quote"]["text"])

    def test_table_and_short_blocks_are_excluded(self):
        quotes = [
            {
                "text": "Model WER SIM CER 2.10 0.65 1.20 2.30 0.64 1.30 2.40 0.63 1.40",
                "section": "4. Results",
                "location_type": "table",
            },
            {
                "text": "LGESQL is adopted in our experiments as the base model for all runs.",
                "section": "4. Experiments",
                "location_type": "body",
            },
        ]
        selection = select_primary_quote(quotes, self.WORK)
        self.assertIn("LGESQL", selection["quote"]["text"])
        self.assertTrue(any(q.get("primary_excluded_reason") for q in selection["excluded"]))


if __name__ == "__main__":
    unittest.main()
