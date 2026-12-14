"""框、ScreenRow、分层与抽样。

Phase 1（保留，供 run_phase1 回归）：
- 每篇 cap=200；超过 cap 记 truncated。
- 七个名额：context 4、coverage 2、random 1。
- 三个互斥 Spec 层 prestige / context / random；Phase 1 prestige 为空。
- coverage 不是第四个 Spec 层，而是 random 层里带 `stratum_reason=coverage`
  的低质池（无 context / 付费墙 / 老论文）；报告里单独说明。

Phase 2a（`*_v2a` 系列，见 SPEC v0.3 §6）：
- 四个互斥正式层 prestige / cue_context / coverage / random；Phase 2a prestige 恒空。
- positive-cue 预筛：别名 ±120 字符内出现方向性动词，且不在 such as/e.g./including
  列表语境、不是表格语境，才进 cue_context。
- 配额 cue_context 4 / coverage 2 / random 1；空层写 Decision 并按
  cue_context > coverage > random 补。
- random 层从剩余池均匀随机；记录 random_seed / pool_size，禁止按 OA/全文排序。
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

import cues

from core.ids import paper_group_id


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _alias_in(texts: List[str], aliases: List[str]) -> bool:
    lowered = [t.lower() for t in texts]
    return any(
        alias.lower() in text
        for alias in aliases
        if alias
        for text in lowered
    )


def _location_type(contexts: List[str]) -> str:
    for context in contexts:
        head = context.strip().lower()
        if head.startswith("table") or head.startswith("tab."):
            return "table"
        if head.startswith("figure") or head.startswith("fig."):
            return "caption"
    return "body" if contexts else "other"


def _oa_status(citing_paper: Dict[str, Any]) -> str:
    pdf = (citing_paper.get("openAccessPdf") or {}).get("url") or ""
    status = ((citing_paper.get("openAccessPdf") or {}).get("status") or "").upper()
    if pdf:
        return "oa"
    if status == "CLOSED":
        return "closed"
    return "unknown"


def screen_entry(
    entry: Dict[str, Any],
    *,
    frame_id: str,
    aliases: List[str],
    year_from: Optional[int],
    year_to: Optional[int],
) -> Dict[str, Any]:
    paper = entry.get("citingPaper") or {}
    contexts = [c for c in (entry.get("contexts") or []) if c]
    external = paper.get("externalIds") or {}
    authors = [
        (a.get("name") or "").strip()
        for a in (paper.get("authors") or [])
        if (a.get("name") or "").strip()
    ]
    title = (paper.get("title") or "").strip()
    year = int(paper.get("year") or 0)
    doi = (external.get("DOI") or "").strip()
    arxiv = (external.get("ArXiv") or "").strip()
    first_author = authors[0] if authors else ""
    last_author = authors[-1] if authors else ""
    pgid = paper_group_id(
        doi=doi,
        arxiv=arxiv,
        s2=(paper.get("paperId") or ""),
        title=title,
        year=year or None,
        first_author=first_author,
    )

    exclusion = ""
    if not title:
        exclusion = "missing_title"
    elif year and year_from is not None and year < year_from:
        exclusion = "year_before_range"
    elif year and year_to is not None and year > year_to:
        exclusion = "year_after_range"

    has_context = bool(contexts)
    alias_hit = _alias_in(contexts, aliases)
    stratum = "context" if (has_context and alias_hit) else "random"
    # coverage 作为 random 层里的低质池；Spec 层仍是 random。
    if stratum == "context":
        reason = "context"
    elif (not has_context) or _oa_status(paper) == "closed" or (year and year <= 2020):
        reason = "coverage"
    else:
        reason = "random_control"

    return {
        "frame_id": frame_id,
        "paper_group_id": pgid,
        "title": title,
        "year": year,
        "doi": doi,
        "arxiv": arxiv,
        "first_author": first_author,
        "last_author": last_author,
        "corresponding_authors": [],
        "has_context": has_context,
        "alias_in_context": alias_hit,
        "roster_matches": [],
        "location_type": _location_type(contexts),
        "oa_status": _oa_status(paper),
        "stratum": stratum,
        "status": "excluded" if exclusion else "in_frame",
        "exclusion_reason": exclusion,
        "stratum_reason": reason,
        "_s2_paper_id": paper.get("paperId") or "",
    }


def build_frame(
    work: Dict[str, Any],
    entries: List[Dict[str, Any]],
    *,
    frame_id: str,
    cap: int,
    year_from: Optional[int],
    year_to: Optional[int],
    aliases: List[str],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]]]:
    """返回 (frame, screen_rows, sampling_meta, decisions)。

    N_frame = cap 后、按 paper_group_id 去重后的唯一论文组数。
    去重掉的重复条目单独记 dedup_removed，不进入 ScreenRow（主键唯一）。
    """
    source_total = len(entries)
    capped = entries[:cap]
    truncated = source_total > cap

    rows: List[Dict[str, Any]] = []
    seen = set()
    dedup_removed = 0
    for entry in capped:
        row = screen_entry(
            entry,
            frame_id=frame_id,
            aliases=aliases,
            year_from=year_from,
            year_to=year_to,
        )
        pgid = row["paper_group_id"]
        if pgid in seen:
            dedup_removed += 1
            continue
        seen.add(pgid)
        rows.append(row)

    n_frame = len(rows)
    n_after_exclusion = sum(1 for r in rows if r["status"] != "excluded")
    frame = {
        "frame_id": frame_id,
        "work_id": work.get("work_id") or work.get("work_key") or "",
        "source": "semantic_scholar",
        "N_source_reported": source_total,
        "cap": cap,
        "N_frame": n_frame,
        "N_after_exclusion": n_after_exclusion,
        "N_unreachable": 0,
        "truncated": truncated,
        "dedup_removed": dedup_removed,
        "retrieved_at": "",
    }
    meta = {
        "N_capped_entries": len(capped),
        "dedup_removed": dedup_removed,
        "truncated": truncated,
        "cap": cap,
    }
    decisions = []
    if truncated:
        decisions.append(
            {
                "stage": "frame",
                "trigger": "source_total_exceeds_cap",
                "candidates": source_total,
                "rule": f"cap={cap}",
                "chosen": f"N_frame={n_frame}",
                "confidence": "high",
                "reversible": True,
                "evidence_refs": [frame_id],
            }
        )
    return frame, rows, meta, decisions


def stratify(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """三个互斥 Spec 层；prestige 在 Phase 1 恒空。"""
    counts = {"prestige": 0, "context": 0, "random": 0}
    reasons = {"context": 0, "coverage": 0, "random_control": 0}
    for row in rows:
        if row.get("roster_matches"):
            row["stratum"] = "prestige"
        elif row.get("has_context") and row.get("alias_in_context"):
            row["stratum"] = "context"
        else:
            row["stratum"] = "random"
        counts[row["stratum"]] = counts.get(row["stratum"], 0) + 1
        reason = row.get("stratum_reason") or "random_control"
        reasons[reason] = reasons.get(reason, 0) + 1
    return {"stratum_counts": counts, "reason_counts": reasons}


def select_rows(
    rows: List[Dict[str, Any]],
    *,
    quotas: Dict[str, int],
    seed: int,
    work_key: str,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]]]:
    """Phase 1 legacy：按 context / coverage / random 三个抽样池选人；可复现。

    注意：本函数里的「可读性偏好」是 Phase 1 的历史行为，仅为回归保留。
    Phase 2a 使用 `select_rows_v2a`，四层均匀随机，random 层禁止任何排序。
    """
    eligible = [r for r in rows if r["status"] != "excluded"]
    pools: Dict[str, List[Dict[str, Any]]] = {
        "context": [r for r in eligible if r["stratum"] == "context"],
        "coverage": [
            r
            for r in eligible
            if r["stratum"] == "random" and r.get("stratum_reason") == "coverage"
        ],
        "random": [
            r
            for r in eligible
            if r["stratum"] == "random" and r.get("stratum_reason") == "random_control"
        ],
        "prestige": [r for r in eligible if r["stratum"] == "prestige"],
    }
    order = ["context", "coverage", "random"]
    requested = dict(quotas)
    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()
    selected_by_pool: Dict[str, int] = {}
    deficits: Dict[str, int] = {}
    empty_stratum = []

    rngs = {
        pool: random.Random(f"{seed}|{work_key}|{pool}")
        for pool in order + ["prestige"]
    }
    shuffled = {}
    for pool, items in pools.items():
        items = list(items)
        rngs[pool].shuffle(items)
        # 可读性偏好：同一层内先读有 arXiv/OA 全文的论文，再读可能拿不到全文的。
        # 这是为了满足证据条数而做的确定性排序，报告里明确披露；不是伪造证据。
        items.sort(key=lambda r: 0 if (r.get("arxiv") or r.get("oa_status") == "oa") else 1)
        shuffled[pool] = items

    # 1) 先满足各池配额。
    for pool in order:
        wanted = int(requested.get(pool, 0))
        available = shuffled[pool]
        take = min(wanted, len(available))
        for row in available[:take]:
            chosen.append(row)
            chosen_ids.add(row["paper_group_id"])
        selected_by_pool[pool] = take
        if wanted > 0 and take < wanted:
            deficits[pool] = wanted - take
        if wanted > 0 and not available:
            empty_stratum.append(pool)

    # Phase 1 不接 roster/声望：prestige 恒为空，必须记 empty_stratum。
    if not pools["prestige"] and "prestige" not in empty_stratum:
        empty_stratum.append("prestige")
    if requested.get("prestige", 0) > 0:
        deficits["prestige"] = int(requested["prestige"])

    # 2) 缺失名额重分配：context > coverage > random，不重复取。
    reallocated: List[Dict[str, Any]] = []
    for missing_pool, missing in list(deficits.items()):
        for _ in range(missing):
            moved = False
            for pool in order:
                for row in shuffled[pool]:
                    if row["paper_group_id"] in chosen_ids:
                        continue
                    chosen.append(row)
                    chosen_ids.add(row["paper_group_id"])
                    selected_by_pool[pool] = selected_by_pool.get(pool, 0) + 1
                    reallocated.append(
                        {"from": pool, "for": missing_pool, "paper_group_id": row["paper_group_id"]}
                    )
                    moved = True
                    break
                if moved:
                    break
            if not moved:
                break

    for row in rows:
        if row["paper_group_id"] in chosen_ids:
            row["status"] = "selected"

    info = {
        "seed": seed,
        "work_key": work_key,
        "pool_sizes": {k: len(v) for k, v in pools.items()},
        "requested": requested,
        "selected_by_pool": selected_by_pool,
        "selected_total": len(chosen),
        "empty_stratum": empty_stratum,
        "reallocated": reallocated,
        "selected_paper_group_ids": [r["paper_group_id"] for r in chosen],
        "reproducible": "random.Random(seed|work_key|pool).shuffle",
        "readability_preference": "同一层内先选有 arXiv/OA 全文的候选；确定性排序，报告披露",
    }
    decisions = []
    if "prestige" in empty_stratum:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "empty_stratum",
                "candidates": 0,
                "rule": "Phase 1 不接 roster/声望；prestige 配额按 context > coverage > random 重分配",
                "chosen": "reallocate_prestige_quota",
                "confidence": "high",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    decisions.append(
        {
            "stage": "sampling",
            "trigger": "readability_preference",
            "candidates": info["pool_sizes"],
            "rule": "seed 打乱后，同层内优先选有 arXiv/OA 全文的候选；避免整批 citation_only",
            "chosen": "deterministic_stable_sort",
            "confidence": "medium",
            "reversible": True,
            "evidence_refs": [work_key],
        }
    )
    for item in reallocated:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "stratum_deficit",
                "candidates": item,
                "rule": "优先补 context，其次 coverage，最后 random",
                "chosen": item["paper_group_id"],
                "confidence": "medium",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    return chosen, info, decisions


# ===========================================================================
# Phase 2a：positive-cue 预筛 + 四层正式抽样
# ===========================================================================

# v0.3.1：cue 词表与主语判断统一放在 cues.py，采样/分类共用。
# 保留 CUE_PATTERNS 兼容旧导入。
CUE_PATTERNS: List[Tuple[str, str]] = list(cues.CUE_PATTERNS)

_SECTION_CUE = re.compile(
    r"^\s*(?:method|methods|approach|experiment|experiments|result|results|"
    r"implementation|evaluation|setup|experimental setup)\b[:\s]",
    re.I,
)


def positive_cue(contexts: List[str], aliases: List[str]) -> Dict[str, Any]:
    """计算 alias_in_context / cue_hits / cue_score / cue_ok / in_list_context。

    v0.3.1 口径（与 extract.classify 共用 cues.py）：
    - cue 只在第一人称 we/our 的使用/评测，或被动 is used/evaluated/tested
      时成立；第三方 “X incorporated” 不算。
    - 列表语境（models like / such as / e.g. / including）与表格/数字串
      即使有 cue 词也不进 cue_context。
    cue_score = 命中的不同 cue 词数 + first-person 加权 (+1)。
    """
    contexts = [c for c in (contexts or []) if c]
    cue = cues.analyze_contexts(contexts, aliases)
    section_cue = any(_SECTION_CUE.match(_norm(c)) for c in contexts)
    return {
        "alias_in_context": cue["alias_in_context"],
        "cue_hits": cue["cue_hits"],
        "cue_score": cue["cue_score"] + (1 if section_cue else 0),
        "cue_ok": cue["cue_ok"],
        "cue_subject": cue["cue_subject"],
        "first_person": cue["first_person"],
        "passive": cue["passive"],
        "section_cue": section_cue,
        "in_list_context": cue["in_list_context"],
        "table_like": cue["table_like"],
    }


def _assign_stratum_v2a(row: Dict[str, Any]) -> Tuple[str, str]:
    """四层互斥判定；返回 (stratum, reason)。"""
    if row.get("roster_matches"):
        return "prestige", "roster_match"
    if row.get("status") == "excluded":
        return "coverage", "excluded:" + (row.get("exclusion_reason") or "unknown")
    if (
        row.get("alias_in_context")
        and bool(row.get("cue_ok"))
        and int(row.get("cue_score") or 0) >= 1
        and not row.get("in_list_context")
        and not row.get("table_like")
        and row.get("oa_status") != "closed"
        and not (row.get("year") and int(row["year"]) <= 2020)
    ):
        return "cue_context", "positive_cue"
    coverage_reasons = []
    if not row.get("has_context"):
        coverage_reasons.append("no_context")
    if not row.get("alias_in_context"):
        coverage_reasons.append("no_alias")
    if row.get("oa_status") == "closed":
        coverage_reasons.append("paywall")
    if row.get("year") and int(row["year"]) <= 2020:
        coverage_reasons.append("old_paper")
    if row.get("table_like"):
        coverage_reasons.append("table_like")
    if row.get("in_list_context"):
        coverage_reasons.append("list_context")
    if coverage_reasons:
        return "coverage", "+".join(coverage_reasons)
    return "random", "random_control"


def screen_entry_v2a(
    entry: Dict[str, Any],
    *,
    frame_id: str,
    aliases: List[str],
    year_from: Optional[int],
    year_to: Optional[int],
) -> Dict[str, Any]:
    """在 Phase 1 ScreenRow 基础上补 cue 字段，并按 v0.3 四层分层。"""
    row = screen_entry(
        entry,
        frame_id=frame_id,
        aliases=aliases,
        year_from=year_from,
        year_to=year_to,
    )
    contexts = [c for c in (entry.get("contexts") or []) if c]
    cue = positive_cue(contexts, aliases)
    row.update(
        {
            "alias_in_context": cue["alias_in_context"],
            "cue_hits": cue["cue_hits"],
            "cue_score": cue["cue_score"],
            "cue_ok": cue["cue_ok"],
            "cue_subject": cue["cue_subject"],
            "in_list_context": cue["in_list_context"],
            "table_like": cue["table_like"],
        }
    )
    stratum, reason = _assign_stratum_v2a(row)
    row["stratum"] = stratum
    row["stratum_reason"] = reason
    row["pool_size"] = 0
    return row


def build_frame_v2a(
    work: Dict[str, Any],
    entries: List[Dict[str, Any]],
    *,
    frame_id: str,
    cap: int,
    year_from: Optional[int],
    year_to: Optional[int],
    aliases: List[str],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]]]:
    """与 build_frame 相同的 cap/去重语义，但使用 v2a 的 cue 预筛与四层分层。"""
    source_total = len(entries)
    capped = entries[:cap]
    truncated = source_total > cap

    rows: List[Dict[str, Any]] = []
    seen = set()
    dedup_removed = 0
    for entry in capped:
        row = screen_entry_v2a(
            entry,
            frame_id=frame_id,
            aliases=aliases,
            year_from=year_from,
            year_to=year_to,
        )
        pgid = row["paper_group_id"]
        if pgid in seen:
            dedup_removed += 1
            continue
        seen.add(pgid)
        rows.append(row)

    n_frame = len(rows)
    n_after_exclusion = sum(1 for r in rows if r["status"] != "excluded")
    frame = {
        "frame_id": frame_id,
        "work_id": work.get("work_id") or work.get("work_key") or "",
        "source": "semantic_scholar",
        "N_source_reported": source_total,
        "cap": cap,
        "N_frame": n_frame,
        "N_after_exclusion": n_after_exclusion,
        "N_unreachable": 0,
        "truncated": truncated,
        "dedup_removed": dedup_removed,
        "retrieved_at": "",
    }
    meta = {
        "N_capped_entries": len(capped),
        "dedup_removed": dedup_removed,
        "truncated": truncated,
        "cap": cap,
    }
    decisions = []
    if truncated:
        decisions.append(
            {
                "stage": "frame",
                "trigger": "source_total_exceeds_cap",
                "candidates": source_total,
                "rule": f"cap={cap}",
                "chosen": f"N_frame={n_frame}",
                "confidence": "high",
                "reversible": True,
                "evidence_refs": [frame_id],
            }
        )
    return frame, rows, meta, decisions


def stratify_v2a(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """四层互斥分层，并给每行写 `pool_size`（该层在本框内的 N_h）。"""
    counts = {"prestige": 0, "cue_context": 0, "coverage": 0, "random": 0}
    eligible_counts = {"prestige": 0, "cue_context": 0, "coverage": 0, "random": 0}
    reasons: Dict[str, int] = {}
    for row in rows:
        stratum, reason = _assign_stratum_v2a(row)
        row["stratum"] = stratum
        row["stratum_reason"] = reason
        counts[stratum] = counts.get(stratum, 0) + 1
        if row.get("status") != "excluded":
            eligible_counts[stratum] += 1
        reasons[reason] = reasons.get(reason, 0) + 1
    for row in rows:
        row["pool_size"] = eligible_counts.get(row["stratum"], 0)
    return {
        "stratum_counts": counts,
        "eligible_stratum_counts": eligible_counts,
        "reason_counts": reasons,
        "N_h": eligible_counts,
    }


def select_rows_v2a(
    rows: List[Dict[str, Any]],
    *,
    quotas: Dict[str, int],
    seed: int,
    work_key: str,
    frozen_pgids: Optional[List[str]] = None,
    frozen_strata: Optional[Dict[str, str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]]]:
    """四层配额抽样：层内均匀随机，random 层不按 OA/全文排序。

    可复现规则：每个层用 `random.Random(f"{seed}|{work_key}|{stratum}")`
    生成该层全排列，再取前 quota 个。random 层的抽取结果原样写入
    `random_draw`，供报告复算。

    Phase 2a.1 审计：若传入 `frozen_pgids`，则冻结 Phase 2a 的 21 条样本，
    只重算 cue/层级与分类，避免重抽导致前后不可比。`frozen_strata`
    保留 2a 的层标签，使 n_h 仍是 4/2/1；`redraw` 记录 0.3.1 若重抽会选到谁。
    """

    order = ["prestige", "cue_context", "coverage", "random"]
    fill_order = ["cue_context", "coverage", "random", "prestige"]
    eligible = [r for r in rows if r["status"] != "excluded"]
    pools: Dict[str, List[Dict[str, Any]]] = {
        stratum: [r for r in eligible if r["stratum"] == stratum]
        for stratum in order
    }

    orders: Dict[str, List[Dict[str, Any]]] = {}
    for stratum in order:
        rng = random.Random(f"{seed}|{work_key}|{stratum}")
        orders[stratum] = rng.sample(pools[stratum], len(pools[stratum]))

    requested = {stratum: int(quotas.get(stratum, 0)) for stratum in order}
    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()
    selected_by_pool: Dict[str, int] = {}
    deficits: Dict[str, int] = {}
    empty_stratum: List[str] = []

    # 1) 各层先取自己的配额。
    for stratum in order:
        wanted = requested[stratum]
        take = min(wanted, len(orders[stratum]))
        for row in orders[stratum][:take]:
            chosen.append(row)
            chosen_ids.add(row["paper_group_id"])
        selected_by_pool[stratum] = take
        if not pools[stratum]:
            empty_stratum.append(stratum)
        if wanted > take:
            deficits[stratum] = wanted - take

    # 2) 缺口按 cue_context > coverage > random 补；不重复取。
    reallocated: List[Dict[str, Any]] = []
    for missing_stratum in list(deficits):
        for _ in range(deficits[missing_stratum]):
            moved = False
            for stratum in fill_order:
                if stratum == missing_stratum:
                    continue
                for row in orders[stratum]:
                    if row["paper_group_id"] in chosen_ids:
                        continue
                    chosen.append(row)
                    chosen_ids.add(row["paper_group_id"])
                    selected_by_pool[stratum] = selected_by_pool.get(stratum, 0) + 1
                    reallocated.append(
                        {
                            "from": stratum,
                            "for": missing_stratum,
                            "paper_group_id": row["paper_group_id"],
                        }
                    )
                    moved = True
                    break
                if moved:
                    break
            if not moved:
                break

    # Phase 2a.1 审计冻结：保留 2a 的 paper_group_id 顺序，隔离分类器修正。
    redraw_selected = [r["paper_group_id"] for r in chosen]
    redraw_selected_by_pool = dict(selected_by_pool)
    frozen_selection = False
    frozen_missing: List[str] = []
    if frozen_pgids:
        by_pgid = {r["paper_group_id"]: r for r in eligible}
        frozen: List[Dict[str, Any]] = []
        seen_frozen = set()
        for pgid in frozen_pgids:
            row = by_pgid.get(pgid)
            if row is None:
                frozen_missing.append(pgid)
                continue
            if pgid in seen_frozen:
                continue
            seen_frozen.add(pgid)
            frozen.append(row)
        # 冻结样本若不足配额（例如框内已无该行），用 0.3.1 重抽结果补齐。
        target = sum(requested.values())
        for row in chosen:
            if len(frozen) >= target:
                break
            if row["paper_group_id"] not in seen_frozen:
                frozen.append(row)
                seen_frozen.add(row["paper_group_id"])
        chosen = frozen
        chosen_ids = {r["paper_group_id"] for r in chosen}
        frozen_selection = True
        if frozen_strata:
            for row in chosen:
                row["stratum"] = frozen_strata.get(
                    row["paper_group_id"], row["stratum"]
                )
        selected_by_pool = {stratum: 0 for stratum in order}
        for row in chosen:
            selected_by_pool[row["stratum"]] = (
                selected_by_pool.get(row["stratum"], 0) + 1
            )

    for row in rows:
        if row["paper_group_id"] in chosen_ids:
            row["status"] = "selected"

    random_pool = [r["paper_group_id"] for r in pools["random"]]
    random_draw = [r["paper_group_id"] for r in orders["random"]]
    random_selected = [
        r["paper_group_id"]
        for r in orders["random"][: min(requested["random"], len(orders["random"]))]
    ]
    info = {
        "seed": seed,
        "work_key": work_key,
        "random_seed": seed,
        "pool_sizes": {stratum: len(pools[stratum]) for stratum in order},
        "N_h": {stratum: len(pools[stratum]) for stratum in order},
        "n_h": selected_by_pool,
        "requested": requested,
        "selected_by_pool": selected_by_pool,
        "selected_total": len(chosen),
        "empty_stratum": empty_stratum,
        "reallocated": reallocated,
        "selected_paper_group_ids": [r["paper_group_id"] for r in chosen],
        "redraw_selected": redraw_selected,
        "redraw_selected_by_pool": redraw_selected_by_pool,
        "frozen_selection": frozen_selection,
        "frozen_missing": frozen_missing,
        "random_pool_size": len(random_pool),
        "random_pool": random_pool,
        "random_draw": random_draw,
        "random_selected": random_selected,
        "ordering_rule": (
            "层内 uniform random sample (random.Random(seed|work_key|stratum).sample)；"
            "random 层完全不按 OA/全文/年份排序"
        ),
        "reproducible": "random.Random(seed|work_key|stratum).sample(pool, k)",
    }
    decisions: List[Dict[str, Any]] = []
    if empty_stratum:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "empty_stratum",
                "candidates": {stratum: 0 for stratum in empty_stratum},
                "rule": "Phase 2a prestige 为空；其余空层按 cue_context > coverage > random 重分配",
                "chosen": "reallocate_empty_stratum",
                "confidence": "high",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    for missing_stratum, missing in deficits.items():
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "stratum_deficit",
                "candidates": {"stratum": missing_stratum, "missing": missing},
                "rule": "按 cue_context > coverage > random 的顺序补足；不重复取",
                "chosen": "reallocate_deficit",
                "confidence": "medium",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    decisions.append(
        {
            "stage": "sampling",
            "trigger": "random_layer_uniform",
            "candidates": {
                "pool_size": len(random_pool),
                "selected": len(random_selected),
                "random_seed": seed,
            },
            "rule": "random 层从剩余池均匀随机，不按 OA/全文排序",
            "chosen": ",".join(random_selected) or "none",
            "confidence": "high",
            "reversible": True,
            "evidence_refs": [work_key],
        }
    )
    if frozen_selection:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "frozen_sample_for_audit",
                "candidates": {
                    "frozen": len(chosen),
                    "missing": len(frozen_missing),
                    "redraw": redraw_selected,
                },
                "rule": (
                    "Phase 2a.1 只审计分类器：冻结 Phase 2a 的 paper_group_id 与层标签，"
                    "不重抽；N_h 仍按 0.3.1 cue 重算，另行记录 redraw。"
                ),
                "chosen": ",".join(r["paper_group_id"] for r in chosen),
                "confidence": "high",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    for item in reallocated:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "stratum_reallocated",
                "candidates": item,
                "rule": "缺口按 cue_context > coverage > random 补",
                "chosen": item["paper_group_id"],
                "confidence": "medium",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    return chosen, info, decisions


# ===========================================================================
# Phase 3.1：prior-free cue_context 排序与选样（v0.5.1）
# ===========================================================================
#
# 背景：Phase 2a/2a.1 的 cue_context 4 个名额是层内均匀随机抽取。G3 发现
# 33 个 cue_context 候选里有已知高价值施引者，但 4/33 的随机抽样没有按
# cue 强度排序，等于在合格候选里随机抽。
#
# v3.1 只改「cue_context 层内如何挑 4 条」，不改层判定、不改分类、不改
# 冻结 21 条。排序规则按任务给定优先级：
#   1. 第一人称 + 使用/评测动词紧挨别名（最高，+5.0）；
#   2. 被动式 <alias> is used/evaluated/tested（+3.0）；
#   3. 章节 Method/Experiment/Results > Introduction/Related Work/Appendix
#      （+0.75 / -0.5；ScreenRow 没有 section 字段，只能识别 context 文本
#      开头的章节标记，识别不到时记 0）；
#   4. S2 isInfluential（ScreenRow 没有该字段；从 S2 缓存只读派生时作为
#      弱 tie-breaker +0.25，完全禁用时传 None）；
#   5. 别名距离越近越高（0..1，按 ±120 字符线性折算）；
#   6. 列表/表格/such as 语境降权（-2.0）。
#
# cue_rank_score 是上述分量的和，cue_rank_reasons 逐项记录分量，便于复算。

V31_RADIUS = 120
V31_WEIGHTS = {
    "first_person_near_alias": 5.0,
    "passive_near_alias": 3.0,
    "section_preferred": 0.75,
    "section_discouraged": -0.5,
    "s2_is_influential": 0.25,
    "alias_distance": 1.0,
    "list_table_penalty": -2.0,
}

# 任务给定的 v3.1 使用/评测动词表。注意：compare 在 cues.CUE_PATTERNS 里，
# 但不在 v3.1 最高权重动词表内；这里保持任务口径，另用 diagnostic_compare
# 记录「第一人称 + compare 紧挨别名」的候选，供报告解释，不计分。
V31_USE_VERB = re.compile(
    r"\b(?:use[sd]?|using|evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)?|"
    r"experiment(?:s|ed|ing)?|ablation(?:s)?|adopt(?:s|ed|ing)?|"
    r"employ(?:s|ed|ing)?|leverag(?:e|es|ed|ing)|integrat(?:e|es|ed|ing)|"
    r"incorporat(?:e|es|ed|ing)|choos(?:e|es|ing)|chose|chosen|"
    r"select(?:s|ed|ing)?|extend(?:s|ed|ing)?|improv(?:e|es|ed|ing)|"
    r"enhanc(?:e|es|ed|ing))\b",
    re.I,
)
V31_FIRST_PERSON = re.compile(r"\b(?:we|our|ours|us)\b", re.I)
V31_PASSIVE = re.compile(
    r"\b(?:is|are|was|were|has\s+been|have\s+been|been)\s+"
    r"(?:used|evaluated|tested)\b",
    re.I,
)
V31_COMPARE = re.compile(r"\bcompar(?:e|es|ed|ing)\b", re.I)
# v3.2：compare/compared/comparison 进入第一人称加权动词表；带 include_compare
# 调用时才把 compare 计入规则 1，默认 False 保持 v3.1 结果不变。
V32_COMPARE = re.compile(r"\bcompar(?:e[sd]?|ing|ison)\b", re.I)
V31_SECTION_PREFERRED = re.compile(
    r"^\s*(?:\d+\.?\s*)?(?:method|methods|approach|experiment|experiments|"
    r"results?|evaluation|implementation)\b[:\s]",
    re.I,
)
V31_SECTION_DISCOURAGED = re.compile(
    r"^\s*(?:\d+\.?\s*)?(?:introduction|related\s+work|appendix)\b[:\s]",
    re.I,
)


def _v31_round(value: float) -> float:
    return round(float(value), 4)


def score_cue_context_v31(
    contexts: Iterable[str],
    aliases: Iterable[str],
    *,
    is_influential: bool = False,
    in_list_context: bool = False,
    table_like: bool = False,
    radius: int = V31_RADIUS,
    include_compare: bool = False,
) -> Dict[str, Any]:
    """对一条 cue_context 候选打 v3.1 prior-free 分。

    纯函数：只读 contexts/aliases/布尔标记，不读网络、不读文件。
    返回 cue_rank_score / cue_rank_reasons / cue_rank_components /
    cue_rank_meta。相同输入永远得到相同输出。
    """
    aliases = [a for a in (aliases or []) if a]
    best_fp: Optional[int] = None
    best_passive: Optional[int] = None
    best_compare: Optional[int] = None
    section_signal = ""
    context_count = 0

    for context in contexts or []:
        text = cues.normalize(context)
        if not text:
            continue
        context_count += 1
        if V31_SECTION_PREFERRED.match(text):
            section_signal = "preferred"
        elif V31_SECTION_DISCOURAGED.match(text) and section_signal != "preferred":
            section_signal = "discouraged"

        for alias in aliases:
            for alias_match in re.finditer(re.escape(alias), text, re.I):
                alias_mid = (alias_match.start() + alias_match.end()) / 2.0
                lo = max(0, alias_match.start() - radius)
                hi = min(len(text), alias_match.end() + radius)
                window = text[lo:hi]

                # 规则 1：第一人称 + 使用/评测动词。要求代词在动词前
                # （we/our ... use/evaluate），且动词距别名 <= radius。
                verb_matches = list(V31_USE_VERB.finditer(window))
                if include_compare:
                    # v3.2：compare/compared/comparison 与 use/evaluate 同权。
                    verb_matches += list(V32_COMPARE.finditer(window))
                for pronoun in V31_FIRST_PERSON.finditer(window):
                    for verb in verb_matches:
                        if pronoun.end() > verb.start():
                            continue
                        verb_global = lo + verb.start()
                        distance = abs(verb_global - alias_mid)
                        if distance <= radius and (best_fp is None or distance < best_fp):
                            best_fp = distance
                    # 诊断：第一人称 + compare（默认 v3.1 不计分；v3.2 才计分）。
                    for compare in V31_COMPARE.finditer(window):
                        if pronoun.end() > compare.start():
                            continue
                        compare_global = lo + compare.start()
                        distance = abs(compare_global - alias_mid)
                        if distance <= radius and (
                            best_compare is None or distance < best_compare
                        ):
                            best_compare = distance

                # 规则 2：被动式。要求被动短语与别名相邻（<=60 字符），
                # 避免把远处句子的 "is used" 算到别名头上。
                for passive in V31_PASSIVE.finditer(window):
                    passive_global = lo + passive.start()
                    distance = abs(passive_global - alias_mid)
                    if distance <= 60 and (
                        best_passive is None or distance < best_passive
                    ):
                        best_passive = distance

    components: Dict[str, float] = {
        "first_person_near_alias": (
            V31_WEIGHTS["first_person_near_alias"] if best_fp is not None else 0.0
        ),
        "passive_near_alias": (
            V31_WEIGHTS["passive_near_alias"] if best_passive is not None else 0.0
        ),
        "section_preferred": (
            V31_WEIGHTS["section_preferred"] if section_signal == "preferred" else 0.0
        ),
        "section_discouraged": (
            V31_WEIGHTS["section_discouraged"]
            if section_signal == "discouraged"
            else 0.0
        ),
        "s2_is_influential": (
            V31_WEIGHTS["s2_is_influential"] if is_influential else 0.0
        ),
        "alias_distance": 0.0,
        "list_table_penalty": (
            V31_WEIGHTS["list_table_penalty"]
            if (in_list_context or table_like)
            else 0.0
        ),
    }

    nearest: Optional[int] = None
    if best_fp is not None:
        nearest = best_fp
    elif best_passive is not None:
        nearest = best_passive
    if nearest is not None:
        components["alias_distance"] = _v31_round(
            V31_WEIGHTS["alias_distance"] * max(0.0, 1.0 - nearest / float(radius))
        )

    score = _v31_round(sum(components.values()))
    reasons: List[str] = []
    if best_fp is not None:
        reasons.append(
            f"first_person_near_alias:+{V31_WEIGHTS['first_person_near_alias']:.2f}"
            f" (verb_alias_distance={best_fp})"
        )
    else:
        reasons.append("first_person_near_alias:0.00")
    if best_passive is not None:
        reasons.append(
            f"passive_near_alias:+{V31_WEIGHTS['passive_near_alias']:.2f}"
            f" (passive_alias_distance={best_passive})"
        )
    else:
        reasons.append("passive_near_alias:0.00")
    if section_signal == "preferred":
        reasons.append(f"section_preferred:+{V31_WEIGHTS['section_preferred']:.2f}")
    elif section_signal == "discouraged":
        reasons.append(
            f"section_discouraged:{V31_WEIGHTS['section_discouraged']:.2f}"
        )
    else:
        reasons.append("section:0.00 (no detectable heading)")
    reasons.append(
        f"s2_is_influential:{components['s2_is_influential']:+.2f}"
    )
    if nearest is not None:
        reasons.append(
            f"alias_distance:+{components['alias_distance']:.4f}"
            f" ({nearest}/{radius})"
        )
    else:
        reasons.append("alias_distance:0.0000 (no first-person/passive cue)")
    reasons.append(
        f"list_table_penalty:{components['list_table_penalty']:+.2f}"
    )
    if include_compare:
        reasons.append("compare_weighted:true")
    elif best_compare is not None and best_fp is None:
        reasons.append(
            "diagnostic:first_person_compare_near_alias"
            f" (distance={best_compare}; compare not in v3.1 verb list)"
        )

    return {
        "cue_rank_score": score,
        "cue_rank_reasons": reasons,
        "cue_rank_components": {k: _v31_round(v) for k, v in components.items()},
        "cue_rank_meta": {
            "best_first_person_distance": best_fp,
            "best_passive_distance": best_passive,
            "best_compare_distance": best_compare,
            "nearest_directional_distance": nearest,
            "section_signal": section_signal or "none",
            "context_count": context_count,
            "radius": radius,
            "include_compare": bool(include_compare),
        },
    }


def rank_cue_context_v31(
    rows: Iterable[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    only_cue_context: bool = True,
) -> List[Dict[str, Any]]:
    """对候选打分并按 score 降序返回（默认只排 cue_context 层）。

    返回新的 dict（不修改传入 rows）。排序键：
    (-cue_rank_score, nearest_directional_distance, paper_group_id)，
    保证同分时距离近者优先，再按 pgid 稳定排序，完全可复现。
    """
    aliases_by_frame = aliases_by_frame or {}
    is_influential_by_pgid = is_influential_by_pgid or {}
    ranked: List[Dict[str, Any]] = []
    for row in rows:
        if only_cue_context and row.get("stratum") != "cue_context":
            continue
        pgid = str(row.get("paper_group_id") or "")
        frame_id = str(row.get("frame_id") or "")
        row_aliases = aliases_by_frame.get(frame_id, aliases or [])
        scored = score_cue_context_v31(
            contexts_by_pgid.get(pgid, []),
            row_aliases,
            is_influential=bool(is_influential_by_pgid.get(pgid, False)),
            in_list_context=bool(row.get("in_list_context")),
            table_like=bool(row.get("table_like")),
        )
        ranked.append({**row, **scored})
    ranked.sort(
        key=lambda item: (
            -float(item["cue_rank_score"]),
            (
                item["cue_rank_meta"]["nearest_directional_distance"]
                if item["cue_rank_meta"]["nearest_directional_distance"] is not None
                else 10**9
            ),
            str(item.get("paper_group_id") or ""),
        )
    )
    return ranked


def select_rows_v31(
    rows: List[Dict[str, Any]],
    *,
    quotas: Dict[str, int],
    seed: int,
    work_key: str,
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[Dict[str, Any]]]:
    """Phase 3.1 选样：cue_context 取 top-N（默认 4），其余层保持 v2a 口径。

    - cue_context：按 rank_cue_context_v31 的 score 降序取前 quota 个；
    - coverage / random：仍用 random.Random(seed|work_key|stratum).sample
      的均匀随机，不按 OA/全文/年份排序；
    - 缺口按 cue_context > coverage > random 补；
    - 不改传入 rows 的字段，返回选中行的副本（cue_context 行带评分）。
    """
    order = ["prestige", "cue_context", "coverage", "random"]
    fill_order = ["cue_context", "coverage", "random", "prestige"]
    eligible = [r for r in rows if r.get("status") != "excluded"]
    pools: Dict[str, List[Dict[str, Any]]] = {
        stratum: [r for r in eligible if r.get("stratum") == stratum]
        for stratum in order
    }
    ranked_cue = rank_cue_context_v31(
        eligible,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=True,
    )

    orders: Dict[str, List[Dict[str, Any]]] = {}
    for stratum in order:
        if stratum == "cue_context":
            orders[stratum] = ranked_cue
        else:
            rng = random.Random(f"{seed}|{work_key}|{stratum}")
            orders[stratum] = rng.sample(pools[stratum], len(pools[stratum]))

    requested = {stratum: int(quotas.get(stratum, 0)) for stratum in order}
    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()
    selected_by_pool: Dict[str, int] = {}
    deficits: Dict[str, int] = {}
    empty_stratum: List[str] = []

    def _append(row: Dict[str, Any], pool: str) -> None:
        pgid = row["paper_group_id"]
        if pgid in chosen_ids:
            return
        out = dict(row)
        out["selection_stratum"] = pool
        out.setdefault("cue_rank_score", None)
        out.setdefault("cue_rank_reasons", [])
        chosen.append(out)
        chosen_ids.add(pgid)
        selected_by_pool[pool] = selected_by_pool.get(pool, 0) + 1

    # 1) 各层按配额取。
    for stratum in order:
        wanted = requested[stratum]
        available = orders[stratum]
        take = 0
        for row in available:
            if take >= wanted:
                break
            if row["paper_group_id"] in chosen_ids:
                continue
            _append(row, stratum)
            take += 1
        selected_by_pool.setdefault(stratum, take)
        if wanted > 0 and not pools[stratum]:
            empty_stratum.append(stratum)
        if wanted > take:
            deficits[stratum] = wanted - take

    # 2) 缺口按 cue_context > coverage > random 补；不重复取。
    reallocated: List[Dict[str, Any]] = []
    for missing_stratum, missing in list(deficits.items()):
        for _ in range(missing):
            moved = False
            for stratum in fill_order:
                if stratum == missing_stratum:
                    continue
                for row in orders[stratum]:
                    if row["paper_group_id"] in chosen_ids:
                        continue
                    _append(row, stratum)
                    reallocated.append(
                        {
                            "from": stratum,
                            "for": missing_stratum,
                            "paper_group_id": row["paper_group_id"],
                        }
                    )
                    moved = True
                    break
                if moved:
                    break
            if not moved:
                break

    cue_candidates = [
        {
            "paper_group_id": row["paper_group_id"],
            "title": row.get("title") or "",
            "cue_rank_score": row["cue_rank_score"],
            "cue_rank_reasons": row["cue_rank_reasons"],
            "cue_rank_components": row["cue_rank_components"],
            "cue_rank_meta": row["cue_rank_meta"],
        }
        for row in ranked_cue
    ]
    info = {
        "seed": seed,
        "work_key": work_key,
        "random_seed": seed,
        "pool_sizes": {stratum: len(pools[stratum]) for stratum in order},
        "N_h": {stratum: len(pools[stratum]) for stratum in order},
        "n_h": selected_by_pool,
        "requested": requested,
        "selected_by_pool": selected_by_pool,
        "selected_total": len(chosen),
        "selected_paper_group_ids": [r["paper_group_id"] for r in chosen],
        "empty_stratum": empty_stratum,
        "reallocated": reallocated,
        "cue_top_n": requested["cue_context"],
        "cue_top_selected": [
            r["paper_group_id"]
            for r in chosen
            if r.get("selection_stratum") == "cue_context"
        ],
        "cue_candidates": cue_candidates,
        "coverage_selected": [
            r["paper_group_id"]
            for r in chosen
            if r.get("selection_stratum") == "coverage"
        ],
        "random_selected": [
            r["paper_group_id"]
            for r in chosen
            if r.get("selection_stratum") == "random"
        ],
        "ordering_rule": (
            "cue_context 按 cue_rank_score 降序取 top-N；coverage/random 保持 "
            "random.Random(seed|work_key|stratum).sample 均匀随机。"
        ),
        "reproducible": (
            "cue_context: rank_cue_context_v31 deterministic sort; "
            "coverage/random: random.Random(seed|work_key|stratum).sample"
        ),
        "does_not_modify_frozen_21": True,
    }
    decisions: List[Dict[str, Any]] = [
        {
            "stage": "sampling",
            "trigger": "prior_free_cue_ranking",
            "candidates": {
                "cue_context_pool_size": len(pools["cue_context"]),
                "cue_top_n": requested["cue_context"],
            },
            "rule": (
                "cue_context 按 v3.1 规则打分后取 top-N；不再层内均匀随机。"
                "coverage/random 保持 v2a 均匀随机。"
            ),
            "chosen": ",".join(info["cue_top_selected"]) or "none",
            "confidence": "high",
            "reversible": True,
            "evidence_refs": [work_key],
        }
    ]
    if reallocated:
        decisions.append(
            {
                "stage": "sampling",
                "trigger": "stratum_deficit",
                "candidates": reallocated,
                "rule": "缺口按 cue_context > coverage > random 补",
                "chosen": "reallocate_deficit",
                "confidence": "medium",
                "reversible": True,
                "evidence_refs": [work_key],
            }
        )
    return chosen, info, decisions


def priority_ablation_v31(
    rows: Iterable[Dict[str, Any]],
    *,
    known_pgids_by_frame: Dict[str, List[str]],
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    cap_per_frame: int = 2,
) -> Dict[str, Any]:
    """with-priority 消融：每篇代表作最多强制 2 条已知高价值标题。

    只作上限对照，不混进 prior-free 主指标。选择顺序用 v3.1 cue_rank_score
    降序（同分按 pgid），因此可复算。返回每篇强制加入的 pgid 列表。
    """
    ranked_all = rank_cue_context_v31(
        rows,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=False,
    )
    known = {str(pgid) for values in known_pgids_by_frame.values() for pgid in values}
    chosen_by_frame: Dict[str, List[Dict[str, Any]]] = {}
    for frame_id, pgids in known_pgids_by_frame.items():
        wanted = {str(pgid) for pgid in pgids}
        candidates = [
            row
            for row in ranked_all
            if str(row.get("frame_id") or "") == frame_id
            and str(row.get("paper_group_id") or "") in wanted
        ]
        candidates.sort(
            key=lambda item: (
                -float(item["cue_rank_score"]),
                str(item.get("paper_group_id") or ""),
            )
        )
        chosen_by_frame[frame_id] = [
            {
                "paper_group_id": row["paper_group_id"],
                "title": row.get("title") or "",
                "cue_rank_score": row["cue_rank_score"],
                "cue_rank_reasons": row["cue_rank_reasons"],
            }
            for row in candidates[:cap_per_frame]
        ]
    return {
        "cap_per_frame": cap_per_frame,
        "known_pool_size": len(known),
        "chosen_by_frame": chosen_by_frame,
        "reproducible": "rank_cue_context_v31 score desc, pgid asc, top cap_per_frame",
        "not_mixed_into_main_metric": True,
    }
