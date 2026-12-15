"""Phase 6.1 marker-first 集成测试：锚点、not_cited、回退、冲突、缓存。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_integration import (  # noqa: E402
    ReferenceIndexCache,
    locate_evidence_marker_first,
)
from sources.fulltext import parse_html_blocks  # noqa: E402

TARGET = {
    "work_key": "LGESQL",
    "title": "LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations",
    "year": 2021,
    "doi": "10.18653/v1/2021.acl-long.198",
    "authors": ["Ruisheng Cao", "Lu Chen", "Zhi Chen", "Yanbin Zhao", "Su Zhu", "Kai Yu"],
    "aliases": ["LGESQL"],
}

TARGET_REF = (
    "Ruisheng Cao, Lu Chen, Zhi Chen, Yanbin Zhao, Su Zhu, and Kai Yu. 2021. "
    "LGESQL: Line graph enhanced text-to-SQL model with mixed local and "
    "non-local relations. In ACL."
)
OTHER_REF = "Gong Y, Chung Y, Glass J. 2021. AST: Audio spectrogram transformer."


def _html(body: str, refs: str = "") -> bytes:
    bibliography = (
        f'<h2>References</h2><ul class="ltx_bibliography">{refs}</ul>' if refs else ""
    )
    return (
        "<html><body><h2>5 Experiments</h2>"
        f"{body}{bibliography}</body></html>"
    ).encode("utf-8")


def _li(ref_id: str, label: str, text: str) -> str:
    return (
        f'<li id="{ref_id}" class="ltx_bibitem">'
        f'<span class="ltx_tag ltx_role_refnum">{label}</span>'
        f'<span class="ltx_bibblock">{text}</span></li>'
    )


def _run(raw: bytes, target=TARGET, cache=None, pgid="PG_TEST", aliases=None):
    blocks = parse_html_blocks(raw)
    return locate_evidence_marker_first(
        blocks=blocks,
        raw=raw,
        fmt="html",
        target=target,
        aliases=aliases or target.get("aliases") or [],
        pgid=pgid,
        evidence_id="T001",
        cache=cache,
    )


class TestHtmlAnchorFirst(unittest.TestCase):
    def test_anchor_is_used_and_primary_quote_contains_marker(self):
        raw = _html(
            '<p>We adopt LGESQL <a href="#bib.bib7" class="ltx_ref">[7]</a> '
            "as the base model for all experiments.</p>",
            _li("bib.bib7", "[7]", TARGET_REF),
        )
        result = _run(raw)
        self.assertEqual(result["location_status"], "marker_exact")
        self.assertEqual(result["location_method"], "marker")
        self.assertEqual(result["target_ref_id"], "bib.bib7")
        self.assertTrue(result["anchor_used"])
        self.assertTrue(result["quotes"])
        self.assertTrue(any(q.get("anchor") for q in result["quotes"]))
        self.assertIn("[7]", result["quotes"][0]["text"])

    def test_bib_id_supplies_numeric_when_label_is_author_year(self):
        # label 是作者-年份，但 li id 是 bib.bib18；正文用 [18]。
        target = {
            "work_key": "SciEval",
            "title": "SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research",
            "year": 2024,
            "doi": "10.1609/aaai.v38i17.29872",
            "authors": ["Liangtai Sun"],
            "aliases": ["SciEval"],
        }
        raw = _html(
            "<p>Further benchmarks include SciEval [ 18 ] and others.</p>",
            _li(
                "bib.bib18",
                "Sun et al. [2024]",
                "Liangtai Sun, Yang Han, et al. 2024. SciEval: A Multi-Level "
                "Large Language Model Evaluation Benchmark for Scientific Research.",
            ),
        )
        result = _run(raw, target=target)
        self.assertEqual(result["location_status"], "marker_exact")
        self.assertEqual(result["marker"], "[18]")
        self.assertIn("[ 18 ]", result["quotes"][0]["text"])


class TestFallbackPolicy(unittest.TestCase):
    def test_references_parsed_target_missing_is_not_cited_without_fallback(self):
        raw = _html(
            "<p>In our experiments we employ LGESQL as the base model.</p>",
            _li("bib.bib1", "[1]", OTHER_REF),
        )
        result = _run(raw)
        self.assertTrue(result["not_cited"])
        self.assertEqual(result["location_status"], "not_cited")
        self.assertEqual(result["location_method"], "marker")
        self.assertFalse(result["fallback_used"])
        self.assertEqual(result["quotes"], [])

    def test_reference_parse_failure_falls_back_to_alias(self):
        raw = _html(
            "<p>In our experiments we employ LGESQL as the base model and "
            "compare it with strong baselines.</p>"
        )
        result = _run(raw)
        self.assertEqual(result["failed_stage"], "reference_parse")
        self.assertEqual(result["fallback_reason"], "reference_parse_failed")
        self.assertTrue(result["fallback_used"])
        self.assertTrue(result["low_confidence"])
        self.assertEqual(result["location_method"], "alias")
        self.assertTrue(result["quotes"])
        self.assertIn("LGESQL", result["quotes"][0]["text"])

    def test_marker_found_but_alias_quote_conflicts_marker_wins(self):
        raw = _html(
            "<p>We use LGESQL as the base model for all experiments. "
            "The results in [7] show strong performance.</p>",
            _li("bib.bib7", "[7]", TARGET_REF),
        )
        result = _run(raw)
        self.assertEqual(result["location_status"], "marker_exact")
        self.assertEqual(result["location_method"], "marker")
        self.assertTrue(result["marker_vs_alias_conflict"])
        self.assertIn("[7]", result["quotes"][0]["text"])


class TestReferenceIndexCache(unittest.TestCase):
    def test_second_run_hits_cache_and_records_required_fields(self):
        raw = _html(
            '<p>We adopt LGESQL <a href="#bib.bib7">[7]</a> in all experiments.</p>',
            _li("bib.bib7", "[7]", TARGET_REF),
        )
        with tempfile.TemporaryDirectory() as tmp:
            cache = ReferenceIndexCache(Path(tmp))
            first = _run(raw, cache=cache, pgid="PG_CACHE")
            second = _run(raw, cache=cache, pgid="PG_CACHE")
            self.assertFalse(first["cache_hit"])
            self.assertTrue(second["cache_hit"])
            path = Path(tmp) / "PG_CACHE.json"
            self.assertTrue(path.exists())
            doc = json.loads(path.read_text(encoding="utf-8"))
            for key in ("pgid", "ref_count", "target_ref_id", "parser", "format"):
                self.assertIn(key, doc)
            self.assertEqual(doc["pgid"], "PG_CACHE")
            self.assertEqual(doc["ref_count"], 1)
            self.assertEqual(doc["target_ref_id"], "bib.bib7")
            self.assertEqual(doc["format"], "html")


if __name__ == "__main__":
    unittest.main()
