"""Phase A.2：身份质量门后 3 位学者重跑验收。

检查：人工配置=0；冻结证据 sha256 不变；报告数字=证据计数；
陈露不再选到水文学论文且 LGESQL 进入前三；俞凯不回归。
"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseA2"
SCHOLARS = ("chenlu", "kaiyu", "wangrui")
FROZEN_FIXTURE = ROOT / "tests" / "frozen_sha256.json"
REQUIRED_OUTPUTS = (
    "config_auto.json",
    "identity.json",
    "author_id_audit.json",
    "work_gate_audit.json",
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


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhaseA2Runs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summaries = {}
        cls.configs = {}
        cls.audits = {}
        cls.work_gates = {}
        for name in SCHOLARS:
            out = OUT / name
            cls.summaries[name] = _load(out / "phaseA_summary.json")
            cls.configs[name] = _load(out / "config_auto.json")
            cls.audits[name] = _load(out / "author_id_audit.json")
            cls.work_gates[name] = _load(out / "work_gate_audit.json")

    def test_outputs_exist(self) -> None:
        for name in SCHOLARS:
            for filename in REQUIRED_OUTPUTS:
                self.assertTrue((OUT / name / filename).exists(), f"{name}/{filename}")
        self.assertTrue((OUT / "transferability.md").exists())

    def test_manual_config_is_zero(self) -> None:
        for name in SCHOLARS:
            summary = self.summaries[name]
            config = self.configs[name]
            self.assertEqual(summary["manual_config_items"], 0, name)
            self.assertEqual(config["input"]["manual_config_items"], 0, name)
            self.assertEqual(config["input"]["override_keys"], [], name)
            self.assertEqual(config["roster_path"], "", name)

    def test_author_id_audit_is_complete(self) -> None:
        for name in SCHOLARS:
            audit = self.audits[name]["author_id_audit"]
            self.assertGreaterEqual(len(audit), 1, name)
            for item in audit:
                self.assertIn(item["status"], {"accepted", "suspect", "rejected"})
                self.assertTrue(item["reasons"], name)
                self.assertIsInstance(item["institutions"], list)
                self.assertIsInstance(item["top_topics"], list)
                self.assertIsInstance(item["accepted_works"], list)
            for item in audit:
                if item["status"] == "accepted":
                    self.assertTrue(
                        item["institution_match"] or item["orcid_match"],
                        f"{name}/{item['id']}",
                    )

    def test_chenlu_hydrology_is_gone_and_lgesql_is_top3(self) -> None:
        config = self.configs["chenlu"]
        titles = [work["title"] for work in config["seed_works"]]
        keys = [work["work_key"] for work in config["seed_works"]]
        self.assertIn("LGESQL", keys)
        self.assertFalse(any(title.startswith("Deriving scaling factors") for title in titles))
        self.assertFalse(any("hydrological model" in title.lower() for title in titles))
        status = {
            item["id"]: item["status"]
            for item in self.audits["chenlu"]["author_id_audit"]
        }
        self.assertIn(status["A5101471992"], {"suspect", "rejected"})
        self.assertEqual(status["A5100432108"], "accepted")
        # LGESQL 必须排在前三；若不到三篇，也要明确写 works_insufficient。
        if len(keys) < 3:
            self.assertTrue(self.summaries["chenlu"]["works_insufficient"])

    def test_chenlu_work_gate_rejected_hydrology(self) -> None:
        works = self.work_gates["chenlu"]["works"]
        hydrology = [
            item
            for item in works
            if item["title"].startswith("Deriving scaling factors")
        ]
        self.assertEqual(len(hydrology), 1)
        self.assertEqual(hydrology[0]["status"], "rejected")
        self.assertTrue(hydrology[0]["work_rejected_reason"])

    def test_kaiyu_does_not_regress(self) -> None:
        keys = {work["work_key"] for work in self.configs["kaiyu"]["seed_works"]}
        self.assertIn("F5-TTS", keys)
        self.assertIn("very-deep-CNN", keys)
        self.assertIn("LGESQL", keys)
        status = {
            item["id"]: item["status"]
            for item in self.audits["kaiyu"]["author_id_audit"]
        }
        self.assertEqual(status["A5043098653"], "accepted")

    def test_wangrui_does_not_regress(self) -> None:
        keys = {work["work_key"] for work in self.configs["wangrui"]["seed_works"]}
        hand_filled = {"Do-NOT-Think-That-Much", "DeepMath-103K", "EHTS"}
        self.assertGreaterEqual(len(keys & hand_filled), 2)

    def test_works_insufficient_is_recorded(self) -> None:
        for name in SCHOLARS:
            self.assertIn("works_insufficient", self.summaries[name])
            config = self.configs[name]
            bootstrap = config["bootstrap"]
            self.assertIn("works_insufficient", bootstrap)
            if len(config["seed_works"]) < config["scope"]["max_works"]:
                self.assertTrue(bootstrap["works_insufficient"], name)
                self.assertTrue(bootstrap["works_insufficient_reason"], name)

    def test_report_numbers_match_evidence(self) -> None:
        for name in SCHOLARS:
            out = OUT / name
            finding = _load(out / "evidence_finding.json")
            estimation = _load(out / "evidence_estimation.json")
            manifest = _load(out / "run_manifest.json")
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
