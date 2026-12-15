"""Phase 6.2 作者-年份 marker 校验测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_integration import (  # noqa: E402
    quote_contains_valid_author_year,
    validate_author_year_marker,
)

WEB_SRC = {
    "work_key": "WebSRC",
    "title": "WebSRC: A Dataset for Web-Based Structural Reading Comprehension",
    "year": 2021,
    "authors": ["Xingyu Chen", "Zhaopeng Chen", "Wenhan Zhao"],
    "aliases": ["WebSRC"],
}
LGESQL = {
    "work_key": "LGESQL",
    "title": "LGESQL: Line Graph Enhanced Text-to-SQL Model",
    "year": 2021,
    "authors": ["Ruisheng Cao", "Lu Chen"],
    "aliases": ["LGESQL"],
}
SCIEVAL = {
    "work_key": "SciEval",
    "title": "SciEval: A Multi-Level Evaluation Benchmark",
    "year": 2024,
    "authors": ["Liangtai Sun", "Yang Han"],
    "aliases": ["SciEval"],
}


def _ok(marker: str, work) -> bool:
    return validate_author_year_marker(marker, work)[0]


class TestAuthorYearValidation(unittest.TestCase):
    def test_learning_2008_is_rejected_for_websrc(self):
        self.assertFalse(_ok("Learning et al. 2008", WEB_SRC))
        self.assertFalse(_ok("(Learning et al., 2008)", WEB_SRC))

    def test_wrong_surname_is_rejected(self):
        # Cao 是 LGESQL 的首作者，不是 WebSRC 的。
        self.assertFalse(_ok("Cao et al. 2021", WEB_SRC))
        self.assertTrue(_ok("Cao et al. 2021", LGESQL))

    def test_chen_2021_passes_for_websrc(self):
        for marker in (
            "Chen et al. 2021",
            "Chen et al., 2021",
            "Chen et al. (2021)",
            "(Chen et al., 2021)",
            "Chen et al. (2021c)",
        ):
            self.assertTrue(_ok(marker, WEB_SRC), marker)

    def test_sun_2024_passes_for_scieval(self):
        for marker in (
            "Sun et al. 2024",
            "Sun et al. (2024)",
            "Sun et al. [2024]",
        ):
            self.assertTrue(_ok(marker, SCIEVAL), marker)

    def test_arxiv_published_one_year_tolerance(self):
        # SciEval：AAAI 2024 / arXiv 2023，±1 都算同一篇。
        self.assertTrue(_ok("Sun et al. 2023", SCIEVAL))
        self.assertTrue(_ok("Sun et al. 2025", SCIEVAL))
        self.assertFalse(_ok("Sun et al. 2022", SCIEVAL))

    def test_year_suffix_a_b_same_year(self):
        self.assertTrue(_ok("Sun et al. 2024a", SCIEVAL))
        self.assertTrue(_ok("Sun et al. 2024b", SCIEVAL))
        self.assertTrue(_ok("Sun et al. 2023b", SCIEVAL))
        self.assertFalse(_ok("Sun et al. 2022b", SCIEVAL))

    def test_numeric_marker_is_not_author_year_checked(self):
        self.assertTrue(_ok("[6]", WEB_SRC))

    def test_missing_target_author_cannot_validate_author_year(self):
        f5 = {"work_key": "F5-TTS", "title": "F5-TTS", "year": 2025, "aliases": ["F5-TTS"]}
        self.assertFalse(_ok("Chen et al. 2025", f5))

    def test_quote_contains_valid_author_year(self):
        text = "We evaluate on WebSRC (Chen et al., 2021) and other sets."
        self.assertTrue(quote_contains_valid_author_year(text, WEB_SRC))
        self.assertFalse(quote_contains_valid_author_year(text, LGESQL))
        self.assertTrue(
            quote_contains_valid_author_year("LGESQL (Cao et al. 2021) as base.", LGESQL)
        )


if __name__ == "__main__":
    unittest.main()
