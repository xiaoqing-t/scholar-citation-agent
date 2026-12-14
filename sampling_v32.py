"""Phase 3.2 选样：12 条/篇预算 + table_like 降权 + compare 动词。

相对 v3.1 的三处变化（SPEC v0.6）：
1. `table_like` 不再一票否决：满足其余 cue 条件时仍进 `cue_context`，
   只在 `cue_rank_score` 里 −2.0；
2. `compare/compared/comparison` 进入第一人称加权动词表；
3. 每篇 12 条：finding = cue_context top 9 + 全部 prestige；
   estimation = coverage 2 + random 1（固定 seed，和 finding 不重叠）。

本模块不修改 `out/phase2a1/screen_rows.json`，只返回派生副本。
"""

from __future__ import annotations

import random
from typing import Any, Dict, Iterable, List, Optional, Tuple

import sampling

V32_SEED_DEFAULT = 20261209
FINDING_CUE_QUOTA = 9
ESTIMATION_COVERAGE_QUOTA = 2
ESTIMATION_RANDOM_QUOTA = 1
STRATA = ("prestige", "cue_context", "coverage", "random")


def _year_ok(row: Dict[str, Any]) -> bool:
    year = row.get("year")
    return not (year and int(year) <= 2020)


def cue_eligible(row: Dict[str, Any]) -> bool:
    """v3.2 的 cue_context 资格：table_like 不再是否决项。

    其余条件沿用 v2a：别名在 context、cue_ok、cue_score>=1、非列表语境、
    非 closed、非 2020 年及以前。`in_list_context` 仍是否决项。
    """
    return bool(
        row.get("status") != "excluded"
        and row.get("alias_in_context")
        and bool(row.get("cue_ok"))
        and int(row.get("cue_score") or 0) >= 1
        and not row.get("in_list_context")
        and row.get("oa_status") != "closed"
        and _year_ok(row)
    )


def stratum_v32(row: Dict[str, Any]) -> Tuple[str, str]:
    """返回 (stratum_v32, reason_v32)。"""
    if row.get("roster_matches"):
        return "prestige", "roster_match"
    if row.get("status") == "excluded":
        return "coverage", "excluded:" + (row.get("exclusion_reason") or "unknown")
    if cue_eligible(row):
        reason = "positive_cue"
        if row.get("table_like"):
            reason += "+table_like_downweighted"
        return "cue_context", reason
    return str(row.get("stratum") or "random"), str(row.get("stratum_reason") or "")


def prepare_rows_v32(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """派生 v3.2 分层副本，不修改输入。"""
    prepared: List[Dict[str, Any]] = []
    for row in rows:
        out = dict(row)
        stratum, reason = stratum_v32(row)
        out["stratum_v31"] = row.get("stratum")
        out["stratum_reason_v31"] = row.get("stratum_reason")
        out["stratum_v32"] = stratum
        out["stratum_reason_v32"] = reason
        out["table_like_downweighted"] = bool(
            row.get("table_like") and stratum == "cue_context"
        )
        prepared.append(out)
    return prepared


def score_cue_context_v32(
    contexts: Iterable[str],
    aliases: Iterable[str],
    *,
    is_influential: bool = False,
    in_list_context: bool = False,
    table_like: bool = False,
    radius: int = sampling.V31_RADIUS,
) -> Dict[str, Any]:
    """v3.1 打分 + compare 入动词表；其余权重不变。"""
    return sampling.score_cue_context_v31(
        contexts,
        aliases,
        is_influential=is_influential,
        in_list_context=in_list_context,
        table_like=table_like,
        radius=radius,
        include_compare=True,
    )


def rank_cue_context_v32(
    rows: Iterable[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    only_cue_context: bool = True,
) -> List[Dict[str, Any]]:
    """按 v3.2 分数降序返回副本。排序键与 v3.1 一致。"""
    aliases_by_frame = aliases_by_frame or {}
    is_influential_by_pgid = is_influential_by_pgid or {}
    ranked: List[Dict[str, Any]] = []
    for row in rows:
        stratum = row.get("stratum_v32") or stratum_v32(row)[0]
        if only_cue_context and stratum != "cue_context":
            continue
        pgid = str(row.get("paper_group_id") or "")
        frame_id = str(row.get("frame_id") or "")
        row_aliases = aliases_by_frame.get(frame_id, aliases or [])
        scored = score_cue_context_v32(
            contexts_by_pgid.get(pgid, []),
            row_aliases,
            is_influential=bool(is_influential_by_pgid.get(pgid, False)),
            in_list_context=bool(row.get("in_list_context")),
            table_like=bool(row.get("table_like")),
        )
        out = dict(row)
        out["stratum_v32"] = stratum
        out.update(scored)
        ranked.append(out)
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


def _pool_sizes(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    eligible = [r for r in rows if r.get("status") != "excluded"]
    sizes = {stratum: 0 for stratum in STRATA}
    for row in eligible:
        stratum = row.get("stratum_v32") or stratum_v32(row)[0]
        if stratum in sizes:
            sizes[stratum] += 1
    return sizes


def _selection_record(row: Dict[str, Any], pool: str, *, note: str = "") -> Dict[str, Any]:
    return {
        "paper_group_id": row["paper_group_id"],
        "title": row.get("title") or "",
        "year": row.get("year"),
        "stratum_v31": row.get("stratum_v31") or row.get("stratum"),
        "stratum_v32": row.get("stratum_v32") or stratum_v32(row)[0],
        "selection_pool": pool,
        "selection_stratum": pool,
        "selection_note": note,
        "cue_rank_score": row.get("cue_rank_score"),
        "cue_rank_reasons": list(row.get("cue_rank_reasons") or []),
        "table_like": bool(row.get("table_like")),
    }


def select_finding_v32(
    rows: List[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    seed: int = V32_SEED_DEFAULT,
    work_key: str = "",
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    cue_quota: int = FINDING_CUE_QUOTA,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """finding 集合：cue_context top `cue_quota` + 全部 prestige。

    不足时按 coverage > random 的 v3.2 分数降序补；补入行标
    `selection_stratum=coverage_fill/random_fill`，报告中与 top9 分开数。
    """
    prepared = rows if all("stratum_v32" in r for r in rows) else prepare_rows_v32(rows)
    ranked_all = rank_cue_context_v32(
        prepared,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=False,
    )
    score_by_pgid = {r["paper_group_id"]: r for r in ranked_all}
    ranked_cue = [r for r in ranked_all if r.get("stratum_v32") == "cue_context"]
    prestige = [r for r in ranked_all if r.get("stratum_v32") == "prestige"]

    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()

    def add(row: Dict[str, Any], pool: str, note: str = "") -> None:
        pgid = row["paper_group_id"]
        if pgid in chosen_ids:
            return
        record = _selection_record(row, pool, note=note)
        record["selection_set"] = "finding"
        chosen.append(record)
        chosen_ids.add(pgid)

    # 1) 全部 prestige（本数据集为 0）。
    for row in prestige:
        add(row, "prestige", "all_prestige_hits")

    # 2) cue_context top-N。
    cue_taken = 0
    for row in ranked_cue:
        if cue_taken >= cue_quota:
            break
        add(row, "cue_context")
        cue_taken += 1

    # 3) 不足按 coverage > random 的分数降序补。
    fills: List[Dict[str, Any]] = []
    if cue_taken < cue_quota:
        fill_candidates: List[Tuple[str, Dict[str, Any]]] = []
        for pool in ("coverage", "random"):
            for row in ranked_all:
                if row.get("stratum_v32") != pool:
                    continue
                if row["paper_group_id"] in chosen_ids:
                    continue
                fill_candidates.append((pool, row))
        fill_candidates.sort(
            key=lambda item: (
                -float(item[1].get("cue_rank_score") or 0.0),
                item[1]["paper_group_id"],
            )
        )
        for pool, row in fill_candidates:
            if cue_taken >= cue_quota:
                break
            add(row, f"{pool}_fill", "cue_context_shortfall")
            fills.append(
                {
                    "paper_group_id": row["paper_group_id"],
                    "from_pool": pool,
                    "cue_rank_score": row.get("cue_rank_score"),
                }
            )
            cue_taken += 1

    info = {
        "set": "finding",
        "seed": seed,
        "work_key": work_key,
        "requested": {"cue_context": cue_quota, "prestige": "all"},
        "N_h": _pool_sizes(prepared),
        "n_h": {
            pool: sum(1 for r in chosen if r.get("selection_stratum") == pool)
            for pool in STRATA + ("coverage_fill", "random_fill")
        },
        "selected_total": len(chosen),
        "selected_paper_group_ids": [r["paper_group_id"] for r in chosen],
        "cue_top_selected": [
            r["paper_group_id"] for r in chosen if r["selection_stratum"] == "cue_context"
        ],
        "prestige_selected": [
            r["paper_group_id"] for r in chosen if r["selection_stratum"] == "prestige"
        ],
        "fills": fills,
        "cue_candidates": [
            {
                "paper_group_id": r["paper_group_id"],
                "title": r.get("title") or "",
                "stratum_v32": r.get("stratum_v32"),
                "cue_rank_score": r["cue_rank_score"],
                "cue_rank_reasons": r["cue_rank_reasons"],
                "cue_rank_components": r["cue_rank_components"],
            }
            for r in ranked_cue
        ],
        "ordering_rule": (
            "cue_context: cue_rank_score desc, nearest distance asc, pgid asc, top9; "
            "shortfall: coverage > random by score desc, pgid asc; prestige: all"
        ),
        "does_not_modify_screen_rows": True,
    }
    return chosen, info


def select_estimation_v32(
    rows: List[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    exclude_pgids: Iterable[str] = (),
    seed: int = V32_SEED_DEFAULT,
    work_key: str = "",
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    coverage_quota: int = ESTIMATION_COVERAGE_QUOTA,
    random_quota: int = ESTIMATION_RANDOM_QUOTA,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """estimation 集合：coverage 2 + random 1，固定 seed，排除 finding。"""
    prepared = rows if all("stratum_v32" in r for r in rows) else prepare_rows_v32(rows)
    excluded = {str(p) for p in exclude_pgids}
    ranked_all = rank_cue_context_v32(
        prepared,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=False,
    )
    score_by_pgid = {r["paper_group_id"]: r for r in ranked_all}
    pools: Dict[str, List[Dict[str, Any]]] = {}
    for stratum in ("coverage", "random"):
        pool = [
            r
            for r in prepared
            if (r.get("stratum_v32") or stratum_v32(r)[0]) == stratum
            and r.get("status") != "excluded"
            and r["paper_group_id"] not in excluded
        ]
        rng = random.Random(f"{seed}|{work_key}|estimation|{stratum}")
        pools[stratum] = rng.sample(pool, len(pool))

    chosen: List[Dict[str, Any]] = []
    chosen_ids = set()

    def take(stratum: str, quota: int) -> int:
        count = 0
        for row in pools.get(stratum, []):
            if count >= quota:
                break
            if row["paper_group_id"] in chosen_ids:
                continue
            scored = score_by_pgid.get(row["paper_group_id"], {})
            record = _selection_record({**row, **scored}, stratum)
            record["selection_set"] = "estimation"
            chosen.append(record)
            chosen_ids.add(row["paper_group_id"])
            count += 1
        return count

    n_cov = take("coverage", coverage_quota)
    n_rnd = take("random", random_quota)
    # 不足时用另一层补，保持 3 条总数；两层都空时如实少选。
    deficits = (coverage_quota - n_cov) + (random_quota - n_rnd)
    for stratum in ("coverage", "random"):
        if deficits <= 0:
            break
        extra = take(stratum, deficits)
        deficits -= extra

    total_sizes = _pool_sizes(prepared)
    info = {
        "set": "estimation",
        "seed": seed,
        "work_key": work_key,
        "requested": {"coverage": coverage_quota, "random": random_quota},
        "N_h": {
            stratum: sum(
                1
                for r in prepared
                if (r.get("stratum_v32") or stratum_v32(r)[0]) == stratum
                and r.get("status") != "excluded"
                and r["paper_group_id"] not in excluded
            )
            for stratum in ("coverage", "random")
        },
        "N_h_total": total_sizes,
        "n_h": {
            stratum: sum(1 for r in chosen if r.get("selection_stratum") == stratum)
            for stratum in ("coverage", "random")
        },
        "selected_total": len(chosen),
        "selected_paper_group_ids": [r["paper_group_id"] for r in chosen],
        "excluded_finding_pgids": sorted(excluded),
        "ordering_rule": (
            "coverage/random: random.Random(seed|work_key|estimation|stratum).sample; "
            "exclude finding pgids; no OA/fulltext/year sorting"
        ),
        "reproducible": True,
        "does_not_modify_screen_rows": True,
    }
    return chosen, info


def priority_ablation_v32(
    rows: List[Dict[str, Any]],
    *,
    known_pgids_by_frame: Dict[str, List[str]],
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    cap_per_frame: int = 2,
) -> Dict[str, Any]:
    """with-priority ablation：每篇最多 2 条已知标题，按 v3.2 分数取。"""
    prepared = rows if all("stratum_v32" in r for r in rows) else prepare_rows_v32(rows)
    ranked_all = rank_cue_context_v32(
        prepared,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=False,
    )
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
        "chosen_by_frame": chosen_by_frame,
        "reproducible": "score_cue_context_v32 desc, pgid asc, top cap_per_frame",
        "not_mixed_into_main_metric": True,
    }
