"""Phase 2a.1 分类器审计：5 个固定错误案例 + 共享 cue/主语守卫。"""

import unittest

from extract.classify import classify
from sampling import build_frame_v2a, positive_cue, stratify_v2a


FIELD_KEYWORDS = {
    "LGESQL": ["text-to-sql", "schema", "graph", "encoder", "sql"],
    "SciEval": ["science", "benchmark", "evaluation", "llm"],
    "WebSRC": ["web", "document", "reading comprehension", "dataset"],
}
KIND = {"LGESQL": "method", "SciEval": "benchmark", "WebSRC": "dataset"}

E003_QUOTE = (
    "In the context-independent setting, we use a widely-used approach RATSQL "
    "Wang et al. (2020a) and a SOTA approach LGESQL Cao et al. (2021) as the "
    "benchmark approaches to understand the characteristics of our dataset."
)
E010_QUOTE = (
    "In the comparative experiments, we selected four widely recognized benchmark "
    "methods—LLM [32], OR [33], Scieval [34], and AECC [35]—to ensure a fair and "
    "rigorous comparison."
)
E009_QUOTE = (
    "For Llama-3.2-3B, fine-tuning improves three of the four science benchmarks "
    "significantly: SciEval by + 5.5 +5.5 points, ScienceQA by + 2.1 +2.1 , and "
    "MoleculeQA by + 1.4 +1.4 ."
)
E015_QUOTE = (
    "We conducted extensive ablation studies on both SWDE and WebSRC to validate "
    "the contribution of each module."
)
E017_QUOTE = (
    "We also evaluate on WebSRC ( Chen et al., 2021 ) and VisualWebBench "
    "( Liu et al., 2024d ) for web UI question answering."
)

E001_QUOTE = (
    "To better integrate schema information, models like RAT-SQL ( Wang et al., "
    "2019 ) and RASAT ( Qi et al., 2022 ) incorporated relation-aware self-attention, "
    "while SADGA ( Cai et al., 2021 ) and LGESQL ( Cao et al., 2021 ) employed graph "
    "neural networks for schema-query relationships."
)


def _classify(work, quote, *, title="", venue=""):
    return classify(
        quote,
        work_aliases=[work],
        work_kind=KIND[work],
        citing_title=title,
        citing_venue=venue,
        field_keywords=FIELD_KEYWORDS[work],
    )


class TestFiveAuditCases(unittest.TestCase):
    def test_e003_baseline_is_not_positive(self):
        result = _classify(
            "LGESQL",
            E003_QUOTE,
            title="SeSQL: Yet Another Large-scale Session-level Chinese Text-to-SQL Dataset",
            venue="arXiv.org",
        )
        self.assertEqual(result["impact_type"].value, "baseline_comparison")
        self.assertEqual(result["polarity"].value, "neutral")
        self.assertIn("baseline_context", result["signal_refs"])

    def test_e010_off_topic_is_unclear_and_needs_review(self):
        result = _classify(
            "SciEval",
            E010_QUOTE,
            title="Environmental sustainability assessment based on accounting information audit",
            venue="PLoS ONE",
        )
        self.assertEqual(result["impact_type"].value, "off_topic_citation")
        self.assertEqual(result["polarity"].value, "unclear")
        self.assertTrue(result.get("needs_review"))
        self.assertTrue(any(s.startswith("off_topic:") for s in result["signal_refs"]))

    def test_e009_dataset_reuse_positive(self):
        result = _classify(
            "SciEval",
            E009_QUOTE,
            title="The WoW: A Large-Scale World Knowledge Corpus for Full-Lifecycle LLM Training",
        )
        self.assertEqual(result["impact_type"].value, "dataset_or_resource_reuse")
        self.assertEqual(result["polarity"].value, "positive")

    def test_e015_ablation_on_dataset_positive(self):
        result = _classify(
            "WebSRC",
            E015_QUOTE,
            title="AXE: Low-Cost Cross-Domain Web Structured Information Extraction",
        )
        self.assertEqual(result["impact_type"].value, "dataset_or_resource_reuse")
        self.assertEqual(result["polarity"].value, "positive")

    def test_e017_evaluate_on_dataset_positive(self):
        result = _classify(
            "WebSRC",
            E017_QUOTE,
            title="DAVE: A VLM Vision Encoder for Document Understanding and Web Agents",
            venue="International Conference on Learning Representations",
        )
        self.assertEqual(result["impact_type"].value, "dataset_or_resource_reuse")
        self.assertEqual(result["polarity"].value, "positive")


class TestSharedCueGuards(unittest.TestCase):
    def test_models_like_incorporated_not_cue_context(self):
        cue = positive_cue([E001_QUOTE], ["LGESQL"])
        self.assertTrue(cue["alias_in_context"])
        # 第三方主动句：有 cue 词但主语不合格。
        self.assertFalse(cue["cue_ok"])
        self.assertEqual(cue["cue_subject"], "third_party")

    def test_models_like_incorporate_goes_to_coverage_not_cue_context(self):
        entry = {
            "contexts": [E001_QUOTE],
            "citingPaper": {
                "paperId": "S2_CHESS",
                "title": "CHESS: Contextual Harnessing for Efficient SQL Synthesis",
                "year": 2024,
                "externalIds": {"DOI": "10.1000/chess", "ArXiv": ""},
                "authors": [{"name": "A. Author"}],
                "openAccessPdf": {
                    "url": "https://example.org/chess.pdf",
                    "status": "GOLD",
                },
            },
        }
        _, rows, _, _ = build_frame_v2a(
            {"work_key": "LGESQL", "work_id": "W_LGESQL"},
            [entry],
            frame_id="F_LGESQL",
            cap=200,
            year_from=2015,
            year_to=2026,
            aliases=["LGESQL"],
        )
        stratify_v2a(rows)
        self.assertNotEqual(rows[0]["stratum"], "cue_context")
        self.assertIn(rows[0]["stratum"], ("coverage", "random"))

    def test_baseline_not_upgraded_by_sota_or_outperform(self):
        quote = (
            "We use LGESQL as the benchmark approach, and our method outperforms "
            "this strong SOTA baseline on Spider."
        )
        result = _classify("LGESQL", quote, title="A Text-to-SQL Schema Encoder")
        self.assertEqual(result["impact_type"].value, "baseline_comparison")
        self.assertEqual(result["polarity"].value, "neutral")
        self.assertIn("positive_word_overridden", result["signal_refs"])
        self.assertIn("outperform_overridden", result["signal_refs"])

    def test_first_person_evaluate_on_dataset_is_cue(self):
        cue = positive_cue([E017_QUOTE], ["WebSRC"])
        self.assertTrue(cue["cue_ok"])
        self.assertEqual(cue["cue_subject"], "first_person")


if __name__ == "__main__":
    unittest.main()
