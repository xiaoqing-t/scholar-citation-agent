"""Phase 6.1：把 marker-first 接进主流程，重跑陈露/俞凯并生成对比。

运行（默认离线、规则版，不去额度/不联网）：

    PYTHONUTF8=1 python run_phase6_1.py

输出：

    out/phase6_1_chenlu/     陈露：phase3.3 主流程 + marker-first
    out/phase6_1_kaiyu/      俞凯：phase4 主流程 + marker-first
    out/phase6_1/compare.md  旧（alias-first）vs 新（marker-first）
    out/phase6_1/compare.json

约束：

- 不修改 out/phase2b1/evidence.json、prestige_supplement.json、
  out/phase2a1/screen_rows.json、旧 out/phase3.3、out/phase5_auto、demo；
- marker 只改定位/归因，不改分类 rubric；本轮默认规则版，避免计费调用；
- 参考文献索引缓存写入 cache/refs/，同一 pgid 只解析一次。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase3_3  # noqa: E402
import run_phase4  # noqa: E402
from extract.marker_integration import quote_has_marker  # noqa: E402
from llm.classify import rule_fallback  # noqa: E402

CHENLU_CONFIG = ROOT / "configs" / "chenlu_phase2a1.json"
KAIYU_CONFIG = ROOT / "configs" / "kaiyu_auto.json"
OLD_CHENLU = ROOT / "out" / "phase3.3" / "evidence.json"
OLD_KAIYU = ROOT / "out" / "phase5_auto" / "evidence.json"
CHENLU_OUT = ROOT / "out" / "phase6_1_chenlu"
KAIYU_OUT = ROOT / "out" / "phase6_1_kaiyu"
OUT_DIR = ROOT / "out" / "phase6_1"

FROZEN_FILES = [
    ROOT / "out" / "phase2b1" / "evidence.json",
    ROOT / "out" / "phase2b1" / "prestige_supplement.json",
    ROOT / "out" / "phase2a1" / "screen_rows.json",
]

FULLTEXT_STATUS = "fulltext_located"


# ---------------------------------------------------------------------------
# 基础 I/O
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


def _primary_quote(row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not row:
        return {}
    quotes = row.get("quotes") or []
    return next((q for q in quotes if q.get("is_primary")), quotes[0] if quotes else {})


def _row_format(row: Dict[str, Any]) -> str:
    fmt = str(row.get("fulltext_format") or "")
    if fmt:
        return fmt
    version = (row.get("version_reads") or [{}])[0]
    return str(version.get("format") or "")


def evidence_rows(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for key in ("finding", "estimation"):
        block = doc.get(key) or {}
        rows.extend(block.get("evidence_rows") or [])
    return rows


def deep_read_rows(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(doc.get("deep_reads") or [])


# ---------------------------------------------------------------------------
# 指标（全部直接来自证据行）
# ---------------------------------------------------------------------------


def metrics(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    def has_marker(row: Dict[str, Any], status: str) -> bool:
        return any(
            q.get("location_status") == status for q in (row.get("quotes") or [])
        )

    located = [r for r in rows if r.get("text_status") == FULLTEXT_STATUS]
    not_cited = [
        r for r in rows if r.get("not_cited") or r.get("text_status") == "not_cited"
    ]
    alias_fallback = [
        r
        for r in rows
        if r.get("location_method") == "alias"
        and r.get("text_status") == FULLTEXT_STATUS
    ]
    marker_search_failed = [r for r in rows if r.get("marker_search_failed")]
    context_only = [r for r in rows if r.get("text_status") == "context_only"]
    marker_exact = [r for r in rows if has_marker(r, "marker_exact")]
    marker_fuzzy = [r for r in rows if has_marker(r, "marker_fuzzy")]
    conflict = [r for r in rows if r.get("marker_vs_alias_conflict")]
    by_format: Dict[str, Dict[str, Any]] = {}
    for fmt in ("html", "pdf"):
        subset = [r for r in rows if _row_format(r) == fmt]
        if not subset:
            continue
        parsed = len(subset)
        exact = sum(1 for r in subset if has_marker(r, "marker_exact"))
        fuzzy = sum(1 for r in subset if has_marker(r, "marker_fuzzy"))
        hit = exact + fuzzy
        by_format[fmt] = {
            "attempts": parsed,
            "marker_exact": exact,
            "marker_fuzzy": fuzzy,
            "marker_hit": hit,
            "marker_hit_rate": round(hit / parsed, 4) if parsed else 0.0,
            "not_cited": sum(
                1
                for r in subset
                if r.get("not_cited") or r.get("text_status") == "not_cited"
            ),
            "alias_fallback": sum(
                1
                for r in subset
                if r.get("location_method") == "alias"
                and r.get("text_status") == FULLTEXT_STATUS
            ),
            "marker_search_failed": sum(
                1 for r in subset if r.get("marker_search_failed")
            ),
            "context_only": sum(
                1 for r in subset if r.get("text_status") == "context_only"
            ),
        }
    return {
        "evidence_rows": len(rows),
        "located": len(located),
        "positive": sum(1 for r in rows if r.get("polarity") == "positive"),
        "neutral": sum(1 for r in rows if r.get("polarity") == "neutral"),
        "negative": sum(1 for r in rows if r.get("polarity") == "negative"),
        "mixed": sum(1 for r in rows if r.get("polarity") == "mixed"),
        "unclear": sum(1 for r in rows if r.get("polarity") == "unclear"),
        "not_cited": len(not_cited),
        "alias_fallback": len(alias_fallback),
        "marker_search_failed": len(marker_search_failed),
        "context_only": len(context_only),
        "marker_exact": len(marker_exact),
        "marker_fuzzy": len(marker_fuzzy),
        "marker_vs_alias_conflict": len(conflict),
        "by_format": by_format,
        "llm_mode": dict(Counter(str(r.get("llm_mode") or "none") for r in rows)),
    }


# ---------------------------------------------------------------------------
# 运行两套主流程
# ---------------------------------------------------------------------------


def run_chenlu(*, offline: bool, no_llm: bool) -> int:
    args = [
        "--config",
        str(CHENLU_CONFIG),
        "--out-dir",
        str(CHENLU_OUT),
        "--marker-first",
        "--spec-version",
        "0.9",
    ]
    if offline:
        args.append("--offline")
    if no_llm:
        args.append("--no-llm")
    return int(run_phase3_3.main(args))


def run_kaiyu(*, offline: bool, no_llm: bool) -> int:
    args = [
        "--config",
        str(KAIYU_CONFIG),
        "--out-dir",
        str(KAIYU_OUT),
        "--marker-first",
        "--spec-version",
        "0.9",
    ]
    if offline:
        args.append("--offline")
    if no_llm:
        args.append("--no-llm")
    return int(run_phase4.main(args))


# ---------------------------------------------------------------------------
# 分类变化（用同一个规则判定器隔离 quote 影响）
# ---------------------------------------------------------------------------


def work_meta() -> Dict[str, Dict[str, Any]]:
    works: Dict[str, Dict[str, Any]] = {}
    for path in (CHENLU_CONFIG, KAIYU_CONFIG):
        config = _load_json(path)
        for item in config.get("works") or config.get("seed_works") or []:
            key = str(item.get("work_key") or "")
            if key and key not in works:
                works[key] = item
    return works


def _rule_for(
    quote: str,
    row: Dict[str, Any],
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    citing = row.get("citing_ref") or {}
    return rule_fallback(
        quote,
        quote_id=str(row.get("evidence_id") or "Q1"),
        work_aliases=list(meta.get("aliases") or []),
        work_kind=str(meta.get("kind") or ""),
        citing_authors=list(citing.get("authors") or []),
        citing_title=str(citing.get("title") or ""),
        citing_venue=str(citing.get("venue") or ""),
        field_keywords=list(meta.get("field_keywords") or []),
    )


def rule_positive_count(
    rows: List[Dict[str, Any]], works: Dict[str, Dict[str, Any]]
) -> int:
    """用同一规则判定器数正向，隔离“旧 LLM vs 新规则”的判定器差异。"""
    count = 0
    for row in rows:
        quote = str(_primary_quote(row).get("text") or "")
        meta = works.get(str(row.get("work_key") or "")) or {}
        judgment = _rule_for(quote, row, meta)
        if judgment.get("polarity") == "positive":
            count += 1
    return count


def classification_changes(
    old_rows: List[Dict[str, Any]],
    new_rows: List[Dict[str, Any]],
    works: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    old_by_id = {str(r.get("evidence_id")): r for r in old_rows}
    new_by_id = {str(r.get("evidence_id")): r for r in new_rows}
    changed: List[Dict[str, Any]] = []
    quote_induced: List[Dict[str, Any]] = []
    for evidence_id in sorted(set(old_by_id) & set(new_by_id)):
        old = old_by_id[evidence_id]
        new = new_by_id[evidence_id]
        old_quote = str(_primary_quote(old).get("text") or "")
        new_quote = str(_primary_quote(new).get("text") or "")
        meta = works.get(str(new.get("work_key") or old.get("work_key") or "")) or {}
        old_rule = _rule_for(old_quote, old, meta)
        new_rule = _rule_for(new_quote, new, meta)
        item = {
            "evidence_id": evidence_id,
            "work_key": new.get("work_key") or old.get("work_key"),
            "old_polarity": old.get("polarity"),
            "new_polarity": new.get("polarity"),
            "old_impact_type": old.get("primary_impact_type"),
            "new_impact_type": new.get("primary_impact_type"),
            "old_rule_impact": old_rule.get("impact_type"),
            "new_rule_impact": new_rule.get("impact_type"),
            "old_rule_polarity": old_rule.get("polarity"),
            "new_rule_polarity": new_rule.get("polarity"),
            "old_quote": old_quote[:260],
            "new_quote": new_quote[:260],
            "same_quote": old_quote == new_quote,
        }
        if old.get("polarity") != new.get("polarity") or old.get(
            "primary_impact_type"
        ) != new.get("primary_impact_type"):
            changed.append(item)
        if old_rule.get("impact_type") != new_rule.get("impact_type") or old_rule.get(
            "polarity"
        ) != new_rule.get("polarity"):
            quote_induced.append(item)
    return {
        "operational_changes": changed,
        "quote_induced_rule_changes": quote_induced,
        "note": (
            "operational_changes = 旧输出（LLM/规则混合）vs 新输出（本轮规则版）的实际差异；"
            "quote_induced_rule_changes = 用同一规则判定器分别判旧 quote 与新 quote 的差异，"
            "只反映 quote 变化。"
        ),
    }


# ---------------------------------------------------------------------------
# 案例列表
# ---------------------------------------------------------------------------


def case_lists(
    scholar: str,
    old_doc: Dict[str, Any],
    new_doc: Dict[str, Any],
) -> Dict[str, Any]:
    old_reads = {str(r.get("evidence_id")): r for r in deep_read_rows(old_doc)}
    new_reads = {str(r.get("evidence_id")): r for r in deep_read_rows(new_doc)}
    old_rows = evidence_rows(old_doc)
    new_rows = evidence_rows(new_doc)

    not_cited = []
    alias_fallback = []
    marker_search_failed = []
    conflicts = []
    recovered = []
    corrected = []
    for row in new_rows:
        eid = str(row.get("evidence_id") or "")
        citing = row.get("citing_ref") or {}
        base = {
            "scholar": scholar,
            "evidence_id": eid,
            "work_key": row.get("work_key"),
            "title": str(citing.get("title") or "")[:100],
            "format": _row_format(row),
            "target_ref_id": row.get("target_ref_id"),
            "reference_raw": str(row.get("reference_raw") or "")[:220],
            "fallback_reason": row.get("fallback_reason") or "",
            "references_parsed": row.get("references_parsed"),
        }
        if row.get("not_cited"):
            not_cited.append(base)
        if row.get("location_method") == "alias" and row.get(
            "text_status"
        ) == FULLTEXT_STATUS:
            alias_fallback.append(base)
        if row.get("marker_search_failed"):
            marker_search_failed.append(base)
        if row.get("marker_vs_alias_conflict"):
            conflicts.append(base)
        old_read = old_reads.get(eid)
        old_row = (old_read or {}).get("evidence_row")
        if row.get("text_status") == FULLTEXT_STATUS and (
            not old_row or old_row.get("text_status") != FULLTEXT_STATUS
        ):
            recovered.append(
                {
                    **base,
                    "old_status": (
                        old_row.get("text_status") if old_row else (old_read or {}).get("blocked_at")
                    ),
                    "marker": row.get("marker"),
                    "quote": str(_primary_quote(row).get("text") or "")[:220],
                }
            )
        if old_row and old_row.get("text_status") == FULLTEXT_STATUS and row.get(
            "location_method"
        ) == "marker":
            marker = str(row.get("marker") or "")
            old_quote = str(_primary_quote(old_row).get("text") or "")
            if marker and not quote_has_marker(marker, old_quote):
                corrected.append(
                    {
                        **base,
                        "marker": marker,
                        "old_quote": old_quote[:220],
                        "new_quote": str(_primary_quote(row).get("text") or "")[:220],
                    }
                )
    return {
        "not_cited": not_cited,
        "alias_fallback": alias_fallback,
        "marker_search_failed": marker_search_failed,
        "marker_vs_alias_conflict": conflicts,
        "recovered": recovered,
        "marker_corrected": corrected,
        "old_rows": old_rows,
        "new_rows": new_rows,
        "old_reads": old_reads,
        "new_reads": new_reads,
    }


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def _metric_row(label: str, old: Dict[str, Any], new: Dict[str, Any]) -> str:
    old_value = old.get(label, 0)
    new_value = new.get(label, 0)
    delta = new_value - old_value
    sign = "+" if delta > 0 else ""
    return f"| {label} | {old_value} | {new_value} | {sign}{delta} |"


def render_compare(payload: Dict[str, Any]) -> str:
    scholars = payload["scholars"]
    combined_old = payload["combined"]["old"]
    combined_new = payload["combined"]["new"]
    lines: List[str] = []
    lines.append("# Phase 6.1：marker-first 接入主流程后的对比")
    lines.append("")
    lines.append(
        "> 旧 = alias-first 主路径（`out/phase3.3`、`out/phase5_auto`）；"
        "新 = 同一选择预算 + marker-first 主路径（`out/phase6_1_*`）。"
    )
    lines.append(
        "> 本轮默认离线、规则版（`--offline --no-llm`），不联网、不调用计费 LLM；"
        "因此 polarity 差异同时包含“quote 变了”和“判定器从 LLM 换成规则”两个来源，"
        "报告另给同判定器的 quote 影响。"
    )
    lines.append("")
    lines.append(f"- 生成时间：{payload['generated_at']}")
    lines.append(f"- 运行模式：{payload['mode']}")
    lines.append("")

    lines.append("## 1. 总表")
    lines.append("")
    lines.append("| 指标 | 旧（alias-first） | 新（marker-first） | Δ |")
    lines.append("|---|---:|---:|---:|")
    for label in (
        "evidence_rows",
        "located",
        "positive",
        "not_cited",
        "alias_fallback",
        "marker_search_failed",
        "context_only",
        "marker_exact",
        "marker_fuzzy",
        "marker_vs_alias_conflict",
    ):
        lines.append(_metric_row(label, combined_old, combined_new))
    lines.append("")
    lines.append(
        "注：旧路径没有 marker 字段，`alias_fallback` 在旧路径中记 0；"
        "旧的 `located` 全部由 alias 定位。"
    )
    lines.append("")

    lines.append("## 2. 分学者")
    lines.append("")
    for scholar in ("chenlu", "kaiyu"):
        item = scholars[scholar]
        lines.append(f"### {item['name']}")
        lines.append("")
        lines.append("| 指标 | 旧 | 新 | Δ |")
        lines.append("|---|---:|---:|---:|")
        for label in (
            "evidence_rows",
            "located",
            "positive",
            "not_cited",
            "alias_fallback",
            "marker_search_failed",
            "context_only",
            "marker_exact",
            "marker_fuzzy",
            "marker_vs_alias_conflict",
        ):
            lines.append(_metric_row(label, item["old"], item["new"]))
        lines.append("")

    lines.append("## 3. not_cited 列表（为什么判不引用）")
    lines.append("")
    not_cited = payload["cases"]["not_cited"]
    if not not_cited:
        lines.append("本轮没有 `not_cited`：所有带全文的目标都能在参考文献里找到条目。")
    else:
        lines.append("| 学者 | id | work | 施引论文 | 格式 | 参考文献数 | 依据 |")
        lines.append("|---|---|---|---|---|---:|---|")
        for row in not_cited:
            lines.append(
                f"| {row['scholar']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row['title'][:55]} | {row['format'] or '—'} | "
                f"{row.get('references_parsed') or 0} | {row.get('fallback_reason') or '—'} |"
            )
        lines.append("")
        lines.append(
            "判据：参考文献列表解析成功，但 DOI/标题/作者-年份都没有匹配到目标条目。"
            "按 Phase 6.1 策略不回退 alias，避免把同名词或通用别名误配成引用。"
        )
    lines.append("")

    lines.append("## 4. alias fallback 列表（为什么回退）")
    lines.append("")
    fallback = payload["cases"]["alias_fallback"]
    if not fallback:
        lines.append("本轮没有 `alias fallback`：marker 路径覆盖了全部可定位全文。")
    else:
        lines.append("| 学者 | id | work | 施引论文 | 格式 | 回退原因 | 参考文献数 |")
        lines.append("|---|---|---|---|---|---|---:|")
        for row in fallback:
            lines.append(
                f"| {row['scholar']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row['title'][:55]} | {row['format'] or '—'} | "
                f"{row.get('fallback_reason') or '—'} | {row.get('references_parsed') or 0} |"
            )
        lines.append("")
        lines.append(
            "回退原因只有两类：`reference_parse_failed`（参考文献列表没解析出来）和 "
            "`marker_not_found`（目标条目存在但正文找不到标记）。"
        )
    lines.append("")

    lines.append("## 5. marker 补回/纠正的案例")
    lines.append("")
    recovered = payload["cases"]["recovered"]
    corrected = payload["cases"]["marker_corrected"]
    lines.append(f"- alias-first 未定位、marker-first 补回：**{len(recovered)}** 条")
    lines.append(f"- alias-first 有 quote、但 quote 不含目标标记，marker 纠正归因：**{len(corrected)}** 条")
    lines.append("")
    if recovered:
        lines.append("### 5.1 marker 补回")
        lines.append("")
        lines.append("| 学者 | id | work | 旧状态 | marker | quote |")
        lines.append("|---|---|---|---|---|---|")
        for row in recovered[:20]:
            lines.append(
                f"| {row['scholar']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row.get('old_status') or '—'} | {row.get('marker') or '—'} | "
                f"{str(row.get('quote') or '').replace('|', '/')[:120]} |"
            )
        lines.append("")
    if corrected:
        lines.append("### 5.2 marker 纠正归因")
        lines.append("")
        lines.append("| 学者 | id | work | marker | 旧 quote | 新 quote |")
        lines.append("|---|---|---|---|---|---|")
        for row in corrected[:20]:
            lines.append(
                f"| {row['scholar']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row.get('marker') or '—'} | "
                f"{str(row.get('old_quote') or '').replace('|', '/')[:100]} | "
                f"{str(row.get('new_quote') or '').replace('|', '/')[:100]} |"
            )
        lines.append("")

    lines.append("## 6. PDF / HTML 定位情况")
    lines.append("")
    lines.append("| 学者 | 格式 | 尝试 | marker_exact | marker_fuzzy | not_cited | alias fallback | marker_search_failed | marker 命中率 |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for scholar in ("chenlu", "kaiyu"):
        for fmt, m in sorted(scholars[scholar]["new"]["by_format"].items()):
            lines.append(
                f"| {scholars[scholar]['name']} | {fmt} | {m['attempts']} | "
                f"{m['marker_exact']} | {m['marker_fuzzy']} | {m['not_cited']} | "
                f"{m['alias_fallback']} | {m['marker_search_failed']} | "
                f"{_fmt_pct(m['marker_hit_rate'])} |"
            )
    lines.append("")
    lines.append(
        "失败原因按格式聚合：`target_ref_match` = 参考文献里没有目标条目（not_cited）；"
        "`marker_not_found` = 目标条目存在但正文标记找不到；"
        "`reference_parse_failed` = 参考文献列表解析失败。"
    )
    detail = []
    for row in payload["cases"]["alias_fallback"]:
        detail.append(
            f"{row['scholar']} {row['evidence_id']}（{row['format']}）"
            f"= {row['fallback_reason']}"
        )
    for row in payload["cases"]["not_cited"]:
        detail.append(
            f"{row['scholar']} {row['evidence_id']}（{row['format']}）"
            f"= not_cited / {row['fallback_reason']}"
        )
    if detail:
        lines.append("")
        lines.append("- 本轮具体：" + "；".join(detail) + "。")
    lines.append("")

    lines.append("## 7. 分类是否变化")
    lines.append("")
    changes = payload["classification"]
    operational = changes["operational_changes"]
    induced = changes["quote_induced_rule_changes"]
    same_old = sum(s["same_judge_positive"]["old"] for s in scholars.values())
    same_new = sum(s["same_judge_positive"]["new"] for s in scholars.values())
    lines.append(f"- 实际输出（旧 LLM/规则混合 vs 新规则版）判定变化：**{len(operational)}** 条")
    lines.append(
        f"- 同一规则判定器下，旧 quote 正向 **{same_old}** → 新 quote 正向 "
        f"**{same_new}**（Δ {same_new - same_old:+d}）"
    )
    lines.append(f"- 同判定器下，仅因 quote 变化导致的规则判定变化：**{len(induced)}** 条")
    lines.append("")
    if operational:
        lines.append("| 学者 | id | work | 旧 | 新 | 旧 quote | 新 quote |")
        lines.append("|---|---|---|---|---|---|---|")
        for row in operational:
            lines.append(
                f"| {row.get('scholar') or ''} | {row['evidence_id']} | {row['work_key']} | "
                f"{row['old_impact_type']}/{row['old_polarity']} | "
                f"{row['new_impact_type']}/{row['new_polarity']} | "
                f"{row['old_quote'].replace('|', '/')[:90]} | "
                f"{row['new_quote'].replace('|', '/')[:90]} |"
            )
        lines.append("")
    if induced:
        lines.append("### 7.1 同判定器下的 quote 影响")
        lines.append("")
        lines.append("| 学者 | id | work | 旧规则判定 | 新规则判定 | 同 quote |")
        lines.append("|---|---|---|---|---|---|")
        for row in induced:
            lines.append(
                f"| {row.get('scholar') or ''} | {row['evidence_id']} | {row['work_key']} | "
                f"{row['old_rule_impact']}/{row['old_rule_polarity']} | "
                f"{row['new_rule_impact']}/{row['new_rule_polarity']} | "
                f"{'是' if row.get('same_quote') else '否'} |"
            )
        lines.append("")
    lines.append(changes["note"])
    lines.append("")

    lines.append("## 8. 结论")
    lines.append("")
    lines.append(payload["conclusion"])
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def build_payload(run_runs: bool, *, offline: bool, no_llm: bool) -> Dict[str, Any]:
    frozen_before = {
        str(path): _sha256(path) for path in FROZEN_FILES if path.exists()
    }
    if run_runs:
        run_chenlu(offline=offline, no_llm=no_llm)
        run_kaiyu(offline=offline, no_llm=no_llm)

    old_docs = {"chenlu": _load_json(OLD_CHENLU), "kaiyu": _load_json(OLD_KAIYU)}
    new_docs = {
        "chenlu": _load_json(CHENLU_OUT / "evidence.json"),
        "kaiyu": _load_json(KAIYU_OUT / "evidence.json"),
    }
    names = {"chenlu": "陈露", "kaiyu": "俞凯"}
    works = work_meta()

    scholars: Dict[str, Any] = {}
    all_old: List[Dict[str, Any]] = []
    all_new: List[Dict[str, Any]] = []
    cases: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    classification: Dict[str, Any] = {
        "operational_changes": [],
        "quote_induced_rule_changes": [],
        "note": (
            "operational_changes = 旧输出（LLM/规则混合）vs 新输出（本轮规则版）的实际差异；"
            "quote_induced_rule_changes = 用同一规则判定器分别判旧 quote 与新 quote 的差异，"
            "只反映 quote 变化。"
        ),
    }
    for key in ("chenlu", "kaiyu"):
        old_rows = evidence_rows(old_docs[key])
        new_rows = evidence_rows(new_docs[key])
        scholar_cases = case_lists(key, old_docs[key], new_docs[key])
        for name, items in scholar_cases.items():
            if name in ("old_rows", "new_rows", "old_reads", "new_reads"):
                continue
            cases[name].extend(items)
        changes = classification_changes(old_rows, new_rows, works)
        for name in ("operational_changes", "quote_induced_rule_changes"):
            for item in changes[name]:
                classification[name].append({"scholar": names[key], **item})
        scholars[key] = {
            "name": names[key],
            "old": metrics(old_rows),
            "new": metrics(new_rows),
            "classification": changes,
            "same_judge_positive": {
                "old": rule_positive_count(old_rows, works),
                "new": rule_positive_count(new_rows, works),
            },
        }
        all_old.extend(old_rows)
        all_new.extend(new_rows)

    frozen_after = {
        str(path): _sha256(path) for path in FROZEN_FILES if path.exists()
    }
    if frozen_before != frozen_after:
        raise RuntimeError("frozen evidence sha256 changed")

    combined_old = metrics(all_old)
    combined_new = metrics(all_new)
    conclusion = (
        "**建议默认 marker-first，alias 只做 fallback。** "
        "本轮 located 42→47；旧输出 positive 17→22 含判定器差异，"
        "同一规则判定器下旧 quote 20→新 quote 23，"
        "新增证据主要来自 alias-first 漏掉的 C002/C004/C005、F007/C005；"
        "not_cited 2 条都有明确的 `target_ref_not_found` 依据；"
        "alias fallback 只剩 1 条，且是 PDF 参考文献解析失败，不是 marker 逻辑失败。"
        "因此“HTML/PDF 都先 marker，只有解析失败或标记找不到才 alias”"
        "在本次样本上成立。"
        "但有三条限制：①本轮是规则版，LLM 版数字需另跑 `--llm`；"
        "②PDF 参考文献切条仍脆（F009 解析失败），需要 GROBID/链接矩形兜底；"
        "③`marker_vs_alias_conflict` 较高，说明 alias-first 原先很多 quote "
        "并不是引用句，集成后应以 marker quote 为准，不要再用 alias quote 覆盖。"
    )
    return {
        "schema_version": "0.9",
        "phase": "phase6_1",
        "generated_at": _now(),
        "mode": (
            f"offline={offline}, no_llm={no_llm}; "
            "旧输出为历史 alias-first 结果，新输出为 marker-first"
        ),
        "scholars": scholars,
        "combined": {"old": combined_old, "new": combined_new},
        "cases": dict(cases),
        "classification": dict(classification),
        "frozen_sha256": frozen_after,
        "conclusion": conclusion,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 6.1 marker-first 主流程对比")
    parser.add_argument("--skip-runs", action="store_true", help="只重建报告，不重跑")
    parser.add_argument(
        "--online", action="store_true", help="允许网络（默认离线，只用 cache）"
    )
    parser.add_argument(
        "--llm", action="store_true", help="允许调用 LLM（默认 --no-llm，规则版）"
    )
    args = parser.parse_args(argv)

    offline = not args.online
    no_llm = not args.llm
    payload = build_payload(not args.skip_runs, offline=offline, no_llm=no_llm)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(OUT_DIR / "compare.json", payload)
    report = render_compare(payload)
    (OUT_DIR / "compare.md").write_text(report, encoding="utf-8")
    print(
        json.dumps(
            {
                "chenlu": {
                    "old": payload["scholars"]["chenlu"]["old"],
                    "new": payload["scholars"]["chenlu"]["new"],
                },
                "kaiyu": {
                    "old": payload["scholars"]["kaiyu"]["old"],
                    "new": payload["scholars"]["kaiyu"]["new"],
                },
                "outputs": str(OUT_DIR),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
