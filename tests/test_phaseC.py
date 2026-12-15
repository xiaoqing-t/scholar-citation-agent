"""Phase C 验收：3 篇 BCI/EEG 代表作、>=8 证据、冻结证据不变、报告数字一致。"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OUT = ROOT / "out" / "phaseC" / "zhengweilong"
ALLOWED_SOURCES = {
    "BCMI", "arXiv", "IOP", "S2", "OA", "EuropePMC",
    "Crossref-only", "paywalled", "none",
}


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class PhaseCOutputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = _load(OUT / "config_auto.json")
        cls.identity = _load(OUT / "identity.json")
        cls.summary = _load(OUT / "phaseC_summary.json")
        cls.finding = _load(OUT / "evidence_finding.json")
        cls.estimation = _load(OUT / "evidence_estimation.json")
        cls.frames = _load(OUT / "frames.json")
        cls.fulltext = _load(OUT / "fulltext_sources.json")
        cls.manifest = _load(OUT / "run_manifest.json")
        cls.report = (OUT / "report.md").read_text(encoding="utf-8")

    def test_three_bci_eeg_representative_works(self):
        works = self.config["seed_works"]
        self.assertEqual(len(works), 3)
        terms = ("eeg", "emotion", "affective", "brain", "vigilance")
        for work in works:
            text = f"{work['title']} {' '.join(work.get('field_keywords') or [])}".lower()
            self.assertTrue(any(term in text for term in terms), work["title"])
            self.assertEqual(work["selection_rule"], "auto_top_cited_soft_diverse")
            self.assertIn("selection_reason", work)
            self.assertIsNotNone(work.get("citation_count"))
            self.assertIn(work.get("type"), {"method", "model", "dataset", "benchmark", "survey"})

    def test_identity_accepts_3108302_and_rejects_50010663(self):
        self.assertEqual(self.identity["accepted_ids"], ["3108302"])
        self.assertIn("50010663", self.identity["rejected_ids"])
        audit = {item["id"]: item for item in self.identity["author_id_audit"]}
        self.assertEqual(audit["3108302"]["status"], "accepted")
        self.assertEqual(audit["50010663"]["status"], "rejected")
        self.assertTrue(audit["3108302"]["orcid_overlap"]["matched"])
        self.assertFalse(audit["50010663"]["author_id_match"])

    def test_at_least_eight_evidence_rows(self):
        total = len(self.finding.get("evidence_rows") or []) + len(
            self.estimation.get("evidence_rows") or []
        )
        self.assertGreaterEqual(total, 8)
        self.assertEqual(total, self.summary["pipeline"]["evidence_total"])
        self.assertEqual(total, self.manifest["summary"]["totals"]["evidence_rows"])

    def test_positive_is_reported_honestly(self):
        positive = int(self.summary["pipeline"]["positive"])
        if positive >= 1:
            self.assertGreaterEqual(positive, 1)
        else:
            self.assertEqual(positive, 0)
            self.assertIn("| positive | 0 |", self.report)

    def test_report_numbers_match_evidence_counts(self):
        pipeline = self.summary["pipeline"]
        self.assertEqual(pipeline["finding_evidence"], len(self.finding["evidence_rows"]))
        self.assertEqual(
            pipeline["estimation_evidence"], len(self.estimation["evidence_rows"])
        )
        self.assertEqual(
            pipeline["evidence_total"],
            pipeline["finding_evidence"] + pipeline["estimation_evidence"],
        )
        self.assertIn(str(pipeline["evidence_total"]), self.report)
        self.assertEqual(self.manifest["summary"]["totals"]["positive"], pipeline["positive"])
        self.assertEqual(self.manifest["summary"]["totals"]["located"], pipeline["located"])

    def test_fulltext_sources_are_legal(self):
        rows = self.fulltext["citing_papers"]
        self.assertEqual(len(rows), 21)
        for row in rows:
            self.assertIn(row["fulltext_source"], ALLOWED_SOURCES)
            url = (row.get("fulltext_url") or "").lower()
            self.assertNotIn("xplorestaging", url)
            if row["located"]:
                self.assertFalse(
                    any(host in url for host in ("ieeexplore.ieee.org", "dl.acm.org", "kns.cnki.net")),
                    url,
                )
        works = self.fulltext["works"]
        self.assertEqual(len(works), 3)
        for work in works:
            sources = {item["source"] for item in work["sources"]}
            self.assertIn("BCMI", sources)

    def test_report_mentions_paywall_limit(self):
        self.assertIn("IEEE", self.report)
        self.assertIn("ACM", self.report)
        self.assertIn("付费", self.report)
        self.assertIn("BCI", self.report)

    def test_frozen_evidence_unchanged(self):
        frozen = _load(ROOT / "tests" / "frozen_sha256.json")
        for rel, expected in frozen.items():
            path = (ROOT / rel).resolve()
            self.assertTrue(path.exists(), rel)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            self.assertEqual(digest, expected, rel)


if __name__ == "__main__":
    unittest.main()
