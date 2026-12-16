"""Phase 6.2：主 quote 评分 + 作者-年份校验，同判定器对比 marker-first / alias-first。

运行（默认离线、规则版，不联网、不调用计费 LLM）：

    PYTHONUTF8=1 python run_phase6_2.py

产物：

    out/phase6_2_chenlu/evidence_marker.json
    out/phase6_2_chenlu/evidence_alias.json
    out/phase6_2_kaiyu/evidence_marker.json
    out/phase6_2_kaiyu/evidence_alias.json
    out/phase6_2/compare.md
    out/phase6_2/compare.json

约束：

- marker-first 与 alias-first 使用同一 config、同一 seed、同一预算；
- 两者都用规则判定器（``--no-llm``），不混 LLM；
- 不改冻结证据、demo、旧 ``out/phase3.3`` / ``out/phase5_auto``。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run_phase3_3  # noqa: E402
import run_phase4  # noqa: E402
from extract.marker_integration import (  # noqa: E402
    apply_weak_context_guard,
    quote_has_target_anchor,
    target_anchor,
    validate_author_year_marker,
)
from llm.classify import rule_fallback  # noqa: E402

CHENLU_CONFIG = ROOT / "configs" / "chenlu_phase2a1.json"
KAIYU_CONFIG = ROOT / "configs" / "kaiyu_auto.json"
PHASE61_CHENLU = ROOT / "out" / "phase6_1_chenlu" / "evidence.json"
PHASE61_KAIYU = ROOT / "out" / "phase6_1_kaiyu" / "evidence.json"

SCHOLARS: Dict[str, Dict[str, Any]] = {
    "chenlu": {
        "name": "陈露",
        "config": CHENLU_CONFIG,
        "runner": run_phase3_3,
        "out": ROOT / "out" / "phase6_2_chenlu",
        "phase61": PHASE61_CHENLU,
    },
    "kaiyu": {
        "name": "俞凯",
        "config": KAIYU_CONFIG,
        "runner": run_phase4,
        "out": ROOT / "out" / "phase6_2_kaiyu",
        "phase61": PHASE61_KAIYU,
    },
}
OUT_DIR = ROOT / "out" / "phase6_2"
CASE_IDS: Tuple[Tuple[str, str], ...] = (
    ("chenlu", "F027"),
    ("chenlu", "F002"),
    ("chenlu", "F005"),
    ("chenlu", "F019"),
    ("kaiyu", "F003"),
    ("kaiyu", "F001"),
)
FROZEN_FILES = [
    ROOT / "out" / "phase2b1" / "evidence.json",
    ROOT / "out" / "phase2b1" / "prestige_supplement.json",
    ROOT / "out" / "phase2a1" / "screen_rows.json",
]
FULLTEXT_STATUS = "fulltext_located"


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


def evidence_rows(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for key in ("finding", "estimation"):
        block = doc.get(key) or {}
        rows.extend(block.get("evidence_rows") or [])
    return rows


def deep_read_rows(doc: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(doc.get("deep_reads") or [])


def primary_quote(row: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not row:
        return {}
    quotes = row.get("quotes") or []
    return next((q for q in quotes if q.get("is_primary")), quotes[0] if quotes else {})


def work_meta() -> Dict[str, Dict[str, Any]]:
    works: Dict[str, Dict[str, Any]] = {}
    for path in (CHENLU_CONFIG, KAIYU_CONFIG):
        config = _load_json(path)
        for item in config.get("works") or config.get("seed_works") or []:
            key = str(item.get("work_key") or "")
            if key and key not in works:
                works[key] = item
    return works


# ---------------------------------------------------------------------------
# 执行两套路径
# ---------------------------------------------------------------------------


def run_path(scholar: str, *, marker_first: bool) -> Dict[str, Any]:
    item = SCHOLARS[scholar]
    mode = "marker" if marker_first else "alias"
    run_dir = Path(item["out"]) / f"_{mode}_run"
    args = [
        "--config",
        str(item["config"]),
        "--out-dir",
        str(run_dir),
        "--offline",
        "--no-llm",
        "--spec-version",
        "1.0",
    ]
    if marker_first:
        args.append("--marker-first")
    code = int(item["runner"].main(args))
    if code != 0:
        raise RuntimeError(f"{scholar} {mode} run failed: {code}")
    source = run_dir / "evidence.json"
    target = Path(item["out"]) / f"evidence_{mode}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    return _load_json(target)


# ---------------------------------------------------------------------------
# 同一规则判定器与指标
# ---------------------------------------------------------------------------


def _rule_for(row: Dict[str, Any], works: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    citing = row.get("citing_ref") or {}
    meta = works.get(str(row.get("work_key") or "")) or {}
    quote = str(primary_quote(row).get("text") or "")
    judgment = rule_fallback(
        quote,
        quote_id=str(row.get("evidence_id") or "Q1"),
        work_aliases=list(meta.get("aliases") or []),
        work_kind=str(meta.get("kind") or ""),
        citing_authors=list(citing.get("authors") or []),
        citing_title=str(citing.get("title") or ""),
        citing_venue=str(citing.get("venue") or ""),
        field_keywords=list(meta.get("field_keywords") or []),
    )
    return apply_weak_context_guard(judgment, bool(row.get("weak_context")))


def _marker_valid(row: Dict[str, Any], works: Dict[str, Dict[str, Any]]) -> bool:
    marker = str(row.get("marker") or "")
    if not marker:
        return False
    work = works.get(str(row.get("work_key") or "")) or {}
    valid, _reason = validate_author_year_marker(marker, work)
    return valid


def metrics(
    rows: List[Dict[str, Any]], works: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    located = [r for r in rows if r.get("text_status") == FULLTEXT_STATUS]
    not_cited = [r for r in rows if r.get("not_cited") or r.get("text_status") == "not_cited"]
    fallback = [
        r
        for r in rows
        if r.get("location_method") == "alias"
        and r.get("text_status") == FULLTEXT_STATUS
    ]
    weak = [r for r in rows if r.get("weak_context")]

    def anchored(row: Dict[str, Any]) -> bool:
        work = works.get(str(row.get("work_key") or "")) or {}
        return quote_has_target_anchor(str(primary_quote(row).get("text") or ""), work)

    judgments = [_rule_for(row, works) for row in rows]
    return {
        "evidence_rows": len(rows),
        "located": len(located),
        "positive_stored": sum(1 for r in rows if r.get("polarity") == "positive"),
        "positive_same_judge": sum(
            1 for j in judgments if j.get("polarity") == "positive"
        ),
        "target_quote_located": sum(1 for r in located if anchored(r)),
        "target_quote_rate_located": (
            round(sum(1 for r in located if anchored(r)) / len(located), 4)
            if located
            else 0.0
        ),
        "target_quote_rate_located_non_weak": (
            round(
                sum(1 for r in located if not r.get("weak_context") and anchored(r))
                / max(1, sum(1 for r in located if not r.get("weak_context"))),
                4,
            )
            if located
            else 0.0
        ),
        "target_quote_all": sum(1 for r in rows if anchored(r)),
        "target_quote_rate_all": (
            round(sum(1 for r in rows if anchored(r)) / len(rows), 4) if rows else 0.0
        ),
        "not_cited": len(not_cited),
        "alias_fallback": len(fallback),
        "weak_context": len(weak),
        "needs_review": sum(1 for r in rows if r.get("needs_review")),
        "marker_valid": sum(1 for r in rows if _marker_valid(r, works)),
        "marker_rejected": sum(1 for r in rows if r.get("marker_rejected")),
        "marker_unverified": sum(1 for r in rows if r.get("marker_unverified")),
    }


# ---------------------------------------------------------------------------
# 案例
# ---------------------------------------------------------------------------


def case_rows(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    works: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    old_rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for scholar, item in SCHOLARS.items():
        doc = _load_json(item["phase61"])
        old_rows[scholar] = {
            str(r.get("evidence_id")): r for r in evidence_rows(doc)
        }

    out: List[Dict[str, Any]] = []
    for scholar, evidence_id in CASE_IDS:
        work_key = ""
        old_row = old_rows[scholar].get(evidence_id) or {}
        marker_row = next(
            (
                r
                for r in evidence_rows(docs[scholar]["marker"])
                if str(r.get("evidence_id")) == evidence_id
            ),
            {},
        )
        alias_row = next(
            (
                r
                for r in evidence_rows(docs[scholar]["alias"])
                if str(r.get("evidence_id")) == evidence_id
            ),
            {},
        )
        work_key = str(
            marker_row.get("work_key")
            or alias_row.get("work_key")
            or old_row.get("work_key")
            or ""
        )
        work = works.get(work_key) or {}
        marker_text = str(primary_quote(marker_row).get("text") or "")
        alias_text = str(primary_quote(alias_row).get("text") or "")
        old_text = str(primary_quote(old_row).get("text") or "")
        marker_anchor = target_anchor(marker_text, work)
        alias_anchor = target_anchor(alias_text, work)
        marker_valid = _marker_valid(marker_row, works) if marker_row else False
        out.append(
            {
                "scholar": scholar,
                "scholar_name": SCHOLARS[scholar]["name"],
                "evidence_id": evidence_id,
                "work_key": work_key,
                "old_marker": old_row.get("marker"),
                "new_marker": marker_row.get("marker"),
                "marker_valid": marker_valid,
                "marker_rejected": bool(marker_row.get("marker_rejected")),
                "marker_rejected_value": marker_row.get("marker_rejected_value"),
                "old_primary": old_text,
                "marker_primary": marker_text,
                "alias_primary": alias_text,
                "marker_anchor": marker_anchor,
                "alias_anchor": alias_anchor,
                "fixed": bool(marker_anchor.get("has_anchor") and marker_valid),
                "changed": old_text != marker_text,
            }
        )
    return out


# ---------------------------------------------------------------------------
# 同判定器下的正负翻转
# ---------------------------------------------------------------------------


def polarity_changes(
    docs: Dict[str, Dict[str, Dict[str, Any]]],
    works: Dict[str, Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    lost: List[Dict[str, Any]] = []
    gained: List[Dict[str, Any]] = []
    for scholar, item in SCHOLARS.items():
        alias_rows = {
            str(r.get("evidence_id")): r for r in evidence_rows(docs[scholar]["alias"])
        }
        marker_rows = {
            str(r.get("evidence_id")): r for r in evidence_rows(docs[scholar]["marker"])
        }
        for evidence_id in sorted(set(alias_rows) | set(marker_rows)):
            alias_row = alias_rows.get(evidence_id)
            marker_row = marker_rows.get(evidence_id)
            alias_pol = (
                _rule_for(alias_row, works).get("polarity") if alias_row else "missing"
            )
            marker_pol = (
                _rule_for(marker_row, works).get("polarity") if marker_row else "missing"
            )
            if alias_pol == marker_pol:
                continue
            base = {
                "scholar": scholar,
                "scholar_name": item["name"],
                "evidence_id": evidence_id,
                "work_key": (marker_row or alias_row or {}).get("work_key"),
                "alias_polarity": alias_pol,
                "marker_polarity": marker_pol,
                "alias_primary": str(primary_quote(alias_row).get("text") or ""),
                "marker_primary": str(primary_quote(marker_row).get("text") or ""),
            }
            if alias_pol == "positive" and marker_pol != "positive":
                lost.append(base)
            elif marker_pol == "positive" and alias_pol != "positive":
                gained.append(base)
    return {"lost_positive": lost, "gained_positive": gained}


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _metric_row(label: str, alias: Dict[str, Any], marker: Dict[str, Any]) -> str:
    a = alias.get(label, 0)
    m = marker.get(label, 0)
    delta = m - a
    sign = "+" if delta > 0 else ""
    return f"| {label} | {a} | {m} | {sign}{delta} |"


def _clip(text: str, width: int = 110) -> str:
    return (text or "").replace("|", "/").replace("\n", " ")[:width]


def render_compare(payload: Dict[str, Any]) -> str:
    lines: List[str] = []
    lines.append("# Phase 6.2：主 quote 评分 + 作者-年份校验（同判定器对比）")
    lines.append("")
    lines.append(
        "> 两条路径使用同一 config、同一 seed、同一选样与预算；"
        "都跑规则判定器（`--offline --no-llm`），不混 LLM。"
    )
    lines.append("> alias-first 的 quote 天然含目标别名（抽取时就按别名过滤）；"
        "marker-first 的目标锚点率是本轮要看的质量指标。")
    lines.append("")
    lines.append(f"- 生成时间：{payload['generated_at']}")
    lines.append(f"- 运行模式：{payload['mode']}")
    lines.append("")

    lines.append("## 1. 总表（同一规则判定器）")
    lines.append("")
    lines.append("| 指标 | alias-first | marker-first | Δ |")
    lines.append("|---|---:|---:|---:|")
    for label in (
        "evidence_rows",
        "located",
        "positive_stored",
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
    lines.append(
        "注：`alias_fallback` 在 alias-first 路径没有 marker 概念，记 0；"
        "alias-first 的 `not_cited` 也记 0（它不做参考文献解析）。"
        "`target_quote_rate_located` = located 行中 primary quote 含目标锚点的比例。"
    )
    lines.append("")

    lines.append("## 2. 分学者")
    lines.append("")
    for key in ("chenlu", "kaiyu"):
        item = payload["scholars"][key]
        lines.append(f"### {item['name']}（同选样：{item['same_sample']}）")
        lines.append("")
        lines.append("| 指标 | alias-first | marker-first | Δ |")
        lines.append("|---|---:|---:|---:|")
        for label in (
            "evidence_rows",
            "located",
            "positive_same_judge",
            "target_quote_rate_located",
            "not_cited",
            "alias_fallback",
            "weak_context",
            "marker_rejected",
            "marker_unverified",
        ):
            lines.append(_metric_row(label, item["alias"], item["marker"]))
        lines.append("")

    lines.append("## 3. 六个已知错误案例")
    lines.append("")
    lines.append("| 学者 | id | work | 旧 marker | 新 marker | 新主 quote 含锚点 | 修好 |")
    lines.append("|---|---|---|---|---|---|---|")
    for row in payload["cases"]:
        anchor = row["marker_anchor"]
        anchor_text = (
            f"{anchor.get('kind')}:{anchor.get('detail')}" if anchor.get("has_anchor") else "否"
        )
        lines.append(
            f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
            f"{row.get('old_marker') or '—'} | {row.get('new_marker') or '—'} | "
            f"{anchor_text} | {'是' if row.get('fixed') else '否'} |"
        )
    lines.append("")
    for row in payload["cases"]:
        lines.append(f"### {row['scholar_name']} {row['evidence_id']}（{row['work_key']}）")
        lines.append("")
        lines.append(f"- 旧 marker：`{row.get('old_marker') or '—'}`；"
            f"新 marker：`{row.get('new_marker') or '—'}`"
            f"（校验：{'通过' if row.get('marker_valid') else '未通过'}）")
        if row.get("marker_rejected"):
            lines.append(
                f"- 丢弃的 marker：`{row.get('marker_rejected_value') or '—'}`"
            )
        lines.append(f"- 旧主 quote：{_clip(row.get('old_primary', ''), 180)}")
        lines.append(f"- 新主 quote：{_clip(row.get('marker_primary', ''), 180)}")
        lines.append(f"- 新 alias-first 主 quote：{_clip(row.get('alias_primary', ''), 180)}")
        lines.append("")

    lines.append("## 4. not_cited / alias fallback / weak_context")
    lines.append("")
    lines.append("### 4.1 not_cited")
    lines.append("")
    if payload["not_cited"]:
        lines.append("| 学者 | id | work | 参考文献数 | 依据 |")
        lines.append("|---|---|---|---:|---|")
        for row in payload["not_cited"]:
            lines.append(
                f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row.get('references_parsed') or 0} | {row.get('fallback_reason') or '—'} |"
            )
    else:
        lines.append("本轮没有 `not_cited`。")
    lines.append("")
    lines.append("### 4.2 alias fallback")
    lines.append("")
    if payload["alias_fallback"]:
        lines.append("| 学者 | id | work | 格式 | 回退原因 |")
        lines.append("|---|---|---|---|---|")
        for row in payload["alias_fallback"]:
            lines.append(
                f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
                f"{row.get('format') or '—'} | {row.get('fallback_reason') or '—'} |"
            )
    else:
        lines.append("本轮没有 `alias fallback`。")
    lines.append("")
    lines.append("### 4.3 weak_context")
    lines.append("")
    if payload["weak_context"]:
        lines.append("| 学者 | id | work | primary quote | 处理 |")
        lines.append("|---|---|---|---|---|")
        for row in payload["weak_context"]:
            lines.append(
                f"| {row['scholar_name']} | {row['evidence_id']} | {row['work_key']} | "
                f"{_clip(row.get('primary_quote', ''), 100)} | needs_review，不判 positive |"
            )
    else:
        lines.append("本轮没有 `weak_context`。")
    lines.append("")

    lines.append("## 5. 同判定器下的正负翻转")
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
        lines.append("| 学者 | id | work | alias 判定 | marker 判定 | marker 主 quote |")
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


def build_payload(run_runs: bool) -> Dict[str, Any]:
    frozen_before = {
        str(path): _sha256(path) for path in FROZEN_FILES if path.exists()
    }
    works = work_meta()
    docs: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for scholar in SCHOLARS:
        if run_runs:
            docs[scholar] = {
                "marker": run_path(scholar, marker_first=True),
                "alias": run_path(scholar, marker_first=False),
            }
        else:
            docs[scholar] = {
                "marker": _load_json(Path(SCHOLARS[scholar]["out"]) / "evidence_marker.json"),
                "alias": _load_json(Path(SCHOLARS[scholar]["out"]) / "evidence_alias.json"),
            }

    scholars: Dict[str, Any] = {}
    all_marker: List[Dict[str, Any]] = []
    all_alias: List[Dict[str, Any]] = []
    not_cited: List[Dict[str, Any]] = []
    alias_fallback: List[Dict[str, Any]] = []
    weak_context: List[Dict[str, Any]] = []
    for scholar, item in SCHOLARS.items():
        marker_rows = evidence_rows(docs[scholar]["marker"])
        alias_rows = evidence_rows(docs[scholar]["alias"])
        # 同选样看 deep_reads（所有选中的施引论文），不能只看 evidence_rows：
        # alias-first 对没有 quote 的行不产出 evidence_row，行数天然更少。
        marker_pgids = {
            str(r.get("citing_ref", {}).get("paper_group_id"))
            for r in deep_read_rows(docs[scholar]["marker"])
        }
        alias_pgids = {
            str(r.get("citing_ref", {}).get("paper_group_id"))
            for r in deep_read_rows(docs[scholar]["alias"])
        }
        for row in marker_rows:
            base = {
                "scholar": scholar,
                "scholar_name": item["name"],
                "evidence_id": row.get("evidence_id"),
                "work_key": row.get("work_key"),
                "format": row.get("fulltext_format") or "",
                "fallback_reason": row.get("fallback_reason") or "",
                "references_parsed": row.get("references_parsed"),
                "primary_quote": str(primary_quote(row).get("text") or ""),
            }
            if row.get("not_cited") or row.get("text_status") == "not_cited":
                not_cited.append(base)
            if (
                row.get("location_method") == "alias"
                and row.get("text_status") == FULLTEXT_STATUS
            ):
                alias_fallback.append(base)
            if row.get("weak_context"):
                weak_context.append(base)
        scholars[scholar] = {
            "name": item["name"],
            "same_sample": marker_pgids == alias_pgids,
            "marker": metrics(marker_rows, works),
            "alias": metrics(alias_rows, works),
        }
        all_marker.extend(marker_rows)
        all_alias.extend(alias_rows)

    combined = {
        "marker": metrics(all_marker, works),
        "alias": metrics(all_alias, works),
    }
    cases = case_rows(docs, works)
    polarity = polarity_changes(docs, works)

    frozen_after = {
        str(path): _sha256(path) for path in FROZEN_FILES if path.exists()
    }
    if frozen_before != frozen_after:
        raise RuntimeError("frozen evidence sha256 changed")

    m = combined["marker"]
    a = combined["alias"]
    can_default = (
        m["located"] >= a["located"]
        and m["positive_same_judge"] >= a["positive_same_judge"]
    )
    if can_default:
        conclusion = (
            "**可以默认 marker-first，alias 只做 fallback。** "
            f"同判定器下 located {a['located']}→{m['located']}，"
            f"positive {a['positive_same_judge']}→{m['positive_same_judge']}；"
            f"marker-first 的 located 目标锚点率 {m['target_quote_rate_located']:.1%}，"
            f"weak_context {m['weak_context']} 条（均不判 positive）。"
            + (
                " 六个已知错误案例全部修好。"
                if all(row.get("fixed") for row in cases)
                else " 但并非六个案例全部修好，需看第 3 节。"
            )
            + (
                f" 代价：{len(polarity['lost_positive'])} 条旧 positive 变非 positive，"
                f"{len(polarity['gained_positive'])} 条新增 positive；"
                "净指标不降，但这些翻转需人工复核。"
                if (polarity["lost_positive"] or polarity["gained_positive"])
                else ""
            )
        )
    else:
        stuck: List[str] = []
        if m["located"] < a["located"]:
            stuck.append(f"located 少 {a['located'] - m['located']} 条")
        if m["positive_same_judge"] < a["positive_same_judge"]:
            stuck.append(
                f"positive 少 {a['positive_same_judge'] - m['positive_same_judge']} 条"
            )
        conclusion = (
            "**暂不默认 marker-first。** "
            f"同判定器下 located {a['located']}→{m['located']}，"
            f"positive {a['positive_same_judge']}→{m['positive_same_judge']}，"
            f"卡在{'、'.join(stuck) or 'quote 质量'}。"
            " marker-first 的归因更可核查，但当前数字不足以替代 alias-first 默认；"
            "alias 继续做主路径，marker 作为补充证据/纠错路径。"
        )

    return {
        "schema_version": "1.0",
        "phase": "phase6_2",
        "generated_at": _now(),
        "mode": "offline=True, no_llm=True; alias-first vs marker-first, same rule judge",
        "scholars": scholars,
        "combined": combined,
        "cases": cases,
        "polarity_changes": polarity,
        "not_cited": not_cited,
        "alias_fallback": alias_fallback,
        "weak_context": weak_context,
        "frozen_sha256": frozen_after,
        "conclusion": conclusion,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 6.2 同判定器对比")
    parser.add_argument("--skip-runs", action="store_true", help="只重建报告，不重跑")
    args = parser.parse_args(argv)

    payload = build_payload(not args.skip_runs)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _write_json(OUT_DIR / "compare.json", payload)
    (OUT_DIR / "compare.md").write_text(render_compare(payload), encoding="utf-8")
    print(
        json.dumps(
            {
                "chenlu": {
                    "alias": payload["scholars"]["chenlu"]["alias"],
                    "marker": payload["scholars"]["chenlu"]["marker"],
                },
                "kaiyu": {
                    "alias": payload["scholars"]["kaiyu"]["alias"],
                    "marker": payload["scholars"]["kaiyu"]["marker"],
                },
                "cases_fixed": sum(1 for row in payload["cases"] if row.get("fixed")),
                "outputs": str(OUT_DIR),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
