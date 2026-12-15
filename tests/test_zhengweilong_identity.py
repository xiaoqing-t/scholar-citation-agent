"""Phase C 身份门：S2 author 3108302 accepted，50010663 rejected。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from phasec import (  # noqa: E402
    STATUS_ACCEPTED,
    STATUS_REJECTED,
    gate_s2_author,
    orcid_overlap,
    resolve_phasec_identity,
)
from run_input_only import load_input  # noqa: E402

SCHOLAR = {
    "name": "郑伟龙",
    "name_en": "Wei-Long Zheng",
    "institution": "上海交通大学",
    "orcid": "0000-0002-9474-6369",
    "homepage": "https://weilongzheng.github.io/",
    "s2_author_id": "3108302",
    "rejected_author_ids": ["50010663"],
}
ORCID = "0000-0002-9474-6369"
ORCID_RECORD = {
    "person": {
        "name": {
            "given-names": {"value": "Wei-Long"},
            "family-name": {"value": "Zheng"},
        }
    },
    "activities-summary": {
        "employments": {
            "affiliation-group": [
                {
                    "summaries": [
                        {
                            "employment-summary": {
                                "organization": {"name": "Shanghai Jiao Tong University"},
                                "role-title": "Associate Professor",
                            }
                        }
                    ]
                }
            ]
        }
    },
}

BCI_PAPER = {
    "paperId": "p1",
    "title": "Identifying Stable Patterns over Time for Emotion Recognition from EEG",
    "abstract": "We study EEG-based emotion recognition and affective computing.",
    "year": 2019,
    "venue": "IEEE Transactions on Affective Computing",
    "citationCount": 938,
    "externalIds": {"DOI": "10.1109/TAFFC.2017.2712143"},
    "openAccessPdf": {"url": "https://arxiv.org/pdf/1601.02197", "status": "GREEN"},
}
PLANT_PAPER = {
    "paperId": "p2",
    "title": "Kaempferol 3-O-Rutinoside from Tetrastigma hemsleyanum",
    "abstract": "A flavone from plant material; antioxidant activity in vitro.",
    "year": 2024,
    "venue": "Molecules",
    "citationCount": 12,
    "externalIds": {"DOI": "10.3390/molecules29071641"},
    "openAccessPdf": {},
}


class FakeStore:
    """只实现 get_json；不触网。"""

    def __init__(self, profiles, papers):
        self.profiles = profiles
        self.papers = papers
        self.calls = []

    def get_json(self, source, path, params=None, *, allow_404=True, max_retries=2, timeout=90):
        self.calls.append((source, path))
        if source == "orcid":
            return ORCID_RECORD, {"status": 200}, "", False
        if source == "crossref" and path == "/works":
            return {
                "message": {
                    "items": [
                        {"DOI": "10.1109/TAFFC.2017.2712143"},
                        {"DOI": "10.1088/1741-2552/aa5a98"},
                    ]
                }
            }, {"status": 200}, "", False
        if source == "s2" and path.startswith("/author/") and path.endswith("/papers"):
            author_id = path.split("/")[2]
            return {"data": self.papers.get(author_id, [])}, {"status": 200}, "", False
        if source == "s2" and path.startswith("/author/"):
            author_id = path.split("/")[2]
            return self.profiles.get(author_id), {"status": 200}, "", False
        return None, {"status": 404}, "", False


class IdentityGateTest(unittest.TestCase):
    def test_3108302_accepted_with_orcid_overlap(self):
        profile = {
            "authorId": "3108302",
            "name": "Wei-Long Zheng",
            "paperCount": 142,
            "citationCount": 10826,
            "hIndex": 44,
        }
        item = gate_s2_author(
            profile=profile,
            papers=[BCI_PAPER, dict(BCI_PAPER, title="EEG emotion recognition")],
            scholar=SCHOLAR,
            expected_author_id="3108302",
            crossref_dois={"10.1109/taffc.2017.2712143"},
            orcid_record=ORCID_RECORD,
            orcid_name="Wei-Long Zheng",
        )
        self.assertEqual(item["status"], STATUS_ACCEPTED)
        self.assertTrue(item["orcid_overlap"]["matched"])
        self.assertGreaterEqual(item["orcid_overlap"]["overlap"], 1)
        self.assertTrue(item["name_match"])

    def test_50010663_rejected_as_different_person(self):
        profile = {
            "authorId": "50010663",
            "name": "Wei-Long Zheng",
            "paperCount": 26,
            "citationCount": 829,
            "hIndex": 12,
        }
        item = gate_s2_author(
            profile=profile,
            papers=[PLANT_PAPER],
            scholar=SCHOLAR,
            expected_author_id="3108302",
            crossref_dois={"10.1109/taffc.2017.2712143"},
            orcid_record=ORCID_RECORD,
            orcid_name="Wei-Long Zheng",
        )
        self.assertEqual(item["status"], STATUS_REJECTED)
        self.assertFalse(item["author_id_match"])
        self.assertFalse(item["orcid_overlap"]["matched"])

    def test_orcid_overlap_requires_shared_doi(self):
        matched = orcid_overlap([BCI_PAPER], {"10.1109/taffc.2017.2712143"})
        missed = orcid_overlap([PLANT_PAPER], {"10.1109/taffc.2017.2712143"})
        self.assertTrue(matched["matched"])
        self.assertFalse(missed["matched"])

    def test_s2_route_resolves_without_openalex(self):
        store = FakeStore(
            profiles={
                "3108302": {
                    "authorId": "3108302",
                    "name": "Wei-Long Zheng",
                    "paperCount": 142,
                    "citationCount": 10826,
                    "hIndex": 44,
                },
                "50010663": {
                    "authorId": "50010663",
                    "name": "Wei-Long Zheng",
                    "paperCount": 26,
                    "citationCount": 829,
                    "hIndex": 12,
                },
            },
            papers={"3108302": [BCI_PAPER], "50010663": [PLANT_PAPER]},
        )
        identity = resolve_phasec_identity(store, SCHOLAR, offline=False)
        self.assertEqual(identity["status"], "resolved")
        self.assertEqual(identity["route"], "s2_author_id")
        self.assertEqual(identity["accepted_ids"], ["3108302"])
        self.assertIn("50010663", identity["rejected_ids"])
        statuses = {item["id"]: item["status"] for item in identity["author_id_audit"]}
        self.assertEqual(statuses["3108302"], STATUS_ACCEPTED)
        self.assertEqual(statuses["50010663"], STATUS_REJECTED)
        self.assertFalse(any(source == "openalex" for source, _ in store.calls))

    def test_input_contract_accepts_s2_author_id(self):
        path = ROOT / "configs" / "input_zhengweilong.json"
        normalized, meta = load_input(path)
        self.assertEqual(normalized["scholar"]["s2_author_id"], "3108302")
        self.assertEqual(normalized["scholar"]["rejected_author_ids"], ["50010663"])
        self.assertEqual(meta["manual_config_items"], 0)


if __name__ == "__main__":
    unittest.main()
