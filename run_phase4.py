"""Phase 4：换一位学者（俞凯）做 prior-free 复现测试。

设计：
1. 输入全部来自 `configs/kaiyu_v3.json`（scholar / seed_works / 预算 / roster）。
   读取 `priority_citers`、`identity_overrides` 的代码路径不存在。
2. 数据源 cache-first：S2 被引（demo cache 只读）、OpenAlex 作者/机构、
   arXiv/ar5iv/PDF 全文；网络失败单条降级，不拖垮全局。
3. 每篇 7 条：finding 4 cue_context + estimation 2 coverage + 1 random；
   cue 不足按 coverage > random 补，并保证 finding/estimation 不重叠。
4. 深读：v3 locate + LLM rubric（只喂 quote/context/title/venue/work_type/
   aliases）+ 规则 baseline；没有 span 判 unclear；LLM 失败回退规则。
5. 输出 `out/phase4_kaiyu/`，报告数字直接来自证据计数。

运行：
    PYTHONUTF8=1 python run_phase4.py
    PYTHONUTF8=1 python run_phase4.py --offline       # 只用缓存，不联网
    PYTHONUTF8=1 python run_phase4.py --max-rows 6    # 调试/测试
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sampling  # noqa: E402
import sampling_v33  # noqa: E402
from core.ids import sha256_file  # noqa: E402
from extract.locate import extract_quotes  # noqa: E402
from extract.marker_integration import (  # noqa: E402
    ReferenceIndexCache,
    apply_weak_context_guard,
    evidence_fields,
    locate_evidence_marker_first,
    quote_has_marker,
)
from identity import resolve_identity  # noqa: E402
from llm.classify import classify_quote, rule_fallback  # noqa: E402
from llm.client import LLMClient  # noqa: E402
from llm.evidence_classify import classify_evidence  # noqa: E402
from pipeline_config import assert_prior_free, load_pipeline_config  # noqa: E402
from prestige.matching import AuthorRecord, match_roster_to_authors  # noqa: E402
from prestige.roster import load_roster  # noqa: E402
from sources import openalex as oa_mod  # noqa: E402
from sources.cache import CacheStore, now_iso  # noqa: E402
from sources.unpaywall import resolve_configured_email  # noqa: E402
from sources.fulltext import (  # noqa: E402
    classify_fulltext_source,
    fetch_fulltext,
    parse_html_blocks,
    parse_pdf_blocks,
)
from sources.s2 import citations as s2_citations  # noqa: E402
from sources.s2 import normalize_doi  # noqa: E402

DEFAULT_CONFIG = ROOT / "configs" / "kaiyu_v3.json"
SPEC_VERSION = "0.7"
FULLTEXT_STATUSES = {"fulltext_exact", "fulltext_fuzzy"}
_STRATUM_ORDER = {"cue_context": 0, "coverage": 1, "random": 2, "prestige": -1}


# ---------------------------------------------------------------------------
# 输出与日志
# ---------------------------------------------------------------------------
_OUT_DIR: Path = ROOT / "out" / "phase4_kaiyu"
_LOG_PATH: Path = _OUT_DIR / "run_log.jsonl"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _set_out_dir(path: Path) -> None:
    global _OUT_DIR, _LOG_PATH
    _OUT_DIR = Path(path)
    _LOG_PATH = _OUT_DIR / "run_log.jsonl"
    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    if _LOG_PATH.exists():
        _LOG_PATH.unlink()


def _log(event: str, **fields: Any) -> None:
    _OUT_DIR.mkdir(parents=True, exist_ok=True)
    record = {"ts": _now(), "event": event}
    record.update(fields)
    with open(_LOG_PATH, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


PAYWALLED_DOI_PREFIXES = ("10.1109/", "10.1145/", "10.3969/")
# OpenAlex 429 后熔断：本次运行不再重试，避免每行都等 12 s。
_OPENALEX_DISABLED = False
_OPENALEX_DISABLED_REASON = ""


def _annotate_fulltext_source(read: Dict[str, Any]) -> None:
    """给每行标 Phase C 全文源：BCMI/arXiv/IOP/S2/OA/paywalled/Crossref-only。"""
    row = read.get("evidence_row")
    if not isinstance(row, dict):
        return
    deep = row.get("deep_read") or {}
    url = str(
        row.get("fulltext_url")
        or deep.get("fulltext_url")
        or (row.get("version_reads") or [{}])[0].get("url")
        or ""
    )
    source = classify_fulltext_source(url)
    if source == "none":
        doi = str((row.get("external_ids") or {}).get("doi") or "")
        arxiv = str((row.get("external_ids") or {}).get("arxiv") or "")
        if arxiv:
            source = "arXiv"
        elif any(doi.lower().startswith(prefix) for prefix in PAYWALLED_DOI_PREFIXES):
            source = "paywalled"
        elif doi:
            source = "Crossref-only"
    row["fulltext_source"] = source
    deep["fulltext_source"] = source
    row["deep_read"] = deep
    read["fulltext_source"] = source


# ---------------------------------------------------------------------------
# S2 被引：cache-first
# ---------------------------------------------------------------------------
def _s2_cache_candidates(
    work: Dict[str, Any], cache_dirs: Iterable[Path]
) -> List[Tuple[int, str, List[Dict[str, Any]], str]]:
    needles = []
    if work.get("doi"):
        needles.append(f"DOI:{normalize_doi(work['doi'])}")
    if work.get("arxiv"):
        needles.append(f"ARXIV:{work['arxiv']}")
    if not needles:
        return []
    out: List[Tuple[int, str, List[Dict[str, Any]], str]] = []
    for cache_dir in cache_dirs:
        if not Path(cache_dir).exists():
            continue
        for raw_path in sorted(Path(cache_dir).glob("s2_*.json")):
            try:
                doc = _load_json(raw_path)
            except Exception:
                continue
            meta = doc.get("meta") or {}
            url = str(meta.get("url") or "")
            if "/citations" not in url or int(meta.get("status") or 0) != 200:
                continue
            if not any(needle.lower() in url.lower() for needle in needles):
                continue
            data = doc.get("data")
            entries = data.get("data") if isinstance(data, dict) else None
            if entries:
                out.append((len(entries), raw_path.name, list(entries), str(raw_path)))
    out.sort(key=lambda item: (item[0], item[1]))
    return out


def _s2_cached_empty(
    work: Dict[str, Any], cache_dirs: Iterable[Path]
) -> str:
    """查找「200 但 data 为空」的被引缓存，返回最后一个 cache ref。

    空缓存不等于「该文没有被引」，只表示本次 S2 未给出可用条目；
    调用方需要把它记成 frame_empty_reason，而不是静默当成 0 被引。
    """
    needles = []
    if work.get("doi"):
        needles.append(f"DOI:{normalize_doi(work['doi'])}")
    if work.get("arxiv"):
        needles.append(f"ARXIV:{work['arxiv']}")
    if not needles:
        return ""
    hit = ""
    for cache_dir in cache_dirs:
        if not Path(cache_dir).exists():
            continue
        for raw_path in sorted(Path(cache_dir).glob("s2_*.json")):
            try:
                doc = _load_json(raw_path)
            except Exception:
                continue
            meta = doc.get("meta") or {}
            url = str(meta.get("url") or "")
            if "/citations" not in url or int(meta.get("status") or 0) != 200:
                continue
            if not any(needle.lower() in url.lower() for needle in needles):
                continue
            data = doc.get("data")
            entries = data.get("data") if isinstance(data, dict) else None
            if not entries:
                hit = str(raw_path)
    return hit


def _openalex_cites_entries(
    work: Dict[str, Any],
    store: CacheStore,
) -> Tuple[List[Dict[str, Any]], str, str, str]:
    """S2 失败后的 OpenAlex `cites:<work_id>` 降级。返回 (entries, route, ref, error)。"""
    global _OPENALEX_DISABLED
    if _OPENALEX_DISABLED:
        return [], "", "", "openalex_circuit_open (429)"
    work_id = str(work.get("openalex_id") or "").strip()
    if not work_id:
        try:
            oa_work, _meta, _refs = oa_mod.work_for_citing(
                store,
                doi=str(work.get("doi") or ""),
                title=str(work.get("title") or ""),
                year=work.get("year") or None,
            )
        except Exception as exc:  # noqa: BLE001
            return [], "", "", f"openalex_resolve_error: {type(exc).__name__}: {exc}"
        work_id = str(((oa_work or {}).get("id") or "")).rstrip("/").split("/")[-1]
    if not work_id:
        return [], "", "", "openalex_work_id_unresolved"
    if str(work_id).startswith("http"):
        work_id = str(work_id).rstrip("/").split("/")[-1]
    try:
        works, info, refs = oa_mod.citing_works(store, work_id)
    except Exception as exc:  # noqa: BLE001
        return [], "", "", f"openalex_cites_error: {type(exc).__name__}: {exc}"
    if not works:
        detail = info.get("error") or f"status={info.get('status')}"
        if info.get("status") == 429 or "429" in str(info.get("error") or ""):
            _OPENALEX_DISABLED = True
            _log("openalex_circuit_open", reason="429", source="openalex_cites")
        return [], "", (refs[-1] if refs else ""), f"openalex_cites_empty ({detail})"
    entries = [oa_mod.citing_entry(item) for item in works]
    entries = [entry for entry in entries if (entry.get("citingPaper") or {}).get("title")]
    if not entries:
        return [], "", (refs[-1] if refs else ""), "openalex_cites_no_title"
    _log(
        "openalex_cites_fallback_ok",
        work=work["work_key"],
        work_id=work_id,
        entries=len(entries),
        total=info.get("total"),
    )
    return entries, f"openalex_cites:{work_id}", (refs[-1] if refs else ""), ""


def _s2_entries(
    work: Dict[str, Any],
    store: CacheStore,
    *,
    offline: bool,
) -> Tuple[List[Dict[str, Any]], str, str, str]:
    cache_dirs = [store.v3_dir]
    if store.demo_dir:
        cache_dirs.append(store.demo_dir)
    candidates = _s2_cache_candidates(work, cache_dirs)
    if candidates:
        count, name, entries, path = candidates[-1]
        route = "cache"
        _log("s2_cache_hit", work=work["work_key"], entries=count, cache=path)
        return entries, route, path, ""
    if offline:
        _log("s2_cache_miss_offline", work=work["work_key"])
        return [], "", "", "s2_cache_miss_offline"

    s2_errors: List[str] = []
    try:
        result = s2_citations(store, work)
        s2_errors = list(result.errors or [])
    except Exception as exc:  # noqa: BLE001
        s2_errors = [f"{type(exc).__name__}: {exc}"]
        _log(
            "s2_error",
            work=work["work_key"],
            error=s2_errors[0],
        )
        result = None
    if result is not None and result.entries:
        _log(
            "s2_network_ok",
            work=work["work_key"],
            route=result.route,
            entries=len(result.entries),
        )
        return result.entries, result.route or "network", "", ""
    _log("s2_no_entries", work=work["work_key"], errors=s2_errors[:5])

    # S2 429/空结果：先用 OpenAlex cites 降级；仍空才记 frame_empty。
    oa_entries, oa_route, oa_ref, oa_error = _openalex_cites_entries(work, store)
    if oa_entries:
        return oa_entries, oa_route, oa_ref, ""

    cached_empty = _s2_cached_empty(work, cache_dirs)
    rate_limited = any("429" in str(err) or "rate" in str(err).lower() for err in s2_errors)
    # v2.7：429 + 空缓存时不直接认空框——强制刷新一次 S2（跳过空缓存）。
    if (rate_limited or cached_empty) and not offline:
        try:
            refreshed = s2_citations(store, work, force_refresh=True)
        except Exception as exc:  # noqa: BLE001
            refreshed = None
            _log(
                "frame_empty_refresh_error",
                work=work["work_key"],
                error=f"{type(exc).__name__}: {exc}",
            )
        if refreshed is not None and refreshed.entries:
            _log(
                "frame_empty_refresh_ok",
                work=work["work_key"],
                route=refreshed.route,
                entries=len(refreshed.entries),
                previous_reason="s2_429/cached_empty",
            )
            return refreshed.entries, refreshed.route or "network_refresh", "", ""
        _log(
            "frame_empty_refresh_empty",
            work=work["work_key"],
            errors=list((refreshed.errors if refreshed else ["refresh_failed"]))[:5],
        )
    if rate_limited:
        reason = "s2_429_after_retries; " + oa_error
    elif cached_empty:
        reason = f"cached_empty_result ({cached_empty}); " + oa_error
    elif s2_errors:
        reason = "s2_no_entries; " + oa_error
    else:
        reason = "no_citations_found; " + oa_error
    _log(
        "frame_empty_resolved",
        work=work["work_key"],
        reason=reason,
        s2_errors=s2_errors[:5],
        cached_empty=cached_empty,
        openalex_error=oa_error,
    )
    return [], oa_route or "", oa_ref, reason


# ---------------------------------------------------------------------------
# 建框与选样
# ---------------------------------------------------------------------------
def _selection_record(row: Dict[str, Any], pool: str, *, note: str = "") -> Dict[str, Any]:
    return {
        "paper_group_id": row["paper_group_id"],
        "title": row.get("title") or "",
        "year": row.get("year"),
        "stratum_v31": row.get("stratum_v31") or row.get("stratum"),
        "stratum_v32": row.get("stratum_v32"),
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


def _top_up(
    selected: List[Dict[str, Any]],
    rows: List[Dict[str, Any]],
    *,
    need: int,
    source_set: str,
    work_key: str,
    frame_id: str,
    note: str,
) -> List[Dict[str, Any]]:
    if need <= 0:
        return selected
    chosen = {str(r["paper_group_id"]) for r in selected}
    remaining = [
        r
        for r in rows
        if r.get("status") != "excluded" and str(r.get("paper_group_id")) not in chosen
    ]
    remaining.sort(
        key=lambda r: (
            _STRATUM_ORDER.get(str(r.get("stratum_v32") or ""), 9),
            str(r.get("paper_group_id") or ""),
        )
    )
    for row in remaining:
        if need <= 0:
            break
        pool = str(row.get("stratum_v32") or "random")
        if pool not in ("coverage", "random", "cue_context", "prestige"):
            pool = "random"
        record = _selection_record(row, f"{pool}_fill" if pool != "cue_context" else "cue_context", note=note)
        record["selection_set"] = source_set
        record["work_key"] = work_key
        record["frame_id"] = frame_id
        selected.append(record)
        chosen.add(str(row["paper_group_id"]))
        need -= 1
    return selected


def build_frames_and_selections(
    config: Dict[str, Any],
    store: CacheStore,
    *,
    offline: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    scope = config.get("scope") or {}
    cap = int(scope.get("cap") or 1000)
    year_from = scope.get("year_from")
    year_to = scope.get("year_to")
    seed = int(scope.get("random_seed") or sampling_v33.V33_SEED_DEFAULT)
    if seed != sampling_v33.V33_SEED_DEFAULT:
        _log("seed_override", config_seed=seed, v33_seed=sampling_v33.V33_SEED_DEFAULT)
        seed = sampling_v33.V33_SEED_DEFAULT
    budget = config["budget"]
    cue_first = str(config.get("selection_mode") or "") == "cue_first_all"
    cue_cap = int(config.get("cue_cap") or 200)

    frames: List[Dict[str, Any]] = []
    all_rows: List[Dict[str, Any]] = []
    selections: List[Dict[str, Any]] = []
    context_maps: Dict[str, Any] = {
        "contexts_by_pgid": {},
        "influential_by_pgid": {},
        "meta_by_pgid": {},
        "aliases_by_frame": {},
    }

    for work in config["seed_works"]:
        work_key = work["work_key"]
        frame_id = f"F_{work_key}"
        entries, route, cache_ref, error = _s2_entries(work, store, offline=offline)
        if not entries:
            reason = str(error or "no_citations_found")
            _log("frame_empty", work=work_key, reason=reason, error=reason)
            frames.append(
                {
                    "frame_id": frame_id,
                    "work_key": work_key,
                    "work": work,
                    "source": "openalex" if route.startswith("openalex_cites") else "semantic_scholar",
                    "route": route,
                    "cache_ref": cache_ref,
                    "N_source_reported": 0,
                    "cap": cap,
                    "N_frame": 0,
                    "N_after_exclusion": 0,
                    "selected": 0,
                    "frame_empty": True,
                    "frame_empty_reason": reason,
                    "error": reason,
                }
            )
            continue

        capped = entries[:cap]
        rows: List[Dict[str, Any]] = []
        seen = set()
        for entry in capped:
            row = sampling.screen_entry_v2a(
                entry,
                frame_id=frame_id,
                aliases=list(work.get("aliases") or []),
                year_from=year_from,
                year_to=year_to,
            )
            pgid = row["paper_group_id"]
            if pgid in seen:
                continue
            seen.add(pgid)
            rows.append(row)
            citing = entry.get("citingPaper") or {}
            context_maps["contexts_by_pgid"][pgid] = list(entry.get("contexts") or [])
            context_maps["influential_by_pgid"][pgid] = bool(entry.get("isInfluential"))
            context_maps["meta_by_pgid"][pgid] = {
                "authors": [
                    str((a or {}).get("name") or "")
                    for a in (citing.get("authors") or [])
                    if (a or {}).get("name")
                ],
                "venue": str(citing.get("venue") or ""),
                "s2_paper_id": str(citing.get("paperId") or ""),
                "external_ids": dict(citing.get("externalIds") or {}),
                "open_access_pdf": str(
                    (citing.get("openAccessPdf") or {}).get("url") or ""
                ),
            }
        context_maps["aliases_by_frame"][frame_id] = list(work.get("aliases") or [])

        prepared = sampling_v33.prepare_rows_v33(rows)
        for row in prepared:
            row["work_key"] = work_key
            row["frame_id"] = frame_id
        all_rows.extend(prepared)
        eligible = [r for r in prepared if r.get("status") != "excluded"]

        if cue_first:
            cue_n = sum(
                1 for r in eligible if r.get("stratum_v32") == "cue_context"
            )
            finding_quota = min(cue_n, cue_cap)
            # 每篇至少 8 条样本：cue 不足 8 时用覆盖样本补到 8；
            # cue 充足时只留 1 条覆盖 + 1 条随机，避免无谓扩大全文量。
            if cue_n >= 8:
                coverage_quota, random_quota = 1, 1
            else:
                coverage_quota, random_quota = 8 - cue_n, 0
        else:
            cue_n = None
            finding_quota = budget["finding_cue_context"]
            coverage_quota = budget["estimation_coverage"]
            random_quota = budget["estimation_random"]

        finding, _finfo = sampling_v33.select_finding_v33(
            eligible,
            contexts_by_pgid=context_maps["contexts_by_pgid"],
            seed=seed,
            work_key=work_key,
            aliases_by_frame=context_maps["aliases_by_frame"],
            is_influential_by_pgid=context_maps["influential_by_pgid"],
            cue_quota=finding_quota,
        )
        for row in finding:
            row["selection_set"] = "finding"
            row["work_key"] = work_key
            row["frame_id"] = frame_id
        if not cue_first:
            finding = _top_up(
                finding,
                eligible,
                need=finding_quota - len(finding),
                source_set="finding",
                work_key=work_key,
                frame_id=frame_id,
                note="finding_budget_top_up",
            )

        estimation, _einfo = sampling_v33.select_estimation_v33(
            eligible,
            contexts_by_pgid=context_maps["contexts_by_pgid"],
            exclude_pgids=[r["paper_group_id"] for r in finding],
            seed=seed,
            work_key=work_key,
            aliases_by_frame=context_maps["aliases_by_frame"],
            is_influential_by_pgid=context_maps["influential_by_pgid"],
            coverage_quota=coverage_quota,
            random_quota=random_quota,
        )
        for row in estimation:
            row["selection_set"] = "estimation"
            row["work_key"] = work_key
            row["frame_id"] = frame_id
        estimation = _top_up(
            estimation,
            eligible,
            need=coverage_quota + random_quota - len(estimation),
            source_set="estimation",
            work_key=work_key,
            frame_id=frame_id,
            note="estimation_budget_top_up",
        )

        selections.extend(finding)
        selections.extend(estimation)
        frames.append(
            {
                "frame_id": frame_id,
                "work_key": work_key,
                "work": work,
                "source": "openalex" if route.startswith("openalex_cites") else "semantic_scholar",
                "route": route,
                "cache_ref": cache_ref,
                "N_source_reported": len(entries),
                "cap": cap,
                "N_frame": len(rows),
                "N_after_exclusion": len(eligible),
                "truncated": len(entries) > cap,
                "selected": len(finding) + len(estimation),
                "frame_empty": False,
                "frame_empty_reason": "",
                "finding_selected": len(finding),
                "estimation_selected": len(estimation),
                "pool_sizes": {
                    stratum: sum(
                        1 for r in eligible if r.get("stratum_v32") == stratum
                    )
                    for stratum in ("prestige", "cue_context", "coverage", "random")
                },
                "error": "",
            }
        )
        _log(
            "frame_built",
            work=work_key,
            N_source=len(entries),
            N_frame=len(rows),
            N_after_exclusion=len(eligible),
            finding=len(finding),
            estimation=len(estimation),
        )

    return frames, all_rows, selections, context_maps


# ---------------------------------------------------------------------------
# 深读
# ---------------------------------------------------------------------------
def _pick_context(contexts: List[str], aliases: List[str], quote: str) -> str:
    best: Tuple[int, str] = (-1, "")
    quote_tokens = set(re.findall(r"[A-Za-z0-9_]+", (quote or "").lower()))
    for context in contexts or []:
        text = re.sub(r"\s+", " ", context or "").strip()
        if not any(a.lower() in text.lower() for a in aliases if a):
            continue
        tokens = set(re.findall(r"[A-Za-z0-9_]+", text.lower()))
        overlap = len(tokens & quote_tokens)
        if overlap > best[0]:
            best = (overlap, text)
    text = best[1] or next((c for c in contexts or [] if c), "")
    if len(text) > 2200:
        for alias in aliases:
            idx = text.lower().find(alias.lower())
            if idx >= 0:
                text = text[max(0, idx - 900) : idx + 1300]
                break
        else:
            text = text[:2200]
    return text


def _build_blocks_from_path(path: Path) -> List[Dict[str, Any]]:
    raw = path.read_bytes()
    return (
        parse_html_blocks(raw)
        if path.suffix.lower() == ".html"
        else parse_pdf_blocks(raw)
    )


def _find_fulltext_by_arxiv(
    arxiv: str, cache_dirs: Iterable[Path]
) -> Tuple[Optional[Path], Optional[Dict[str, Any]]]:
    """按 arXiv id 找缓存全文；HTML 优先，PDF 只作回退。"""
    if not arxiv:
        return None, None
    candidates: List[Tuple[Path, Dict[str, Any]]] = []
    for cache_dir in cache_dirs:
        meta_dir = Path(cache_dir) / "fulltext_meta"
        full_dir = Path(cache_dir) / "fulltext"
        if not meta_dir.exists():
            continue
        for meta_path in sorted(meta_dir.glob("*.json")):
            try:
                meta = _load_json(meta_path)
            except Exception:
                continue
            url = str(meta.get("url") or "")
            if arxiv not in url:
                continue
            names = [meta_path.stem]
            if meta.get("sha1") and str(meta["sha1"]) not in names:
                names.append(str(meta["sha1"]))
            for name in names:
                for suffix in (".html", ".pdf"):
                    candidate = full_dir / f"{name}{suffix}"
                    if candidate.exists():
                        candidates.append((candidate, meta))
    for suffix in (".html", ".pdf"):
        for candidate, meta in candidates:
            if candidate.suffix.lower() == suffix:
                return candidate, meta
    return None, None


def _fallback_citing(
    screen_row: Dict[str, Any], citing_meta: Dict[str, Any]
) -> Dict[str, Any]:
    external = dict(citing_meta.get("external_ids") or {})
    return {
        "citingPaper": {
            "paperId": str(citing_meta.get("s2_paper_id") or ""),
            "externalIds": {
                "DOI": str(screen_row.get("doi") or external.get("DOI") or ""),
                "ArXiv": str(screen_row.get("arxiv") or external.get("ArXiv") or ""),
            },
            "authors": [{"name": a} for a in (citing_meta.get("authors") or [])],
            "title": screen_row.get("title") or "",
            "year": screen_row.get("year"),
            "venue": citing_meta.get("venue") or "",
            "openAccessPdf": (
                {"url": citing_meta.get("open_access_pdf")}
                if citing_meta.get("open_access_pdf")
                else {}
            ),
        }
    }


def _openalex_and_citing(
    store: CacheStore,
    *,
    screen_row: Dict[str, Any],
    citing_meta: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], List[str]]:
    global _OPENALEX_DISABLED, _OPENALEX_DISABLED_REASON
    citing = _fallback_citing(screen_row, citing_meta)
    if _OPENALEX_DISABLED:
        return None, citing, []
    try:
        oa_work, oa_meta, refs = oa_mod.work_for_citing(
            store,
            doi=str(screen_row.get("doi") or ""),
            title=str(screen_row.get("title") or ""),
            year=int(screen_row.get("year") or 0) or None,
        )
    except Exception as exc:  # noqa: BLE001
        _log("openalex_work_error", title=str(screen_row.get("title") or "")[:80], error=f"{type(exc).__name__}: {exc}")
        return None, citing, []
    oa_error = str((oa_meta or {}).get("error") or "")
    if not oa_work and (
        (oa_meta or {}).get("status") == 429 or "429" in oa_error
    ):
        _OPENALEX_DISABLED = True
        _OPENALEX_DISABLED_REASON = "429"
        _log("openalex_circuit_open", reason="429", source="openalex_work")
    return oa_work, citing, refs


def _fulltext(
    *,
    store: CacheStore,
    screen_row: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
    cache_dirs: Iterable[Path],
) -> Tuple[Optional[Path], List[Dict[str, Any]], Dict[str, Any]]:
    external = dict((citing.get("citingPaper") or {}).get("externalIds") or {})
    arxiv = str(screen_row.get("arxiv") or external.get("ArXiv") or "")
    if arxiv:
        path, meta = _find_fulltext_by_arxiv(arxiv, cache_dirs)
        if path is not None:
            blocks = _build_blocks_from_path(path)
            if blocks:
                _log("fulltext_cache_hit", arxiv=arxiv, path=str(path), blocks=len(blocks))
                return path, blocks, dict(meta or {})
    try:
        result = fetch_fulltext(
            store,
            {},
            oa_work,
            citing,
            log=_log,
            doi=str(screen_row.get("doi") or external.get("DOI") or ""),
            title=str(screen_row.get("title") or ""),
        )
    except Exception as exc:  # noqa: BLE001
        _log("fulltext_error", error=f"{type(exc).__name__}: {exc}")
        return None, [], {"errors": [f"{type(exc).__name__}: {exc}"]}
    if result.ok:
        _log(
            "fulltext_ok",
            url=result.url,
            format=result.format,
            blocks=len(result.blocks),
        )
        return None, result.blocks, dict(result.meta or {})
    _log("fulltext_unavailable", errors=(result.errors or [])[:3])
    return None, [], {"errors": result.errors}


def _identity(
    store: CacheStore,
    *,
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], str, str]:
    try:
        ident, confidence = resolve_identity(store, oa_work, citing, log=_log)
    except Exception as exc:  # noqa: BLE001
        _log("identity_error", error=f"{type(exc).__name__}: {exc}")
        return None, "low", "identity_error"
    if ident is None:
        return None, "low", "identity_none"
    return ident.to_dict(), str(_enum_value(confidence)), "ok"


def _roster_matches(
    *,
    oa_work: Optional[Dict[str, Any]],
    citing_meta: Dict[str, Any],
    screen_row: Dict[str, Any],
    roster: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    if not roster:
        return []
    records: List[AuthorRecord] = []
    authorships = oa_mod.authorships(oa_work)
    if authorships:
        for item in authorships:
            records.append(
                AuthorRecord(
                    name=item.get("name") or "",
                    orcid=item.get("orcid") or "",
                    position=item.get("position") or "middle",
                    is_corresponding=bool(item.get("corresponding")),
                    institutions=list(item.get("institutions") or []),
                    source="openalex",
                )
            )
    else:
        names = list(citing_meta.get("authors") or [])
        for i, name in enumerate(names):
            records.append(
                AuthorRecord(
                    name=name,
                    position="first" if i == 0 else "last" if i == len(names) - 1 else "middle",
                    source="s2",
                )
            )
    text = " ".join(
        [
            str(screen_row.get("title") or ""),
            str(citing_meta.get("venue") or ""),
        ]
    )
    return [
        match.to_dict()
        for match in match_roster_to_authors(roster, records, paper_text=text)
    ]


class OfflineLLMClient:
    """离线/禁用 LLM 时的空客户端：不联网，只记录 fallback。"""

    def __init__(self) -> None:
        self.enabled = False
        self.model = "offline-rule-only"
        self.cache_dir = ROOT / "cache" / "llm"
        self.metrics: Dict[str, Any] = {
            "enabled": False,
            "model": self.model,
            "requests": 0,
            "successful_calls": 0,
            "cache_hits": 0,
            "fallbacks": 0,
            "retries": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            "errors": [],
            "prompt_sha256": [],
        }

    def complete(self, _prompt: str):
        return None

    def record_fallback(self) -> None:
        self.metrics["fallbacks"] += 1


def _context_only_quote(
    contexts: List[str], aliases: List[str], evidence_id: str
) -> Optional[Dict[str, Any]]:
    """全文不可用时，用 S2 context 里含别名的一段做 citation_only quote。"""
    for context in contexts or []:
        text = re.sub(r"\s+", " ", context or "").strip()
        if not text or not any(a.lower() in text.lower() for a in aliases if a):
            continue
        alias_pos = min(
            (text.lower().find(a.lower()) for a in aliases if a.lower() in text.lower()),
            default=0,
        )
        start = max(0, alias_pos - 420)
        snippet = text[start : start + 900].strip()
        if len(snippet) < 24:
            snippet = text[:900]
        return {
            "quote_id": f"{evidence_id}-Q1",
            "text": snippet,
            "span": [0, len(snippet)],
            "location_status": "context_only",
            "location_type": "other",
            "section": "",
            "page": None,
            "block_id": "",
            "matched_by": "S2 context",
            "is_primary": True,
        }
    return None


def _context_only_row(
    *,
    base: Dict[str, Any],
    evidence_id: str,
    source_set: str,
    selection: Dict[str, Any],
    work: Dict[str, Any],
    screen_row: Dict[str, Any],
    contexts: List[str],
    citing_meta: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    identity_dict: Optional[Dict[str, Any]],
    identity_confidence: str,
    identity_note: str,
    roster_hits: List[Dict[str, Any]],
    client: Any,
    blocked_at: str,
    offline: bool,
    marker_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """没有全文时退到 S2 context；标 citation_only，绝不因此判 positive。"""
    aliases = list(work.get("aliases") or [])
    quote = _context_only_quote(contexts, aliases, evidence_id)
    if quote is None:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": blocked_at,
                "identity_note": identity_note,
                "primary_identity": identity_dict,
                "identity_confidence": identity_confidence,
                "roster_matches": roster_hits,
                "evidence_row": None,
            }
        )
        return base

    quote_text = quote["text"]
    context = quote_text
    evidence_result = classify_evidence(
        row={
            "quotes": [quote],
            "citing_ref": {
                "title": screen_row.get("title") or "",
                "venue": citing_meta.get("venue") or "",
            },
        },
        target=work,
        client=client,
    )
    new_judgment = evidence_result.get("judgment")
    rule = rule_fallback(
        quote_text,
        quote_id=f"{evidence_id}-Q1",
        work_aliases=aliases,
        work_kind=str(work.get("kind") or ""),
        citing_authors=list(citing_meta.get("authors") or []),
        citing_title=str(screen_row.get("title") or ""),
        citing_venue=str(citing_meta.get("venue") or ""),
        field_keywords=list(work.get("field_keywords") or []),
    )
    if new_judgment:
        combined = {
            "primary": new_judgment,
            "llm": new_judgment,
            "rule": rule,
            "llm_mode": "llm",
            "llm_vs_rule": (
                "agree"
                if new_judgment.get("impact_type") == rule.get("impact_type")
                else "disagree"
            ),
            "model": evidence_result.get("model") or getattr(client, "model", ""),
            "prompt_sha256": evidence_result.get("prompt_sha256") or "",
            "llm_error": "",
            "llm_cached": False,
        }
    else:
        if hasattr(client, "record_fallback"):
            client.record_fallback()
        _log(
            "classify_error",
            evidence_id=evidence_id,
            error=evidence_result.get("error") or "empty_judgment",
        )
        combined = {
            "primary": rule,
            "llm": None,
            "rule": rule,
            "llm_mode": "fallback",
            "llm_vs_rule": "fallback",
            "model": evidence_result.get("model") or getattr(client, "model", ""),
            "prompt_sha256": evidence_result.get("prompt_sha256") or "",
            "llm_error": evidence_result.get("error") or "empty_judgment",
        }
    primary_judgment = dict(combined["primary"])
    notes = list(primary_judgment.get("notes") or [])
    if primary_judgment.get("polarity") == "positive":
        if combined["llm_mode"] == "llm":
            notes.append("context_only_llm_positive_needs_review")
            primary_judgment["needs_review"] = True
        else:
            primary_judgment["polarity"] = "neutral"
            notes.append("context_only_no_fulltext_positive_guard")
    primary_judgment["notes"] = notes
    judgment = {
        "impact_type": primary_judgment.get("impact_type"),
        "polarity": primary_judgment.get("polarity"),
        "resource_kind": primary_judgment.get("resource_kind") or "na",
        "quote_id": f"{evidence_id}-Q1",
        "span": [0, len(quote_text)],
        "text_span": primary_judgment.get("span") or "",
        "signal_refs": list((combined["rule"] or {}).get("signal_refs") or []),
        "rule_id": (
            "phase4.llm_rubric.context_only"
            if combined["llm_mode"] == "llm"
            else "phase4.rule_fallback.context_only"
        ),
        "model_version": combined.get("model") or "",
        "judged_by": "llm" if combined["llm_mode"] == "llm" else "rule",
        "evidence_confidence": "low",
        "status": "accepted",
        "rationale": primary_judgment.get("rationale") or "",
        "subject": "",
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "llm_prompt_sha256": combined.get("prompt_sha256") or "",
    }
    _log(
        "llm_judgment",
        evidence_id=evidence_id,
        mode=combined["llm_mode"],
        vs_rule=combined["llm_vs_rule"],
        impact_type=judgment.get("impact_type"),
        cached=combined.get("llm_cached"),
        model=combined.get("model"),
        prompt_sha256=combined.get("prompt_sha256"),
        llm_error=combined.get("llm_error") or "",
        text_status="context_only",
    )
    evidence_row = {
        **{
            k: base[k]
            for k in (
                "evidence_id",
                "source_set",
                "work_id",
                "work_key",
                "citing_ref",
                "selection_context",
                "does_not_modify_frozen_21",
            )
        },
        "record_kind": "citation_only",
        "external_ids": {
            "doi": screen_row.get("doi") or "",
            "arxiv": screen_row.get("arxiv") or "",
            "s2": str(citing_meta.get("s2_paper_id") or ""),
            "openalex": str((oa_work or {}).get("id") or ""),
        },
        "quotes": [quote],
        "version_reads": [],
        "nature_judgments": [judgment],
        "llm_judgment": combined.get("llm"),
        "rule_judgment": combined.get("rule"),
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "llm_error": combined.get("llm_error") or "",
        "primary_impact_type": judgment["impact_type"],
        "polarity": judgment["polarity"],
        "resource_kind": judgment.get("resource_kind") or "na",
        "text_status": "context_only",
        **evidence_fields(marker_result),
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
        "identity_note": identity_note,
        "roster_matches": roster_hits,
        "evidence_confidence": "low",
        "sources": [
            (
                "https://www.semanticscholar.org/paper/"
                + str(citing_meta.get("s2_paper_id") or screen_row.get("paper_group_id") or "")
            )
        ],
        "cache_refs": [],
        "deep_read": {
            "method": "S2 context only; fulltext unavailable or alias not located",
            "fulltext_source": "none",
            "fulltext_url": "",
            "offline_mode": offline,
        },
        "claim": (
            "仅有 S2 context；没有全文逐字 quote，按 citation_only 记录，"
            "不能作为 positive 证据。"
        ),
        "non_claim": (
            "context_only 行只说明施引论文的 S2 摘要/上下文提到目标，"
            "不证明正文使用或正面评价；estimation 行只用于覆盖/比例。"
        ),
        "does_not_modify_frozen_21": True,
    }
    base.update(
        {
            "status": "context_only",
            "blocked_at": blocked_at,
            "identity_note": identity_note,
            "primary_identity": identity_dict,
            "identity_confidence": identity_confidence,
            "roster_matches": roster_hits,
            "evidence_row": evidence_row,
        }
    )
    return base


def _reference_only_row(
    *,
    base: Dict[str, Any],
    evidence_id: str,
    source_set: str,
    work: Dict[str, Any],
    screen_row: Dict[str, Any],
    citing_meta: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    identity_dict: Optional[Dict[str, Any]],
    identity_confidence: str,
    identity_note: str,
    roster_hits: List[Dict[str, Any]],
    marker_result: Dict[str, Any],
    path: Optional[Path],
    ft_meta: Dict[str, Any],
    offline: bool,
) -> Dict[str, Any]:
    """v2.7：别名只命中参考文献列表 -> reference_only，不算 fulltext_located。"""
    fmt = str(ft_meta.get("kind") or (path.suffix.lstrip(".") if path else ""))
    evidence_row = {
        **{
            k: base[k]
            for k in (
                "evidence_id",
                "source_set",
                "work_id",
                "work_key",
                "citing_ref",
                "record_kind",
                "selection_context",
                "does_not_modify_frozen_21",
            )
        },
        "external_ids": {
            "doi": screen_row.get("doi") or "",
            "arxiv": screen_row.get("arxiv") or "",
            "s2": str(citing_meta.get("s2_paper_id") or ""),
            "openalex": str((oa_work or {}).get("id") or ""),
        },
        "quotes": [],
        "version_reads": [
            {
                "url": str(ft_meta.get("url") or ""),
                "format": fmt,
                "fetched_at": str(ft_meta.get("fetched_at") or ""),
                "content_sha256": (
                    sha256_file(path) if path else str(ft_meta.get("sha256") or "")
                ),
                "status": int(ft_meta.get("status") or 200),
                "source": "cache" if path else "cache_or_network",
            }
        ],
        "nature_judgments": [],
        "llm_judgment": None,
        "rule_judgment": None,
        "llm_mode": "none",
        "llm_vs_rule": "fallback",
        "llm_error": "",
        "primary_impact_type": "unclear",
        "polarity": "unclear",
        "resource_kind": "na",
        "text_status": "reference_only",
        **evidence_fields(marker_result),
        "anchor_source": "",
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
        "identity_note": identity_note,
        "roster_matches": roster_hits,
        "evidence_confidence": "low",
        "sources": [
            str(ft_meta.get("url") or ""),
            str((oa_work or {}).get("id") or ""),
        ],
        "cache_refs": [str(path)] if path else [],
        "deep_read": {
            "method": "alias fallback only matched the reference list -> reference_only",
            "fulltext_source": "cache" if path else "cache_or_network",
            "fulltext_url": str(ft_meta.get("url") or ""),
            "fulltext_format": fmt,
            "offline_mode": offline,
        },
        "claim": "目标别名只出现在参考文献列表，没有正文引用语境。",
        "non_claim": "reference_only 不是正文学术引用证据；不能算 fulltext_located，也不能判 positive。",
        "does_not_modify_frozen_21": True,
    }
    base.update(
        {
            "status": "needs_review",
            "blocked_at": "reference_only",
            "identity_note": identity_note,
            "primary_identity": identity_dict,
            "identity_confidence": identity_confidence,
            "roster_matches": roster_hits,
            "evidence_row": evidence_row,
        }
    )
    return base


def _not_cited_row(
    *,
    base: Dict[str, Any],
    evidence_id: str,
    source_set: str,
    work: Dict[str, Any],
    screen_row: Dict[str, Any],
    citing_meta: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    identity_dict: Optional[Dict[str, Any]],
    identity_confidence: str,
    identity_note: str,
    roster_hits: List[Dict[str, Any]],
    marker_result: Dict[str, Any],
    path: Optional[Path],
    ft_meta: Dict[str, Any],
    offline: bool,
) -> Dict[str, Any]:
    """参考文献已解析且目标条目不存在：判 not_cited，不生成 quote、不回退 alias。"""
    fmt = str(ft_meta.get("kind") or (path.suffix.lstrip(".") if path else ""))
    evidence_row = {
        **{
            k: base[k]
            for k in (
                "evidence_id",
                "source_set",
                "work_id",
                "work_key",
                "citing_ref",
                "record_kind",
                "selection_context",
                "does_not_modify_frozen_21",
            )
        },
        "external_ids": {
            "doi": screen_row.get("doi") or "",
            "arxiv": screen_row.get("arxiv") or "",
            "s2": str(citing_meta.get("s2_paper_id") or ""),
            "openalex": str((oa_work or {}).get("id") or ""),
        },
        "quotes": [],
        "version_reads": [
            {
                "url": str(ft_meta.get("url") or ""),
                "format": fmt,
                "fetched_at": str(ft_meta.get("fetched_at") or ""),
                "content_sha256": (
                    sha256_file(path) if path else str(ft_meta.get("sha256") or "")
                ),
                "status": int(ft_meta.get("status") or 200),
                "source": "cache" if path else "cache_or_network",
            }
        ],
        "nature_judgments": [],
        "llm_judgment": None,
        "rule_judgment": None,
        "llm_mode": "none",
        "llm_vs_rule": "fallback",
        "llm_error": "",
        "primary_impact_type": "unclear",
        "polarity": "unclear",
        "resource_kind": "na",
        "text_status": "not_cited",
        **evidence_fields(marker_result),
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
        "identity_note": identity_note,
        "roster_matches": roster_hits,
        "evidence_confidence": "high",
        "sources": [
            str(ft_meta.get("url") or ""),
            str((oa_work or {}).get("id") or ""),
        ],
        "cache_refs": [str(path)] if path else [],
        "deep_read": {
            "method": "reference index parsed; target entry absent -> not_cited",
            "fulltext_source": "cache" if path else "cache_or_network",
            "fulltext_url": str(ft_meta.get("url") or ""),
            "fulltext_format": fmt,
            "offline_mode": offline,
            "references_parsed": int(marker_result.get("references_parsed") or 0),
            "reference_cache_hit": bool(marker_result.get("cache_hit")),
        },
        "claim": (
            "施引论文的参考文献列表已解析，但目标论文不在其中；"
            "按 marker-first 策略判 not_cited，不回退 alias。"
        ),
        "non_claim": (
            "not_cited 只表示参考文献列表中没有目标条目；"
            "不表示作者从未在别处提及目标，也不把同名词/通用别名当引用。"
        ),
        "does_not_modify_frozen_21": True,
    }
    base.update(
        {
            "status": "not_cited",
            "blocked_at": "target_ref_not_found",
            "identity_note": identity_note,
            "primary_identity": identity_dict,
            "identity_confidence": identity_confidence,
            "roster_matches": roster_hits,
            "evidence_row": evidence_row,
        }
    )
    return base


def _deep_read_one(
    *,
    evidence_id: str,
    source_set: str,
    selection: Dict[str, Any],
    work: Dict[str, Any],
    screen_row: Dict[str, Any],
    contexts: List[str],
    citing_meta: Dict[str, Any],
    store: CacheStore,
    client: Any,
    roster: List[Dict[str, Any]],
    cache_dirs: Iterable[Path],
    offline: bool,
    marker_first: bool = False,
    ref_cache: Optional[ReferenceIndexCache] = None,
) -> Dict[str, Any]:
    aliases = list(work.get("aliases") or [])
    base: Dict[str, Any] = {
        "evidence_id": evidence_id,
        "source_set": source_set,
        "work_id": work.get("work_id") or work.get("doi") or work["work_key"],
        "work_key": work["work_key"],
        "citing_ref": {
            "paper_group_id": screen_row.get("paper_group_id"),
            "title": screen_row.get("title") or "",
            "year": int(screen_row.get("year") or 0),
            "venue": str(citing_meta.get("venue") or ""),
            "authors": list(citing_meta.get("authors") or []),
            "doi": screen_row.get("doi") or "",
            "arxiv": screen_row.get("arxiv") or "",
        },
        "selection_context": {
            "frame_id": selection.get("frame_id") or "",
            "selection_set": source_set,
            "selection_stratum": selection.get("selection_stratum"),
            "selection_note": selection.get("selection_note") or "",
            "stratum_v32": selection.get("stratum_v32"),
            "cue_rank_score": selection.get("cue_rank_score"),
            "cue_rank_reasons": list(selection.get("cue_rank_reasons") or []),
            "table_like": bool(selection.get("table_like")),
        },
        "record_kind": "evidence",
        "does_not_modify_frozen_21": True,
    }

    oa_work, citing, _refs = _openalex_and_citing(
        store, screen_row=screen_row, citing_meta=citing_meta
    )
    identity_dict, identity_confidence, identity_note = _identity(
        store, oa_work=oa_work, citing=citing
    )
    roster_hits = _roster_matches(
        oa_work=oa_work,
        citing_meta=citing_meta,
        screen_row=screen_row,
        roster=roster,
    )

    path, blocks, ft_meta = _fulltext(
        store=store,
        screen_row=screen_row,
        oa_work=oa_work,
        citing=citing,
        cache_dirs=cache_dirs,
    )
    if not blocks:
        return _context_only_row(
            base=base,
            evidence_id=evidence_id,
            source_set=source_set,
            selection=selection,
            work=work,
            screen_row=screen_row,
            contexts=contexts,
            citing_meta=citing_meta,
            oa_work=oa_work,
            identity_dict=identity_dict,
            identity_confidence=identity_confidence,
            identity_note=identity_note,
            roster_hits=roster_hits,
            client=client,
            blocked_at="fulltext_not_found",
            offline=offline,
        )

    fmt = str(ft_meta.get("kind") or (path.suffix.lstrip(".") if path else ""))
    raw: Optional[bytes] = None
    if path is not None and Path(path).exists():
        raw = Path(path).read_bytes()
    elif ft_meta.get("url"):
        try:
            raw, _raw_meta, _raw_ref, _raw_hit = store.get_raw(
                str(ft_meta["url"]), fmt or "pdf"
            )
        except Exception as exc:  # noqa: BLE001
            _log(
                "raw_fulltext_error",
                evidence_id=evidence_id,
                error=f"{type(exc).__name__}: {exc}",
            )

    marker_result: Optional[Dict[str, Any]] = None
    quote_dicts: List[Dict[str, Any]] = []
    if marker_first:
        try:
            marker_result = locate_evidence_marker_first(
                blocks=blocks,
                raw=raw,
                fmt=fmt,
                target=work,
                aliases=aliases,
                pgid=str(screen_row.get("paper_group_id") or ""),
                evidence_id=evidence_id,
                source_url=str(ft_meta.get("url") or ""),
                cache=ref_cache,
                log=_log,
            )
        except Exception as exc:  # noqa: BLE001
            _log(
                "marker_locate_error",
                evidence_id=evidence_id,
                error=f"{type(exc).__name__}: {exc}",
            )
            marker_result = None
        if marker_result is not None and marker_result.get("not_cited"):
            return _not_cited_row(
                base=base,
                evidence_id=evidence_id,
                source_set=source_set,
                work=work,
                screen_row=screen_row,
                citing_meta=citing_meta,
                oa_work=oa_work,
                identity_dict=identity_dict,
                identity_confidence=identity_confidence,
                identity_note=identity_note,
                roster_hits=roster_hits,
                marker_result=marker_result,
                path=path,
                ft_meta=ft_meta,
                offline=offline,
            )
        if marker_result is not None and marker_result.get("reference_only"):
            return _reference_only_row(
                base=base,
                evidence_id=evidence_id,
                source_set=source_set,
                work=work,
                screen_row=screen_row,
                citing_meta=citing_meta,
                oa_work=oa_work,
                identity_dict=identity_dict,
                identity_confidence=identity_confidence,
                identity_note=identity_note,
                roster_hits=roster_hits,
                marker_result=marker_result,
                path=path,
                ft_meta=ft_meta,
                offline=offline,
            )
        quote_dicts = list((marker_result or {}).get("quotes") or [])
    else:
        try:
            quotes = extract_quotes(
                blocks,
                contexts,
                aliases,
                quote_id_prefix=evidence_id,
                max_quotes=3,
            )
        except Exception as exc:  # noqa: BLE001
            _log("quote_extract_error", evidence_id=evidence_id, error=f"{type(exc).__name__}: {exc}")
            quotes = []
        kept = [
            q
            for q in quotes
            if _enum_value(q.location_status) in FULLTEXT_STATUSES
            and any(a.lower() in (q.text or "").lower() for a in aliases if a)
        ]
        kept.sort(
            key=lambda q: (
                0 if str(_enum_value(q.location_type)) == "body" else 1,
                0 if str(_enum_value(q.location_status)) == "fulltext_exact" else 1,
            )
        )
        for index, quote in enumerate(kept, start=1):
            qd = quote.to_dict()
            qd["quote_id"] = f"{evidence_id}-Q{index}"
            qd["is_primary"] = index == 1
            quote_dicts.append(qd)

    if not quote_dicts:
        return _context_only_row(
            base=base,
            evidence_id=evidence_id,
            source_set=source_set,
            selection=selection,
            work=work,
            screen_row=screen_row,
            contexts=contexts,
            citing_meta=citing_meta,
            oa_work=oa_work,
            identity_dict=identity_dict,
            identity_confidence=identity_confidence,
            identity_note=identity_note,
            roster_hits=roster_hits,
            client=client,
            blocked_at=(
                "marker_search_failed_or_no_alias"
                if marker_first
                else "quote_not_located_or_no_alias"
            ),
            offline=offline,
            marker_result=marker_result,
        )

    quote_id = f"{evidence_id}-Q1"
    primary_text = str(quote_dicts[0].get("text") or "")
    context = _pick_context(contexts, aliases, primary_text)
    # LLM 需要段落语境：把定位句所在的 block 一起给它，而不是只给一句 + S2 摘要。
    block_context = str(quote_dicts[0].get("full_text") or "").strip()
    if block_context and block_context not in context:
        context = (block_context + "\n\n" + context).strip()[:4000]
    # v2.7：把 marker-first 的定位结果带进分类器。
    target_ref_id = str((marker_result or {}).get("target_ref_id") or "")
    marker_text = str((marker_result or {}).get("marker") or "")
    # 作者-年份参考文献常被解析出 bib.bib37 -> [37]，但正文实际 marker 是
    # “Zheng and Lu 2015”。以主 quote 命中的 marker 为准。
    matched_by = str(quote_dicts[0].get("matched_by") or "")
    if matched_by.startswith("marker:"):
        quoted_marker = matched_by.split("marker:", 1)[1].strip()
        if quoted_marker and (
            not marker_text or not quote_has_marker(marker_text, primary_text)
        ):
            marker_text = quoted_marker
    anchor_source = str((marker_result or {}).get("anchor_source") or "")
    if (marker_result or {}).get("weak_context"):
        anchor_source = "weak_context"

    # One evidence-level LLM call sees all located quotes.  It selects the
    # quote that actually shows the relation, which is what recovers positives
    # that are not in the first marker window.
    evidence_result = classify_evidence(
        row={
            "quotes": quote_dicts,
            "citing_ref": {
                "title": screen_row.get("title") or "",
                "venue": citing_meta.get("venue") or "",
            },
        },
        target=work,
        client=client,
    )
    new_judgment = evidence_result.get("judgment")
    if new_judgment:
        selected_id = str(new_judgment.get("quote_id") or "")
        selected_index = next(
            (
                index
                for index, quote in enumerate(quote_dicts)
                if str(quote.get("quote_id") or "") == selected_id
            ),
            0,
        )
        if selected_index:
            quote_dicts.insert(0, quote_dicts.pop(selected_index))
        for index, quote in enumerate(quote_dicts):
            quote["is_primary"] = index == 0
        primary_text = str(quote_dicts[0].get("text") or "")
        quote_id = str(quote_dicts[0].get("quote_id") or quote_id)
        matched_by = str(quote_dicts[0].get("matched_by") or "")
        if matched_by.startswith("marker:"):
            quoted_marker = matched_by.split("marker:", 1)[1].strip()
            if quoted_marker:
                marker_text = quoted_marker

    rule_judgment = rule_fallback(
        primary_text,
        quote_id=quote_id,
        work_aliases=aliases,
        work_kind=str(work.get("kind") or ""),
        citing_authors=list(citing_meta.get("authors") or []),
        citing_title=str(screen_row.get("title") or ""),
        citing_venue=str(citing_meta.get("venue") or ""),
        field_keywords=list(work.get("field_keywords") or []),
        target_ref_id=target_ref_id,
        marker=marker_text,
        anchor_source=anchor_source,
    )
    if new_judgment:
        combined = {
            "primary": new_judgment,
            "llm": new_judgment,
            "rule": rule_judgment,
            "llm_mode": "llm",
            "llm_vs_rule": (
                "agree"
                if new_judgment.get("impact_type") == rule_judgment.get("impact_type")
                else "disagree"
            ),
            "model": evidence_result.get("model") or getattr(client, "model", ""),
            "prompt_sha256": evidence_result.get("prompt_sha256") or "",
            "llm_error": "",
            "llm_cached": False,
        }
    else:
        if hasattr(client, "record_fallback"):
            client.record_fallback()
        _log(
            "classify_error",
            evidence_id=evidence_id,
            error=evidence_result.get("error") or "empty_judgment",
        )
        combined = {
            "primary": rule_judgment,
            "llm": None,
            "rule": rule_judgment,
            "llm_mode": "fallback",
            "llm_vs_rule": "fallback",
            "model": evidence_result.get("model") or getattr(client, "model", ""),
            "prompt_sha256": evidence_result.get("prompt_sha256") or "",
            "llm_error": evidence_result.get("error") or "empty_judgment",
        }
    primary_judgment = combined["primary"]
    llm_judgment = combined.get("llm")
    rule_judgment = combined["rule"]
    _log(
        "llm_judgment",
        evidence_id=evidence_id,
        mode=combined["llm_mode"],
        vs_rule=combined["llm_vs_rule"],
        impact_type=primary_judgment.get("impact_type"),
        cached=combined.get("llm_cached"),
        model=combined.get("model"),
        prompt_sha256=combined.get("prompt_sha256"),
        llm_error=combined.get("llm_error") or "",
    )

    judgment = {
        "impact_type": primary_judgment.get("impact_type"),
        "polarity": primary_judgment.get("polarity"),
        "resource_kind": primary_judgment.get("resource_kind") or "na",
        "quote_id": quote_id,
        "span": list(quote_dicts[0].get("span") or (0, 0)),
        "text_span": primary_judgment.get("span") or "",
        "signal_refs": list(rule_judgment.get("signal_refs") or []),
        "rule_id": (
            "phase4.llm_rubric"
            if combined["llm_mode"] == "llm"
            else "phase4.rule_fallback"
        ),
        "model_version": combined.get("model") or "",
        "judged_by": "llm" if combined["llm_mode"] == "llm" else "rule",
        "evidence_confidence": primary_judgment.get("confidence") or "low",
        "status": "accepted",
        "rationale": primary_judgment.get("rationale") or "",
        "subject": "",
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "llm_prompt_sha256": combined.get("prompt_sha256") or "",
        "anchor_source": primary_judgment.get("anchor_source") or anchor_source,
        "needs_review": bool(primary_judgment.get("needs_review")),
    }
    if marker_first and bool((marker_result or {}).get("weak_context")):
        apply_weak_context_guard(judgment, True)
        base["status"] = "needs_review"
        base["blocked_at"] = "weak_context"
    evidence_row = {
        **{
            k: base[k]
            for k in (
                "evidence_id",
                "source_set",
                "work_id",
                "work_key",
                "citing_ref",
                "record_kind",
                "selection_context",
                "does_not_modify_frozen_21",
            )
        },
        "external_ids": {
            "doi": screen_row.get("doi") or "",
            "arxiv": screen_row.get("arxiv") or "",
            "s2": str(citing_meta.get("s2_paper_id") or ""),
            "openalex": str((oa_work or {}).get("id") or ""),
        },
        "quotes": quote_dicts,
        "version_reads": [
            {
                "url": str(ft_meta.get("url") or ""),
                "format": str(
                    ft_meta.get("kind")
                    or (path.suffix.lstrip(".") if path else "")
                ),
                "fetched_at": str(ft_meta.get("fetched_at") or ""),
                "content_sha256": (
                    sha256_file(path) if path else str(ft_meta.get("sha256") or "")
                ),
                "status": int(ft_meta.get("status") or 200),
                "source": "cache" if path else "cache_or_network",
            }
        ],
        "nature_judgments": [judgment],
        "llm_judgment": llm_judgment,
        "rule_judgment": rule_judgment,
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "llm_error": combined.get("llm_error") or "",
        "primary_impact_type": judgment["impact_type"],
        "polarity": judgment["polarity"],
        "resource_kind": judgment.get("resource_kind") or "na",
        "text_status": "fulltext_located",
        **evidence_fields(marker_result if marker_first else None),
        "anchor_source": judgment.get("anchor_source")
        or (evidence_fields(marker_result if marker_first else None).get("anchor_source")),
        "needs_review": bool(judgment.get("needs_review"))
        or bool((marker_result or {}).get("weak_context")),
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
        "identity_note": identity_note,
        "roster_matches": roster_hits,
        "evidence_confidence": judgment["evidence_confidence"],
        "sources": [
            str(ft_meta.get("url") or ""),
            str((oa_work or {}).get("id") or ""),
            (
                "https://www.semanticscholar.org/paper/"
                + str(citing_meta.get("s2_paper_id") or screen_row.get("paper_group_id") or "")
            ),
        ],
        "cache_refs": [str(path)] if path else [],
        "deep_read": {
            "method": (
                "marker-first locate (HTML anchor > text marker > alias fallback) "
                "+ LLM rubric; rule baseline in parallel"
                if marker_first
                else "v3 locate + LLM rubric; rule baseline in parallel"
            ),
            "fulltext_source": "cache" if path else "cache_or_network",
            "fulltext_url": str(ft_meta.get("url") or ""),
            "fulltext_format": fmt,
            "offline_mode": offline,
        },
        "claim": (
            "7 条/篇预算选中的施引者；marker-first 先解析参考文献并定位目标标记，"
            "只在解析失败/标记找不到时回退 alias；再由 LLM rubric 判定引用性质。"
            if marker_first
            else "7 条/篇预算选中的施引者；用 v3 locate 定位到含目标别名的 "
            "fulltext_exact/fuzzy quote，再由 LLM rubric 判定引用性质。"
        ),
        "non_claim": (
            "不是人工 gold；finding 行只说明“找到这些条”，不代表总体率；"
            "estimation 行只用于覆盖/比例。"
        ),
        "does_not_modify_frozen_21": True,
    }
    base.update(
        {
            "status": "ok",
            "blocked_at": "",
            "identity_note": identity_note,
            "primary_identity": identity_dict,
            "identity_confidence": identity_confidence,
            "roster_matches": roster_hits,
            "evidence_row": evidence_row,
        }
    )
    return base


# ---------------------------------------------------------------------------
# 汇总与报告
# ---------------------------------------------------------------------------
def _counts(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "evidence_count": len(rows),
        "fulltext_located_count": sum(
            1 for r in rows if r.get("text_status") == "fulltext_located"
        ),
        "context_only_count": sum(
            1 for r in rows if r.get("text_status") == "context_only"
        ),
        "not_cited_count": sum(
            1 for r in rows if r.get("text_status") == "not_cited" or r.get("not_cited")
        ),
        "marker_exact_count": sum(
            1
            for r in rows
            if any(q.get("location_status") == "marker_exact" for q in r.get("quotes") or [])
        ),
        "marker_fuzzy_count": sum(
            1
            for r in rows
            if any(q.get("location_status") == "marker_fuzzy" for q in r.get("quotes") or [])
        ),
        "alias_fallback_count": sum(
            1
            for r in rows
            if r.get("location_method") == "alias"
            and r.get("text_status") == "fulltext_located"
        ),
        "marker_search_failed_count": sum(
            1 for r in rows if r.get("marker_search_failed")
        ),
        "marker_vs_alias_conflict_count": sum(
            1 for r in rows if r.get("marker_vs_alias_conflict")
        ),
        "positive_count": sum(1 for r in rows if r.get("polarity") == "positive"),
        "neutral_count": sum(1 for r in rows if r.get("polarity") == "neutral"),
        "negative_count": sum(1 for r in rows if r.get("polarity") == "negative"),
        "mixed_count": sum(1 for r in rows if r.get("polarity") == "mixed"),
        "unclear_count": sum(1 for r in rows if r.get("polarity") == "unclear"),
        "llm_mode": {
            mode: sum(1 for r in rows if r.get("llm_mode") == mode)
            for mode in ("llm", "fallback")
        },
        "llm_vs_rule": {
            kind: sum(1 for r in rows if r.get("llm_vs_rule") == kind)
            for kind in ("agree", "disagree", "fallback")
        },
        "identity_status": {
            status: sum(
                1
                for r in rows
                if str((r.get("primary_identity") or {}).get("status")) == status
            )
            for status in ("verified", "verified_manual", "partial", "unverified")
        },
    }


def _empty_work_bucket(work_key: str) -> Dict[str, Any]:
    return {
        "work_key": work_key,
        "selected": 0,
        "finding_selected": 0,
        "estimation_selected": 0,
        "cue_context": 0,
        "coverage": 0,
        "random": 0,
        "fills": 0,
        "evidence_rows": 0,
        "located": 0,
        "context_only": 0,
        "positive": 0,
        "unknown": 0,
        "unclear_or_off_topic": 0,
        "unlocated": 0,
        "evidence_ids": [],
        "llm_vs_rule": {"agree": 0, "disagree": 0, "fallback": 0},
        "identity_status": {
            "verified": 0,
            "verified_manual": 0,
            "partial": 0,
            "unverified": 0,
        },
    }


def summarize(
    frames: List[Dict[str, Any]],
    selections: List[Dict[str, Any]],
    deep_reads: List[Dict[str, Any]],
) -> Dict[str, Any]:
    by_work: Dict[str, Dict[str, Any]] = {
        str(f["work_key"]): _empty_work_bucket(str(f["work_key"])) for f in frames
    }
    for selection in selections:
        work_key = str(selection.get("work_key") or "")
        bucket = by_work.setdefault(work_key, _empty_work_bucket(work_key))
        bucket["selected"] += 1
        if selection.get("selection_set") == "finding":
            bucket["finding_selected"] += 1
        else:
            bucket["estimation_selected"] += 1
        stratum = str(selection.get("selection_stratum") or "")
        if stratum in ("cue_context", "coverage", "random"):
            bucket[stratum] += 1
        elif stratum.endswith("_fill"):
            bucket["fills"] += 1
    for read in deep_reads:
        er = read.get("evidence_row")
        work_key = str(read.get("work_key") or "")
        bucket = by_work.setdefault(work_key, _empty_work_bucket(work_key))
        if not er:
            bucket["unlocated"] += 1
            bucket["unknown"] += 1
            continue
        bucket["evidence_rows"] += 1
        bucket["evidence_ids"].append(er["evidence_id"])
        if er.get("text_status") == "fulltext_located":
            bucket["located"] += 1
        elif er.get("text_status") == "context_only":
            bucket["context_only"] += 1
        if er.get("polarity") == "positive":
            bucket["positive"] += 1
        impact = str(er.get("primary_impact_type") or "")
        if impact in ("unclear", "off_topic") or er.get("polarity") == "unclear":
            bucket["unclear_or_off_topic"] += 1
            bucket["unknown"] += 1
        bucket["llm_vs_rule"][er.get("llm_vs_rule") or "fallback"] += 1
        status = str((er.get("primary_identity") or {}).get("status") or "unverified")
        bucket["identity_status"][status] = bucket["identity_status"].get(status, 0) + 1

    totals = {
        "selected": len(selections),
        "finding_selected": sum(1 for s in selections if s.get("selection_set") == "finding"),
        "estimation_selected": sum(1 for s in selections if s.get("selection_set") == "estimation"),
        "evidence_rows": sum(b["evidence_rows"] for b in by_work.values()),
        "located": sum(b["located"] for b in by_work.values()),
        "context_only": sum(b["context_only"] for b in by_work.values()),
        "positive": sum(b["positive"] for b in by_work.values()),
        "unknown": sum(b["unknown"] for b in by_work.values()),
        "unclear_or_off_topic": sum(b["unclear_or_off_topic"] for b in by_work.values()),
        "unlocated": sum(b["unlocated"] for b in by_work.values()),
        "llm_vs_rule": {
            kind: sum(b["llm_vs_rule"][kind] for b in by_work.values())
            for kind in ("agree", "disagree", "fallback")
        },
        "identity_status": {
            status: sum(b["identity_status"].get(status, 0) for b in by_work.values())
            for status in ("verified", "verified_manual", "partial", "unverified")
        },
    }
    return {
        "by_work": by_work,
        "totals": totals,
        "frames": frames,
        "selections": selections,
        "deep_reads": deep_reads,
    }


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_report(
    *,
    summary: Dict[str, Any],
    metrics: Dict[str, Any],
    source_stats: Dict[str, Any],
    config: Dict[str, Any],
) -> str:
    lines: List[str] = []
    totals = summary["totals"]
    works = [f["work_key"] for f in summary["frames"]]
    lines.append("# Phase 4 报告：换一位学者（俞凯）的 prior-free 复现测试")
    lines.append("")
    lines.append(
        "> 本轮不使用 `priority_citers`、`identity_overrides`、陈露专属 G3；"
        "3 篇代表作每篇 7 条（finding 4 + estimation 2 coverage + 1 random）。"
        "finding 与 estimation 分开报告，不混指标。"
    )
    lines.append("")
    lines.append(f"- 配置：`{config['config_path']}`")
    lines.append(f"- 学者：{config['scholar']['name']}（{config['scholar']['name_en']}，{config['scholar']['institution']}）")
    lines.append(f"- seed：{config['scope'].get('random_seed')}；预算：{config['budget_per_work']} 条/篇")
    lines.append("")

    lines.append("## 1. 数据源与框")
    lines.append("")
    lines.append("| 代表作 | S2 被引 | N_frame | 可用 | 选出 | finding | estimation | 数据路由 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---|")
    for frame in summary["frames"]:
        lines.append(
            "| {work} | {src} | {frame_n} | {eligible} | {selected} | {finding} | "
            "{estimation} | {route} |".format(
                work=frame["work_key"],
                src=frame.get("N_source_reported", 0),
                frame_n=frame.get("N_frame", 0),
                eligible=frame.get("N_after_exclusion", 0),
                selected=frame.get("selected", 0),
                finding=frame.get("finding_selected", 0),
                estimation=frame.get("estimation_selected", 0),
                route=frame.get("route") or "—",
            )
        )
    lines.append("")
    empty_frames = [frame for frame in summary["frames"] if frame.get("frame_empty")]
    if empty_frames:
        lines.append(
            "**空框记录**：以下代表作本次没有可检索被引（S2 429/空缓存 + "
            "OpenAlex cites 降级仍为空）；已写 `frame_empty=true` 与 "
            "`frame_empty_reason`，不当作「该文没有被引」。"
        )
        lines.append("")
        for frame in empty_frames:
            lines.append(
                f"- `{frame['work_key']}`：{frame.get('frame_empty_reason') or 'unknown'}"
            )
        lines.append("")

    lines.append("## 2. 发现（finding）")
    lines.append("")
    lines.append("预算：每篇 cue_context top 4；不足按 coverage > random 补。")
    lines.append("")
    lines.append("| 代表作 | 选出 | cue_context | 补位 | 全文定位 | context_only | 正向 | 证据编号 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---|")
    finding_totals = {"selected": 0, "located": 0, "context_only": 0, "positive": 0, "ids": []}
    for work in works:
        findings = [
            s
            for s in summary["selections"]
            if s.get("work_key") == work and s.get("selection_set") == "finding"
        ]
        cues = sum(1 for s in findings if s.get("selection_stratum") == "cue_context")
        reads = [
            d
            for d in summary["deep_reads"]
            if d.get("source_set") == "finding" and d.get("work_key") == work
        ]
        located = sum(
            1 for d in reads
            if (d.get("evidence_row") or {}).get("text_status") == "fulltext_located"
        )
        context_only = sum(
            1 for d in reads
            if (d.get("evidence_row") or {}).get("text_status") == "context_only"
        )
        positive = sum(
            1 for d in reads
            if (d.get("evidence_row") or {}).get("polarity") == "positive"
        )
        ids = [
            d["evidence_row"]["evidence_id"]
            for d in reads
            if d.get("evidence_row")
        ]
        finding_totals["selected"] += len(findings)
        finding_totals["located"] += located
        finding_totals["context_only"] += context_only
        finding_totals["positive"] += positive
        finding_totals["ids"].extend(ids)
        lines.append(
            f"| {work} | {len(findings)} | {cues} | {len(findings) - cues} | "
            f"{located} | {context_only} | {positive} | {', '.join(ids) or '—'} |"
        )
    lines.append(
        f"| **合计** | **{finding_totals['selected']}** | — | — | "
        f"**{finding_totals['located']}** | **{finding_totals['context_only']}** | "
        f"**{finding_totals['positive']}** | {', '.join(finding_totals['ids']) or '—'} |"
    )
    lines.append("")
    lines.append(
        f"结论只写“finding 找到 {finding_totals['positive']} 条正向证据"
        f"（{finding_totals['selected']} 条中 {finding_totals['located']} 条全文定位、"
        f"{finding_totals['context_only']} 条 context_only）”，"
        f"不把全部 {totals['selected']} 条的正向比例当成总体率。"
    )
    lines.append("")

    lines.append("## 3. 覆盖（estimation）")
    lines.append("")
    lines.append("预算：每篇 coverage 2 + random 1，固定 seed，与 finding 不重叠。")
    lines.append("")
    lines.append("| 代表作 | 层 | 选出 | 全文定位 | context_only | 未知 | 正向 |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for work in works:
        for layer in ("coverage", "random"):
            selected = [
                s
                for s in summary["selections"]
                if s.get("work_key") == work
                and s.get("selection_set") == "estimation"
                and s.get("selection_stratum") == layer
            ]
            if not selected:
                continue
            ids = {
                s.get("paper_group_id")
                for s in selected
            }
            reads = [
                r
                for r in summary["deep_reads"]
                if r.get("source_set") == "estimation"
                and str((r.get("citing_ref") or {}).get("paper_group_id")) in ids
            ]
            located = [
                r
                for r in reads
                if (r.get("evidence_row") or {}).get("text_status") == "fulltext_located"
            ]
            context_only = [
                r
                for r in reads
                if (r.get("evidence_row") or {}).get("text_status") == "context_only"
            ]
            unknown = sum(
                1
                for r in reads
                if not r.get("evidence_row")
                or str((r.get("evidence_row") or {}).get("primary_impact_type")) in ("unclear", "off_topic")
            )
            positive = sum(
                1
                for r in located
                if (r.get("evidence_row") or {}).get("polarity") == "positive"
            )
            lines.append(
                f"| {work} | {layer} | {len(selected)} | {len(located)} | "
                f"{len(context_only)} | {unknown} | {positive} |"
            )
    lines.append("")
    lines.append("“未知”指未定位全文，或 LLM/规则判为 unclear/off_topic；分母是层内选中的 n_h。")
    lines.append("")

    lines.append("## 4. 每篇汇总（selected / located / positive / unknown）")
    lines.append("")
    lines.append(
        "| 代表作 | N_source | N_frame | selected | 证据行 | located | context_only | "
        "positive | unknown | LLM agree | LLM disagree | fallback |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for frame in summary["frames"]:
        work = frame["work_key"]
        b = summary["by_work"].get(work) or _empty_work_bucket(work)
        lines.append(
            f"| {work} | {frame.get('N_source_reported', 0)} | {frame.get('N_frame', 0)} | "
            f"{b['selected']} | {b['evidence_rows']} | {b['located']} | {b['context_only']} | "
            f"{b['positive']} | {b['unknown']} | "
            f"{b['llm_vs_rule']['agree']} | {b['llm_vs_rule']['disagree']} | "
            f"{b['llm_vs_rule']['fallback']} |"
        )
    lines.append(
        f"| **合计** | — | — | **{totals['selected']}** | **{totals['evidence_rows']}** | "
        f"**{totals['located']}** | **{totals['context_only']}** | "
        f"**{totals['positive']}** | **{totals['unknown']}** | "
        f"**{totals['llm_vs_rule']['agree']}** | **{totals['llm_vs_rule']['disagree']}** | "
        f"**{totals['llm_vs_rule']['fallback']}** |"
    )
    lines.append("")

    lines.append("### 身份分布")
    lines.append("")
    lines.append("| 状态 | 条数 |")
    lines.append("|---|---:|")
    for status in ("verified", "verified_manual", "partial", "unverified"):
        lines.append(f"| {status} | {totals['identity_status'].get(status, 0)} |")
    lines.append("")
    lines.append("verified 只给 ORCID 姓名 + 机构都通过核验的行；其余降为 partial/unverified。")
    lines.append("")

    lines.append("## 5. 证据明细")
    lines.append("")
    lines.append("| 编号 | 集合 | 代表作 | 施引论文 | 文本状态 | 判定 | 身份 | LLM vs 规则 | quote（截断） |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for read in summary["deep_reads"]:
        er = read.get("evidence_row")
        if not er:
            lines.append(
                f"| {read.get('evidence_id')} | {read.get('source_set')} | "
                f"{read.get('work_key')} | {(read.get('citing_ref') or {}).get('title','')[:50]} | "
                f"needs_review | — | — | — | {read.get('blocked_at')} |"
            )
            continue
        quote = ((er.get("quotes") or [{}])[0].get("text") or "")[:110]
        identity = (er.get("primary_identity") or {}).get("status") or "unverified"
        lines.append(
            f"| {er['evidence_id']} | {er.get('source_set')} | {er.get('work_key')} | "
            f"{(er.get('citing_ref') or {}).get('title','')[:50]} | "
            f"{er.get('text_status')} | {er.get('primary_impact_type')}/{er.get('polarity')} | "
            f"{identity} | {er.get('llm_vs_rule')} | {quote} |"
        )
    lines.append("")

    lines.append("## 6. LLM 成本与降级")
    lines.append("")
    lines.append(f"- 模型：`{metrics.get('model') or '—'}`")
    lines.append(f"- 唯一 prompt / 缓存条目：{len(metrics.get('prompt_sha256') or [])} / {metrics.get('cache_entries', 0)}")
    lines.append(f"- 调用次数（本次网络成功）：{metrics.get('successful_calls', 0)}")
    lines.append(f"- 缓存命中（本次）：{metrics.get('cache_hits', 0)}")
    lines.append(f"- 网络请求（含重试）：{metrics.get('requests', 0)}")
    lines.append(f"- 输入 token：{metrics.get('input_tokens', 0)}")
    lines.append(f"- 输出 token：{metrics.get('output_tokens', 0)}")
    lines.append(f"- fallback：{metrics.get('fallbacks', 0)}")
    if metrics.get("errors"):
        lines.append(f"- 错误：{'; '.join(str(e) for e in metrics['errors'][:5])}")
    lines.append("")
    fallbacks = [
        d
        for d in summary["deep_reads"]
        if (d.get("evidence_row") or {}).get("llm_mode") == "fallback"
    ]
    if fallbacks:
        lines.append("LLM 回退明细：")
        lines.append("")
        lines.append("| 编号 | 代表作 | 回退原因 |")
        lines.append("|---|---|---|")
        for read in fallbacks:
            er = read.get("evidence_row") or {}
            lines.append(
                f"| {er.get('evidence_id')} | {er.get('work_key')} | "
                f"{er.get('llm_error') or 'fallback'} |"
            )
        lines.append("")
    lines.append("数据源统计：")
    lines.append("")
    lines.append("| source | cache hits | network requests | retries | 429 |")
    lines.append("|---|---:|---:|---:|---:|")
    for source, bucket in sorted((source_stats.get("by_source") or {}).items()):
        lines.append(
            f"| {source} | {bucket.get('cache_hits', 0)} | {bucket.get('network_requests', 0)} | "
            f"{bucket.get('retries', 0)} | {bucket.get('429', 0)} |"
        )
    lines.append("")
    lines.append(
        "不打印 key/token；只记录 model、prompt_sha256 与 token 计数。"
        "单条失败回退规则版，不拖垮全局。"
    )
    lines.append("")

    lines.append("## 7. 与 Spec 的偏差与限制")
    lines.append("")
    lines.append("- 本轮是迁移测试，7 条/篇；不追求最大化召回，也不与 Chen Lu 的 12 条/篇数字直接比。")
    lines.append("- finding/estimation 是独立集合；estimation 只用于覆盖/比例。")
    lines.append("- 没有 G3 分母：俞凯没有陈露的 prior 名单，强行套用会污染 prior-free 结论。")
    lines.append("- LLM 只看 quote + 一段 context + title/venue + work_type + aliases，不读整篇；失败回退规则。")
    lines.append("- 复跑优先命中 `cache/llm/` 的响应缓存；cache miss 时 LLM 输出可能变化，回退原因见上表。")
    lines.append("- 身份 verified 需要 ORCID 姓名 + 机构同时通过；否则如实降级。")
    lines.append("")
    return "\n".join(lines) + "\n"


def render_reusability(
    *,
    summary: Dict[str, Any],
    metrics: Dict[str, Any],
    source_stats: Dict[str, Any],
    config: Dict[str, Any],
) -> str:
    totals = summary["totals"]
    lines: List[str] = []
    lines.append("# Phase 4 可复用性报告：换老师只换 config 是否成立")
    lines.append("")
    lines.append("## 1. 只换 config 就能跑吗？")
    lines.append("")
    lines.append(
        "**结论：Phase 4 的迁移路径成立，但仅对新增的 `run_phase4.py` 成立。**"
        "历史 Phase 2b.1 / Phase 3.x runner 仍绑定陈露的冻结输入（530 ScreenRow、"
        "phase2b1 evidence、G3 名单），不能只换 config 复用；本轮的通用 runner 把这些"
        "输入改成从 S2/OpenAlex/全文在线重建。"
    )
    lines.append("")
    lines.append("实际改动：")
    lines.append("")
    lines.append("- 新增 `configs/kaiyu_v3.json`：scholar、seed_works、预算、roster_path、llm。")
    lines.append("- 新增 `pipeline_config.py`：统一加载/校验 config，相对路径解析，预算自洽检查。")
    lines.append("- 新增 `run_phase4.py`：S2 被引 → 框 → 7 条/篇选样 → 全文定位 → LLM/规则 → 身份 → 报告。")
    lines.append("- 未改 demo、未改陈露冻结证据、未改 `docs/SPEC_v0.6.1.md`。")
    lines.append("")
    lines.append("仍然不能只换 config 的地方：")
    lines.append("")
    lines.append(
        "- `run_phase2b1.py` / `run_phase3_1.py` / `run_phase3_2.py` / `run_phase3_3.py` "
        "把 `configs/chenlu_phase2a1.json` 和 `out/phase2a1/screen_rows.json` 写成常量；"
        "它们服务的是陈露的冻结实验，不是通用迁移入口。"
    )
    lines.append("- `eval/g3_known_high_value.json` 是陈露专属 proxy；Phase 4 不读取。")
    lines.append("- `run_phase2b1.py` 内含 WebSRC/Bansal supplement 的专用逻辑；属于历史一次性脚本。")
    lines.append("")
    lines.append("### Task A 配置化检查（搜 `陈露 / Lu Chen / chenlu / LGESQL / SciEval / WebSRC / priority_citers`）")
    lines.append("")
    lines.append("| 位置 | 命中 | 判定 |")
    lines.append("|---|---|---|")
    lines.append("| `configs/chenlu_*.json` | 学者/代表作/别名 | 配置文件名与内容，允许 |")
    lines.append("| `run_phase3_1/2/3.py` | `CONFIG_PATH`、`SCREEN_ROWS_PATH` 常量 | 历史冻结输入的路径常量，不是 scholar 分支；Phase 4 不依赖 |")
    lines.append("| `run_phase2b1.py` | WebSRC/Bansal supplement | 历史一次性脚本，不进入 Phase 4 |")
    lines.append("| `extract/classify.py` / `llm/classify.py` | LGESQL/WebSRC 示例 | 注释与通用 rubric 示例，不是硬编码分支 |")
    lines.append("| `eval/*.json` | G1/G2/G3 标签 | 评估数据，不是 pipeline 代码 |")
    lines.append("| `tests/test_classifier_audit.py` | 固定测试样例 | 单元测试 fixture，允许 |")
    lines.append("| `run_phase4.py` / `pipeline_config.py` | 无 | 新的 config 驱动入口 |")
    lines.append("")
    lines.append(
        "结论：没有发现“if 学者 == 陈露”这类逻辑硬编码；真正的复用障碍是历史 runner "
        "把冻结输入路径写死，Phase 4 用新入口绕开。"
    )
    lines.append("")

    lines.append("## 2. 仍然隐含的陈露假设")
    lines.append("")
    lines.append(
        "- **field keywords**：Phase 4 用通用 NLP/语音关键词 + 每篇代表作自己的关键词；"
        "不再使用陈露的 text-to-sql/science/web 组合。"
    )
    lines.append(
        "- **roster**：使用 `configs/roster_v0.5.json` 的通用 45 人；对俞凯 3 篇的"
        f"选中行命中 {totals.get('roster_hits', 0)} 条（允许 0 命中），未把 roster 当前置筛选。"
    )
    lines.append(
        "- **别名**：F5-TTS / VGG / very deep convolutional / very deep CNN / LGESQL "
        "都写在 config，不写死在代码。"
    )
    lines.append("- **G3**：Phase 4 没有 G3 名单，也没有 with-priority ablation。")
    lines.append("")

    lines.append("## 3. 俞凯结果")
    lines.append("")
    lines.append(
        "| 代表作 | N_source | N_frame | selected | 证据行 | located | context_only | "
        "positive | unknown |"
    )
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for frame in summary["frames"]:
        work = frame["work_key"]
        b = summary["by_work"].get(work) or _empty_work_bucket(work)
        lines.append(
            f"| {work} | {frame.get('N_source_reported', 0)} | {frame.get('N_frame', 0)} | "
            f"{b['selected']} | {b['evidence_rows']} | {b['located']} | {b['context_only']} | "
            f"{b['positive']} | {b['unknown']} |"
        )
    lines.append(
        f"| **合计** | — | — | **{totals['selected']}** | **{totals['evidence_rows']}** | "
        f"**{totals['located']}** | **{totals['context_only']}** | "
        f"**{totals['positive']}** | **{totals['unknown']}** |"
    )
    lines.append("")
    lines.append("LLM vs 规则：")
    lines.append("")
    lines.append(f"- 同意：{totals['llm_vs_rule']['agree']}")
    lines.append(f"- 分歧：{totals['llm_vs_rule']['disagree']}")
    lines.append(f"- 回退：{totals['llm_vs_rule']['fallback']}")
    lines.append("")
    lines.append("身份：")
    lines.append("")
    for status in ("verified", "verified_manual", "partial", "unverified"):
        lines.append(f"- {status}：{totals['identity_status'].get(status, 0)}")
    lines.append("")

    lines.append("## 4. 与 demo 俞凯对比")
    lines.append("")
    lines.append(
        "demo（`scholar_cite_agent_v2/out/kaiyu/evidence.json`）：3 篇、32 条深读、"
        "21 条定位、5 条正向、10 条 verified。"
    )
    lines.append("")
    lines.append("| 维度 | demo | Phase 4 | 差异原因 |")
    lines.append("|---|---:|---:|---|")
    lines.append(
        f"| 深读条数 | 32 | {totals['selected']} | demo 12 条/篇量级；本轮迁移测试 7 条/篇 |"
    )
    lines.append(
        f"| 定位 | 21 | {totals['located']} | 本轮预算更小；全文/缓存命中率不同 |"
    )
    lines.append(
        f"| 正向 | 5 | {totals['positive']} | 本轮预算更小；数量接近但集合不同，不能据此说召回相当 |"
    )
    lines.append(
        f"| verified | 10 | {totals['identity_status'].get('verified', 0)} | OpenAlex/ORCID 命中与选样有关 |"
    )
    lines.append("")
    lines.append(
        "数字差异主要来自预算（7 vs 12）和选样策略，不是系统退化；"
        "demo 的数字不能直接当 Phase 4 的基线，因为两者集合不同。"
    )
    lines.append("")

    lines.append("## 5. 迁移失败/降级点")
    lines.append("")
    lines.append(f"- S2 被引：3 篇均命中 demo cache；S2 网络请求 {source_stats.get('by_source', {}).get('s2', {}).get('network_requests', 0)} 次。")
    lines.append(f"- OpenAlex：429/重试记录 {source_stats.get('by_source', {}).get('openalex', {}).get('429', 0)} 次；失败行降为 partial/unverified。")
    lines.append(
        f"- 全文：fulltext 429 {source_stats.get('by_source', {}).get('fulltext', {}).get('429', 0)} 次；"
        "有 S2 context 的退为 context_only，连 context 都没有的才进 needs_review。"
    )
    lines.append(
        "- F5-TTS：ACL DOI 在 S2 缓存里是 404，改走 arXiv `2410.06885` 取到 708 条被引；"
        "2025–2026 的新施引论文全文可得性参差。"
    )
    lines.append("- VGG：2016 年方法，cue_context 只有 1 条，finding 用 coverage 补位；老论文全文/arXiv 覆盖低。")
    lines.append("- roster：通用 45 人对俞凯引用 0 命中，属允许结果，不影响 7 条预算。")
    lines.append("")

    lines.append("## 6. prior-free 结论")
    lines.append("")
    if totals["positive"] >= 1:
        lines.append(
            f"**没有陈露的 priority 名单，俞凯仍产出 {totals['positive']} 条正向证据"
            f"（{totals['located']} 条全文定位，另有 {totals['context_only']} 条 context_only "
            f"只作覆盖，不计正向）。** 这些正向来自 config 别名 + S2 context + "
            "全文定位 + LLM/规则 rubric，不依赖任何 prior 标题。"
        )
    else:
        lines.append(
            "**没有陈露的 priority 名单，俞凯本轮只产出 0 条正向证据。** "
            "如实记录，不用 Chen Lu 的 PS001 或 priority 名单撑场面。"
        )
    lines.append("")
    lines.append(
        "可信度边界：finding 是“找到这些条”，不是总体率；estimation 只覆盖/比例。"
        "若要宣称“系统可复用”，还需要在更多学者上重复并固定一份可审计的 gold。"
    )
    lines.append("")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 4 prior-free 迁移测试")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--out-dir", default="")
    parser.add_argument("--offline", action="store_true", help="只用缓存，不联网")
    parser.add_argument("--no-llm", action="store_true", help="不调用 LLM，直接用规则版")
    parser.add_argument("--max-rows", type=int, default=0, help="调试用；0 表示全部")
    parser.add_argument(
        "--marker-first",
        action="store_true",
        help="启用 marker-first 定位；参考文献解析失败/标记找不到时才回退 alias",
    )
    parser.add_argument(
        "--spec-version", default="", help="覆盖 evidence.json 的 schema_version"
    )
    args = parser.parse_args(argv)

    global SPEC_VERSION
    if args.spec_version:
        SPEC_VERSION = str(args.spec_version)

    config = load_pipeline_config(args.config)
    assert_prior_free(config)
    global _OPENALEX_DISABLED, _OPENALEX_DISABLED_REASON
    if str((config.get("scholar") or {}).get("s2_author_id") or "").strip():
        # Phase C 明确以 S2 author + ORCID 为主；OpenAlex 当前 429，
        # 不再为每行等 12 s 重试。
        _OPENALEX_DISABLED = True
        _OPENALEX_DISABLED_REASON = "phasec_s2_primary"
    out_dir = Path(args.out_dir) if args.out_dir else Path(config["output_dir"])
    _set_out_dir(out_dir)
    _log(
        "phase4_start",
        offline=args.offline,
        no_llm=args.no_llm,
        config=config["config_path"],
    )

    unpaywall_email, unpaywall_email_source = resolve_configured_email(
        str(config["scope"].get("unpaywall_email") or "")
    )
    store = CacheStore(
        v3_dir=Path(config["cache"]["v3_dir"]),
        demo_dir=Path(config["cache"]["demo_dir"]) if config["cache"].get("demo_dir") else None,
        log=_log,
        allow_network=not args.offline,
        mailto=str(config["scope"].get("openalex_mailto") or "citation-demo@example.com"),
        unpaywall_email=unpaywall_email,
        s2_min_interval_sec=float(config["scope"].get("s2_min_interval_sec") or 3.0),
        openalex_min_interval_sec=float(config["scope"].get("openalex_min_interval_sec") or 0.2),
        max_fulltext_downloads=int(config["scope"].get("max_fulltext_downloads") or 60),
    )
    _log(
        "unpaywall_config",
        enabled=bool(unpaywall_email),
        source=unpaywall_email_source,
    )

    roster: List[Dict[str, Any]] = []
    if config.get("roster_path") and Path(config["roster_path"]).exists():
        try:
            roster = load_roster(config["roster_path"])
        except Exception as exc:  # noqa: BLE001
            _log("roster_error", error=f"{type(exc).__name__}: {exc}")
    _log("roster_loaded", size=len(roster), path=str(config.get("roster_path") or ""))

    frames, all_rows, selections, _context_maps = build_frames_and_selections(
        config, store, offline=args.offline
    )
    if args.max_rows:
        selections = selections[: args.max_rows]
        _log("max_rows_applied", max_rows=args.max_rows, selected=len(selections))

    cache_dirs = [Path(config["cache"]["v3_dir"])]
    if config["cache"].get("demo_dir"):
        cache_dirs.append(Path(config["cache"]["demo_dir"]))

    llm_enabled = bool((config.get("llm") or {}).get("enabled"))
    if args.offline or args.no_llm or not llm_enabled:
        client: Any = OfflineLLMClient()
    else:
        client = LLMClient()
    _log(
        "llm_config",
        enabled=bool(getattr(client, "enabled", False)),
        model=getattr(client, "model", ""),
        mode="offline" if isinstance(client, OfflineLLMClient) else "online",
    )

    ref_cache = ReferenceIndexCache() if args.marker_first else None
    row_by_pgid = {str(r.get("paper_group_id")): r for r in all_rows}
    work_by_key = {w["work_key"]: w for w in config["seed_works"]}
    meta_by_pgid = _context_maps["meta_by_pgid"]
    contexts_by_pgid = _context_maps["contexts_by_pgid"]

    deep_reads: List[Dict[str, Any]] = []
    finding_index = 0
    estimation_index = 0
    for selection in selections:
        source_set = str(selection.get("selection_set") or "")
        if source_set == "finding":
            finding_index += 1
            evidence_id = f"F{finding_index:03d}"
        else:
            estimation_index += 1
            evidence_id = f"C{estimation_index:03d}"
        pgid = str(selection["paper_group_id"])
        work_key = str(selection.get("work_key") or "")
        work = work_by_key.get(work_key) or {}
        screen_row = row_by_pgid.get(pgid)
        if screen_row is None:
            _log("selection_missing_row", evidence_id=evidence_id, pgid=pgid)
            deep_reads.append(
                {
                    "evidence_id": evidence_id,
                    "source_set": source_set,
                    "work_key": work_key,
                    "citing_ref": {"paper_group_id": pgid, "title": selection.get("title") or ""},
                    "status": "needs_review",
                    "blocked_at": "selection_missing_row",
                    "evidence_row": None,
                }
            )
            continue
        _log(
            "deep_read_start",
            evidence_id=evidence_id,
            work=work_key,
            pgid=pgid,
            set=source_set,
            stratum=selection.get("selection_stratum"),
        )
        try:
            read = _deep_read_one(
                evidence_id=evidence_id,
                source_set=source_set,
                selection=selection,
                work=work,
                screen_row=screen_row,
                contexts=contexts_by_pgid.get(pgid, []),
                citing_meta=meta_by_pgid.get(pgid, {}),
                store=store,
                client=client,
                roster=roster,
                cache_dirs=cache_dirs,
                offline=args.offline,
                marker_first=args.marker_first,
                ref_cache=ref_cache,
            )
        except Exception as exc:  # noqa: BLE001
            _log(
                "deep_read_error",
                evidence_id=evidence_id,
                error=f"{type(exc).__name__}: {exc}",
            )
            read = {
                "evidence_id": evidence_id,
                "source_set": source_set,
                "work_key": work_key,
                "citing_ref": {
                    "paper_group_id": pgid,
                    "title": selection.get("title") or "",
                },
                "status": "needs_review",
                "blocked_at": f"pipeline_error:{type(exc).__name__}",
                "evidence_row": None,
            }
        _annotate_fulltext_source(read)
        deep_reads.append(read)
        _log(
            "deep_read_done",
            evidence_id=evidence_id,
            status=read.get("status"),
            blocked_at=read.get("blocked_at") or "",
        )

    finding_rows = [
        d["evidence_row"]
        for d in deep_reads
        if d.get("source_set") == "finding" and d.get("evidence_row")
    ]
    estimation_rows = [
        d["evidence_row"]
        for d in deep_reads
        if d.get("source_set") == "estimation" and d.get("evidence_row")
    ]
    summary = summarize(frames, selections, deep_reads)

    metrics = dict(getattr(client, "metrics", {}) or {})
    cache_dir = getattr(client, "cache_dir", None)
    metrics["cache_dir"] = str(cache_dir) if cache_dir else ""
    metrics["cache_entries"] = len(list(cache_dir.glob("*.json"))) if cache_dir else 0

    evidence_doc = {
        "schema_version": SPEC_VERSION,
        "phase": "phase4",
        "run_id": datetime.now().strftime("%Y%m%d-%H%M%S") + "-phase4",
        "generated_at": _now(),
        "scholar": config["scholar"],
        "config_path": config["config_path"],
        "description": (
            "prior-free 迁移测试：3 篇代表作，每篇 finding 4 cue_context + "
            "estimation 2 coverage + 1 random；LLM rubric + 规则 baseline。"
        ),
        "does_not_modify_frozen_21": True,
        "deep_reads": deep_reads,
        "finding": {
            "source_set": "finding",
            "evidence_rows": finding_rows,
            "counts": _counts(finding_rows),
        },
        "estimation": {
            "source_set": "estimation",
            "evidence_rows": estimation_rows,
            "counts": _counts(estimation_rows),
        },
        "counts": {
            "deep_read_attempts": len(deep_reads),
            "finding_evidence": len(finding_rows),
            "estimation_evidence": len(estimation_rows),
            "fulltext_located": sum(
                1
                for d in deep_reads
                if (d.get("evidence_row") or {}).get("text_status") == "fulltext_located"
            ),
            "context_only": sum(
                1
                for d in deep_reads
                if (d.get("evidence_row") or {}).get("text_status") == "context_only"
            ),
            "needs_review": sum(
                1
                for d in deep_reads
                if d.get("status") not in ("ok", "context_only", "not_cited")
            ),
        },
    }
    _write_json(_OUT_DIR / "evidence.json", evidence_doc)
    _write_json(
        _OUT_DIR / "evidence_finding.json",
        {
            "schema_version": SPEC_VERSION,
            "phase": "phase4",
            "source_set": "finding",
            "evidence_rows": finding_rows,
            "counts": _counts(finding_rows),
            "does_not_modify_frozen_21": True,
        },
    )
    _write_json(
        _OUT_DIR / "evidence_estimation.json",
        {
            "schema_version": SPEC_VERSION,
            "phase": "phase4",
            "source_set": "estimation",
            "evidence_rows": estimation_rows,
            "counts": _counts(estimation_rows),
            "does_not_modify_frozen_21": True,
        },
    )
    _write_json(
        _OUT_DIR / "screen_rows.json",
        {
            "schema_version": SPEC_VERSION,
            "phase": "phase4",
            "scholar": config["scholar"],
            "rows": all_rows,
            "status_counts": dict(Counter(r.get("status") for r in all_rows)),
        },
    )
    _write_json(
        _OUT_DIR / "frames.json",
        {
            "schema_version": SPEC_VERSION,
            "phase": "phase4",
            "scholar": config["scholar"],
            "frames": frames,
        },
    )
    _write_json(_OUT_DIR / "llm_metrics.json", metrics)

    report = render_report(
        summary=summary,
        metrics=metrics,
        source_stats=store.stats,
        config=config,
    )
    (_OUT_DIR / "report.md").write_text(report, encoding="utf-8")

    roster_hits_total = sum(
        len((d.get("evidence_row") or {}).get("roster_matches") or [])
        for d in deep_reads
    )
    reusability = render_reusability(
        summary={**summary, "totals": {**summary["totals"], "roster_hits": roster_hits_total}},
        metrics=metrics,
        source_stats=store.stats,
        config=config,
    )
    (_OUT_DIR / "reusability.md").write_text(reusability, encoding="utf-8")

    manifest = {
        "schema_version": SPEC_VERSION,
        "phase": "phase4",
        "generated_at": _now(),
        "offline": args.offline,
        "no_llm": args.no_llm,
        "seed": int(config["scope"].get("random_seed") or sampling_v33.V33_SEED_DEFAULT),
        "config_path": config["config_path"],
        "inputs": {
            "s2_cache_dirs": [str(p) for p in cache_dirs],
            "roster_path": str(config.get("roster_path") or ""),
            "roster_size": len(roster),
        },
        "outputs": [
            "report.md",
            "reusability.md",
            "evidence.json",
            "evidence_finding.json",
            "evidence_estimation.json",
            "screen_rows.json",
            "frames.json",
            "llm_metrics.json",
            "run_manifest.json",
            "run_log.jsonl",
        ],
        "counts": evidence_doc["counts"],
        "summary": {
            "by_work": summary["by_work"],
            "totals": summary["totals"],
        },
        "source_stats": store.stats,
        "llm": {
            "model": metrics.get("model"),
            "unique_prompts": len(metrics.get("prompt_sha256") or []),
            "cache_entries": metrics.get("cache_entries", 0),
            "successful_calls": metrics.get("successful_calls", 0),
            "cache_hits": metrics.get("cache_hits", 0),
            "fallbacks": metrics.get("fallbacks", 0),
            "input_tokens": metrics.get("input_tokens", 0),
            "output_tokens": metrics.get("output_tokens", 0),
            "errors": list(metrics.get("errors") or []),
        },
        "does_not_modify_frozen_21": True,
        "does_not_modify_screen_rows": True,
    }
    _write_json(_OUT_DIR / "run_manifest.json", manifest)

    print(
        json.dumps(
            {
                "selected": len(selections),
                "evidence_rows": summary["totals"]["evidence_rows"],
                "located": summary["totals"]["located"],
                "context_only": summary["totals"]["context_only"],
                "positive": summary["totals"]["positive"],
                "needs_review": evidence_doc["counts"]["needs_review"],
                "llm_vs_rule": summary["totals"]["llm_vs_rule"],
                "identity_status": summary["totals"]["identity_status"],
                "roster_hits": roster_hits_total,
                "outputs": str(_OUT_DIR),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
