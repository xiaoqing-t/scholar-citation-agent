"""Phase D 评测回归：P/R、needs_human 排除、paywalled/not_cited 分开、表数字=证据计数、冻结 sha256。

只读既有产物；不联网、不重跑 pipeline、不调用 LLM。
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval import phaseD_metrics as m  # noqa: E402


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _labels():
    return m.load_labels()


class PhaseDMetricsTest(unittest.TestCase):
    def test_precision_recall_synthetic(self):
        labels = [
            {"audit_id": "a", "row_type": "evidence", "status": "confirmed",
             "system_polarity": "positive", "gold_polarity": "positive"},
            {"audit_id": "b", "row_type": "evidence", "status": "confirmed",
             "system_polarity": "positive", "gold_polarity": "neutral"},
            {"audit_id": "c", "row_type": "evidence", "status": "confirmed",
             "system_polarity": "neutral", "gold_polarity": "positive"},
            {"audit_id": "d", "row_type": "evidence", "status": "confirmed",
             "system_polarity": "neutral", "gold_polarity": "neutral"},
        ]
        result = m.precision_recall(labels)
        self.assertEqual((result["tp"], result["fp"], result["fn"], result["tn"]), (1, 1, 1, 1))
        self.assertAlmostEqual(result["precision"], 0.5)
        self.assertAlmostEqual(result["recall"], 0.5)
        self.assertAlmostEqual(result["accuracy"], 0.5)

    def test_needs_human_and_not_assessable_excluded(self):
        labels = [
            {"audit_id": "a", "row_type": "evidence", "status": "confirmed",
             "system_polarity": "positive", "gold_polarity": "positive"},
            {"audit_id": "b", "row_type": "evidence", "status": "needs_human",
             "system_polarity": "positive", "gold_polarity": "positive"},
            {"audit_id": "c", "row_type": "evidence", "status": "not_assessable",
             "system_polarity": "positive", "gold_polarity": "positive"},
        ]
        result = m.precision_recall(labels)
        self.assertEqual(result["n_confirmed"], 1)
        self.assertEqual(result["system_positive"], 1)
        self.assertAlmostEqual(result["precision"], 1.0)
        self.assertAlmostEqual(result["recall"], 1.0)
        split = m.status_split(labels)
        self.assertEqual(split, {"audited": 3, "confirmed": 1, "needs_human": 1, "not_assessable": 1})

    def test_accuracy_metrics_match_audited_labels(self):
        labels = _labels()
        overall = m.precision_recall(labels)
        self.assertEqual(overall["n_confirmed"], 36)
        self.assertEqual((overall["tp"], overall["fp"], overall["fn"], overall["tn"]), (14, 1, 6, 15))
        self.assertAlmostEqual(overall["precision"], 14 / 15)
        self.assertAlmostEqual(overall["recall"], 14 / 20)

        quote = m.quote_fidelity(labels)
        self.assertEqual((quote["n_with_quote"], quote["n_quote_ok"]), (36, 36))
        self.assertAlmostEqual(quote["rate"], 1.0)

        location = m.location_precision(labels)
        self.assertEqual((location["n_confirmed"], location["n_location_ok"]), (36, 28))
        self.assertAlmostEqual(location["precision"], 28 / 36)

        identity = m.identity_precision(labels)
        self.assertEqual((identity["n_verified"], identity["n_identity_ok"]), (9, 9))
        self.assertAlmostEqual(identity["precision"], 1.0)

    def test_labels_valid_and_stratified(self):
        labels = _labels()
        self.assertEqual(m.validate_labels(labels), [])
        evidence = [row for row in labels if row.get("row_type") == "evidence"]
        paywalled = [row for row in labels if row.get("row_type") == "paywalled_no_evidence"]
        self.assertEqual(len(evidence), 52)
        self.assertEqual(len(paywalled), 4)
        self.assertTrue(40 <= len(evidence) <= 60)

        # 所有 system positive 都必须被审计（precision 是普查）。
        for scholar in m.SCHOLARS:
            rows = m.load_evidence_rows(scholar["base"])
            positives = {row["evidence_id"] for row in rows if row.get("polarity") == "positive"}
            audited = {
                row["evidence_id"]
                for row in evidence
                if row["scholar_key"] == scholar["key"]
            }
            self.assertTrue(positives.issubset(audited), f"{scholar['key']} positive 未全部审计")

    def test_paywalled_and_not_cited_are_separate(self):
        metrics = m.all_metrics()["scholars"]
        bci = metrics["zhengweilong"]
        self.assertEqual(bci["paywalled"], 8)
        self.assertEqual(bci["crossref_only"], 5)
        self.assertEqual(bci["context_only"], 1)
        self.assertEqual(bci["not_cited"], 0)
        self.assertEqual(bci["fulltext_unavailable_selected"], 13)
        # 13 = 1 context_only + 0 not_cited + 12 needs_review；paywalled 是子集，不能与 not_cited 相加。
        self.assertEqual(
            bci["context_only"] + bci["not_cited"]
            + bci["selected_status"].get("needs_review:fulltext_not_found", 0)
            + bci["selected_status"].get("needs_review:marker_search_failed_or_no_alias", 0),
            bci["fulltext_unavailable_selected"],
        )
        self.assertEqual(metrics["chenlu"]["not_cited"], 2)
        self.assertEqual(metrics["chenlu"]["paywalled"], 0)
        self.assertEqual(metrics["kaiyu"]["context_only"], 5)

    def test_transferability_table_matches_metrics(self):
        text = (ROOT / "out" / "phaseD" / "transferability.md").read_text(encoding="utf-8")
        lines = [line for line in text.splitlines() if line.strip().startswith("|")]
        header = None
        rows = {}
        for line in lines:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if "selected" in cells and "evidence" in cells and "located/selected" in cells:
                header = cells
                continue
            if (
                header
                and len(cells) == len(header)
                and cells
                and cells[0] in {"陈露", "俞凯", "王瑞", "郑伟龙"}
            ):
                rows[cells[0]] = cells
        self.assertIsNotNone(header, "找不到 transferability 表头")
        idx = {name: header.index(name) for name in ("selected", "evidence", "located", "positive")}

        expected = m.all_metrics()["scholars"]
        for scholar in m.SCHOLARS:
            cells = rows[scholar["name"]]
            item = expected[scholar["key"]]
            for name, index in idx.items():
                self.assertEqual(
                    int(cells[index]),
                    item[name],
                    f"{scholar['name']} {name} 表值 {cells[index]} != 证据计数 {item[name]}",
                )

    def test_bci_zero_positive_is_not_no_impact(self):
        bci = m.all_metrics()["scholars"]["zhengweilong"]
        self.assertEqual(bci["positive"], 0)
        self.assertEqual(bci["located"], 8)
        self.assertEqual(bci["paywalled"], 8)
        self.assertEqual(bci["fulltext_unavailable_selected"], 13)

        labels = [
            row for row in _labels()
            if row["scholar_key"] == "zhengweilong"
            and row.get("row_type") == "evidence"
            and row.get("status") == "confirmed"
            and row.get("gold_polarity") == "positive"
        ]
        self.assertEqual({row["evidence_id"] for row in labels}, {"F002", "F003", "F004"})
        self.assertEqual(len(labels), 3)

    def test_accuracy_table_matches_labels(self):
        text = (ROOT / "out" / "phaseD" / "accuracy.md").read_text(encoding="utf-8")
        lines = [line for line in text.splitlines() if line.strip().startswith("|")]
        header = None
        rows = {}
        for line in lines:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            if "audited" in cells and "confirmed" in cells and "TP" in cells:
                header = cells
                continue
            if (
                header
                and len(cells) == len(header)
                and cells
                and cells[0] in {"陈露", "俞凯", "王瑞", "郑伟龙"}
            ):
                rows[cells[0]] = cells
        self.assertIsNotNone(header, "找不到 accuracy 分学者表头")
        index = {name: header.index(name) for name in (
            "audited", "confirmed", "needs_human", "not_assessable",
            "sys pos", "gold pos", "TP", "FP", "FN",
        )}
        labels = _labels()
        for scholar in m.SCHOLARS:
            cells = rows[scholar["name"]]
            status = m.status_split(labels, scholar["key"])
            pr = m.precision_recall(labels, scholar["key"])
            expected = {
                "audited": status["audited"],
                "confirmed": status["confirmed"],
                "needs_human": status["needs_human"],
                "not_assessable": status["not_assessable"],
                "sys pos": pr["system_positive"],
                "gold pos": pr["gold_positive"],
                "TP": pr["tp"],
                "FP": pr["fp"],
                "FN": pr["fn"],
            }
            for name, value in expected.items():
                self.assertEqual(
                    int(cells[index[name]]), value,
                    f"{scholar['name']} {name} 表值 {cells[index[name]]} != {value}",
                )

    def test_metrics_json_matches_recomputation(self):
        payload = _load(ROOT / "out" / "phaseD" / "metrics.json")
        self.assertEqual(payload["scholars"], m.all_metrics()["scholars"])
        self.assertEqual(payload["audit"]["overall"], m.precision_recall(_labels()))
        self.assertEqual(
            payload["audit"]["by_scholar"]["zhengweilong"]["pr"]["recall"], 0.0
        )

    def test_audit_labels_are_not_human_gold(self):
        accuracy = (ROOT / "out" / "phaseD" / "accuracy.md").read_text(encoding="utf-8")
        self.assertIn("不是人工 gold", accuracy)
        payload = _load(ROOT / "eval" / "phaseD_labels.json")
        self.assertIn("不是人工 gold", payload.get("note", ""))


class PhaseDFrozenTest(unittest.TestCase):
    def test_frozen_sha256_unchanged(self):
        manifest = _load(ROOT / "tests" / "frozen_sha256.json")
        changed = []
        missing = []
        for rel, expected in manifest.items():
            path = (ROOT / rel).resolve()
            if not path.exists():
                missing.append(rel)
                continue
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual != expected:
                changed.append((rel, expected, actual))
        self.assertEqual(missing, [], f"冻结文件缺失: {missing}")
        self.assertEqual(changed, [], f"冻结文件被改动: {changed}")


if __name__ == "__main__":
    unittest.main()
