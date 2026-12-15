"""Phase E：alias fallback 只接受正文 block。

C002/C004 的教训：参考文献列表里的标题不是正文引用语境；只命中
reference list 时必须记 reference_only，不能算 fulltext_located。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_integration import (  # noqa: E402
    _is_reference_section,
    locate_evidence_marker_first,
)
from sources.fulltext import parse_html_blocks  # noqa: E402

TARGET = {
    "work_key": "SciEval",
    "title": "SciEval: A Multi-Level Large Language Model Evaluation Benchmark for Scientific Research",
    "year": 2024,
    "authors": ["Liangtai Sun"],
    "aliases": ["SciEval"],
}


def _html(body: str, refs: str) -> bytes:
    return (
        "<html><body><h2>1 Introduction</h2>"
        f"{body}<h2>References</h2><ol>{refs}</ol></body></html>"
    ).encode("utf-8")


def _run(raw: bytes, pgid: str = "PG_ALIAS_TEST"):
    return locate_evidence_marker_first(
        blocks=parse_html_blocks(raw),
        raw=raw,
        fmt="html",
        target=TARGET,
        aliases=TARGET["aliases"],
        pgid=pgid,
        evidence_id="C001",
    )


class TestAliasFallbackBodyOnly(unittest.TestCase):
    def test_reference_section_is_detected(self):
        self.assertTrue(_is_reference_section("References"))
        self.assertTrue(_is_reference_section("23. Katsigiannis, S. & Ramzan, N. DREAMER"))
        self.assertTrue(_is_reference_section("9. Anthropic. The Claude 3 Model Family (2024)."))
        self.assertFalse(_is_reference_section("3.1 Datasets and Experimental Setup"))

    def test_reference_list_only_is_reference_only(self):
        raw = _html(
            "<p>This paper studies scientific reasoning evaluation.</p>",
            "<li>SciEval: A Multi-Level Large Language Model Evaluation Benchmark "
            "for Scientific Research.</li>",
        )
        result = _run(raw)
        self.assertTrue(result["reference_only"])
        self.assertFalse(result["not_cited"])
        self.assertEqual(result["location_status"], "not_located")
        self.assertEqual(result["quotes"], [])
        self.assertNotEqual(result["location_status"], "fulltext_located")

    def test_body_alias_still_located(self):
        raw = _html(
            "<p>We evaluate our model on SciEval and find it challenging.</p>",
            "<li>SciEval: A Multi-Level Large Language Model Evaluation Benchmark "
            "for Scientific Research. Sun et al. 2024.</li>",
        )
        result = _run(raw)
        self.assertFalse(result["reference_only"])
        self.assertEqual(result["location_status"], "alias_fallback")
        self.assertTrue(result["quotes"])
        self.assertTrue(
            all("scieval" in quote["text"].lower() for quote in result["quotes"])
        )


if __name__ == "__main__":
    unittest.main()
