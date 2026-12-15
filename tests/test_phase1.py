"""Phase 1 离线端到端测试：小型缓存 fixture，不联网。

覆盖：S2 被引缓存、OpenAlex 作者/机构缓存、全文缓存、抽样、证据行、
正向硬不变量、报告计数与漏斗复算。
"""

import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

import run_phase1
from core.schema import (
    LocationStatus,
    Polarity,
    TextStatus,
    evidence_counts,
    validate,
)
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


def _entry(i: int, *, contexts=None, pdf=True):
    doi = f"10.1000/test.{i}"
    arxiv = f"2401.0000{i}"
    return {
        "contexts": contexts or [],
        "citingPaper": {
            "paperId": f"S2ID{i}",
            "title": f"Citing Paper {i}",
            "year": 2024,
            "externalIds": {"DOI": doi, "ArXiv": arxiv},
            "authors": [{"name": "Last Author"}],
            "openAccessPdf": {
                "url": f"https://example.org/pdf/{i}.pdf" if pdf else "",
                "status": "GOLD" if pdf else None,
            },
        },
    }


def _oa_work(i: int):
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
                    "orcid": "https://orcid.org/0000-0002-1825-0097",
                },
                "author_position": "last",
                "is_corresponding": True,
                "institutions": [{"display_name": "Test University"}],
                "raw_affiliation_strings": ["Test University"],
            }
        ],
    }


HTML = b"""<!doctype html><html><body>
<h2>Method</h2>
<p>We use TestModel to encode the schema and improve accuracy on the benchmark.</p>
</body></html>"""


class TestPhase1Offline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        cls.v3 = cls.root / "v3cache"
        cls.demo = cls.root / "democache"
        cls.out = cls.root / "out"
        cls.config_path = cls.root / "config.json"

        entries = [
            _entry(1, contexts=["We use TestModel to encode the schema."]),
            _entry(2, contexts=["We use TestModel to encode the schema."]),
            _entry(3, contexts=["We use TestModel to encode the schema."]),
            _entry(4, contexts=[]),
            _entry(5, contexts=[]),
            _entry(6, contexts=["A related line of work."]),
        ]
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
            "spec_version": "0.2",
            "phase": "phase1",
            "scholar": {
                "name": "Test Scholar",
                "institution": "Test University",
            },
            "works": [work],
            "scope": {
                "cap": 50,
                "n_per_work": 4,
                "quotas": {"prestige": 0, "context": 2, "coverage": 1, "random": 1},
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
        cls.config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")

        # S2 citations cache.
        s2_key = cache_key(
            "s2",
            f"/paper/DOI:{work['doi']}/citations",
            {"fields": S2_CITE_FIELDS, "limit": 1000},
        )
        _write_cache(cls.demo, f"s2_{s2_key}.json", {"offset": 0, "data": entries})

        # OpenAlex work caches.
        for i in range(1, 7):
            params = {
                "filter": f"doi:10.1000/test.{i}",
                "per-page": 1,
                "select": WORK_SELECT,
                "mailto": MAILTO,
            }
            key = cache_key("openalex", "/works", params)
            _write_cache(cls.demo, f"openalex_{key}.json", {"results": [_oa_work(i)]})

        # Fulltext caches (HTML by URL sha1, same as demo).
        for i in range(1, 7):
            url = f"https://arxiv.org/html/2401.0000{i}"
            digest = sha1_text(url)
            (cls.demo / "fulltext").mkdir(parents=True, exist_ok=True)
            (cls.demo / "fulltext" / f"{digest}.html").write_bytes(HTML)
            meta = {
                "url": url,
                "status": 200,
                "kind": "html",
                "bytes": len(HTML),
                "fetched_at": "2026-12-09T00:00:00+08:00",
                "sha256": hashlib.sha256(HTML).hexdigest(),
            }
            (cls.demo / "fulltext_meta").mkdir(parents=True, exist_ok=True)
            (cls.demo / "fulltext_meta" / f"{digest}.json").write_text(
                json.dumps(meta, ensure_ascii=False), encoding="utf-8"
            )

        cls.result = run_phase1.run(
            config_path=cls.config_path,
            out_dir=cls.out,
            allow_network=False,
        )
        cls.evidence = json.loads((cls.out / "evidence.json").read_text(encoding="utf-8"))
        cls.screen = json.loads((cls.out / "screen_rows.json").read_text(encoding="utf-8"))
        cls.frames = json.loads((cls.out / "frames.json").read_text(encoding="utf-8"))
        cls.manifest = json.loads((cls.out / "run_manifest.json").read_text(encoding="utf-8"))
        cls.html = (cls.out / "report.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_outputs_exist(self):
        for name in (
            "evidence.json",
            "screen_rows.json",
            "frames.json",
            "run_manifest.json",
            "report.html",
            "run_log.jsonl",
        ):
            self.assertTrue((self.out / name).exists(), name)

    def test_manifest_contract(self):
        for key in (
            "run_id",
            "spec_version",
            "input_hash",
            "code_sha",
            "started_at",
            "ended_at",
            "exit_status",
        ):
            self.assertTrue(self.manifest.get(key), key)
        self.assertEqual(self.manifest["exit_status"], "success")
        self.assertEqual(len(self.manifest["input_hash"]), 64)
        self.assertEqual(len(self.manifest["code_sha"]), 64)

    def test_screen_rows_cover_frame(self):
        frame = self.frames["frames"][0]
        rows = self.screen["rows"]
        self.assertEqual(len(rows), frame["N_frame"])
        self.assertFalse(frame["truncated"])
        self.assertEqual(frame["N_source_reported"], 6)
        for row in rows:
            validate(row)

    def test_evidence_unique_and_valid(self):
        rows = self.evidence["evidence_rows"]
        self.assertGreaterEqual(len(rows), 4)
        keys = [(r["work_id"], r["citing_ref"]["paper_group_id"]) for r in rows]
        self.assertEqual(len(keys), len(set(keys)))
        for row in rows:
            validate(row)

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

    def test_funnel_recomputes(self):
        frame = self.frames["frames"][0]
        rows = self.evidence["evidence_rows"]
        screen = self.screen["rows"]
        selected = [
            r
            for r in screen
            if r["status"] in ("selected", "deep_read", "evidence_created")
        ]
        located = [
            r for r in rows if r["text_status"] == TextStatus.fulltext_located.value
        ]
        positive = [r for r in rows if r["polarity"] == Polarity.positive.value]
        counts = evidence_counts(
            [run_phase1.EvidenceRow.from_dict(r) for r in rows]
        )
        self.assertEqual(counts["evidence_count"], len(rows))
        self.assertEqual(len(selected), frame["N_frame"] if frame["N_frame"] < 4 else 4)
        self.assertEqual(len(located), counts["fulltext_located_count"])
        self.assertEqual(len(positive), counts["positive_count"])

    def test_report_counts_equal_evidence_counts(self):
        rows = self.evidence["evidence_rows"]
        expected = {
            "evidence_count": len(rows),
            "positive_count": sum(1 for r in rows if r["polarity"] == "positive"),
            "fulltext_located_count": sum(
                1 for r in rows if r["text_status"] == "fulltext_located"
            ),
            "screen_row_count": len(self.screen["rows"]),
        }
        for metric, value in expected.items():
            match = re.search(rf'data-metric="{metric}">(\d+)<', self.html)
            self.assertIsNotNone(match, metric)
            self.assertEqual(int(match.group(1)), value, metric)

    def test_report_contains_quote_and_section(self):
        row = next(r for r in self.evidence["evidence_rows"] if r["quotes"])
        quote = row["quotes"][0]
        self.assertIn(quote["text"][:60], self.html)
        self.assertIn(quote["section"], self.html)
        self.assertIn(row["version_reads"][0]["url"], self.html)

    def test_run_log_has_cache_and_validation_events(self):
        events = [
            json.loads(line)
            for line in (self.out / "run_log.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        names = {e["event"] for e in events}
        self.assertIn("run_started", names)
        self.assertIn("cache_hit", names)
        self.assertIn("evidence_validated", names)
        self.assertIn("run_finished", names)
        # 日志不得包含密钥字段。
        for event in events:
            for key in ("api_key", "authorization", "cookie"):
                self.assertNotIn(key, event)

    def test_no_duplicate_evidence_per_work_paper(self):
        rows = self.evidence["evidence_rows"]
        keys = [(r["work_id"], r["citing_ref"]["paper_group_id"]) for r in rows]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main()
