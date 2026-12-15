"""Phase E：参考文献解析守卫（越界 marker / 拼接 ref / author-year 歧义）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.marker_locate import (  # noqa: E402
    ReferenceEntry,
    is_concatenated_reference,
    marker_number_invalid,
    match_target_reference,
)


def _entry(ref_id: str, raw: str, *, numeric=None, year=None, label="") -> ReferenceEntry:
    return ReferenceEntry(
        ref_id=ref_id,
        label=label,
        raw_text=raw,
        year=year,
        numeric=numeric,
    )


class TestReferenceParserV27(unittest.TestCase):
    def test_out_of_range_marker_rejected(self):
        refs = [
            _entry(
                "870",
                "Zhao G, Ge Y, Shen B, Wei X, Wang H (2017) Emotion analysis. "
                "Zheng W-L, Lu B-L (2016) Personalizing EEG. "
                "Zheng W-L, Lu B-L (2015) Investigating critical frequency bands.",
                numeric=870,
                year=2017,
            )
        ]
        self.assertTrue(marker_number_invalid(refs[0], len(refs)))
        entry, basis = match_target_reference(refs, {"title": "EmotionMeter"}, validate_v27=True)
        self.assertIsNone(entry)
        self.assertEqual(basis, "marker_invalid")

    def test_numeric_offset_list_is_tolerated(self):
        entry = _entry("[48]", "Shehzad A (2026) Graph transformers: a survey.", numeric=48, year=2026)
        self.assertFalse(marker_number_invalid(entry, 47))

    def test_concatenated_reference_rejected(self):
        raw = (
            "Zhao G, Ge Y (2017) Emotion analysis for personality inference. "
            "Zheng W-L, Lu B-L (2016) Personalizing EEG-based affective models. "
            "Zheng W-L, Lu B-L (2015) Investigating critical frequency bands."
        )
        self.assertTrue(is_concatenated_reference(raw))
        refs = [_entry("1", raw, numeric=1, year=2017)]
        entry, basis = match_target_reference(
            refs,
            {"title": "Investigating Critical Frequency Bands", "year": 2015},
            validate_v27=True,
        )
        self.assertIsNone(entry)
        self.assertEqual(basis, "reference_concatenated")

    def test_single_reference_with_repeated_year_is_not_concatenated(self):
        raw = (
            "Kingma and Ba (2014) Diederik P Kingma and Jimmy Ba. 2014. Adam: "
            "A method for stochastic optimization. arXiv preprint arXiv:1412.6980 (2014)."
        )
        self.assertFalse(is_concatenated_reference(raw))

    def test_author_year_must_be_unique(self):
        refs = [
            _entry(
                "1",
                "He et al. (2026) AMC23 mathematical dataset for reasoning.",
                year=2026,
            ),
            _entry(
                "2",
                "He et al. (2026) DeepMath mathematical dataset for reasoning.",
                year=2026,
            ),
        ]
        entry, basis = match_target_reference(
            refs,
            {"title": "", "year": 2026, "authors": ["Z. He"]},
            validate_v27=True,
        )
        self.assertIsNone(entry)
        self.assertEqual(basis, "author_year_ambiguous")

    def test_author_year_requires_title_overlap(self):
        refs = [
            _entry(
                "19",
                "He et al. (2026) AMC23 competition algebra geometry problems.",
                year=2026,
            )
        ]
        entry, basis = match_target_reference(
            refs,
            {
                "title": "DeepMath-103K: A Large-Scale Mathematical Dataset",
                "year": 2026,
                "authors": ["Z. He"],
            },
            validate_v27=True,
        )
        self.assertIsNone(entry)
        self.assertEqual(basis, "target_ref_not_found")


if __name__ == "__main__":
    unittest.main()
