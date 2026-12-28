import unittest
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from prestige.recheck import DEFAULT_CACHE, DIRECTORIES, Sources, check, load


class RecheckTests(unittest.TestCase):
    def setUp(self):
        self.src = Sources(DEFAULT_CACHE, True, 0)
        self.directory = [p for u in DIRECTORIES for p in self.src.get(u)]

    def tearDown(self):
        self.assertEqual(self.src.calls, 0)

    def case(self, group="kaiyu", eid="F047", audit=None, **updates):
        out = ROOT / "out" / "phaseF" / group
        rows = load(out / "evidence_finding.json")["evidence_rows"]
        row = next(r for r in rows if r["evidence_id"] == eid)
        row.update(updates)
        config = load(out / "config_auto.json")
        work = next(w for w in config["seed_works"] if w["work_key"] == row["work_key"])
        return check(row, work, self.directory, self.src, audit, {}, config["scholar"]["name_en"])

    def test_pdf_fallback(self):
        case = self.case()
        self.assertEqual(case["status"], "verified_team")
        self.assertEqual(case["matches"][0]["author"], "Mark J. F. Gales")
        self.assertIn("https://arxiv.org/pdf/2507.19374", self.src.used)

    def test_html_affiliation(self):
        case = self.case("wangrui", "F004")
        self.assertEqual(case["status"], "verified_team")
        self.assertEqual(case["matches"][0]["honors"], ["MacArthur Fellow"])

    def test_missing_affiliation(self):
        self.src.records["https://arxiv.org/pdf/2507.19374"] = None
        self.assertEqual(self.case()["status"], "unresolved")

    def test_ambiguous_initials(self):
        self.src.get("https://arxiv.org/abs/2507.19374")["authors"].append("Michael Gales")
        self.assertEqual(self.case()["status"], "unresolved")

    def test_conflicting_affiliation(self):
        aff = self.src.get("https://arxiv.org/html/2509.25454")["aff"]
        aff["Yejin Choi"] = ["Other University"]
        self.assertEqual(self.case("wangrui", "F004")["status"], "unresolved")
        self.assertNotIn("https://arxiv.org/pdf/2509.25454", self.src.used)

    def test_wrong_citation(self):
        self.assertEqual(self.case(target_ref_id="bib.other")["status"], "unresolved")

    def test_quote_not_in_paper(self):
        ref = self.src.get("https://arxiv.org/html/2507.19374")["references"]["bib.bib20"]
        ref["contexts"] = []
        self.assertEqual(self.case()["status"], "unresolved")

    def test_no_automatic_upgrade(self):
        self.assertEqual(self.case(audit={"status":"uncertain","gold_polarity":"positive"})["status"], "stop")
        self.assertEqual(self.case(primary_impact_type="comparison")["status"], "stop")
        self.assertEqual(self.case(source_set="estimation")["status"], "stop")
        self.assertEqual(self.case(needs_review=True)["status"], "stop")


if __name__ == "__main__":
    unittest.main()
