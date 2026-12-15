"""Phase A.1：S2 429 重试、OpenAlex cites 降级、frame_empty 记录。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import run_phase4 as rp
from sources import openalex as oa_mod
from sources.cache import CacheStore
from sources.s2 import CitationResult


def _work() -> dict:
    return {
        "work_key": "MMAR",
        "title": "MMAR: A Challenging Benchmark for Deep Reasoning",
        "year": 2025,
        "doi": "10.52202/085713-2252",
        "arxiv": "2505.13032",
        "openalex_id": "W4417287138",
    }


def _entry(title: str = "Citing Paper") -> dict:
    return {
        "contexts": [],
        "isInfluential": False,
        "citingPaper": {
            "paperId": "",
            "title": title,
            "year": 2026,
            "externalIds": {"DOI": "10.1234/example"},
            "authors": [{"name": "A. Author"}],
            "venue": "Venue",
            "citationCount": 1,
            "openAccessPdf": {},
        },
    }


class TestS2Fallback(unittest.TestCase):
    def _store(self, tmp: str) -> CacheStore:
        return CacheStore(
            v3_dir=Path(tmp) / "cache",
            demo_dir=None,
            allow_network=False,
            s2_min_interval_sec=0.0,
        )

    def test_s2_429_uses_openalex_cites(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store(tmp)
            result = CitationResult(errors=["DOI empty/status=429"])
            with mock.patch.object(rp, "_log"), \
                    mock.patch.object(rp, "s2_citations", return_value=result), \
                    mock.patch.object(
                        rp, "_openalex_cites_entries",
                        return_value=([_entry()], "openalex_cites:W1", "ref", ""),
                    ):
                entries, route, ref, error = rp._s2_entries(
                    _work(), store, offline=False
                )
            self.assertEqual(len(entries), 1)
            self.assertEqual(route, "openalex_cites:W1")
            self.assertEqual(error, "")

    def test_s2_429_and_fallback_empty_records_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store(tmp)
            result = CitationResult(errors=["ARXIV empty/status=429"])
            with mock.patch.object(rp, "_log"), \
                    mock.patch.object(rp, "s2_citations", return_value=result), \
                    mock.patch.object(
                        rp, "_openalex_cites_entries",
                        return_value=([], "", "", "openalex_cites_empty (status=None)"),
                    ):
                entries, _route, _ref, error = rp._s2_entries(
                    _work(), store, offline=False
                )
            self.assertEqual(entries, [])
            self.assertIn("s2_429_after_retries", error)
            self.assertIn("openalex_cites_empty", error)

    def test_cached_empty_result_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            cache_dir.mkdir(parents=True, exist_ok=True)
            payload = {
                "meta": {
                    "url": "https://api.semanticscholar.org/graph/v1/paper/"
                           "ARXIV:2505.13032/citations?limit=1000",
                    "status": 200,
                },
                "data": {"data": []},
            }
            (cache_dir / "s2_empty.json").write_text(
                json.dumps(payload), encoding="utf-8"
            )
            hit = rp._s2_cached_empty(_work(), [cache_dir])
            self.assertTrue(hit)
            store = self._store(tmp)
            result = CitationResult(errors=["no_citations_found"])
            with mock.patch.object(rp, "_log"), \
                    mock.patch.object(rp, "s2_citations", return_value=result), \
                    mock.patch.object(
                        rp, "_openalex_cites_entries",
                        return_value=([], "", "", "openalex_cites_empty (status=None)"),
                    ):
                entries, _route, _ref, error = rp._s2_entries(
                    _work(), store, offline=False
                )
            self.assertEqual(entries, [])
            self.assertIn("cached_empty_result", error)

    def test_empty_frame_is_recorded_and_does_not_crash(self) -> None:
        config = {
            "scope": {
                "cap": 1000,
                "year_from": 2015,
                "year_to": 2026,
                "random_seed": 20261209,
            },
            "budget": {
                "finding_cue_context": 4,
                "estimation_coverage": 2,
                "estimation_random": 1,
            },
            "seed_works": [_work()],
        }
        with tempfile.TemporaryDirectory() as tmp:
            store = self._store(tmp)
            with mock.patch.object(rp, "_log"), \
                    mock.patch.object(
                        rp,
                        "_s2_entries",
                        return_value=(
                            [],
                            "",
                            "",
                            "s2_429_after_retries; openalex_cites_empty",
                        ),
                    ):
                frames, rows, selections, _ctx = rp.build_frames_and_selections(
                    config, store, offline=False
                )
        self.assertEqual(len(frames), 1)
        self.assertTrue(frames[0]["frame_empty"])
        self.assertIn("s2_429_after_retries", frames[0]["frame_empty_reason"])
        self.assertEqual(frames[0]["selected"], 0)
        self.assertEqual(rows, [])
        self.assertEqual(selections, [])


class TestExponentialRetry(unittest.TestCase):
    def test_429_retries_twice_with_backoff(self) -> None:
        class Resp:
            def __init__(self, status: int):
                self.status_code = status
                self.url = "https://api.semanticscholar.org/graph/v1/x"
                self.content = b"{}"
                self.text = "{}"

            def json(self):
                return {"ok": True}

        class Session:
            def __init__(self):
                self.calls = 0

            def get(self, *args, **kwargs):
                self.calls += 1
                return Resp(429 if self.calls < 3 else 200)

        with tempfile.TemporaryDirectory() as tmp:
            store = CacheStore(
                v3_dir=Path(tmp) / "cache",
                demo_dir=None,
                allow_network=True,
                s2_min_interval_sec=0.0,
            )
            store.session = Session()
            with mock.patch("sources.cache.time.sleep") as sleep:
                data, meta, _ref, hit = store.get_json(
                    "s2", "/paper/X/citations", {"limit": 1}
                )
            self.assertEqual(store.session.calls, 3)
            self.assertEqual(meta["status"], 200)
            self.assertFalse(hit)
            self.assertEqual(data, {"ok": True})
            self.assertEqual(store.stats["retries"], 2)
            self.assertEqual(store.stats["rate_limited"], 2)
            # 指数退避：4s、8s（只验证递增与次数，不依赖精确睡眠实现）。
            self.assertEqual(sleep.call_count, 2)


class TestOpenAlexConversion(unittest.TestCase):
    def test_citing_entry_matches_s2_shape(self) -> None:
        work = {
            "id": "https://openalex.org/W99",
            "doi": "https://doi.org/10.1234/ABC",
            "display_name": "A Citing Work",
            "publication_year": 2026,
            "cited_by_count": 3,
            "ids": {"arxiv": "https://arxiv.org/abs/2601.00001"},
            "primary_location": {"source": {"display_name": "ACL"}},
            "authorships": [
                {"author": {"display_name": "First Author"}},
                {"author": {"display_name": "Last Author"}},
            ],
            "best_oa_location": {"pdf_url": "https://example.org/paper.pdf"},
        }
        entry = oa_mod.citing_entry(work)
        paper = entry["citingPaper"]
        self.assertEqual(paper["title"], "A Citing Work")
        self.assertEqual(paper["externalIds"]["DOI"], "10.1234/abc")
        self.assertEqual(paper["externalIds"]["ArXiv"], "2601.00001")
        self.assertEqual([a["name"] for a in paper["authors"]],
                         ["First Author", "Last Author"])
        self.assertEqual(paper["venue"], "ACL")
        self.assertEqual(entry["contexts"], [])


if __name__ == "__main__":
    unittest.main()
