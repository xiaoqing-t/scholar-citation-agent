"""Phase B.1 验收：3 位重跑、同名消歧、中文桥接留痕、冻结证据不变。"""

from __future__ import annotations

import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseB1"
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
    "match_basis",
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class TestPhaseB1Runs(unittest.TestCase):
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

    def test_candidate_and_tier_counts(self) -> None:
        for name in SCHOLARS:
            data = self.data[name]
            self.assertGreater(data["candidate_count"], 0, name)
            self.assertEqual(
                data["candidate_count"], len(data["candidates"]), name
            )
            self.assertEqual(
                sum(data["tier_counts"].values()), data["candidate_count"], name
            )

    def test_required_fields_and_traceability(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                for field in REQUIRED_FIELDS:
                    self.assertIn(field, candidate, f"{name}/{candidate.get('name')}")
                self.assertTrue(
                    candidate["matched_citing_papers"],
                    f"{name}/{candidate['name']}",
                )

    def test_t1_t2_have_source_url_year_match_basis(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                if candidate["tier"] in {"T1", "T2"}:
                    self.assertTrue(
                        candidate["source_url"], f"{name}/{candidate['name']}"
                    )
                    self.assertIsNotNone(
                        candidate["year"], f"{name}/{candidate['name']}"
                    )
                    self.assertTrue(
                        candidate["match_basis"], f"{name}/{candidate['name']}"
                    )

    def test_t3_never_writes_fellow_or_academician(self) -> None:
        for name in SCHOLARS:
            for candidate in self.data[name]["candidates"]:
                if candidate["tier"] == "T3":
                    honor = candidate["honor_type"]
                    self.assertNotIn("Fellow", honor)
                    self.assertNotIn("fellow", honor)
                    self.assertNotIn("院士", honor)
                    self.assertTrue(candidate["source_url"])

    def test_no_manual_roster(self) -> None:
        forbidden = [
            ROOT / "configs" / "roster_phaseB1.json",
            ROOT / "configs" / "roster_auto.json",
            OUT / "roster_input.json",
        ]
        for path in forbidden:
            self.assertFalse(path.exists(), str(path))
        for name in SCHOLARS:
            data = self.data[name]
            self.assertNotIn("roster_path", data)
            self.assertNotIn("manual_roster", data)
            self.assertIn("phaseA2", data["source_frames_dir"].replace("\\", "/"))


class TestDisambiguationOutcome(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = {
            name: _load(OUT / name / "roster_candidates.json")
            for name in SCHOLARS
        }

    def _find(self, scholar: str, target: str) -> dict:
        for candidate in self.data[scholar]["candidates"]:
            if candidate["name"] == target:
                return candidate
        self.fail(f"{target} not found in {scholar}")

    def test_michael_jordan_upgraded_by_citer_affiliation(self) -> None:
        jordan = self._find("wangrui", "Michael I. Jordan")
        self.assertEqual(jordan["tier"], "T2")
        self.assertEqual(jordan["identity_status"], "citer_affiliation_match")
        self.assertEqual(jordan["year"], 2002)
        self.assertIn("施引论文机构对齐", jordan["match_basis"])
        evidence = [
            paper
            for paper in jordan["matched_citing_papers"]
            if paper.get("citer_lookup") == "found"
        ]
        self.assertTrue(evidence)
        self.assertIn("University of California, Berkeley",
                      evidence[0].get("citer_institutions") or [])
        self.assertTrue(evidence[0].get("citer_aligned"))

    def test_min_zhang_stays_rejected_on_soochow(self) -> None:
        for scholar in SCHOLARS:
            matches = [
                c for c in self.data[scholar]["candidates"]
                if c["name"] == "Min Zhang"
            ]
            for candidate in matches:
                self.assertFalse(candidate["candidate"], scholar)
                self.assertEqual(candidate["tier"], "candidate", scholar)
                citer = candidate.get("citer_disambiguation") or {}
                self.assertTrue(citer.get("attempted"), scholar)
                self.assertFalse(citer.get("resolved"), scholar)

    def test_jie_tang_stays_rejected_without_institution(self) -> None:
        jie = self._find("chenlu", "Jie Tang")
        self.assertFalse(jie["candidate"])
        citer = jie.get("citer_disambiguation") or {}
        self.assertTrue(citer.get("attempted"))
        self.assertFalse(citer.get("resolved"))
        self.assertIn("未取到", citer.get("reason") or "")

    def test_at_least_one_target_has_match_basis(self) -> None:
        targets = []
        for scholar in SCHOLARS:
            for candidate in self.data[scholar]["candidates"]:
                if candidate["name"] in {
                    "Min Zhang",
                    "Michael I. Jordan",
                    "Jie Tang",
                } and candidate["tier"] in {"T1", "T2"}:
                    targets.append(candidate)
        self.assertTrue(targets, "至少一个重点候选应升到 T1/T2")
        for candidate in targets:
            self.assertTrue(candidate["source_url"])
            self.assertIsNotNone(candidate["year"])
            self.assertTrue(candidate["match_basis"])


class TestChineseBridgeRecord(unittest.TestCase):
    def test_chinese_bridge_summary_is_recorded(self) -> None:
        for scholar in SCHOLARS:
            data = _load(OUT / scholar / "roster_candidates.json")
            summary = data.get("chinese_bridge_summary") or {}
            self.assertGreater(summary.get("chinese_entries_indexed", 0), 0, scholar)
            self.assertIsInstance(summary.get("pypinyin_available"), bool, scholar)
            self.assertTrue(summary.get("method"), scholar)
            # 成功或失败都必须留痕：alternatives 或中文名检索至少有一个尝试记录。
            probe = summary.get("openalex_chinese_search") or {}
            self.assertTrue(
                summary.get("openalex_alternatives_available")
                or probe.get("attempted"),
                scholar,
            )
            if summary.get("verified", 0) == 0:
                self.assertNotIn("verified", summary.get("status_counts") or {})

    def test_review_documents_disambiguation_and_bridge(self) -> None:
        for scholar in SCHOLARS:
            review = (OUT / scholar / "review.md").read_text(encoding="utf-8")
            self.assertIn("同名消歧", review, scholar)
            self.assertIn("中文院士桥接", review, scholar)
            self.assertIn("0 命中", review, scholar)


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
