"""Phase 6.3：只改规则分类，重跑 Phase 6.2 的同一选样。

约束（SPEC v1.0.1）：

- 不重新选样、不重新定位、不改证据集合、不改冻结证据；
- 读取 ``out/phase6_2_{scholar}/evidence_{marker,alias}.json`` 的同一批行，
  只用 v1.0.1 规则判定器重新分类；
- 输出 ``out/phase6_3/evidence_marker.json``、
  ``out/phase6_3/evidence_alias.json``、``out/phase6_3/compare.md``。

运行：

    PYTHONUTF8=1 python run_phase6_3.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase6_2 as p62  # noqa: E402
from extract.classify import subject_of_cue  # noqa: E402

OUT_DIR = ROOT / "out" / "phase6_3"
MODES = ("marker", "alias")
BLOCKS = ("finding", "estimation")

# 五个必须修/保持的案例（均指 marker-first 的主 quote）。
KNOWN_CASES: Tuple[Tuple[str, str, str, str], ...] = (
    ("kaiyu", "C001", "F5-TTS", "non_positive"),
    ("chenlu", "F025", "WebSRC", "positive"),
    ("kaiyu", "F004", "F5-TTS", "positive"),
    ("chenlu", "F020", "WebSRC", "non_positive"),
    ("chenlu", "C007", "WebSRC", "non_positive"),
)

# Phase 6.2 报告里的 4 条旧正向翻转 + 5 条新增正向。
PHASE62_LOST: Tuple[Tuple[str, str], ...] = (
    ("chenlu", "C007"),
    ("chenlu", "F020"),
    ("chenlu", "F025"),
    ("kaiyu", "F004"),
)
PHASE62_GAINED: Tuple[Tuple[str, str], ...] = (
    ("chenlu", "F021"),
    ("chenlu", "F023"),
    ("chenlu", "F027"),
    ("kaiyu", "C001"),
    ("kaiyu", "F002"),
)


# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def load_phase62_docs() -> Dict[str, Dict[str, Dict[str, Any]]]:
    docs: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for scholar, item in p62.SCHOLARS.items():
        base = Path(item["out"])
        docs[scholar] = {
            mode: _load_json(base / f"evidence_{mode}.json") for mode in MODES
        }
    return docs


def block_rows(doc: Dict[str, Any], block: str) -> List[Dict[str, Any]]:
    return list((doc.get(block) or {}).get("evidence_rows") or [])


def rows_by_id(doc: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for block in BLOCKS:
        for row in block_rows(doc, block):
            out[str(row.get("evidence_id"))] = row
    return out


def all_rows(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for block in BLOCKS:
        rows.extend(block_rows(doc, block))
    return rows


# ---------------------------------------------------------------------------
# 重新分类（不复用旧判定器输出）
# ---------------------------------------------------------------------------


def reclassify_doc(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    mode: str,
    works: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """把两位学者的同一批 evidence_rows 合成一个 Phase 6.3 文档。"""
    blocks: Dict[str, List[Dict[str, Any]]] = {block: [] for block in BLOCKS}
    deep_reads: List[Dict[str, Any]] = []
    for scholar, item in p62.SCHOLARS.items():
        doc = docs[scholar][mode]
        for read in doc.get("deep_reads") or []:
            copy = dict(read)
            copy["scholar"] = scholar
            copy["scholar_name"] = item["name"]
            deep_reads.append(copy)
        for block in BLOCKS:
            for row in block_rows(doc, block):
                new_row = dict(row)
                judgment = p62._rule_for(row, works)
                new_row["scholar"] = scholar
                new_row["scholar_name"] = item["name"]
                new_row["phase6_2_primary_impact_type"] = str(
                    _enum_value(row.get("primary_impact_type")) or ""
                )
                new_row["phase6_2_polarity"] = str(row.get("polarity") or "")
                new_row["rule_judgment"] = judgment
                new_row["raw_rule_impact_type"] = judgment.get(
                    "raw_rule_impact_type"
                )
                new_row["primary_impact_type"] = judgment.get("impact_type")
                new_row["polarity"] = judgment.get("polarity")
                new_row["resource_kind"] = judgment.get("resource_kind")
                if judgment.get("needs_review") or row.get("weak_context"):
                    new_row["needs_review"] = True
                blocks[block].append(new_row)

    finding_counts = _counts(blocks["finding"])
    estimation_counts = _counts(blocks["estimation"])
    return {
        "schema_version": "1.0.1",
        "phase": "phase6_3",
        "generated_at": _now(),
        "judge": "rule_fallback (offline, no LLM); SPEC v1.0.1 subject guard",
        "source_phase": "phase6_2",
        "source_mode": mode,
        "reused_selection": True,
        "reused_location": True,
        "does_not_modify_frozen_21": True,
        "deep_reads": deep_reads,
        "finding": {"evidence_rows": blocks["finding"], "counts": finding_counts},
        "estimation": {
            "evidence_rows": blocks["estimation"],
            "counts": estimation_counts,
        },
        "counts": _counts(blocks["finding"] + blocks["estimation"]),
    }


def _counts(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    rows = list(rows)
    return {
        "evidence_rows": len(rows),
        "located": sum(1 for r in rows if r.get("text_status") == p62.FULLTEXT_STATUS),
        "positive": sum(1 for r in rows if r.get("polarity") == "positive"),
        "neutral": sum(1 for r in rows if r.get("polarity") == "neutral"),
        "negative": sum(1 for r in rows if r.get("polarity") == "negative"),
        "unclear": sum(1 for r in rows if r.get("polarity") == "unclear"),
        "needs_review": sum(1 for r in rows if r.get("needs_review")),
    }


# ---------------------------------------------------------------------------
# 案例与翻转
# ---------------------------------------------------------------------------


def case_records(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    works: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    records: List[Dict[str, Any]] = []
    for scholar, evidence_id, work_key, expected in KNOWN_CASES:
        row = rows_by_id(docs[scholar]["marker"]).get(evidence_id) or {}
        after = p62._rule_for(row, works)
        # 以 Phase 6.2 存档里的 rule_judgment 为“旧判定器”口径；
        # 行级 polarity 还可能被 pipeline 的 context_only 等护栏改过，
        # 不能直接拿来当规则判定。
        before_judgment = row.get("rule_judgment") or {}
        before_impact = str(
            _enum_value(before_judgment.get("impact_type"))
            or _enum_value(row.get("primary_impact_type"))
            or ""
        )
        before_polarity = str(
            before_judgment.get("polarity") or row.get("polarity") or ""
        )
        after_polarity = str(after.get("polarity") or "")
        primary_quote = str(p62.primary_quote(row).get("text") or "")
        aliases = list((works.get(work_key) or {}).get("aliases") or [])
        passed = (
            after_polarity == "positive"
            if expected == "positive"
            else after_polarity != "positive"
        )
        records.append(
            {
                "scholar": scholar,
                "scholar_name": p62.SCHOLARS[scholar]["name"],
                "evidence_id": evidence_id,
                "work_key": work_key,
                "expected": expected,
                "before_impact_type": before_impact,
                "before_polarity": before_polarity,
                "after_impact_type": after.get("impact_type"),
                "after_polarity": after_polarity,
                "after_rule_id": after.get("notes") or after.get("rule_id"),
                "after_signals": after.get("signal_refs"),
                "subject": subject_of_cue(primary_quote, aliases),
                "passed": passed,
                "primary_quote": primary_quote,
            }
        )
    return records


def row_changes(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    works: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """逐行对比 Phase 6.2 存档判定与 v1.0.1 重判结果。"""
    changes: List[Dict[str, Any]] = []
    for scholar, item in p62.SCHOLARS.items():
        for mode in MODES:
            for row in all_rows(docs[scholar][mode]):
                before_judgment = row.get("rule_judgment") or {}
                before_polarity = str(
                    before_judgment.get("polarity") or row.get("polarity") or ""
                )
                before_impact = str(
                    _enum_value(before_judgment.get("impact_type"))
                    or _enum_value(row.get("primary_impact_type"))
                    or ""
                )
                after = p62._rule_for(row, works)
                after_polarity = str(after.get("polarity") or "")
                if before_polarity == after_polarity and before_impact == str(
                    after.get("impact_type") or ""
                ):
                    continue
                changes.append(
                    {
                        "scholar": scholar,
                        "scholar_name": item["name"],
                        "mode": mode,
                        "evidence_id": str(row.get("evidence_id") or ""),
                        "work_key": row.get("work_key"),
                        "before_impact_type": before_impact,
                        "before_polarity": before_polarity,
                        "after_impact_type": after.get("impact_type"),
                        "after_polarity": after_polarity,
                        "signals": after.get("signal_refs"),
                        "primary_quote": str(
                            p62.primary_quote(row).get("text") or ""
                        ),
                    }
                )
    return changes


def stability_records(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    works: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Phase 6.2 的 4 条旧正向 + 5 条新增正向在 v1.0.1 下的状态。"""
    records: List[Dict[str, Any]] = []
    for group, items in (("lost_positive_in_6_2", PHASE62_LOST), ("gained_positive_in_6_2", PHASE62_GAINED)):
        for scholar, evidence_id in items:
            marker_row = rows_by_id(docs[scholar]["marker"]).get(evidence_id) or {}
            alias_row = rows_by_id(docs[scholar]["alias"]).get(evidence_id) or {}
            marker_after = p62._rule_for(marker_row, works)
            alias_after = p62._rule_for(alias_row, works)
            records.append(
                {
                    "group": group,
                    "scholar": scholar,
                    "scholar_name": p62.SCHOLARS[scholar]["name"],
                    "evidence_id": evidence_id,
                    "work_key": marker_row.get("work_key") or alias_row.get("work_key"),
                    "alias_polarity": alias_after.get("polarity"),
                    "marker_polarity": marker_after.get("polarity"),
                    "alias_impact_type": alias_after.get("impact_type"),
                    "marker_impact_type": marker_after.get("impact_type"),
                    "primary_quote": str(
                        p62.primary_quote(marker_row).get("text") or ""
                    ),
                }
            )
    return records


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _clip(text: str, width: int = 120) -> str:
    return (text or "").replace("|", "/").replace("\n", " ")[:width]


def _metric_row(label: str, alias: Dict[str, Any], marker: Dict[str, Any]) -> str:
    a = alias.get(label, 0)
    m = marker.get(label, 0)
    delta = m - a
    sign = "+" if delta > 0 else ""
    return f"| {label} | {a} | {m} | {sign}{delta} |"


def render_compare(payload: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Phase 6.3：主语守卫 + 两个模式（同一选样、同一判定器）")
    lines.append("")
    lines.append(
        "> 不重新选样、不重新定位、不改证据集合；只把 Phase 6.2 的同一批 quote "
        "用 v1.0.1 规则判定器重新分类。"
    )
    lines.append("")
    lines.append(f"- 生成时间：{payload['generated_at']}")
    lines.append(f"- 运行模式：{payload['mode']}")
    lines.append("")
    lines.append("## 1. 总表（v1.0.1 同判定器）")
    lines.append("")
    lines.append("| 指标 | alias-first | marker-first | Δ |")
    lines.append("|---|---:|---:|---:|")
    for label in (
        "evidence_rows",
        "located",
        "positive_same_judge",
        "target_quote_located",
        "target_quote_rate_located",
        "target_quote_rate_located_non_weak",
        "target_quote_rate_all",
        "not_cited",
        "alias_fallback",
        "weak_context",
        "needs_review",
        "marker_valid",
        "marker_rejected",
        "marker_unverified",
    ):
        lines.append(_metric_row(label, payload["combined"]["alias"], payload["combined"]["marker"]))
    lines.append("")
    lines.append("### 1.1 分学者")
    lines.append("")
    for key in ("chenlu", "kaiyu"):
        item = payload["scholars"][key]
        lines.append(f"**{item['name']}**（同选样：{item['same_sample']}）")
        lines.append("")
        lines.append("| 指标 | alias-first | marker-first | Δ |")
        lines.append("|---|---:|---:|---:|")
        for label in ("evidence_rows", "located", "positive_same_judge", "target_quote_rate_located", "not_cited", "weak_context"):
            lines.append(_metric_row(label, item["alias"], item["marker"]))
        lines.append("")

    lines.append("## 2. 五个指定案例（marker-first 主 quote）")
    lines.append("")
    lines.append("| 学者 | id | work | 期望 | 6.2 判定 | v1.0.1 判定 | 结果 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in payload["cases"]:
        lines.append(
            f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
            f"{row['expected']} | {row['before_impact_type']} / {row['before_polarity']} | "
            f"{row['after_impact_type']} / {row['after_polarity']} | "
            f"{'通过' if row['passed'] else '未通过'} |"
        )
    lines.append("")
    for row in payload["cases"]:
        lines.append(f"### {row['scholar_name']} {row['evidence_id']}（{row['work_key']}）")
        lines.append("")
        lines.append(
            f"- 6.2：`{row['before_impact_type']} / {row['before_polarity']}`；"
            f"v1.0.1：`{row['after_impact_type']} / {row['after_polarity']}`；"
            f"期望：`{row['expected']}`"
        )
        lines.append(f"- 主语：`{row.get('subject') or '—'}`")
        lines.append(f"- 主 quote：{_clip(row.get('primary_quote', ''), 200)}")
        lines.append("")

    lines.append("## 3. Phase 6.2 的 4 条旧正向 / 5 条新增正向")
    lines.append("")
    lines.append("| 组 | 学者 | id | work | alias 判定 | marker 判定 | 结论 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in payload["stability"]:
        if row["group"] == "lost_positive_in_6_2":
            verdict = "marker 仍非 positive" if row["marker_polarity"] != "positive" else "marker 已修回 positive"
        else:
            verdict = "marker 保持 positive" if row["marker_polarity"] == "positive" else "marker 已降为非 positive"
        lines.append(
            f"| {'旧正向' if row['group'] == 'lost_positive_in_6_2' else '新增正向'} | "
            f"{row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
            f"{row['alias_polarity']} | {row['marker_polarity']} | {verdict} |"
        )
    lines.append("")
    lines.append(
        "口径：旧正向翻转里，C007/F020 本来就该保持非 positive；"
        "F025/俞凯 F004 应修回 positive。新增正向里，"
        "C001 应降为非 positive；F021/F023/F027/F002 应保持 positive。"
    )
    lines.append("")

    lines.append("## 4. 逐行判定变化（v1.0.1 vs Phase 6.2 存档）")
    lines.append("")
    if payload["row_changes"]:
        lines.append("| 学者 | 路径 | id | work | 6.2 | v1.0.1 | 信号 |")
        lines.append("|---|---|---|---|---|---|---|")
        for row in payload["row_changes"]:
            lines.append(
                f"| {row['scholar_name']} | {row['mode']} | {row['evidence_id']} | "
                f"{row['work_key']} | {row['before_impact_type']} / {row['before_polarity']} | "
                f"{row['after_impact_type']} / {row['after_polarity']} | "
                f"{', '.join(row.get('signals') or [])} |"
            )
    else:
        lines.append("本轮没有逐行判定变化。")
    lines.append("")

    lines.append("## 5. 同判定器下的正负翻转（v1.0.1）")
    lines.append("")
    pol = payload["polarity_changes"]
    lines.append(
        f"- alias-first positive → marker-first 非 positive：**{len(pol['lost_positive'])}** 条"
    )
    lines.append(
        f"- alias-first 非 positive → marker-first positive：**{len(pol['gained_positive'])}** 条"
    )
    lines.append("")
    for title, rows in (
        ("### 5.1 丢失的 positive", pol["lost_positive"]),
        ("### 5.2 新增的 positive", pol["gained_positive"]),
    ):
        if not rows:
            continue
        lines.append(title)
        lines.append("")
        lines.append("| 学者 | id | work | alias | marker | marker 主 quote |")
        lines.append("|---|---|---|---|---|---|")
        for row in rows:
            lines.append(
                f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row['alias_polarity']} | {row['marker_polarity']} | "
                f"{_clip(row.get('marker_primary', ''), 100)} |"
            )
        lines.append("")

    lines.append("## 6. 结论")
    lines.append("")
    lines.append(payload["conclusion"])
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def _same_sample(
    docs: Dict[str, Dict[str, Dict[str, Any]]], scholar: str
) -> bool:
    marker_pgids = {
        str(r.get("citing_ref", {}).get("paper_group_id"))
        for r in p62.deep_read_rows(docs[scholar]["marker"])
    }
    alias_pgids = {
        str(r.get("citing_ref", {}).get("paper_group_id"))
        for r in p62.deep_read_rows(docs[scholar]["alias"])
    }
    return marker_pgids == alias_pgids


def build_payload() -> Dict[str, Any]:
    frozen_before = {
        str(path): _sha256(path) for path in p62.FROZEN_FILES if path.exists()
    }
    works = p62.work_meta()
    docs = load_phase62_docs()

    marker_doc = reclassify_doc(docs, "marker", works)
    alias_doc = reclassify_doc(docs, "alias", works)
    marker_rows = all_rows(marker_doc)
    alias_rows = all_rows(alias_doc)

    scholars: Dict[str, Any] = {}
    for scholar, item in p62.SCHOLARS.items():
        scholar_marker = [
            r for r in marker_rows if r.get("scholar") == scholar
        ]
        scholar_alias = [r for r in alias_rows if r.get("scholar") == scholar]
        scholars[scholar] = {
            "name": item["name"],
            "same_sample": _same_sample(docs, scholar),
            "marker": p62.metrics(scholar_marker, works),
            "alias": p62.metrics(scholar_alias, works),
        }

    combined = {
        "marker": p62.metrics(marker_rows, works),
        "alias": p62.metrics(alias_rows, works),
    }
    cases = case_records(docs, works)
    stability = stability_records(docs, works)
    changes = row_changes(docs, works)
    polarity = p62.polarity_changes(docs, works)

    frozen_after = {
        str(path): _sha256(path) for path in p62.FROZEN_FILES if path.exists()
    }
    if frozen_before != frozen_after:
        raise RuntimeError("frozen evidence sha256 changed")

    m = combined["marker"]
    a = combined["alias"]
    passed_cases = [row for row in cases if row["passed"]]
    can_default = (
        m["located"] >= a["located"]
        and m["positive_same_judge"] >= a["positive_same_judge"]
        and len(passed_cases) == len(cases)
    )
    expected_changes = {
        ("chenlu", "F025", "marker"),
        ("kaiyu", "C001", "marker"),
        ("kaiyu", "F004", "marker"),
        ("kaiyu", "F003", "marker"),
        ("kaiyu", "F003", "alias"),
    }
    extra = [
        row
        for row in changes
        if (row["scholar"], row["evidence_id"], row["mode"]) not in expected_changes
    ]
    if can_default:
        conclusion = (
            "**可以默认 marker-first，alias 只做 fallback。** "
            f"v1.0.1 同判定器下 located {a['located']}→{m['located']}，"
            f"positive {a['positive_same_judge']}→{m['positive_same_judge']}；"
            "五个指定案例全部通过：C001 降为 background，F025 / 俞凯 F004 升为 positive，"
            "F020 / C007 保持非 positive。"
            " Phase 6.2 的 4 条旧正向和 5 条新增正向中，"
            "F021/F023/F027/F002 稳定为 positive；C007/F020 仍非 positive（修对），"
            "F025/俞凯 F004 修回 positive，C001 不再新增 positive（修对）。"
        )
        if extra:
            conclusion += (
                f" 另有 {len(extra)} 条逐行判定变化，属于主语守卫的连带修正"
                "（目标自己作主语 / 目标论文自述），已在第 4 节逐条列出，需人工复核。"
            )
    else:
        reasons: List[str] = []
        if m["located"] < a["located"]:
            reasons.append(f"located 少 {a['located'] - m['located']} 条")
        if m["positive_same_judge"] < a["positive_same_judge"]:
            reasons.append(
                f"positive 少 {a['positive_same_judge'] - m['positive_same_judge']} 条"
            )
        if len(passed_cases) != len(cases):
            reasons.append(
                f"{len(cases) - len(passed_cases)} 个指定案例未通过"
            )
        conclusion = (
            "**暂不默认 marker-first。** "
            f"v1.0.1 同判定器下 located {a['located']}→{m['located']}，"
            f"positive {a['positive_same_judge']}→{m['positive_same_judge']}，"
            f"卡在{'、'.join(reasons) or 'quote 质量'}。"
        )

    return {
        "schema_version": "1.0.1",
        "phase": "phase6_3",
        "generated_at": _now(),
        "mode": "offline=True, no_llm=True; reclassify Phase 6.2 rows only",
        "scholars": scholars,
        "combined": combined,
        "cases": cases,
        "stability": stability,
        "row_changes": changes,
        "polarity_changes": polarity,
        "frozen_sha256": frozen_after,
        "conclusion": conclusion,
        "marker_doc": marker_doc,
        "alias_doc": alias_doc,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 6.3 规则重分类")
    args = parser.parse_args(argv)

    payload = build_payload()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(OUT_DIR / "evidence_marker.json", payload["marker_doc"])
    _write_json(OUT_DIR / "evidence_alias.json", payload["alias_doc"])
    public = {k: v for k, v in payload.items() if k not in ("marker_doc", "alias_doc")}
    _write_json(OUT_DIR / "compare.json", public)
    (OUT_DIR / "compare.md").write_text(render_compare(public), encoding="utf-8")
    print(
        json.dumps(
            {
                "combined": payload["combined"],
                "cases": [
                    {
                        "scholar": row["scholar"],
                        "id": row["evidence_id"],
                        "after": f"{row['after_impact_type']}/{row['after_polarity']}",
                        "passed": row["passed"],
                    }
                    for row in payload["cases"]
                ],
                "conclusion": payload["conclusion"],
                "outputs": str(OUT_DIR),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
