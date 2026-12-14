"""Phase 3.3 选样：context 级 `table_like` + v3.2 的 12 条/篇预算。

相对 v3.2 只改一处打分口径（SPEC v0.6.1）：

- v3.2 的 `table_like` 是行级标记：同一施引论文只要任一 context 像表格，
  整行 `cue_rank_score` 就 −2.0，哪怕另一条 context 是干净的
  "we choose LGESQL ..."。
- v3.3 逐条 context 判断：只有“真正贡献 cue 的 context”是表格/数字串时
  才 −2.0；另一条干净 context 命中同一别名时不扣。

其余保持不变：`in_list_context` 仍是行级否决；12 条/篇预算；
finding = cue_context top9 + 全部 prestige；estimation = coverage2 + random1；
compare 仍按 v3.2 进入第一人称加权动词表。
"""

from __future__ import annotations

import random
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

import cues
import sampling
import sampling_v32

V33_SEED_DEFAULT = sampling_v32.V32_SEED_DEFAULT
FINDING_CUE_QUOTA = sampling_v32.FINDING_CUE_QUOTA
ESTIMATION_COVERAGE_QUOTA = sampling_v32.ESTIMATION_COVERAGE_QUOTA
ESTIMATION_RANDOM_QUOTA = sampling_v32.ESTIMATION_RANDOM_QUOTA
STRATA = sampling_v32.STRATA


def _v33_round(value: float) -> float:
    return round(float(value), 4)


def prepare_rows_v33(rows: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """沿用 v3.2 的分层资格；table_like 的差别只在打分阶段。"""
    return sampling_v32.prepare_rows_v32(rows)


def score_cue_context_v33(
    contexts: Iterable[str],
    aliases: Iterable[str],
    *,
    is_influential: bool = False,
    in_list_context: bool = False,
    radius: int = sampling.V31_RADIUS,
    include_compare: bool = True,
) -> Dict[str, Any]:
    """v3.2 打分，但 `table_like` 只看“命中 cue 的那个 context”。

    纯函数。返回 `cue_rank_score / cue_rank_reasons / cue_rank_components /
    cue_rank_meta`，并额外记录：

    - `cue_rank_meta["table_like_contexts"]`：逐条 context 的表格判定；
    - `cue_rank_meta["cue_in_table_like_context"]`：是否只有表格 context
      贡献了合格 cue；
    - `cue_rank_meta["clean_context_has_cue"]`：是否有干净 context 命中 cue。
    """
    aliases = [a for a in (aliases or []) if a]
    best_fp: Optional[int] = None
    best_passive: Optional[int] = None
    best_compare: Optional[int] = None
    section_signal = ""
    context_count = 0
    table_like_contexts: List[int] = []
    has_clean_cue = False
    has_any_cue = False

    for context_index, context in enumerate(contexts or []):
        text = cues.normalize(context)
        if not text:
            continue
        context_count += 1
        context_table_like = cues.is_table_like(text)
        if context_table_like:
            table_like_contexts.append(context_index)
        if sampling.V31_SECTION_PREFERRED.match(text):
            section_signal = "preferred"
        elif sampling.V31_SECTION_DISCOURAGED.match(text) and section_signal != "preferred":
            section_signal = "discouraged"

        for alias in aliases:
            for alias_match in re.finditer(re.escape(alias), text, re.I):
                alias_mid = (alias_match.start() + alias_match.end()) / 2.0
                lo = max(0, alias_match.start() - radius)
                hi = min(len(text), alias_match.end() + radius)
                window = text[lo:hi]

                # 规则 1：第一人称 + 使用/评测/compare 动词。
                verb_matches = list(sampling.V31_USE_VERB.finditer(window))
                if include_compare:
                    verb_matches += list(sampling.V32_COMPARE.finditer(window))
                for pronoun in sampling.V31_FIRST_PERSON.finditer(window):
                    for verb in verb_matches:
                        if pronoun.end() > verb.start():
                            continue
                        verb_global = lo + verb.start()
                        distance = abs(verb_global - alias_mid)
                        if distance <= radius:
                            has_any_cue = True
                            if not context_table_like:
                                has_clean_cue = True
                            if best_fp is None or distance < best_fp:
                                best_fp = distance
                    # 诊断：compare 在 v3.1 不计分；v3.3 与 v3.2 一样计分。
                    for compare in sampling.V31_COMPARE.finditer(window):
                        if pronoun.end() > compare.start():
                            continue
                        compare_global = lo + compare.start()
                        distance = abs(compare_global - alias_mid)
                        if distance <= radius and (
                            best_compare is None or distance < best_compare
                        ):
                            best_compare = distance

                # 规则 2：被动式，且与别名相邻（<=60 字符）。
                for passive in sampling.V31_PASSIVE.finditer(window):
                    passive_global = lo + passive.start()
                    distance = abs(passive_global - alias_mid)
                    if distance <= 60:
                        has_any_cue = True
                        if not context_table_like:
                            has_clean_cue = True
                        if best_passive is None or distance < best_passive:
                            best_passive = distance

    cue_in_table_like_context = bool(has_any_cue and not has_clean_cue)
    penalty_applies = bool(in_list_context or cue_in_table_like_context)

    components: Dict[str, float] = {
        "first_person_near_alias": (
            sampling.V31_WEIGHTS["first_person_near_alias"]
            if best_fp is not None
            else 0.0
        ),
        "passive_near_alias": (
            sampling.V31_WEIGHTS["passive_near_alias"]
            if best_passive is not None
            else 0.0
        ),
        "section_preferred": (
            sampling.V31_WEIGHTS["section_preferred"]
            if section_signal == "preferred"
            else 0.0
        ),
        "section_discouraged": (
            sampling.V31_WEIGHTS["section_discouraged"]
            if section_signal == "discouraged"
            else 0.0
        ),
        "s2_is_influential": (
            sampling.V31_WEIGHTS["s2_is_influential"] if is_influential else 0.0
        ),
        "alias_distance": 0.0,
        "list_table_penalty": (
            sampling.V31_WEIGHTS["list_table_penalty"] if penalty_applies else 0.0
        ),
    }

    nearest: Optional[int] = None
    if best_fp is not None:
        nearest = best_fp
    elif best_passive is not None:
        nearest = best_passive
    if nearest is not None:
        components["alias_distance"] = _v33_round(
            sampling.V31_WEIGHTS["alias_distance"]
            * max(0.0, 1.0 - nearest / float(radius))
        )

    score = _v33_round(sum(components.values()))
    reasons: List[str] = []
    if best_fp is not None:
        reasons.append(
            f"first_person_near_alias:+{sampling.V31_WEIGHTS['first_person_near_alias']:.2f}"
            f" (verb_alias_distance={best_fp})"
        )
    else:
        reasons.append("first_person_near_alias:0.00")
    if best_passive is not None:
        reasons.append(
            f"passive_near_alias:+{sampling.V31_WEIGHTS['passive_near_alias']:.2f}"
            f" (passive_alias_distance={best_passive})"
        )
    else:
        reasons.append("passive_near_alias:0.00")
    if section_signal == "preferred":
        reasons.append(
            f"section_preferred:+{sampling.V31_WEIGHTS['section_preferred']:.2f}"
        )
    elif section_signal == "discouraged":
        reasons.append(
            f"section_discouraged:{sampling.V31_WEIGHTS['section_discouraged']:.2f}"
        )
    else:
        reasons.append("section:0.00 (no detectable heading)")
    reasons.append(f"s2_is_influential:{components['s2_is_influential']:+.2f}")
    if nearest is not None:
        reasons.append(
            f"alias_distance:+{components['alias_distance']:.4f}"
            f" ({nearest}/{radius})"
        )
    else:
        reasons.append("alias_distance:0.0000 (no first-person/passive cue)")
    reasons.append(
        f"list_table_penalty:{components['list_table_penalty']:+.2f}"
        f" (in_list={bool(in_list_context)}, cue_in_table={cue_in_table_like_context})"
    )
    reasons.append(
        "table_like_contexts:[" + ", ".join(str(i) for i in table_like_contexts) + "]"
        f" clean_context_has_cue={has_clean_cue}"
    )

    return {
        "cue_rank_score": score,
        "cue_rank_reasons": reasons,
        "cue_rank_components": {k: _v33_round(v) for k, v in components.items()},
        "cue_rank_meta": {
            "best_first_person_distance": best_fp,
            "best_passive_distance": best_passive,
            "best_compare_distance": best_compare,
            "nearest_directional_distance": nearest,
            "section_signal": section_signal or "none",
            "context_count": context_count,
            "radius": radius,
            "include_compare": bool(include_compare),
            "table_like_contexts": table_like_contexts,
            "cue_in_table_like_context": cue_in_table_like_context,
            "clean_context_has_cue": has_clean_cue,
        },
    }


def rank_cue_context_v33(
    rows: Iterable[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    only_cue_context: bool = True,
) -> List[Dict[str, Any]]:
    """按 v3.3 分数降序返回副本；排序键与 v3.2 完全一致。"""
    aliases_by_frame = aliases_by_frame or {}
    is_influential_by_pgid = is_influential_by_pgid or {}
    ranked: List[Dict[str, Any]] = []
    for row in rows:
        stratum = row.get("stratum_v32") or sampling_v32.stratum_v32(row)[0]
        if only_cue_context and stratum != "cue_context":
            continue
        pgid = str(row.get("paper_group_id") or "")
        frame_id = str(row.get("frame_id") or "")
        row_aliases = aliases_by_frame.get(frame_id, aliases or [])
        scored = score_cue_context_v33(
            contexts_by_pgid.get(pgid, []),
            row_aliases,
            is_influential=bool(is_influential_by_pgid.get(pgid, False)),
            in_list_context=bool(row.get("in_list_context")),
        )
        out = dict(row)
        out["stratum_v32"] = stratum
        out.update(scored)
        meta = scored["cue_rank_meta"]
        out["table_like_row"] = bool(row.get("table_like"))
        out["table_like_contexts"] = list(meta["table_like_contexts"])
        out["table_like_penalized"] = bool(
            meta["cue_in_table_like_context"] or row.get("in_list_context")
        )
        out["clean_context_has_cue"] = bool(meta["clean_context_has_cue"])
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
        stratum = row.get("stratum_v32") or sampling_v32.stratum_v32(row)[0]
        if stratum in sizes:
            sizes[stratum] += 1
    return sizes


def _selection_record(row: Dict[str, Any], pool: str, *, note: str = "") -> Dict[str, Any]:
    return {
        "paper_group_id": row["paper_group_id"],
        "title": row.get("title") or "",
        "year": row.get("year"),
        "stratum_v31": row.get("stratum_v31") or row.get("stratum"),
        "stratum_v32": row.get("stratum_v32") or sampling_v32.stratum_v32(row)[0],
        "selection_pool": pool,
        "selection_stratum": pool,
        "selection_note": note,
        "cue_rank_score": row.get("cue_rank_score"),
        "cue_rank_reasons": list(row.get("cue_rank_reasons") or []),
        "table_like": bool(row.get("table_like")),
        "table_like_row": bool(row.get("table_like_row", row.get("table_like"))),
        "table_like_contexts": list(row.get("table_like_contexts") or []),
        "table_like_penalized": bool(row.get("table_like_penalized")),
        "clean_context_has_cue": bool(row.get("clean_context_has_cue")),
        "cue_rank_meta": dict(row.get("cue_rank_meta") or {}),
    }


def select_finding_v33(
    rows: List[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    seed: int = V33_SEED_DEFAULT,
    work_key: str = "",
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    cue_quota: int = FINDING_CUE_QUOTA,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """finding：cue_context top `cue_quota` + 全部 prestige；不足按层补。"""
    prepared = (
        rows
        if all("stratum_v32" in r for r in rows)
        else sampling_v32.prepare_rows_v32(rows)
    )
    ranked_all = rank_cue_context_v33(
        prepared,
        contexts_by_pgid=contexts_by_pgid,
        aliases=aliases,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=is_influential_by_pgid,
        only_cue_context=False,
    )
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

    for row in prestige:
        add(row, "prestige", "all_prestige_hits")

    cue_taken = 0
    for row in ranked_cue:
        if cue_taken >= cue_quota:
            break
        add(row, "cue_context")
        cue_taken += 1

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
            r["paper_group_id"]
            for r in chosen
            if r.get("selection_stratum") == "cue_context"
        ],
        "prestige_selected": [
            r["paper_group_id"]
            for r in chosen
            if r.get("selection_stratum") == "prestige"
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
                "table_like_row": bool(r.get("table_like_row")),
                "table_like_penalized": bool(r.get("table_like_penalized")),
                "table_like_contexts": list(r.get("table_like_contexts") or []),
                "clean_context_has_cue": bool(r.get("clean_context_has_cue")),
            }
            for r in ranked_cue
        ],
        "ordering_rule": (
            "cue_context: v3.3 cue_rank_score desc (context-level table_like), "
            "nearest distance asc, pgid asc, top9; shortfall: coverage > random; "
            "prestige: all"
        ),
        "table_like_mode": "context_level",
        "does_not_modify_screen_rows": True,
    }
    return chosen, info


def select_estimation_v33(
    rows: List[Dict[str, Any]],
    *,
    contexts_by_pgid: Dict[str, List[str]],
    exclude_pgids: Iterable[str] = (),
    seed: int = V33_SEED_DEFAULT,
    work_key: str = "",
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    coverage_quota: int = ESTIMATION_COVERAGE_QUOTA,
    random_quota: int = ESTIMATION_RANDOM_QUOTA,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """estimation：coverage 2 + random 1，固定 seed，排除 finding。"""
    prepared = (
        rows
        if all("stratum_v32" in r for r in rows)
        else sampling_v32.prepare_rows_v32(rows)
    )
    excluded = {str(p) for p in exclude_pgids}
    ranked_all = rank_cue_context_v33(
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
            if (r.get("stratum_v32") or sampling_v32.stratum_v32(r)[0]) == stratum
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
                if (r.get("stratum_v32") or sampling_v32.stratum_v32(r)[0]) == stratum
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
        "table_like_mode": "context_level",
        "does_not_modify_screen_rows": True,
    }
    return chosen, info


def priority_ablation_v33(
    rows: List[Dict[str, Any]],
    *,
    known_pgids_by_frame: Dict[str, List[str]],
    contexts_by_pgid: Dict[str, List[str]],
    aliases: Optional[List[str]] = None,
    aliases_by_frame: Optional[Dict[str, List[str]]] = None,
    is_influential_by_pgid: Optional[Dict[str, bool]] = None,
    cap_per_frame: int = 2,
) -> Dict[str, Any]:
    """with-priority ablation：每篇最多 2 条已知标题，按 v3.3 分数取。"""
    prepared = (
        rows
        if all("stratum_v32" in r for r in rows)
        else sampling_v32.prepare_rows_v32(rows)
    )
    ranked_all = rank_cue_context_v33(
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
        "reproducible": "score_cue_context_v33 desc, pgid asc, top cap_per_frame",
        "not_mixed_into_main_metric": True,
    }
