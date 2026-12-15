"""Phase A.1：soft-diverse 代表作选择 + S2 429 降级后的 3 位重跑验收。"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseA1"
SCHOLARS = ("chenlu", "kaiyu", "wangrui")
FROZEN_FIXTURE = ROOT / "tests" / "frozen_sha256.json"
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


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhaseA1Runs(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.summaries = {}
        cls.configs = {}
        cls.frames = {}
        for name in SCHOLARS:
            out = OUT / name
            cls.summaries[name] = _load(out / "phaseA_summary.json")
            cls.configs[name] = _load(out / "config_auto.json")
            cls.frames[name] = _load(out / "frames.json")["frames"]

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

    def test_selection_rule_is_soft_diverse(self) -> None:
        for name in SCHOLARS:
            config = self.configs[name]
            self.assertEqual(len(config["seed_works"]), 3, name)
            for work in config["seed_works"]:
                self.assertEqual(
                    work["selection_rule"], "auto_top_cited_soft_diverse", name
                )
                self.assertIn(
                    work.get("type"), ("method", "model", "dataset", "benchmark", "survey")
                )
                self.assertIsInstance(work.get("selection_score"), (int, float))
                self.assertTrue(work["selection_reason"], name)
            audit = config["bootstrap"]["selection_audit"]
            self.assertEqual(audit["rule"], "auto_top_cited_soft_diverse")
            self.assertEqual(audit["soft_replace_ratio"], 0.75)

    def test_kaiyu_has_at_least_two_method_or_model(self) -> None:
        works = self.configs["kaiyu"]["seed_works"]
        method_like = [work for work in works if work.get("type") in ("method", "model")]
        self.assertGreaterEqual(len(method_like), 2, [w["work_key"] for w in works])
        keys = {work["work_key"] for work in works}
        # 俞凯：VDCNN / LGESQL 不再被 WebSRC/MMAR 挤掉。
        self.assertIn("very-deep-CNN", keys)
        self.assertIn("LGESQL", keys)

    def test_chenlu_lgesql_is_explained_if_absent(self) -> None:
        config = self.configs["chenlu"]
        keys = {work["work_key"] for work in config["seed_works"]}
        review = (OUT / "chenlu" / "auto_config_review.md").read_text(encoding="utf-8")
        self.assertIn("LGESQL", review)
        if "LGESQL" not in keys:
            # 必须能指出 LGESQL 的全局排名与被谁挡在 top 3 之外。
            audit = config["bootstrap"]["selection_audit"]
            not_selected = audit["not_selected_in_pool"]
            lgesql = next(
                item for item in not_selected if item["title"].startswith("LGESQL")
            )
            self.assertGreater(lgesql["global_rank"], 3)
            self.assertIn("未入选", review)

    def test_frame_empty_is_recorded(self) -> None:
        for name in SCHOLARS:
            for frame in self.frames[name]:
                if frame.get("frame_empty"):
                    self.assertTrue(
                        frame.get("frame_empty_reason"), f"{name}/{frame['work_key']}"
                    )
                    self.assertEqual(frame.get("selected"), 0)
                else:
                    self.assertFalse(frame.get("frame_empty_reason"))
            summary = self.summaries[name]
            self.assertEqual(
                summary["pipeline"]["frame_empty"], bool(summary["pipeline"]["frames_empty"])
            )
        # 俞凯 MMAR：本轮纯被引前三不含 MMAR，因此没有它的 frame；
        # 用单独探针验证 429 重试/OpenAlex 降级可用，且不静默。
        mmar = next(
            (f for f in self.frames["kaiyu"] if f["work_key"] == "MMAR"), None
        )
        probe = _load(OUT / "kaiyu" / "mmar_429_probe.json")
        if mmar is None:
            self.assertGreater(probe["entries_count"], 0)
            self.assertFalse(probe["frame_empty"])
        elif mmar.get("frame_empty"):
            self.assertTrue(mmar.get("frame_empty_reason"))
        else:
            self.assertGreater(mmar.get("N_frame", 0), 0)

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
