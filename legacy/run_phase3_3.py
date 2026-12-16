"""Phase 3.3：context 级 table_like + 12 条/篇预算 + LLM rubric。

流程：
1. 从 530 ScreenRow 派生 v3.3 分层（table_like 只在命中 cue 的 context
   是表格时降权；compare 仍按 v3.2 计入动词表）；
2. finding = cue_context top9 + 全部 prestige；estimation = coverage2 + random1；
3. 逐条 cache-first 抓全文、v3 locate、LLM rubric + 规则 baseline、身份核验；
4. 分开发布 finding / estimation 两个集合，报告不混指标。

运行：
    PYTHONUTF8=1 python run_phase3_3.py
    PYTHONUTF8=1 python run_phase3_3.py --offline   # 只用缓存，不联网

不修改 out/phase2b1/evidence.json、prestige_supplement.json 和
out/phase2a1/screen_rows.json；不把 key/token 写进任何文件或日志。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sampling_v33  # noqa: E402
from core.ids import sha256_file  # noqa: E402
from extract.locate import extract_quotes  # noqa: E402
from extract.marker_integration import (  # noqa: E402
    ReferenceIndexCache,
    apply_weak_context_guard,
    evidence_fields,
    locate_evidence_marker_first,
)
from identity import resolve_identity  # noqa: E402
from llm.classify import classify_quote  # noqa: E402
from llm.client import LLMClient  # noqa: E402
from sources import openalex as oa_mod  # noqa: E402
from sources.cache import CacheStore, now_iso  # noqa: E402
from sources.fulltext import fetch_fulltext, parse_html_blocks, parse_pdf_blocks  # noqa: E402
from run_phase3_1 import (  # noqa: E402
    _build_context_map,
    _find_fulltext_by_arxiv,
    _load_json,
    _write_json,
)

CONFIG_PATH = ROOT / "configs" / "chenlu_phase2a1.json"
SCREEN_ROWS_PATH = ROOT / "out" / "phase2a1" / "screen_rows.json"
EVIDENCE_PATH = ROOT / "out" / "phase2b1" / "evidence.json"
SUPPLEMENT_PATH = ROOT / "out" / "phase2b1" / "prestige_supplement.json"
G3_PATH = ROOT / "eval" / "g3_known_high_value.json"
DEMO_CACHE = ROOT.parent / "scholar_cite_agent_v2" / "cache"
OUT_DIR = ROOT / "out" / "phase3.3"
LOG_PATH = OUT_DIR / "run_log.jsonl"
PRIOR32_EVIDENCE_PATH = ROOT / "out" / "phase3.2" / "evidence_finding.json"

SPEC_VERSION = "0.6.1"
FULLTEXT_STATUSES = {"fulltext_exact", "fulltext_fuzzy"}


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _log(event: str, **fields: Any) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    record = {"ts": _now(), "event": event}
    record.update(fields)
    with open(LOG_PATH, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _pick_context(contexts: List[str], aliases: List[str], quote: str) -> str:
    """选与 quote 词重叠最多、且含别名的 S2 context；截到别名 ±900 字符。"""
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
    return parse_html_blocks(raw) if path.suffix.lower() == ".html" else parse_pdf_blocks(raw)


def _openalex_and_citing(
    store: CacheStore,
    *,
    screen_row: Dict[str, Any],
    citing_meta: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], List[str]]:
    external = dict(citing_meta.get("external_ids") or {})
    doi = str(screen_row.get("doi") or external.get("DOI") or "")
    arxiv = str(screen_row.get("arxiv") or external.get("ArXiv") or "")
    oa_work, oa_meta, refs = oa_mod.work_for_citing(
        store,
        doi=doi,
        title=str(screen_row.get("title") or ""),
        year=int(screen_row.get("year") or 0) or None,
    )
    citing = {
        "citingPaper": {
            "paperId": str(citing_meta.get("s2_paper_id") or ""),
            "externalIds": {"DOI": doi, "ArXiv": arxiv},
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
    return oa_work, citing, refs


def _fulltext(
    *,
    store: CacheStore,
    screen_row: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
) -> Tuple[Optional[Path], List[Dict[str, Any]], Dict[str, Any]]:
    """cache-first：先查本地 meta/全文，再走 CacheStore（必要时网络）。"""
    external = dict((citing.get("citingPaper") or {}).get("externalIds") or {})
    arxiv = str(screen_row.get("arxiv") or external.get("ArXiv") or "")
    if arxiv:
        path, meta = _find_fulltext_by_arxiv(arxiv)
        if path is not None:
            blocks = _build_blocks_from_path(path)
            if blocks:
                _log("fulltext_cache_hit", arxiv=arxiv, path=str(path), blocks=len(blocks))
                return path, blocks, dict(meta or {})
    result = fetch_fulltext(store, {}, oa_work, citing, log=_log)
    if result.ok:
        _log("fulltext_ok", url=result.url, format=result.format, blocks=len(result.blocks))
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


def _quote_dict(quote, quote_id: str) -> Dict[str, Any]:
    value = quote.to_dict()
    value["quote_id"] = quote_id
    return value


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
    marker_result: Dict[str, Any],
    path: Optional[Path],
    ft_meta: Dict[str, Any],
    offline: bool,
) -> Dict[str, Any]:
    """参考文献已解析且目标条目不存在：判 not_cited，不回退 alias。"""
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
                "sha1": str(ft_meta.get("sha1") or ""),
                "status": int(ft_meta.get("status") or 200),
                "source": "cache" if path else "cache_or_network",
            }
        ],
        "nature_judgments": [],
        "llm_judgment": None,
        "rule_judgment": None,
        "llm_mode": "none",
        "llm_vs_rule": "fallback",
        "primary_impact_type": "unclear",
        "polarity": "unclear",
        "resource_kind": "na",
        "text_status": "not_cited",
        **evidence_fields(marker_result),
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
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
    work_id: str,
    screen_row: Dict[str, Any],
    contexts: List[str],
    citing_meta: Dict[str, Any],
    store: CacheStore,
    client: LLMClient,
    offline: bool,
    marker_first: bool = False,
    ref_cache: Optional[ReferenceIndexCache] = None,
) -> Dict[str, Any]:
    frame_id = str(screen_row.get("frame_id") or "")
    aliases = list(work.get("aliases") or [])
    base: Dict[str, Any] = {
        "evidence_id": evidence_id,
        "source_set": source_set,
        "work_id": work_id,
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
            "frame_id": frame_id,
            "selection_set": source_set,
            "selection_stratum": selection.get("selection_stratum"),
            "selection_note": selection.get("selection_note") or "",
            "stratum_v31": selection.get("stratum_v31"),
            "stratum_v32": selection.get("stratum_v32"),
            "cue_rank_score": selection.get("cue_rank_score"),
            "cue_rank_reasons": list(selection.get("cue_rank_reasons") or []),
            "table_like": bool(selection.get("table_like")),
        },
        "record_kind": "evidence",
        "does_not_modify_frozen_21": True,
    }

    # 身份核验先做：OpenAlex work 也可能是全文 PDF 的来源。
    oa_work, citing, _refs = _openalex_and_citing(
        store, screen_row=screen_row, citing_meta=citing_meta
    )
    identity_dict, identity_confidence, identity_note = _identity(
        store, oa_work=oa_work, citing=citing
    )

    path, blocks, ft_meta = _fulltext(
        store=store, screen_row=screen_row, oa_work=oa_work, citing=citing
    )
    if not blocks:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": "fulltext_not_found",
                "identity_note": identity_note,
                "primary_identity": identity_dict,
                "identity_confidence": identity_confidence,
                "evidence_row": None,
            }
        )
        return base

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
                marker_result=marker_result,
                path=path,
                ft_meta=ft_meta,
                offline=offline,
            )
        quote_dicts = list((marker_result or {}).get("quotes") or [])
    else:
        quotes = extract_quotes(
            blocks,
            contexts,
            aliases,
            quote_id_prefix=evidence_id,
            max_quotes=3,
        )
        kept = [
            q
            for q in quotes
            if _enum_value(q.location_status) in FULLTEXT_STATUSES
            and any(a.lower() in (q.text or "").lower() for a in aliases if a)
        ]
        # 优先正文 quote；没有正文再用 abstract/table/caption。
        kept.sort(
            key=lambda q: (
                0 if str(_enum_value(q.location_type)) == "body" else 1,
                0 if str(_enum_value(q.location_status)) == "fulltext_exact" else 1,
            )
        )
        for index, quote in enumerate(kept, start=1):
            qd = _quote_dict(quote, f"{evidence_id}-Q{index}")
            qd["is_primary"] = index == 1
            quote_dicts.append(qd)

    if not quote_dicts:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": (
                    "marker_search_failed_or_no_alias"
                    if marker_first
                    else "quote_not_located_or_no_alias"
                ),
                "identity_note": identity_note,
                "primary_identity": identity_dict,
                "identity_confidence": identity_confidence,
                "evidence_row": None,
                "location": evidence_fields(marker_result),
            }
        )
        return base

    quote_id = f"{evidence_id}-Q1"
    primary_text = str(quote_dicts[0].get("text") or "")
    context = _pick_context(contexts, aliases, primary_text)

    combined = classify_quote(
        primary_text,
        context,
        quote_id=quote_id,
        work_aliases=aliases,
        work_kind=str(work.get("kind") or ""),
        client=client,
        citing_authors=list(citing_meta.get("authors") or []),
        citing_title=str(screen_row.get("title") or ""),
        citing_venue=str(citing_meta.get("venue") or ""),
        field_keywords=list(work.get("field_keywords") or []),
    )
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
    )

    judgment = {
        "impact_type": primary_judgment.get("impact_type"),
        "polarity": primary_judgment.get("polarity"),
        "resource_kind": primary_judgment.get("resource_kind") or "na",
        "quote_id": quote_id,
        "span": list(quote_dicts[0].get("span") or (0, 0)),
        "text_span": primary_judgment.get("span") or "",
        "signal_refs": list(rule_judgment.get("signal_refs") or []),
        "rule_id": "phase3.3.llm_rubric" if combined["llm_mode"] == "llm" else "phase3.3.rule_fallback",
        "model_version": combined.get("model") or "",
        "judged_by": "llm" if combined["llm_mode"] == "llm" else "rule",
        "evidence_confidence": primary_judgment.get("confidence") or "low",
        "status": "accepted",
        "rationale": primary_judgment.get("rationale") or "",
        "subject": "",
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "llm_prompt_sha256": combined.get("prompt_sha256") or "",
    }
    if marker_first and bool((marker_result or {}).get("weak_context")):
        apply_weak_context_guard(judgment, True)
        base["status"] = "needs_review"
        base["blocked_at"] = "weak_context"
    evidence_row = {
        **{k: base[k] for k in ("evidence_id", "source_set", "work_id", "work_key", "citing_ref", "record_kind", "selection_context", "does_not_modify_frozen_21")},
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
                "format": str(ft_meta.get("kind") or (path.suffix.lstrip(".") if path else "")),
                "fetched_at": str(ft_meta.get("fetched_at") or ""),
                "content_sha256": sha256_file(path) if path else str(ft_meta.get("sha256") or ""),
                "sha1": str(ft_meta.get("sha1") or ""),
                "status": int(ft_meta.get("status") or 200),
                "source": "cache" if path else "cache_or_network",
            }
        ],
        "nature_judgments": [judgment],
        "llm_judgment": llm_judgment,
        "rule_judgment": rule_judgment,
        "llm_mode": combined["llm_mode"],
        "llm_vs_rule": combined["llm_vs_rule"],
        "primary_impact_type": judgment["impact_type"],
        "polarity": judgment["polarity"],
        "resource_kind": judgment.get("resource_kind") or "na",
        "text_status": "fulltext_located",
        **evidence_fields(marker_result if marker_first else None),
        "primary_identity": identity_dict,
        "identity_confidence": identity_confidence,
        "evidence_confidence": judgment["evidence_confidence"],
        "sources": [
            str(ft_meta.get("url") or ""),
            str((oa_work or {}).get("id") or ""),
            "https://www.semanticscholar.org/paper/"
            + str(citing_meta.get("s2_paper_id") or screen_row.get("paper_group_id") or ""),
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
            "12 条/篇预算选中的施引者；marker-first 先解析参考文献并定位目标标记，"
            "只在解析失败/标记找不到时回退 alias；再由 LLM rubric 判定引用性质。"
            if marker_first
            else "12 条/篇预算选中的施引者；用 v3 locate 定位到含目标别名的 "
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
            "evidence_row": evidence_row,
        }
    )
    return base


def summarize_finding(deep_reads: List[Dict[str, Any]], selections: List[Dict[str, Any]]) -> Dict[str, Any]:
    rows = [d for d in selections if d.get("selection_set") == "finding"]
    located = [d for d in deep_reads if d.get("source_set") == "finding" and d.get("evidence_row")]
    by_work: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        work = str(row.get("work_key") or "")
        bucket = by_work.setdefault(
            work,
            {
                "work_key": work,
                "selected": 0,
                "cue_context": 0,
                "prestige": 0,
                "coverage_fill": 0,
                "random_fill": 0,
                "positive": 0,
                "evidence_ids": [],
                "llm_vs_rule": {"agree": 0, "disagree": 0, "fallback": 0},
            },
        )
        bucket["selected"] += 1
        stratum = str(row.get("selection_stratum") or "")
        if stratum in bucket:
            bucket[stratum] += 1
    for read in located:
        work = str((read.get("evidence_row") or {}).get("work_key") or "")
        bucket = by_work.setdefault(
            work,
            {
                "work_key": work,
                "selected": 0,
                "cue_context": 0,
                "prestige": 0,
                "coverage_fill": 0,
                "random_fill": 0,
                "positive": 0,
                "evidence_ids": [],
                "llm_vs_rule": {"agree": 0, "disagree": 0, "fallback": 0},
            },
        )
        er = read["evidence_row"]
        bucket["evidence_ids"].append(er["evidence_id"])
        if er.get("polarity") == "positive":
            bucket["positive"] += 1
        bucket["llm_vs_rule"][er.get("llm_vs_rule") or "fallback"] += 1
    totals = {
        "selected": len(rows),
        "located": len(located),
        "positive": sum(1 for d in located if d["evidence_row"].get("polarity") == "positive"),
        "llm_vs_rule": {"agree": 0, "disagree": 0, "fallback": 0},
        "evidence_ids": [d["evidence_row"]["evidence_id"] for d in located],
    }
    for read in located:
        totals["llm_vs_rule"][read["evidence_row"].get("llm_vs_rule") or "fallback"] += 1
    return {"by_work": by_work, "totals": totals}


def summarize_estimation(
    deep_reads: List[Dict[str, Any]],
    selections: List[Dict[str, Any]],
    info_by_work: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    rows = [d for d in selections if d.get("selection_set") == "estimation"]
    by_layer: Dict[str, Dict[str, Any]] = {
        layer: {
            "layer": layer,
            "N_h": 0,
            "n_h": 0,
            "located": 0,
            "body_located": 0,
            "unknown": 0,
            "positive": 0,
            "unclear": 0,
            "evidence_ids": [],
        }
        for layer in ("coverage", "random")
    }
    for work_key, info in info_by_work.items():
        for layer in ("coverage", "random"):
            by_layer[layer]["N_h"] += int((info.get("N_h") or {}).get(layer) or 0)
            by_layer[layer]["n_h"] += int((info.get("n_h") or {}).get(layer) or 0)
    read_by_pgid = {
        str((d.get("citing_ref") or {}).get("paper_group_id")): d
        for d in deep_reads
        if d.get("source_set") == "estimation"
    }
    for row in rows:
        layer = str(row.get("selection_stratum") or "")
        if layer not in by_layer:
            continue
        read = read_by_pgid.get(str(row.get("paper_group_id"))) or {}
        er = read.get("evidence_row")
        bucket = by_layer[layer]
        if not er:
            bucket["unknown"] += 1
            continue
        bucket["located"] += 1
        bucket["evidence_ids"].append(er["evidence_id"])
        quote = next((q for q in er.get("quotes") or [] if q.get("is_primary")), None)
        if quote and str(quote.get("location_type")) == "body":
            bucket["body_located"] += 1
        impact = str(er.get("primary_impact_type") or "")
        if impact in ("unclear", "off_topic"):
            bucket["unknown"] += 1
        if impact == "unclear":
            bucket["unclear"] += 1
        if er.get("polarity") == "positive":
            bucket["positive"] += 1
    for layer, bucket in by_layer.items():
        n = bucket["n_h"] or 0
        bucket["located_rate"] = round(bucket["located"] / n, 4) if n else 0.0
        bucket["body_located_rate"] = round(bucket["body_located"] / n, 4) if n else 0.0
        bucket["unknown_rate"] = round(bucket["unknown"] / n, 4) if n else 0.0
        bucket["positive_rate"] = round(bucket["positive"] / n, 4) if n else 0.0
        bucket["unclear_rate"] = round(bucket["unclear"] / n, 4) if n else 0.0
    return {"by_layer": by_layer, "total_selected": len(rows)}


def _g3_section(
    *,
    g3: Dict[str, Any],
    selected_pgids: Iterable[str],
    frozen_pgids: Iterable[str],
    ps_pgids: Iterable[str],
    with_priority_pgids: Iterable[str],
    frame_pgids: Iterable[str],
    row_by_pgid: Dict[str, Dict[str, Any]],
    cue_rank_by_pgid: Dict[str, int],
    ablation: Dict[str, Any],
) -> Dict[str, Any]:
    selected = set(selected_pgids)
    frozen = set(frozen_pgids)
    ps = set(ps_pgids)
    with_priority = set(with_priority_pgids)
    frame = set(frame_pgids)

    def hits(which: set) -> List[str]:
        return [row["paper_group_id"] for row in g3["rows"] if row["paper_group_id"] in which]

    rows = []
    for g3_row in g3["rows"]:
        pgid = g3_row["paper_group_id"]
        screen = row_by_pgid.get(pgid) or {}
        rows.append(
            {
                "work": g3_row["work"],
                "title": g3_row["title"],
                "paper_group_id": pgid,
                "frame_id": g3_row["frame_id"],
                "stratum_v31": screen.get("stratum"),
                "stratum_v32": screen.get("stratum_v32"),
                "stratum_reason_v32": screen.get("stratum_reason_v32"),
                "cue_rank_position": cue_rank_by_pgid.get(pgid),
                "in_prior_free_v33": pgid in selected,
                "in_with_priority_ablation": pgid in with_priority,
                "in_frozen_21": pgid in frozen,
                "in_ps001_supplement": pgid in ps,
                "in_530_frame": pgid in frame,
            }
        )
    return {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "denominator": 10,
        "frozen_21": "1/10",
        "frozen_21_strict": f"{len(hits(frozen))}/10",
        "frozen_21_incl_ps001": f"{len(hits(frozen | ps))}/10",
        "prior_free_v33": f"{len(hits(selected))}/10",
        "with_priority": f"{len(hits(with_priority))}/10",
        "frame": f"{len(hits(frame))}/10",
        "main_metric": "prior_free_v33",
        "ablation": {
            "name": "with_priority",
            "rule": "每篇最多强制 2 条已知高价值标题，按 v3.3 cue_rank_score 取；只作 ablation。",
            "cap_per_frame": ablation.get("cap_per_frame", 2),
            "chosen_by_frame": ablation.get("chosen_by_frame") or {},
            "not_mixed_into_main_metric": True,
        },
        "prior_free_hits": hits(selected),
        "with_priority_hits": hits(with_priority),
        "frozen_hits": hits(frozen),
        "ps001_hits": hits(ps),
        "frame_hits": hits(frame),
        "rows": rows,
        "does_not_modify_frozen_21": True,
    }


def _fmt_pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def audit_prior_positives(
    new_rows: List[Dict[str, Any]],
    prior_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """按 paper_group_id 对齐 v3.2 的 14 条正向，逐条给出 v3.3 状态。

    solid：仍为 positive，LLM 判定、与规则一致、confidence high/medium、
           无 notes、主 quote 来自正文；
    borderline：仍为 positive 但有回退/分歧/低置信/notes，或被有意降级为
           neutral/mixed/baseline（F002/F021 等）；
    needs_review：unclear/off_topic、未定位，或因新版选样掉出 finding。
    """
    by_pgid: Dict[str, Dict[str, Any]] = {}
    for row in new_rows:
        pgid = str((row.get("citing_ref") or {}).get("paper_group_id") or "")
        if pgid:
            by_pgid[pgid] = row
    audits: List[Dict[str, Any]] = []
    for old in prior_rows:
        old_pgid = str((old.get("citing_ref") or {}).get("paper_group_id") or "")
        new = by_pgid.get(old_pgid)
        item = {
            "old_evidence_id": old.get("evidence_id"),
            "paper_group_id": old_pgid,
            "title": (old.get("citing_ref") or {}).get("title") or "",
            "work_key": old.get("work_key") or "",
            "old_impact_type": old.get("primary_impact_type"),
            "old_polarity": old.get("polarity"),
            "new_evidence_id": (new or {}).get("evidence_id"),
            "new_impact_type": (new or {}).get("primary_impact_type"),
            "new_polarity": (new or {}).get("polarity"),
            "resource_kind": (new or {}).get("resource_kind") or "na",
            "llm_mode": (new or {}).get("llm_mode"),
            "llm_vs_rule": (new or {}).get("llm_vs_rule"),
            "evidence_confidence": (new or {}).get("evidence_confidence"),
            "audit_class": "",
            "audit_reason": "",
        }
        if new is None:
            item["audit_class"] = "needs_review"
            item["audit_reason"] = "dropped_from_finding"
        else:
            impact = str(new.get("primary_impact_type") or "")
            polarity = str(new.get("polarity") or "")
            notes = list(((new.get("llm_judgment") or {}).get("notes")) or [])
            primary_quote = next(
                (q for q in new.get("quotes") or [] if q.get("is_primary")), {}
            )
            if impact in ("unclear", "off_topic") or polarity == "unclear":
                item["audit_class"] = "needs_review"
                item["audit_reason"] = "unclear_or_off_topic"
            elif polarity == "positive":
                solid = bool(
                    new.get("llm_mode") == "llm"
                    and new.get("llm_vs_rule") == "agree"
                    and str(new.get("evidence_confidence")) in ("high", "medium")
                    and not notes
                    and str(primary_quote.get("location_type")) == "body"
                )
                item["audit_class"] = "solid" if solid else "borderline"
                item["audit_reason"] = "" if solid else "positive_with_caveat"
            else:
                item["audit_class"] = "borderline"
                item["audit_reason"] = f"downgraded_to_{polarity}"
        audits.append(item)
    counts = {name: 0 for name in ("solid", "borderline", "needs_review")}
    for item in audits:
        counts[item["audit_class"]] += 1
    return {
        "prior_positive_total": len(audits),
        "counts": counts,
        "rows": audits,
        "matching_key": "citing_ref.paper_group_id",
    }


def render_report(
    *,
    finding_summary: Dict[str, Any],
    estimation_summary: Dict[str, Any],
    g3: Dict[str, Any],
    deep_reads: List[Dict[str, Any]],
    metrics: Dict[str, Any],
    selection_finding: Dict[str, Any],
    selection_estimation: Dict[str, Any],
    audit: Optional[Dict[str, Any]] = None,
) -> str:
    lines: List[str] = []
    lines.append("# Phase 3.3 报告：context 级 table_like + LLM rubric 最后一轮优化")
    lines.append("")
    lines.append(
        "> 主指标是 G3 prior-free v3.3；with-priority 只作 ablation。"
        "finding 与 estimation 分开报告，不混指标。"
    )
    lines.append("")

    lines.append("## 1. 发现（finding）")
    lines.append("")
    lines.append("预算：每篇 cue_context top 9 + 全部 prestige；不足按 coverage > random 分数补。")
    lines.append("证据编号：`F` = finding，`C` = estimation。")
    lines.append("")
    lines.append("| 代表作 | 选出 | cue_context | prestige | coverage 补 | random 补 | 定位 | 正向 | 证据编号 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for work_key, bucket in sorted(finding_summary["by_work"].items()):
        lines.append(
            "| {work} | {sel} | {cue} | {prestige} | {cf} | {rf} | {loc} | {pos} | {ids} |".format(
                work=work_key,
                sel=bucket["selected"],
                cue=bucket["cue_context"],
                prestige=bucket["prestige"],
                cf=bucket["coverage_fill"],
                rf=bucket["random_fill"],
                loc=len(bucket["evidence_ids"]),
                pos=bucket["positive"],
                ids=", ".join(bucket["evidence_ids"]) or "—",
            )
        )
    totals = finding_summary["totals"]
    lines.append(
        f"| **合计** | **{totals['selected']}** | — | — | — | — | **{totals['located']}** | "
        f"**{totals['positive']}** | {', '.join(totals['evidence_ids']) or '—'} |"
    )
    lines.append("")
    lines.append(
        f"结论只写“找到 {totals['positive']} 条正向证据（finding 集合，{totals['located']} 条成功定位）”，"
        "不把这 27 条的正向比例当成总体率。"
    )
    needs_review = [
        d
        for d in deep_reads
        if d.get("source_set") == "finding"
        and d.get("status") not in ("ok", "not_cited")
    ]
    if needs_review:
        lines.append("")
        lines.append(
            "未定位（needs_review）："
            + "；".join(
                f"{d['evidence_id']} {d['citing_ref']['title'][:50]}（{d.get('blocked_at')}）"
                for d in needs_review
            )
            + "。这些不计入正向，也不从分母里偷偷删掉。"
        )
    lines.append("")

    vs = totals["llm_vs_rule"]
    lines.append("### LLM vs 规则版")
    lines.append("")
    lines.append(f"- 同意：**{vs['agree']}**")
    lines.append(f"- 分歧：**{vs['disagree']}**")
    lines.append(f"- 回退：**{vs['fallback']}**")
    lines.append("")
    disagreements = []
    for read in deep_reads:
        er = read.get("evidence_row")
        if not er or er.get("source_set") != "finding":
            continue
        if er.get("llm_vs_rule") == "disagree":
            llm = er.get("llm_judgment") or {}
            rule = er.get("rule_judgment") or {}
            disagreements.append(
                {
                    "evidence_id": er["evidence_id"],
                    "title": (er.get("citing_ref") or {}).get("title") or "",
                    "llm": llm.get("impact_type"),
                    "rule": rule.get("impact_type"),
                    "quote": (er.get("quotes") or [{}])[0].get("text", "")[:180],
                }
            )
    if disagreements:
        lines.append("| 证据编号 | 施引论文 | LLM | 规则 | quote（截断） |")
        lines.append("|---|---|---|---|---|")
        for item in disagreements:
            lines.append(
                f"| {item['evidence_id']} | {item['title'][:60]} | {item['llm']} | "
                f"{item['rule']} | {item['quote']} |"
            )
    else:
        lines.append("本轮没有 LLM 与规则版分歧。")
    lines.append("")

    if audit:
        lines.append("### v3.2 的 14 条正向逐条审计")
        lines.append("")
        lines.append(
            "按 `citing_ref.paper_group_id` 对齐 v3.2 finding 的 14 条 positive。"
            "solid = 仍 positive 且 LLM 判定/与规则一致/无 notes/正文 quote；"
            "borderline = 仍 positive 但有回退、分歧、低置信或 notes，"
            "或按新守卫有意降级为 neutral/mixed/baseline；"
            "needs_review = unclear/off_topic、未定位，或掉出 finding。"
        )
        lines.append("")
        counts = audit.get("counts") or {}
        lines.append(
            f"- solid：**{counts.get('solid', 0)}** / borderline：**{counts.get('borderline', 0)}**"
            f" / needs_review：**{counts.get('needs_review', 0)}**"
            f"（共 {audit.get('prior_positive_total', 0)} 条）"
        )
        lines.append("")
        lines.append(
            "| v3.2 | 施引论文 | 旧判定 | v3.3 判定 | resource_kind | 审计 | 说明 |"
        )
        lines.append("|---|---|---|---|---|---|---|")
        for item in audit.get("rows") or []:
            lines.append(
                f"| {item['old_evidence_id']} | {item['title'][:55]} | "
                f"{item['old_impact_type']}/{item['old_polarity']} | "
                f"{item['new_evidence_id'] or '—'} "
                f"{item['new_impact_type'] or '—'}/{item['new_polarity'] or '—'} | "
                f"{item['resource_kind']} | {item['audit_class']} | "
                f"{item['audit_reason'] or '—'} |"
            )
        lines.append("")

    lines.append("## 2. 覆盖（estimation）")
    lines.append("")
    lines.append("预算：每篇 coverage 2 + random 1，固定 seed=20261209，与 finding 不重叠。")
    lines.append("")
    lines.append("| 层 | N_h | n_h | 定位 | 正文定位 | 未知 | 正向 | 定位率 | 正文定位率 | 未知率 | 层内正向率 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for layer in ("coverage", "random"):
        b = estimation_summary["by_layer"][layer]
        lines.append(
            f"| {layer} | {b['N_h']} | {b['n_h']} | {b['located']} | {b['body_located']} | "
            f"{b['unknown']} | {b['positive']} | {_fmt_pct(b['located_rate'])} | "
            f"{_fmt_pct(b['body_located_rate'])} | {_fmt_pct(b['unknown_rate'])} | "
            f"{_fmt_pct(b['positive_rate'])} |"
        )
    lines.append("")
    lines.append(
        "“未知”指未能定位全文，或 LLM 判为 unclear/off_topic；"
        "分母是层内选中的 n_h，不是全库。"
    )
    lines.append("")

    lines.append("## 3. G3 known high-value")
    lines.append("")
    lines.append("| 口径 | 命中 | 说明 |")
    lines.append("|---|---:|---|")
    lines.append(f"| frozen_21_strict | {g3['frozen_21_strict']} | 只数冻结 21 条 evidence_rows |")
    lines.append(f"| frozen_21_incl_ps001 | {g3['frozen_21_incl_ps001']} | 21 条 + PS001 |")
    lines.append(f"| **prior_free_v33（主指标）** | **{g3['prior_free_v33']}** | 12×3 选样 |")
    lines.append(f"| with_priority（ablation） | {g3['with_priority']} | 每篇最多 2 条已知标题 |")
    lines.append(f"| frame | {g3['frame']} | 10 条是否都在 530 框内 |")
    lines.append("")
    lines.append(
        "prior-free 是主指标；with-priority 只说明“如果按标题强塞已知高价值能到多少”，"
        "不替代主指标。"
    )
    prior_hits = int(str(g3.get("prior_free_v33") or "0/10").split("/")[0])
    if prior_hits < 4:
        lines.append("")
        lines.append(
            f"**如实记录：prior-free v3.3 为 {g3['prior_free_v33']}，低于退出目标 4/10。**"
            "没有用 with-priority 冒充主指标；原因见分歧表与 SPEC v0.6.1 的已知偏差。"
        )
    else:
        lines.append("")
        lines.append(
            f"**prior-free v3.3 为 {g3['prior_free_v33']}，达到退出目标 4/10；"
            "with-priority 仍只作 ablation。**"
        )
    lines.append("")

    lines.append("## 4. LLM 成本")
    lines.append("")
    lines.append(f"- 模型：`{metrics.get('model') or '—'}`")
    lines.append(f"- 唯一 prompt / 缓存条目：{len(metrics.get('prompt_sha256') or [])} / {metrics.get('cache_entries', 0)}")
    lines.append(f"- 调用次数（本次网络成功）：{metrics.get('successful_calls', 0)}")
    lines.append(f"- 缓存命中（本次）：{metrics.get('cache_hits', 0)}")
    lines.append(f"- 网络请求（含重试）：{metrics.get('requests', 0)}")
    lines.append(f"- 输入 token：{metrics.get('input_tokens', 0)}")
    lines.append(f"- 输出 token：{metrics.get('output_tokens', 0)}")
    lines.append(f"- 缓存创建 token：{metrics.get('cache_creation_input_tokens', 0)}")
    lines.append(f"- 缓存读取 token：{metrics.get('cache_read_input_tokens', 0)}")
    lines.append(f"- fallback：{metrics.get('fallbacks', 0)}")
    if metrics.get("errors"):
        lines.append(f"- 错误：{'; '.join(str(e) for e in metrics['errors'][:5])}")
    lines.append("")
    lines.append(
        f"{len(metrics.get('prompt_sha256') or [])} 个唯一 prompt 中，"
        f"{metrics.get('cache_hits', 0)} 个命中缓存、{metrics.get('fallbacks', 0)} 个回退；"
        "缓存命中时按原响应 usage 记账，所以 token 合计等于缓存 prompt 的总量，"
        "不随复跑重复计费。"
    )
    lines.append("不打印 key/token；只记录 model、prompt_sha256 与 token 计数。")
    lines.append("")

    lines.append("## 5. 与 Spec 的偏差与限制")
    lines.append("")
    lines.append("- G3 prior-free 实际数字见上表；若低于 4/10，报告如实写出，不用 with-priority 冒充。")
    lines.append("- 冻结 21 条与 PS001 未改；finding/estimation 是独立新集合。")
    lines.append("- estimation 只用于覆盖/比例，不并入 finding 的“找到了 X 条”。")
    lines.append(
        "- LLM 只看 quote + 前后一段 context + 施引论文 title/venue，不读整篇；"
        "失败已回退规则。"
    )
    lines.append(
        "- `table_like` 在 v3.3 里是 context 级；`in_list_context` 仍是行级否决，本轮未放宽。"
    )
    lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true", help="只用缓存，不联网")
    parser.add_argument("--max-rows", type=int, default=0, help="调试用；0 表示全部")
    parser.add_argument("--out-dir", default="", help="覆盖输出目录")
    parser.add_argument("--config", default=str(CONFIG_PATH), help="配置路径")
    parser.add_argument("--no-llm", action="store_true", help="不调用 LLM，直接用规则版")
    parser.add_argument(
        "--marker-first",
        action="store_true",
        help="启用 marker-first 定位；参考文献解析失败/标记找不到时才回退 alias",
    )
    parser.add_argument(
        "--spec-version", default="", help="覆盖 evidence.json 的 schema_version"
    )
    args = parser.parse_args(argv)

    global OUT_DIR, LOG_PATH, SPEC_VERSION
    if args.out_dir:
        OUT_DIR = Path(args.out_dir)
        if not OUT_DIR.is_absolute():
            OUT_DIR = ROOT / OUT_DIR
        LOG_PATH = OUT_DIR / "run_log.jsonl"
    if args.spec_version:
        SPEC_VERSION = str(args.spec_version)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if LOG_PATH.exists():
        LOG_PATH.unlink()
    _log("phase33_start", offline=args.offline, marker_first=args.marker_first)

    config = _load_json(Path(args.config) if Path(args.config).is_absolute() else ROOT / args.config)
    screen_doc = _load_json(SCREEN_ROWS_PATH)
    screen_rows: List[Dict[str, Any]] = list(screen_doc["rows"])
    evidence = _load_json(EVIDENCE_PATH)
    supplement = _load_json(SUPPLEMENT_PATH)
    g3 = _load_json(G3_PATH)

    contexts_by_pgid, influential_by_pgid, aliases_by_frame, meta_by_pgid = _build_context_map(
        config, screen_rows
    )
    rows32 = sampling_v33.prepare_rows_v33(screen_rows)
    row_by_pgid = {r["paper_group_id"]: r for r in rows32}
    work_by_key = {w["work_key"]: w for w in config["works"]}
    work_id_by_key: Dict[str, str] = {}
    for item in evidence.get("works") or []:
        work = item.get("work") if isinstance(item, dict) else None
        if isinstance(work, dict) and work.get("work_key"):
            work_id_by_key[work["work_key"]] = work.get("work_id")

    seed = int(config["scope"]["random_seed"])
    if seed != sampling_v33.V33_SEED_DEFAULT:
        _log("seed_override", config_seed=seed, v33_seed=sampling_v33.V33_SEED_DEFAULT)
        seed = sampling_v33.V33_SEED_DEFAULT

    finding_selections: List[Dict[str, Any]] = []
    estimation_selections: List[Dict[str, Any]] = []
    selection_finding_works: List[Dict[str, Any]] = []
    selection_estimation_works: List[Dict[str, Any]] = []
    estimation_info_by_work: Dict[str, Dict[str, Any]] = {}

    for work in config["works"]:
        frame_id = f"F_{work['work_key']}"
        frame_rows = [r for r in rows32 if r.get("frame_id") == frame_id]
        finding, finding_info = sampling_v33.select_finding_v33(
            frame_rows,
            contexts_by_pgid=contexts_by_pgid,
            seed=seed,
            work_key=work["work_key"],
            aliases_by_frame=aliases_by_frame,
            is_influential_by_pgid=influential_by_pgid,
        )
        for row in finding:
            row["work_key"] = work["work_key"]
            row["frame_id"] = frame_id
        estimation, estimation_info = sampling_v33.select_estimation_v33(
            frame_rows,
            contexts_by_pgid=contexts_by_pgid,
            exclude_pgids=finding_info["selected_paper_group_ids"],
            seed=seed,
            work_key=work["work_key"],
            aliases_by_frame=aliases_by_frame,
            is_influential_by_pgid=influential_by_pgid,
        )
        for row in estimation:
            row["work_key"] = work["work_key"]
            row["frame_id"] = frame_id
        finding_selections.extend(finding)
        estimation_selections.extend(estimation)
        estimation_info_by_work[work["work_key"]] = estimation_info
        selection_finding_works.append(
            {
                "work_key": work["work_key"],
                "frame_id": frame_id,
                "quotas": {"cue_context": sampling_v33.FINDING_CUE_QUOTA, "prestige": "all"},
                "selected": finding,
                "sampling": finding_info,
            }
        )
        selection_estimation_works.append(
            {
                "work_key": work["work_key"],
                "frame_id": frame_id,
                "quotas": {
                    "coverage": sampling_v33.ESTIMATION_COVERAGE_QUOTA,
                    "random": sampling_v33.ESTIMATION_RANDOM_QUOTA,
                },
                "selected": estimation,
                "sampling": estimation_info,
            }
        )

    selection_finding = {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "description": "finding 集合：cue_context top9 + 全部 prestige；不足按 coverage > random 补。",
        "seed": seed,
        "budget_per_work": {"finding": 12, "estimation": 3},
        "does_not_modify_screen_rows": True,
        "does_not_modify_frozen_21": True,
        "works": selection_finding_works,
        "totals": {
            "selected_total": len(finding_selections),
            "selected_by_pool": {
                pool: sum(1 for r in finding_selections if r.get("selection_stratum") == pool)
                for pool in ("cue_context", "prestige", "coverage_fill", "random_fill")
            },
        },
    }
    selection_estimation = {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "description": "estimation 集合：coverage2 + random1，固定 seed，与 finding 不重叠。",
        "seed": seed,
        "budget_per_work": {"coverage": 2, "random": 1},
        "does_not_modify_screen_rows": True,
        "does_not_modify_frozen_21": True,
        "works": selection_estimation_works,
        "totals": {
            "selected_total": len(estimation_selections),
            "selected_by_pool": {
                pool: sum(1 for r in estimation_selections if r.get("selection_stratum") == pool)
                for pool in ("coverage", "random")
            },
        },
    }
    _write_json(OUT_DIR / "selection_finding.json", selection_finding)
    _write_json(OUT_DIR / "selection_estimation.json", selection_estimation)
    _log(
        "selection_written",
        finding=len(finding_selections),
        estimation=len(estimation_selections),
    )

    # G3：先算 selection-level，再深读。
    selected_all = finding_selections + estimation_selections
    selected_pgids = {r["paper_group_id"] for r in selected_all}
    frozen_pgids = {
        r["citing_ref"]["paper_group_id"] for r in evidence.get("evidence_rows") or []
    }
    ps_pgids = {
        r["citing_ref"]["paper_group_id"]
        for r in supplement.get("evidence_rows") or []
        if isinstance(r, dict) and r.get("citing_ref")
    }
    frame_pgids = set(row_by_pgid)
    known_by_frame: Dict[str, List[str]] = {}
    for row in g3["rows"]:
        known_by_frame.setdefault(row["frame_id"], []).append(row["paper_group_id"])
    ablation = sampling_v33.priority_ablation_v33(
        rows32,
        known_pgids_by_frame=known_by_frame,
        contexts_by_pgid=contexts_by_pgid,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=influential_by_pgid,
        cap_per_frame=2,
    )
    forced_pgids = {
        item["paper_group_id"]
        for items in (ablation.get("chosen_by_frame") or {}).values()
        for item in items
    }
    all_ranked = sampling_v33.rank_cue_context_v33(
        rows32,
        contexts_by_pgid=contexts_by_pgid,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=influential_by_pgid,
        only_cue_context=False,
    )
    cue_rank_by_pgid: Dict[str, int] = {}
    for frame_id in aliases_by_frame:
        cue_rows = [
            r
            for r in all_ranked
            if r.get("frame_id") == frame_id and r.get("stratum_v32") == "cue_context"
        ]
        for index, row in enumerate(cue_rows, start=1):
            cue_rank_by_pgid[row["paper_group_id"]] = index
    g3_section = _g3_section(
        g3=g3,
        selected_pgids=selected_pgids,
        frozen_pgids=frozen_pgids,
        ps_pgids=ps_pgids,
        with_priority_pgids=selected_pgids | forced_pgids,
        frame_pgids=frame_pgids,
        row_by_pgid=row_by_pgid,
        cue_rank_by_pgid=cue_rank_by_pgid,
        ablation=ablation,
    )
    _write_json(OUT_DIR / "g3_compare_v33.json", g3_section)

    # 深读。
    if args.no_llm:
        from run_phase4 import OfflineLLMClient

        client: Any = OfflineLLMClient()
    else:
        client = LLMClient()
    _log("llm_config", enabled=getattr(client, "enabled", False), model=getattr(client, "model", ""))
    store = CacheStore(
        v3_dir=ROOT / "cache",
        demo_dir=DEMO_CACHE,
        log=_log,
        allow_network=not args.offline,
        max_fulltext_downloads=60,
    )
    ref_cache = ReferenceIndexCache() if args.marker_first else None
    all_selections = finding_selections + estimation_selections
    if args.max_rows:
        all_selections = all_selections[: args.max_rows]
    deep_reads: List[Dict[str, Any]] = []
    finding_index = 0
    estimation_index = 0
    for selection in all_selections:
        work_key = str(selection.get("work_key") or "")
        work = work_by_key[work_key]
        screen_row = row_by_pgid[selection["paper_group_id"]]
        source_set = str(selection.get("selection_set") or "")
        if source_set == "finding":
            finding_index += 1
            evidence_id = f"F{finding_index:03d}"
        else:
            estimation_index += 1
            evidence_id = f"C{estimation_index:03d}"
        _log(
            "deep_read_start",
            evidence_id=evidence_id,
            work=work_key,
            pgid=selection["paper_group_id"],
            set=source_set,
        )
        read = _deep_read_one(
            evidence_id=evidence_id,
            source_set=source_set,
            selection=selection,
            work=work,
            work_id=str(work_id_by_key.get(work_key) or ""),
            screen_row=screen_row,
            contexts=contexts_by_pgid.get(selection["paper_group_id"], []),
            citing_meta=meta_by_pgid.get(selection["paper_group_id"], {}),
            store=store,
            client=client,
            offline=args.offline,
            marker_first=args.marker_first,
            ref_cache=ref_cache,
        )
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

    prior_positive_rows: List[Dict[str, Any]] = []
    if PRIOR32_EVIDENCE_PATH.exists():
        prior_doc = _load_json(PRIOR32_EVIDENCE_PATH)
        prior_positive_rows = [
            r
            for r in (prior_doc.get("evidence_rows") or [])
            if r.get("polarity") == "positive"
        ]
    audit = audit_prior_positives(finding_rows, prior_positive_rows)
    _write_json(
        OUT_DIR / "prior_positive_audit.json",
        {
            "schema_version": SPEC_VERSION,
            "phase": "phase3.3",
            "source": str(PRIOR32_EVIDENCE_PATH),
            **audit,
        },
    )

    def _counts(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "evidence_count": len(rows),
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

    evidence_doc = {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "run_id": datetime.now().strftime("%Y%m%d-%H%M%S") + "-phase33",
        "generated_at": _now(),
        "description": (
            "finding（cue_context top9 + prestige）与 estimation（coverage2 + random1）"
            "两个独立证据集合；LLM rubric + 规则 baseline。"
        ),
        "does_not_modify_frozen_21": True,
        "does_not_modify_screen_rows": True,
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
            "needs_review": sum(
                1
                for d in deep_reads
                if d.get("status") not in ("ok", "not_cited")
            ),
        },
    }
    _write_json(OUT_DIR / "evidence.json", evidence_doc)
    _write_json(OUT_DIR / "evidence_finding.json", {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "source_set": "finding",
        "evidence_rows": finding_rows,
        "counts": _counts(finding_rows),
        "does_not_modify_frozen_21": True,
    })
    _write_json(OUT_DIR / "evidence_estimation.json", {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "source_set": "estimation",
        "evidence_rows": estimation_rows,
        "counts": _counts(estimation_rows),
        "does_not_modify_frozen_21": True,
    })

    finding_summary = summarize_finding(deep_reads, finding_selections)
    estimation_summary = summarize_estimation(
        deep_reads, estimation_selections, estimation_info_by_work
    )
    metrics = dict(client.metrics)
    metrics["cache_dir"] = str(client.cache_dir)
    metrics["cache_entries"] = len(list(client.cache_dir.glob("*.json")))
    _write_json(OUT_DIR / "llm_metrics.json", metrics)

    report = render_report(
        finding_summary=finding_summary,
        estimation_summary=estimation_summary,
        g3=g3_section,
        deep_reads=deep_reads,
        metrics=metrics,
        selection_finding=selection_finding,
        selection_estimation=selection_estimation,
        audit=audit,
    )
    (OUT_DIR / "report.md").write_text(report, encoding="utf-8")

    manifest = {
        "schema_version": SPEC_VERSION,
        "phase": "phase3.3",
        "generated_at": _now(),
        "offline": args.offline,
        "seed": seed,
        "inputs": {
            "screen_rows": str(SCREEN_ROWS_PATH),
            "frozen_21": str(EVIDENCE_PATH),
            "ps001": str(SUPPLEMENT_PATH),
            "g3": str(G3_PATH),
        },
        "outputs": [
            "selection_finding.json",
            "selection_estimation.json",
            "evidence.json",
            "evidence_finding.json",
            "evidence_estimation.json",
            "g3_compare_v33.json",
            "llm_metrics.json",
            "prior_positive_audit.json",
            "report.md",
            "run_log.jsonl",
        ],
        "counts": evidence_doc["counts"],
        "prior_positive_audit": audit.get("counts") or {},
        "llm": {
            "model": metrics.get("model"),
            "unique_prompts": len(metrics.get("prompt_sha256") or []),
            "cache_entries": metrics.get("cache_entries", 0),
            "successful_calls": metrics.get("successful_calls", 0),
            "cache_hits": metrics.get("cache_hits", 0),
            "fallbacks": metrics.get("fallbacks", 0),
            "input_tokens": metrics.get("input_tokens", 0),
            "output_tokens": metrics.get("output_tokens", 0),
        },
        "does_not_modify_frozen_21": True,
        "does_not_modify_screen_rows": True,
    }
    _write_json(OUT_DIR / "run_manifest.json", manifest)

    print(
        json.dumps(
            {
                "finding_selected": len(finding_selections),
                "estimation_selected": len(estimation_selections),
                "deep_read_ok": len(finding_rows) + len(estimation_rows),
                "needs_review": evidence_doc["counts"]["needs_review"],
                "finding_positive": evidence_doc["finding"]["counts"]["positive_count"],
                "prior_free_v33": g3_section["prior_free_v33"],
                "with_priority": g3_section["with_priority"],
                "frozen_21_strict": g3_section["frozen_21_strict"],
                "llm": {
                    "successful_calls": metrics.get("successful_calls", 0),
                    "cache_hits": metrics.get("cache_hits", 0),
                    "fallbacks": metrics.get("fallbacks", 0),
                    "input_tokens": metrics.get("input_tokens", 0),
                    "output_tokens": metrics.get("output_tokens", 0),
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
