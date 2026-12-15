"""Phase 6.1 可复算测试：重跑产物、报告=证据计数、冻结证据不变。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase6_1 as phase61  # noqa: E402

# 在 Phase 6.1 之前记录的冻结证据 sha256；本轮不允许改变。
FROZEN_SHA256 = {
    "out/phase2b1/evidence.json": "9796b67512d2484bf4574b715fdb3c121cd9d1148d523ec604fa3e3a28793145",
    "out/phase2b1/prestige_supplement.json": "c9b6122465dac076debfdbbd927d7df0948f310bdb38a5542169ab042f687fb6",
    "out/phase2a1/screen_rows.json": "76f3ca61952a13af5269384b6b8874bf0c7988dcceccc1041ce09e39db0cc044",
}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhase61Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.payload = json.loads(
            (phase61.OUT_DIR / "compare.json").read_text(encoding="utf-8")
        )
        cls.compare_md = (phase61.OUT_DIR / "compare.md").read_text(encoding="utf-8")
        cls.docs = {
            "chenlu": json.loads(
                (phase61.CHENLU_OUT / "evidence.json").read_text(encoding="utf-8")
            ),
            "kaiyu": json.loads(
                (phase61.KAIYU_OUT / "evidence.json").read_text(encoding="utf-8")
            ),
        }

    def test_rerun_outputs_exist(self):
        for path in (
            phase61.CHENLU_OUT / "evidence.json",
            phase61.CHENLU_OUT / "report.md",
            phase61.CHENLU_OUT / "run_log.jsonl",
            phase61.KAIYU_OUT / "evidence.json",
            phase61.KAIYU_OUT / "report.md",
            phase61.KAIYU_OUT / "run_log.jsonl",
            phase61.OUT_DIR / "compare.md",
            phase61.OUT_DIR / "compare.json",
        ):
            self.assertTrue(path.exists(), str(path))

    def test_report_numbers_equal_evidence_counts(self):
        for key in ("chenlu", "kaiyu"):
            rows = phase61.evidence_rows(self.docs[key])
            recomputed = phase61.metrics(rows)
            self.assertEqual(
                self.payload["scholars"][key]["new"], recomputed, key
            )
        combined = phase61.metrics(
            phase61.evidence_rows(self.docs["chenlu"])
            + phase61.evidence_rows(self.docs["kaiyu"])
        )
        self.assertEqual(self.payload["combined"]["new"], combined)
        # compare.md 的总表必须写同一组数字。
        self.assertIn(
            f"| evidence_rows | {self.payload['combined']['old']['evidence_rows']} | "
            f"{combined['evidence_rows']} |",
            self.compare_md,
        )
        self.assertIn(
            f"| positive | {self.payload['combined']['old']['positive']} | "
            f"{combined['positive']} |",
            self.compare_md,
        )

    def test_not_cited_and_alias_fallback_are_recorded(self):
        rows = phase61.evidence_rows(self.docs["chenlu"]) + phase61.evidence_rows(
            self.docs["kaiyu"]
        )
        not_cited = [r for r in rows if r.get("not_cited")]
        self.assertGreaterEqual(len(not_cited), 1)
        for row in not_cited:
            self.assertEqual(row.get("text_status"), "not_cited")
            self.assertEqual(row.get("quotes"), [])
            self.assertEqual(row.get("location_method"), "marker")
            self.assertIn("target_ref_not_found", row.get("fallback_reason") or "")
        fallback = [
            r
            for r in rows
            if r.get("location_method") == "alias"
            and r.get("text_status") == "fulltext_located"
        ]
        self.assertGreaterEqual(len(fallback), 1)
        for row in fallback:
            self.assertIn(
                row.get("fallback_reason"),
                ("reference_parse_failed", "marker_not_found"),
            )
            self.assertTrue(row.get("quotes"))

    def test_reference_cache_has_required_fields(self):
        cache_dir = ROOT / "cache" / "refs"
        files = list(cache_dir.glob("*.json"))
        self.assertTrue(files)
        doc = json.loads(files[0].read_text(encoding="utf-8"))
        for key in ("pgid", "ref_count", "target_ref_id", "parser", "format"):
            self.assertIn(key, doc)

    def test_frozen_evidence_sha256_unchanged(self):
        for relative, expected in FROZEN_SHA256.items():
            path = ROOT / relative
            self.assertEqual(_sha(path), expected, relative)


if __name__ == "__main__":
    unittest.main()
