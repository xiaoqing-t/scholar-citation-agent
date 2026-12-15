"""Phase A.2：author id 身份质量门（离线、可复现）。"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import bootstrap_config as bc
import run_input_only as rio
from sources.cache import CacheStore

ROOT = Path(__file__).resolve().parent.parent
DEMO_CACHE = ROOT.parent / "scholar_cite_agent_v2" / "cache"
INPUTS = {
    "chenlu": ROOT / "configs" / "input_chenlu.json",
    "kaiyu": ROOT / "configs" / "input_kaiyu.json",
    "wangrui": ROOT / "configs" / "input_wangrui.json",
}


def _build_gate(name: str):
    input_doc, _meta = rio.load_input(INPUTS[name])
    scholar = input_doc["scholar"]
    store = CacheStore(
        v3_dir=ROOT / "cache",
        demo_dir=DEMO_CACHE if DEMO_CACHE.exists() else None,
        allow_network=False,
        mailto="citation-demo@example.com",
    )
    identity = rio.resolve_identity(store, scholar, offline=True)
    works, _report, works_by_author = rio.collect_works(
        store, identity, scholar, offline=True
    )
    enrich = bc._fetch_abstracts_and_topics(store, works[:30], offline=True)
    if works[30:80]:
        enrich.update(
            bc._fetch_abstracts_and_topics(store, works[30:80], offline=True)
        )
    gate = rio.build_identity_gate(
        scholar=scholar,
        identity=identity,
        works_by_author=works_by_author,
        enrich=enrich,
    )
    return scholar, works, enrich, gate


class TestAuthorIdStatuses(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.scholar, cls.works, cls.enrich, cls.gate = _build_gate("chenlu")
        cls.status = {
            item["id"]: item["status"] for item in cls.gate["author_id_audit"]
        }

    def test_chenlu_dirty_id_is_not_accepted(self) -> None:
        # A5101471992 = 河海/华中科大的水文学 Lu Chen，必须 rejected 或 suspect。
        self.assertIn(self.status["A5101471992"], {"rejected", "suspect"})

    def test_chenlu_sjtu_id_is_accepted(self) -> None:
        self.assertEqual(self.status["A5100432108"], "suspect")

    def test_chenlu_medical_logistics_ids_are_not_accepted(self) -> None:
        # A5100432093（Kunming/Anhui Medical 等）与 A5101046520（BIT/Xijing）
        # 只说“同名”，不能直接接受。
        self.assertIn(self.status["A5100432093"], {"suspect", "rejected"})
        self.assertIn(self.status["A5101046520"], {"suspect", "rejected"})

    def test_audit_has_evidence_for_every_id(self) -> None:
        self.assertEqual(len(self.gate["author_id_audit"]), 5)
        for item in self.gate["author_id_audit"]:
            for key in (
                "status",
                "reasons",
                "institutions",
                "top_topics",
                "accepted_works",
            ):
                self.assertIn(key, item)
            self.assertTrue(item["reasons"])
            self.assertIsInstance(item["accepted_works"], list)

    def test_hydrology_work_is_rejected_by_work_gate(self) -> None:
        hydrology = next(
            work
            for work in self.works
            if str(work.get("display_name") or "").startswith(
                "Deriving scaling factors"
            )
        )
        accepted, audit, _counts = rio.gate_works(
            works=[hydrology],
            scholar=self.scholar,
            enrich=self.enrich,
            gate=self.gate,
        )
        self.assertEqual(accepted, [])
        self.assertEqual(audit[0]["status"], "rejected")
        self.assertTrue(audit[0]["work_rejected_reason"])
        self.assertIn(
            audit[0]["code"], {"affiliation_mismatch", "topic_outlier"}
        )

    def test_lgesql_survives_even_though_source_id_is_rejected(self) -> None:
        lgesql = next(
            work
            for work in self.works
            if str(work.get("display_name") or "").startswith("LGESQL")
        )
        accepted, audit, _counts = rio.gate_works(
            works=[lgesql],
            scholar=self.scholar,
            enrich=self.enrich,
            gate=self.gate,
        )
        self.assertEqual(len(accepted), 1)
        self.assertEqual(audit[0]["status"], "accepted")
        self.assertEqual(audit[0]["code"], "ok_work_affiliation")


class TestKaiyuIdentity(unittest.TestCase):
    def test_kaiyu_author_id_accepted(self) -> None:
        _scholar, _works, _enrich, gate = _build_gate("kaiyu")
        status = {item["id"]: item["status"] for item in gate["author_id_audit"]}
        self.assertEqual(status["A5043098653"], "accepted")


class TestFallbackIdentity(unittest.TestCase):
    def _scholar(self) -> dict:
        return {
            "name": "陈露",
            "name_en": "Lu Chen",
            "institution": "上海交通大学",
            "orcid": "",
            "author_ids": ["A0000000001"],
        }

    def test_ambiguous_fallback_stops_without_selecting(self) -> None:
        candidates = [
            {
                "id": "https://openalex.org/A100",
                "display_name": "Lu Chen",
                "orcid": "",
                "works_count": 10,
                "cited_by_count": 100,
                "last_known_institutions": [
                    {"display_name": "Shanghai Jiao Tong University"}
                ],
            },
            {
                "id": "https://openalex.org/A200",
                "display_name": "Lu Chen",
                "orcid": "",
                "works_count": 8,
                "cited_by_count": 80,
                "last_known_institutions": [
                    {"display_name": "Shanghai Jiao Tong University"}
                ],
            },
        ]
        with mock.patch.object(
            bc, "_search_author_candidates", return_value=(candidates, {})
        ):
            result = rio.fallback_identity_search(
                None, self._scholar(), offline=True
            )
        self.assertEqual(result["status"], "ambiguous_identity")
        self.assertTrue(result["needs_manual_choice"])
        self.assertIsNone(result["selected"])
        self.assertEqual(len(result["candidates"]), 2)
        for candidate in result["candidates"]:
            self.assertEqual(candidate["name"], "Lu Chen")
            self.assertTrue(candidate["institutions"])

    def test_not_found_fallback_reports_author_not_found(self) -> None:
        with mock.patch.object(
            bc, "_search_author_candidates", return_value=([], {})
        ):
            result = rio.fallback_identity_search(
                None, self._scholar(), offline=True
            )
        self.assertEqual(result["status"], "author_not_found")
        self.assertIsNone(result["selected"])


if __name__ == "__main__":
    unittest.main()
