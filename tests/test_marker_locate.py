"""marker-first 定位器单元测试：数字标记、作者-年份、条目匹配、回退。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_locate import (  # noqa: E402
    marker_locate,
    match_target_reference,
    parse_html_references,
    parse_pdf_references,
)

TARGET = {
    "work_key": "LGESQL",
    "title": "LGESQL: Line Graph Enhanced Text-to-SQL Model with Mixed Local and Non-Local Relations",
    "year": 2021,
    "doi": "10.18653/v1/2021.acl-long.198",
    "authors": ["Ruisheng Cao", "Lu Chen", "Zhi Chen", "Yanbin Zhao", "Su Zhu", "Kai Yu"],
    "aliases": ["LGESQL"],
}

TARGET_TITLE_LINE = (
    "LGESQL: Line graph enhanced text-to-SQL model with mixed local and "
    "non-local relations"
)


def _html_refs(body: str) -> bytes:
    return f"<html><body><h2>References</h2><ul>{body}</ul></body></html>".encode("utf-8")


def _li(ref_id: str, label: str, text: str) -> str:
    return (
        f'<li id="{ref_id}" class="ltx_bibitem">'
        f'<span class="ltx_tag ltx_role_refnum">{label}</span>'
        f'<span class="ltx_bibblock">{text}</span></li>'
    )


def _block(text: str, section: str = "5 Experiments") -> dict:
    return {"section": section, "text": text, "page": None, "location_type": "body"}


class TestHtmlReferences(unittest.TestCase):
    def test_numeric_reference_and_marker(self):
        raw = _html_refs(
            _li(
                "bib.bib7",
                "[7]",
                "Ruisheng Cao, Lu Chen, Zhi Chen, Yanbin Zhao, Su Zhu, and Kai Yu. "
                f"2021. {TARGET_TITLE_LINE}. In ACL.",
            )
        )
        refs = parse_html_references(raw)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0].numeric, 7)
        self.assertEqual(refs[0].marker_kind, "numeric")
        blocks = [_block("We adopt LGESQL [ 7 ] as our base model and extend it.")]
        result = marker_locate(blocks, raw, "html", TARGET)
        self.assertEqual(result["location_status"], "marker_exact")
        self.assertEqual(result["target_ref_id"], "bib.bib7")
        self.assertEqual(result["marker"], "[7]")
        self.assertIn("[ 7 ]", result["primary_quote"])

    def test_numeric_range_and_list(self):
        raw = _html_refs(
            _li("bib.bib7", "[7]", f"Cao et al. 2021. {TARGET_TITLE_LINE}.")
        )
        for marker in ("[5, 7, 9]", "[6-8]"):
            blocks = [_block(f"Several parsers {marker} are compared in our experiments.")]
            result = marker_locate(blocks, raw, "html", TARGET)
            self.assertEqual(
                result["location_status"], "marker_exact", marker
            ), marker

    def test_author_year_marker(self):
        raw = _html_refs(
            _li(
                "bib.bib2",
                "Cao et al. (2021)",
                "Ruisheng Cao, Lu Chen, Zhi Chen, Yanbin Zhao, Su Zhu, and Kai Yu. "
                f"2021. {TARGET_TITLE_LINE}.",
            )
        )
        blocks = [
            _block(
                "In the experiments, we choose LGESQL (Cao et al., 2021) as our "
                "base model given its superior performance."
            )
        ]
        result = marker_locate(blocks, raw, "html", TARGET)
        self.assertEqual(result["location_status"], "marker_exact")
        self.assertIn("Cao et al., 2021", result["primary_quote"])

    def test_year_suffix_disambiguates_same_author_year(self):
        raw = _html_refs(
            _li(
                "bib.bib10",
                "Sun et al. (2024a)",
                "Liangtai Sun, Yang Han, Zihan Zhao. 2024a. SciEval: a multi-level "
                "large language model evaluation benchmark for scientific research.",
            )
            + _li(
                "bib.bib11",
                "Sun et al. (2024b)",
                "Liangtai Sun, Other Author. 2024b. A different paper about LLM "
                "supply chains and software engineering.",
            )
        )
        target = {
            "work_key": "SciEval",
            "title": "SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research",
            "year": 2024,
            "doi": "10.1609/aaai.v38i17.29872",
            "authors": ["Liangtai Sun"],
            "aliases": ["SciEval"],
        }
        # 只有 2024b 时不应把 SciEval(2024a) 当成命中。
        result = marker_locate(
            [_block("Recent work (Sun et al., 2024b) studies LLM supply chains.")],
            raw,
            "html",
            target,
        )
        self.assertEqual(result["location_status"], "not_located")
        # 正文明确写 2024a 时才命中。
        result = marker_locate(
            [_block("SciEval (Sun et al., 2024a) is used as a benchmark.")],
            raw,
            "html",
            target,
        )
        self.assertEqual(result["location_status"], "marker_exact")


class TestTargetMatching(unittest.TestCase):
    def test_doi_beats_title(self):
        raw = _html_refs(
            _li(
                "bib.bib1",
                "[1]",
                "Someone else. 2021. LGESQL: Line graph enhanced text-to-SQL model "
                "with mixed local and non-local relations.",
            )
            + _li(
                "bib.bib2",
                "[2]",
                "Ruisheng Cao et al. 2021. A different title. "
                "https://doi.org/10.18653/v1/2021.acl-long.198",
            )
        )
        refs = parse_html_references(raw)
        entry, basis = match_target_reference(refs, TARGET)
        self.assertEqual(basis, "doi")
        self.assertEqual(entry.ref_id, "bib.bib2")

    def test_title_fuzzy_handles_hyphenation(self):
        raw = _html_refs(
            _li(
                "bib.bib3",
                "[3]",
                "Cao R, Chen L, Chen Z, Zhao Y, Zhu S, Yu K (2021) LGESQL: Line graph "
                "enhanced textto- SQL model with mixed local and non-local relations.",
            )
        )
        refs = parse_html_references(raw)
        entry, basis = match_target_reference(refs, TARGET)
        self.assertIsNotNone(entry)
        self.assertTrue(basis.startswith("title:"), basis)


class TestFallback(unittest.TestCase):
    def test_missing_target_ref_falls_back_to_alias(self):
        raw = _html_refs(
            _li(
                "bib.bib1",
                "[1]",
                "Gong Y, Chung Y, Glass J. 2021. AST: Audio spectrogram transformer.",
            )
        )
        blocks = [
            _block(
                "In our experiments, we employ LGESQL as the base model for all "
                "downstream text-to-SQL experiments."
            )
        ]
        result = marker_locate(blocks, raw, "html", TARGET)
        self.assertEqual(result["location_status"], "not_located")
        self.assertEqual(result["failed_stage"], "target_ref_match")
        self.assertTrue(result["fallback_used"])
        self.assertTrue(result["fallback_quotes"])
        self.assertIn("LGESQL", result["fallback_quotes"][0]["text"])

    def test_reference_parse_failure_falls_back(self):
        raw = b"<html><body><p>No bibliography here.</p></body></html>"
        blocks = [_block("We use LGESQL in all experiments and compare it with baselines.")]
        result = marker_locate(blocks, raw, "html", TARGET)
        self.assertEqual(result["failed_stage"], "reference_parse")
        self.assertTrue(result["fallback_used"])
        self.assertTrue(result["fallback_quotes"])


class TestPdfReferences(unittest.TestCase):
    def test_pdf_numeric_reference_smoke(self):
        import pymupdf

        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 60), "References", fontsize=12)
        page.insert_text(
            (50, 82),
            "[1] Cao R, Chen L, Chen Z, Zhao Y, Zhu S, Yu K (2021) LGESQL: Line graph "
            "enhanced text-to-SQL model with mixed local and non-local relations.",
            fontsize=8,
        )
        page.insert_text(
            (50, 100),
            "[2] Gong Y, Chung Y, Glass J (2021) AST: Audio spectrogram transformer.",
            fontsize=8,
        )
        raw = doc.tobytes()
        refs = parse_pdf_references(raw)
        self.assertGreaterEqual(len(refs), 2)
        numeric = [ref.numeric for ref in refs if ref.numeric is not None]
        self.assertIn(1, numeric)
        matched = [ref for ref in refs if "LGESQL" in ref.raw_text]
        self.assertTrue(matched)
        self.assertEqual(matched[0].numeric, 1)


if __name__ == "__main__":
    unittest.main()
