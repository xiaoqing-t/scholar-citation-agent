"""Phase 0 端到端测试：fixture → 定位 → 分类 → EvidenceRow → 报告。"""

import json
import re
import tempfile
import unittest
from pathlib import Path

import run_phase0
from extract.classify import classify
from extract.locate import locate_in_blocks
from sources.fixture import fulltext_blocks, load_fixture


class TestLocateClassify(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_fixture(run_phase0.DEFAULT_FIXTURE_DIR)
        cls.citing = cls.data["citing_paper.json"]
        cls.work = cls.data["work.json"]

    def test_locate_returns_fulltext_exact_with_section_page(self):
        quote = locate_in_blocks(
            fulltext_blocks(self.citing),
            self.citing["target_quote"]["text"],
            quote_id_value="E001-Q1",
        )
        self.assertEqual(quote.location_status.value, "fulltext_exact")
        self.assertEqual(quote.section, "Implementation Details")
        self.assertEqual(quote.page, 5)

    def test_classify_method_adoption_positive(self):
        result = classify(
            self.citing["target_quote"]["text"],
            work_aliases=self.work["aliases"],
            citing_authors=self.citing["authors"],
            work_authors=[a["name"] for a in self.work["authors"]],
        )
        self.assertEqual(result["impact_type"].value, "method_adoption")
        self.assertEqual(result["polarity"].value, "positive")


class TestPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        cls.result = run_phase0.run(
            fixture_dir=run_phase0.DEFAULT_FIXTURE_DIR,
            out_dir=cls.out,
        )
        cls.evidence = json.loads(
            (cls.out / "evidence.json").read_text(encoding="utf-8")
        )
        cls.manifest = json.loads(
            (cls.out / "run_manifest.json").read_text(encoding="utf-8")
        )
        cls.html = (cls.out / "report.html").read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_outputs_exist(self):
        for name in ("evidence.json", "run_manifest.json", "report.html", "run_log.jsonl"):
            self.assertTrue((self.out / name).exists(), name)

    def test_pipeline_creates_one_evidence_row(self):
        rows = self.evidence["evidence_rows"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["evidence_id"], "E001")
        self.assertEqual(row["record_kind"], "evidence")
        self.assertEqual(row["polarity"], "positive")
        self.assertEqual(row["primary_impact_type"], "method_adoption")
        self.assertEqual(row["text_status"], "fulltext_located")

        quote = row["quotes"][0]
        self.assertEqual(quote["location_status"], "fulltext_exact")
        self.assertEqual(quote["section"], "Implementation Details")
        self.assertEqual(quote["page"], 5)

        version = row["version_reads"][0]
        self.assertTrue(version["url"])
        self.assertEqual(version["format"], "pdf")
        self.assertTrue(version["fetched_at"])

    def test_report_contains_quote_section_page_version(self):
        row = self.evidence["evidence_rows"][0]
        self.assertIn(row["quotes"][0]["text"], self.html)
        self.assertIn("Implementation Details", self.html)
        self.assertIn("页码：<b>5</b>", self.html)
        self.assertIn(row["version_reads"][0]["url"], self.html)

    def test_report_numbers_equal_evidence_counts(self):
        rows = self.evidence["evidence_rows"]
        expected = {
            "evidence_count": len(rows),
            "quote_count": sum(len(r["quotes"]) for r in rows),
            "positive_count": sum(1 for r in rows if r["polarity"] == "positive"),
            "fulltext_exact_count": sum(
                1
                for r in rows
                for q in r["quotes"]
                if q["location_status"] == "fulltext_exact"
            ),
        }
        for metric, value in expected.items():
            match = re.search(
                rf'data-metric="{metric}">(\d+)<', self.html
            )
            self.assertIsNotNone(match, metric)
            self.assertEqual(int(match.group(1)), value, metric)

    def test_manifest_has_required_fields(self):
        for key in (
            "run_id",
            "input_hash",
            "code_sha",
            "started_at",
            "ended_at",
            "exit_status",
        ):
            self.assertTrue(self.manifest.get(key), key)
        self.assertEqual(self.manifest["exit_status"], "success")
        self.assertEqual(len(self.manifest["code_sha"]), 64)
        self.assertEqual(len(self.manifest["input_hash"]), 64)

    def test_input_hash_stable_across_output_paths(self):
        # fixture 内容相同，换输出目录不应改变 input_hash。
        with tempfile.TemporaryDirectory() as other:
            result2 = run_phase0.run(
                fixture_dir=run_phase0.DEFAULT_FIXTURE_DIR,
                out_dir=Path(other),
            )
        self.assertEqual(
            self.manifest["input_hash"], result2["manifest"]["input_hash"]
        )


if __name__ == "__main__":
    unittest.main()
