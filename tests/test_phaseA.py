"""Phase A：3 位学者 input-only 跑通；人工配置=0；冻结证据不变；报告数字=证据计数。"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

import run_input_only as rio

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseA"
SCHOLARS = ("chenlu", "kaiyu", "wangrui")
INPUTS = {
    "chenlu": ROOT / "configs" / "input_chenlu.json",
    "kaiyu": ROOT / "configs" / "input_kaiyu.json",
    "wangrui": ROOT / "configs" / "input_wangrui.json",
}
REQUIRED_OUTPUTS = (
    "config_auto.json",
    "identity.json",
    "auto_config_review.md",
    "report.md",
    "evidence_finding.json",
    "evidence_estimation.json",
    "screen_rows.json",
    "frames.json",
    "run_manifest.json",
    "run_log.jsonl",
    "phaseA_summary.json",
)
FROZEN_FIXTURE = ROOT / "tests" / "frozen_sha256.json"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestInputFiles(unittest.TestCase):
    def test_inputs_are_input_only(self) -> None:
        for name, path in INPUTS.items():
            doc = _load(path)
            self.assertEqual(set(doc), {"scholar", "scope"}, name)
            self.assertNotIn("seed_works", doc)
            self.assertNotIn("aliases", doc)
            self.assertNotIn("field_keywords", doc)
            self.assertNotIn("roster", doc)
            for field in ("name", "name_en", "institution"):
                self.assertTrue(doc["scholar"].get(field), f"{name}.{field}")
            self.assertEqual(doc["scope"]["max_works"], 3)
            self.assertIn(doc["scope"]["max_citing_per_work"], (7, 12))
            self.assertGreaterEqual(doc["scope"]["budget"]["max_fulltext_downloads"], 1)


class TestScholarRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summaries = {}
        cls.configs = {}
        cls.manifests = {}
        for name in SCHOLARS:
            out = OUT / name
            cls.summaries[name] = _load(out / "phaseA_summary.json")
            cls.configs[name] = _load(out / "config_auto.json")
            cls.manifests[name] = _load(out / "run_manifest.json")

    def test_all_outputs_exist(self) -> None:
        for name in SCHOLARS:
            for filename in REQUIRED_OUTPUTS:
                path = OUT / name / filename
                self.assertTrue(path.exists(), f"{name}/{filename}")

    def test_three_scholars_ran(self) -> None:
        for name in SCHOLARS:
            summary = self.summaries[name]
            self.assertEqual(summary["pipeline"]["exit_code"], 0, name)
            self.assertEqual(len(summary["works"]), 3, name)
            by_work = summary["pipeline"]["by_work"]
            nonempty = [work for work in by_work.values() if work["selected"] > 0]
            self.assertGreaterEqual(len(nonempty), 1, name)
            for work in nonempty:
                self.assertEqual(work["selected"], 7, f"{name}/{work['work_key']}")
            self.assertEqual(
                summary["pipeline"]["selected"], 7 * len(nonempty), name
            )

    def test_manual_config_is_zero(self) -> None:
        for name in SCHOLARS:
            summary = self.summaries[name]
            config = self.configs[name]
            self.assertEqual(summary["manual_config_items"], 0, name)
            self.assertEqual(config["input"]["manual_config_items"], 0, name)
            self.assertEqual(config["input"]["override_keys"], [], name)
            self.assertEqual(config["roster_path"], "", name)
            for key in ("alias_overrides", "priority_citers", "identity_overrides"):
                self.assertNotIn(key, config, name)

    def test_auto_works_aliases_keywords(self) -> None:
        for name in SCHOLARS:
            config = self.configs[name]
            self.assertEqual(len(config["seed_works"]), 3, name)
            self.assertTrue(config["field_keywords"], name)
            self.assertLessEqual(len(config["field_keywords"]), 10, name)
            for work in config["seed_works"]:
                self.assertEqual(work["selection_rule"], "auto_diverse", name)
                self.assertTrue(work["selection_reason"], name)
                self.assertTrue(work["aliases"], name)
                self.assertTrue(work["alias_meta"], name)
                self.assertLessEqual(len(work["field_keywords"]), 10, name)
                for meta in work["alias_meta"]:
                    self.assertIn(meta["alias_source"], rio.AUTO_ALIAS_SOURCES)
                    self.assertIn(
                        meta["alias_confidence"], ("high", "medium", "low")
                    )
                    self.assertFalse(rio.is_generic_alias(meta["alias"]))

    def test_roster_not_run_and_zero_hits(self) -> None:
        for name in SCHOLARS:
            summary = self.summaries[name]
            manifest = self.manifests[name]
            self.assertEqual(summary["roster"]["status"], "not_run", name)
            self.assertEqual(summary["roster"]["hits"], 0, name)
            self.assertEqual(
                (manifest.get("inputs") or {}).get("roster_size"), 0, name
            )

    def test_report_numbers_match_evidence(self) -> None:
        for name in SCHOLARS:
            out = OUT / name
            finding = _load(out / "evidence_finding.json")
            estimation = _load(out / "evidence_estimation.json")
            manifest = self.manifests[name]
            counts = manifest.get("counts") or {}
            totals = (manifest.get("summary") or {}).get("totals") or {}
            self.assertEqual(
                counts["finding_evidence"], len(finding["evidence_rows"]), name
            )
            self.assertEqual(
                counts["estimation_evidence"], len(estimation["evidence_rows"]), name
            )
            self.assertEqual(
                totals["evidence_rows"],
                len(finding["evidence_rows"]) + len(estimation["evidence_rows"]),
                name,
            )
            self.assertTrue(self.summaries[name]["pipeline"]["report_numbers_match"], name)
            report = (out / "report.md").read_text(encoding="utf-8")
            self.assertIn(f"**{totals['evidence_rows']}**", report, name)

    def test_total_evidence_and_positive(self) -> None:
        total_evidence = sum(
            self.summaries[name]["pipeline"]["evidence_total"] for name in SCHOLARS
        )
        total_positive = sum(
            self.summaries[name]["pipeline"]["positive"] for name in SCHOLARS
        )
        self.assertGreaterEqual(total_evidence, 15)
        self.assertGreaterEqual(total_positive, 1)

    def test_failure_stage_is_recorded_honestly(self) -> None:
        # 俞凯的 MMAR 因 S2 429/无被引缓存导致 frame 为空；不隐藏。
        kaiyu = self.summaries["kaiyu"]["pipeline"]["by_work"]
        self.assertIn("MMAR", kaiyu)
        self.assertEqual(kaiyu["MMAR"]["selected"], 0)


class TestFrozenEvidence(unittest.TestCase):
    def test_frozen_sha256_unchanged(self) -> None:
        expected = _load(FROZEN_FIXTURE)
        self.assertGreaterEqual(len(expected), 10)
        for rel_path, digest in expected.items():
            path = (ROOT / rel_path).resolve()
            self.assertTrue(path.exists(), rel_path)
            self.assertEqual(_sha256(path), digest, rel_path)


if __name__ == "__main__":
    unittest.main()
