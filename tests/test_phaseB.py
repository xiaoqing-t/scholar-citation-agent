"""Phase B 验收：3 位学者 roster 自动候选、分层合同、0 命中口径、冻结证据不变。"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseB"
SCHOLARS = ("chenlu", "kaiyu", "wangrui")
FROZEN_FIXTURE = ROOT / "tests" / "frozen_sha256.json"
REQUIRED_FIELDS = (
    "name",
    "aliases",
    "orcid",
    "institution",
    "honor_type",
    "tier",
    "source_url",
    "year",
    "verification_status",
    "discovered_via",
    "matched_citing_papers",
    "confidence",
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhaseBRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = {
            name: _load(OUT / name / "roster_candidates.json")
            for name in SCHOLARS
        }

    def test_outputs_exist(self) -> None:
        for name in SCHOLARS:
            self.assertTrue((OUT / name / "roster_candidates.json").exists(), name)
            self.assertTrue((OUT / name / "review.md").exists(), name)
        self.assertTrue((OUT / "transferability.md").exists())

    def test_candidates_and_tiers_are_counted(self) -> None:
        for name in SCHOLARS:
            data = self.data[name]
            self.assertGreater(data["candidate_count"], 0, name)
            self.assertEqual(
                data["candidate_count"], len(data["candidates"]), name
            )
            self.assertEqual(
                sum(data["tier_counts"].values()), data["candidate_count"], name
            )
            for tier in ("T1", "T2", "T3", "candidate"):
                self.assertIn(tier, data["tier_counts"], name)

    def test_required_fields_and_traceability(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                for field in REQUIRED_FIELDS:
                    self.assertIn(field, candidate, f"{name}/{candidate.get('name')}")
                papers = candidate["matched_citing_papers"]
                self.assertTrue(papers, f"{name}/{candidate['name']}")
                for paper in papers:
                    self.assertTrue(
                        paper.get("title") or paper.get("paper_group_id"),
                        f"{name}/{candidate['name']}",
                    )
                    self.assertIn(paper.get("source"), {
                        "evidence_finding", "evidence_estimation", "screen_rows"
                    })

    def test_t1_t2_have_source_url_and_year(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                if candidate["tier"] in {"T1", "T2"}:
                    self.assertTrue(candidate["source_url"], f"{name}/{candidate['name']}")
                    self.assertIsNotNone(candidate["year"], f"{name}/{candidate['name']}")

    def test_t3_does_not_write_fellow_or_academician(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                if candidate["tier"] == "T3":
                    honor = candidate["honor_type"]
                    self.assertNotIn("Fellow", honor, f"{name}/{candidate['name']}")
                    self.assertNotIn("fellow", honor, f"{name}/{candidate['name']}")
                    self.assertNotIn("院士", honor, f"{name}/{candidate['name']}")
                    self.assertTrue(candidate["source_url"], f"{name}/{candidate['name']}")

    def test_t1_t2_only_with_verified_status(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                if candidate["tier"] in {"T1", "T2"}:
                    self.assertEqual(
                        candidate["verification_status"],
                        "verified_official_list",
                        f"{name}/{candidate['name']}",
                    )

    def test_official_list_probes_record_403(self) -> None:
        probes = self.data["chenlu"]["official_list_probes"]
        by_id = {p["id"]: p for p in probes}
        self.assertEqual(by_id["acm_fellows"]["status"], 403)
        self.assertEqual(by_id["ieee_fellows"]["entries"], 0)
        self.assertIn("JS", by_id["ieee_fellows"]["note"])
        self.assertGreater(by_id["acl_fellows"]["entries"], 0)
        self.assertGreater(by_id["cae_academicians"]["entries"], 0)

    def test_review_writes_zero_hit_disclaimer(self) -> None:
        for name in SCHOLARS:
            review = (OUT / name / "review.md").read_text(encoding="utf-8")
            self.assertIn("0 命中", review, name)
            self.assertIn("不等于", review, name)
            self.assertIn("本次未检索到", review, name)
            for probe in self.data[name]["official_list_probes"]:
                if probe["status"] == 403:
                    self.assertIn(probe["id"], review, name)


class TestNoManualRoster(unittest.TestCase):
    def test_no_manual_roster_file_or_input(self) -> None:
        forbidden = [
            ROOT / "configs" / "roster_phaseB.json",
            ROOT / "configs" / "roster_auto.json",
            OUT / "roster_input.json",
        ]
        for path in forbidden:
            self.assertFalse(path.exists(), str(path))
        for name in SCHOLARS:
            data = _load(OUT / name / "roster_candidates.json")
            self.assertNotIn("roster_path", data)
            self.assertNotIn("manual_roster", data)
            # 输入只来自 frames，输出候选全部有施引论文溯源。
            self.assertIn("phaseA2", data["source_frames_dir"].replace("\\", "/"))

    def test_transferability_table(self) -> None:
        text = (OUT / "transferability.md").read_text(encoding="utf-8")
        for name in ("陈露", "俞凯", "王瑞"):
            self.assertIn(name, text)
        self.assertIn("候选作者数", text)
        self.assertIn("T1", text)
        self.assertIn("T2", text)
        self.assertIn("T3", text)
        self.assertIn("source_url", text)


class TestFrozenEvidenceUnchanged(unittest.TestCase):
    def test_frozen_sha256_unchanged(self) -> None:
        expected = _load(FROZEN_FIXTURE)
        self.assertGreaterEqual(len(expected), 10)
        for rel_path, digest in expected.items():
            path = (ROOT / rel_path).resolve()
            self.assertTrue(path.exists(), rel_path)
            self.assertEqual(_sha256(path), digest, rel_path)


if __name__ == "__main__":
    unittest.main()
