"""Phase 2a 离线端到端测试：四层抽样、ORCID 身份、random 层真随机。

全部读本地缓存，不联网。
"""

import hashlib
import json
import random
import re
import tempfile
import unittest
from pathlib import Path

import run_phase2
from core.schema import TextStatus, evidence_counts, validate
from sources.cache import cache_key, sha1_text
from sources.openalex import WORK_SELECT
from sources.s2 import S2_CITE_FIELDS


MAILTO = "test@example.com"


def _write_cache(root: Path, name: str, data, status=200):
    root.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(
        json.dumps(
            {
                "meta": {
                    "status": status,
                    "url": "https://example.org/" + name,
                    "fetched_at": "2026-12-09T00:00:00+08:00",
                },
                "data": data,
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _entry(i: int, *, contexts=None, arxiv=None):
    doi = f"10.1000/test.{i}"
    arxiv = arxiv or f"2401.0000{i}"
    return {
        "contexts": contexts or [],
        "citingPaper": {
            "paperId": f"S2ID{i}",
            "title": f"Citing Paper {i}",
            "year": 2024,
            "externalIds": {"DOI": doi, "ArXiv": arxiv},
            "authors": [{"name": "Last Author"}],
            "openAccessPdf": {
                "url": f"https://example.org/pdf/{i}.pdf",
                "status": "GOLD",
            },
        },
    }


def _oa_work(i: int, *, orcid="", institutions=("Test University",)):
    doi = f"10.1000/test.{i}"
    return {
        "id": f"https://openalex.org/W{i}",
        "doi": f"https://doi.org/{doi}",
        "display_name": f"Citing Paper {i}",
        "publication_year": 2024,
        "open_access": {"is_oa": True, "oa_status": "gold"},
        "best_oa_location": {"pdf_url": f"https://example.org/pdf/{i}.pdf"},
        "ids": {"arxiv": f"https://arxiv.org/abs/2401.0000{i}"},
        "authorships": [
            {
                "author": {
                    "id": f"https://openalex.org/A{i}",
                    "display_name": "Last Author",
                    "orcid": orcid,
                },
                "author_position": "last",
                "is_corresponding": True,
                "institutions": [
                    {"display_name": inst} for inst in institutions
                ],
                "raw_affiliation_strings": list(institutions),
            }
        ],
    }


def _orcid_person(given, family):
    return {
        "name": {
            "given-names": {"value": given},
            "family-name": {"value": family},
        }
    }


def _orcid_employments(org):
    return {
        "affiliation-group": [
            {
                "summaries": [
                    {
                        "employment-summary": {
                            "organization": {"name": org},
                            "department-name": "",
                        }
                    }
                ]
            }
        ]
    }


HTML = b"""<!doctype html><html><body>
<h2>Method</h2>
<p>We use TestModel to encode the schema and improve accuracy on the benchmark.</p>
</body></html>"""

HTML_BACKGROUND = b"""<!doctype html><html><body>
<h2>Related Work</h2>
<p>TestModel is discussed in related work.</p>
</body></html>"""


class TestPhase2aOffline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.v3 = cls.root / "v3cache"
        cls.demo = cls.root / "democache"
        cls.out = cls.root / "out"
        cls.config_path = cls.root / "config.json"

        contexts = {
            1: ["We use TestModel to encode the schema and improve accuracy."],
            2: ["Our method builds on TestModel and extends it."],
            3: ["TestModel is a related approach in this area."],
            4: [],
            5: ["A related line of work studies text-to-SQL."],
            6: ["Methods such as TestModel are used in this area."],
            7: ["Table 1: TestModel and its variants."],
            8: ["TestModel is discussed in related work."],
            9: ["TestModel appears as an approach."],
        }
        entries = [_entry(i, contexts=contexts[i]) for i in range(1, 10)]
        work = {
            "work_key": "TestModel",
            "title": "TestModel: A Test Work",
            "year": 2024,
            "doi": "10.1000/work.1",
            "arxiv": "2401.99999",
            "aliases": ["TestModel"],
            "kind": "method",
            "kind_zh": "方法",
            "contribution": "test contribution",
            "selection_reason": "test selection",
            "authors": ["Work Author"],
        }
        config = {
            "spec_version": "0.3",
            "phase": "phase2a",
            "scholar": {
                "name": "Test Scholar",
                "institution": "Test University",
            },
            "works": [work],
            "scope": {
                "cap": 50,
                "n_per_work": 4,
                "quotas": {
                    "prestige": 0,
                    "cue_context": 2,
                    "coverage": 1,
                    "random": 1,
                },
                "year_from": 2015,
                "year_to": 2026,
                "random_seed": 42,
                "max_fulltext_downloads": 20,
                "openalex_mailto": MAILTO,
                "s2_min_interval_sec": 0,
                "openalex_min_interval_sec": 0,
            },
            "cache": {"v3": str(cls.v3), "demo": str(cls.demo)},
        }
        cls.config_path.write_text(
            json.dumps(config, ensure_ascii=False), encoding="utf-8"
        )

        # S2 citations cache.
        s2_key = cache_key(
            "s2",
            f"/paper/DOI:{work['doi']}/citations",
            {"fields": S2_CITE_FIELDS, "limit": 1000},
        )
        _write_cache(cls.demo, f"s2_{s2_key}.json", {"offset": 0, "data": entries})

        # OpenAlex work caches：1 号 ORCID 与姓名/机构匹配；2 号姓名不匹配。
        for i in range(1, 10):
            orcid = ""
            if i == 1:
                orcid = "https://orcid.org/0000-0001-0000-0001"
            elif i == 2:
                orcid = "https://orcid.org/0000-0001-0000-0002"
            params = {
                "filter": f"doi:10.1000/test.{i}",
                "per-page": 1,
                "select": WORK_SELECT,
                "mailto": MAILTO,
            }
            key = cache_key("openalex", "/works", params)
            _write_cache(
                cls.demo,
                f"openalex_{key}.json",
                {"results": [_oa_work(i, orcid=orcid)]},
            )

        # ORCID caches.
        _write_cache(
            cls.demo,
            f"orcid_{cache_key('orcid', '/0000-0001-0000-0001/person', {})}.json",
            _orcid_person("Last", "Author"),
        )
        _write_cache(
            cls.demo,
            f"orcid_{cache_key('orcid', '/0000-0001-0000-0001/employments', {})}.json",
            _orcid_employments("Test University"),
        )
        _write_cache(
            cls.demo,
            f"orcid_{cache_key('orcid', '/0000-0001-0000-0002/person', {})}.json",
            _orcid_person("Someone", "Else"),
        )
        _write_cache(
            cls.demo,
            f"orcid_{cache_key('orcid', '/0000-0001-0000-0002/employments', {})}.json",
            _orcid_employments("Test University"),
        )

        # Fulltext caches；2 号只给背景句，用来验证身份与 polarity 正交。
        for i in range(1, 10):
            url = f"https://arxiv.org/html/2401.0000{i}"
            digest = sha1_text(url)
            raw = HTML_BACKGROUND if i == 2 else HTML
            (cls.demo / "fulltext").mkdir(parents=True, exist_ok=True)
            (cls.demo / "fulltext" / f"{digest}.html").write_bytes(raw)
            meta = {
                "url": url,
                "status": 200,
                "kind": "html",
                "bytes": len(raw),
                "fetched_at": "2026-12-09T00:00:00+08:00",
                "sha256": hashlib.sha256(raw).hexdigest(),
            }
            (cls.demo / "fulltext_meta").mkdir(parents=True, exist_ok=True)
            (cls.demo / "fulltext_meta" / f"{digest}.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8"
            )

        cls.result = run_phase2.run(
            config_path=cls.config_path,
            out_dir=cls.out,
            allow_network=False,
        )
        cls.evidence = json.loads(
            (cls.out / "evidence.json").read_text(encoding="utf-8")
        )
        cls.screen = json.loads(
            (cls.out / "screen_rows.json").read_text(encoding="utf-8")
        )
        cls.frames = json.loads(
            (cls.out / "frames.json").read_text(encoding="utf-8")
        )
        cls.manifest = json.loads(
            (cls.out / "run_manifest.json").read_text(encoding="utf-8")
        )
        cls.html = (cls.out / "report.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_outputs_and_manifest(self):
        for name in (
            "evidence.json",
            "screen_rows.json",
            "frames.json",
            "run_manifest.json",
            "report.html",
            "run_log.jsonl",
        ):
            self.assertTrue((self.out / name).exists(), name)
        self.assertEqual(self.manifest["spec_version"], "0.3")
        self.assertEqual(self.manifest["phase"], "phase2a")
        self.assertEqual(self.manifest["exit_status"], "success")
        self.assertEqual(len(self.manifest["input_hash"]), 64)
        self.assertEqual(len(self.manifest["code_sha"]), 64)

    def test_four_strata_and_screen_rows(self):
        rows = self.screen["rows"]
        self.assertEqual(len(rows), 9)
        for row in rows:
            validate(row)
        counts = {}
        for row in rows:
            counts[row["stratum"]] = counts.get(row["stratum"], 0) + 1
        self.assertEqual(counts["cue_context"], 2)
        self.assertEqual(counts["coverage"], 4)
        self.assertEqual(counts["random"], 3)
        self.assertEqual(counts.get("prestige", 0), 0)

    def test_quota_and_layer_table(self):
        rows = self.evidence["evidence_rows"]
        self.assertEqual(len(rows), 4)
        work = self.frames["work_reports"][0]
        stats = work["sampling"]["stratum_stats"]
        self.assertEqual(stats["cue_context"]["N_h"], 2)
        self.assertEqual(stats["cue_context"]["n_h"], 2)
        self.assertEqual(stats["coverage"]["N_h"], 4)
        self.assertEqual(stats["coverage"]["n_h"], 1)
        self.assertEqual(stats["random"]["N_h"], 3)
        self.assertEqual(stats["random"]["n_h"], 1)
        self.assertEqual(stats["prestige"]["N_h"], 0)
        self.assertIn(
            "<tr><td>cue_context</td><td>2</td><td>2</td>", self.html
        )
        self.assertIn("<tr><td>coverage</td><td>4</td><td>1</td>", self.html)
        self.assertIn("<tr><td>random</td><td>3</td><td>1</td>", self.html)

    def test_random_layer_reproduces_and_is_not_sorted(self):
        work = self.frames["work_reports"][0]
        sampling = work["sampling"]
        seed = sampling["random_seed"]
        work_key = work["work_key"]
        pool = sampling["random_pool"]
        expected = random.Random(f"{seed}|{work_key}|random").sample(
            pool, len(pool)
        )
        self.assertEqual(sampling["random_draw"], expected)
        self.assertEqual(sampling["random_selected"], expected[:1])
        self.assertEqual(sampling["random_pool_size"], len(pool))
        oa_first = [pid for pid in pool]
        # 该 fixture 的 random 池顺序不是按 OA 排序；RNG 抽样顺序与其不同。
        self.assertNotEqual(sampling["random_draw"], oa_first)
        self.assertIn("random_seed", self.html)
        self.assertIn("RNG 顺序", self.html)

    def test_identity_requires_orcid_name_and_institution(self):
        rows = self.evidence["evidence_rows"]
        statuses = [r["primary_identity"]["status"] for r in rows]
        self.assertEqual(statuses.count("verified"), 1)
        self.assertEqual(statuses.count("partial"), 3)
        verified = next(r for r in rows if r["primary_identity"]["status"] == "verified")
        ev = verified["primary_identity"]["identity_evidence"]
        self.assertTrue(ev["name_match"])
        self.assertTrue(ev["institution_match"])
        self.assertEqual(ev["reason"], "orcid_name_and_institution")
        for row in rows:
            identity = row["primary_identity"]
            self.assertTrue(identity.get("identity_evidence"))
            self.assertIn("steps", identity["identity_evidence"])
        # 身份与性质正交：verified 行可以是 positive，partial 行也可以是 background。
        by_id = {r["citing_ref"]["title"]: r for r in rows}
        self.assertEqual(
            by_id["Citing Paper 1"]["primary_identity"]["status"], "verified"
        )
        self.assertEqual(by_id["Citing Paper 1"]["polarity"], "positive")
        self.assertEqual(
            by_id["Citing Paper 2"]["primary_identity"]["status"], "partial"
        )
        self.assertEqual(
            by_id["Citing Paper 2"]["polarity"], "neutral"
        )

    def test_positive_hard_invariant(self):
        rows = self.evidence["evidence_rows"]
        positives = [r for r in rows if r["polarity"] == "positive"]
        self.assertGreaterEqual(len(positives), 1)
        for row in positives:
            self.assertEqual(row["text_status"], "fulltext_located")
            self.assertTrue(
                any(
                    q["location_status"] in ("fulltext_exact", "fulltext_fuzzy")
                    for q in row["quotes"]
                )
            )

    def test_report_counts_equal_evidence_counts(self):
        rows = self.evidence["evidence_rows"]
        expected = {
            "evidence_count": len(rows),
            "positive_count": sum(1 for r in rows if r["polarity"] == "positive"),
            "fulltext_located_count": sum(
                1 for r in rows if r["text_status"] == "fulltext_located"
            ),
            "screen_row_count": len(self.screen["rows"]),
            "verified_count": sum(
                1
                for r in rows
                if r["primary_identity"]["status"] == "verified"
            ),
            "partial_count": sum(
                1
                for r in rows
                if r["primary_identity"]["status"] == "partial"
            ),
        }
        for metric, value in expected.items():
            match = re.search(rf'data-metric="{metric}">(\d+)<', self.html)
            self.assertIsNotNone(match, metric)
            self.assertEqual(int(match.group(1)), value, metric)

    def test_evidence_counts_and_comparison(self):
        counts = self.evidence["counts"]
        rows = self.evidence["evidence_rows"]
        parsed = evidence_counts(
            [run_phase2.EvidenceRow.from_dict(r) for r in rows]
        )
        self.assertEqual(counts["evidence_count"], parsed["evidence_count"])
        self.assertEqual(counts["positive_count"], parsed["positive_count"])
        self.assertIn("phase1_comparison", self.evidence)
        self.assertIn("phase2a", self.evidence["phase1_comparison"])

    def test_run_log_has_no_secrets(self):
        events = [
            json.loads(line)
            for line in (self.out / "run_log.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip()
        ]
        names = {e["event"] for e in events}
        self.assertIn("run_started", names)
        self.assertIn("sample_selected", names)
        self.assertIn("run_finished", names)
        for event in events:
            self.assertNotIn("api_key", event)
            self.assertNotIn("authorization", event)
            self.assertNotIn("cookie", event)


if __name__ == "__main__":
    unittest.main()
