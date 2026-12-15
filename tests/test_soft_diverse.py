"""Phase A.1：auto_top_cited_soft_diverse 的软多样性规则。"""

from __future__ import annotations

import unittest

import run_input_only as rio


def _c(title: str, kind: str, cites: int, rank: int = 0) -> dict:
    return {
        "title": title,
        "kind": kind,
        "year": 2020,
        "cited_by_count": cites,
        "global_rank": rank,
    }


class TestSoftDiverseSelection(unittest.TestCase):
    def test_low_cited_dataset_cannot_displace_high_cited_method(self) -> None:
        candidates = [
            _c("Method A", "method", 1000, 1),
            _c("Method B", "method", 900, 2),
            _c("Method C", "model", 800, 3),
            _c("Dataset D", "dataset", 10, 4),
            _c("Benchmark E", "benchmark", 9, 5),
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        self.assertEqual(
            [item["title"] for item in selected],
            ["Method A", "Method B", "Method C"],
        )
        self.assertNotIn("Dataset D", {item["title"] for item in selected})

    def test_replace_second_dataset_only_when_075_rule_met(self) -> None:
        candidates = [
            _c("Dataset A", "dataset", 900, 1),
            _c("Method B", "method", 800, 2),
            _c("Benchmark C", "benchmark", 100, 3),
            _c("Method D", "method", 80, 4),  # 80 >= 75，可替换
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        titles = {item["title"] for item in selected}
        self.assertIn("Method D", titles)
        self.assertNotIn("Benchmark C", titles)
        self.assertEqual(
            {item["kind"] for item in selected} & {"dataset", "benchmark"},
            {"dataset"},
        )

    def test_second_dataset_kept_when_replacement_below_075(self) -> None:
        candidates = [
            _c("Dataset A", "dataset", 900, 1),
            _c("Method B", "method", 800, 2),
            _c("Benchmark C", "benchmark", 100, 3),
            _c("Method D", "method", 70, 4),  # 70 < 75，不能替换
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        titles = {item["title"] for item in selected}
        self.assertIn("Benchmark C", titles)
        self.assertNotIn("Method D", titles)
        victim = next(item for item in selected if item["title"] == "Benchmark C")
        self.assertIn("软约束未触发", victim["selection_reason"])

    def test_at_least_one_method_or_model(self) -> None:
        candidates = [
            _c("Dataset A", "dataset", 1000, 1),
            _c("Benchmark B", "benchmark", 900, 2),
            _c("Dataset C", "dataset", 800, 3),
            _c("Method D", "method", 700, 4),
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        self.assertTrue(
            any(item["kind"] in rio.METHOD_LIKE for item in selected),
            [item["title"] for item in selected],
        )

    def test_no_method_candidate_records_unmet_instead_of_fabricating(self) -> None:
        candidates = [
            _c("Dataset A", "dataset", 1000, 1),
            _c("Benchmark B", "benchmark", 900, 2),
            _c("Dataset C", "dataset", 800, 3),
            _c("Survey D", "survey", 100, 4),
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        self.assertFalse(any(item["kind"] in rio.METHOD_LIKE for item in selected))
        self.assertTrue(any("至少 1 篇 method/model 未满足" in item["selection_reason"]
                            for item in selected))

    def test_selection_score_has_type_bonus(self) -> None:
        method = _c("Method A", "method", 100, 1)
        dataset = _c("Dataset B", "dataset", 100, 2)
        self.assertGreater(rio.selection_score(method), rio.selection_score(dataset))

    def test_pool_is_limited_to_three_times_max_works(self) -> None:
        candidates = [
            _c(f"Method {index}", "method", 1000 - index, index + 1)
            for index in range(20)
        ]
        selected = rio.select_soft_diverse_works(candidates, 3)
        # 池只有前 9 篇；第 10 篇之后不可能入选。
        self.assertTrue(all(item["global_rank"] <= 9 for item in selected))


if __name__ == "__main__":
    unittest.main()
