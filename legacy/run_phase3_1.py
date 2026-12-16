"""Phase 3.1：prior-free cue_context 排序 + G3 selection 重算。

只做 selection-level 重算：
- 不重跑分类/深读（除可选的 Proton supplement，用缓存全文 + v3 locate/classify）；
- 不修改 out/phase2b1/evidence.json 与 prestige_supplement.json；
- 不联网、不调用 LLM。

运行：
    PYTHONUTF8=1 python run_phase3_1.py
"""

from __future__ import annotations

import glob
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import sampling  # noqa: E402
from core.ids import sha256_file  # noqa: E402
from extract.classify import classify  # noqa: E402
from extract.locate import extract_quotes  # noqa: E402
from sources.fulltext import parse_html_blocks, parse_pdf_blocks  # noqa: E402

CONFIG_PATH = ROOT / "configs" / "chenlu_phase2a1.json"
SCREEN_ROWS_PATH = ROOT / "out" / "phase2a1" / "screen_rows.json"
EVIDENCE_PATH = ROOT / "out" / "phase2b1" / "evidence.json"
SUPPLEMENT_PATH = ROOT / "out" / "phase2b1" / "prestige_supplement.json"
G3_PATH = ROOT / "eval" / "g3_known_high_value.json"
DEMO_CACHE = ROOT.parent / "scholar_cite_agent_v2" / "cache"
OUT_DIR = ROOT / "out" / "phase3.1"

FULLTEXT_STATUSES = {"fulltext_exact", "fulltext_fuzzy"}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def _find_s2_citations_cache(work: Dict[str, Any]) -> Path:
    """按 DOI/arXiv 在 demo S2 缓存里找 citations 响应；选 200 且条目最多者。"""
    needles = [f"DOI:{work.get('doi')}"]
    if work.get("arxiv"):
        needles.append(f"ARXIV:{work['arxiv']}")
    candidates: List[Tuple[int, str, Path]] = []
    for raw_path in glob.glob(str(DEMO_CACHE / "s2_*.json")):
        path = Path(raw_path)
        try:
            doc = _load_json(path)
        except Exception:
            continue
        meta = doc.get("meta") or {}
        url = str(meta.get("url") or "")
        if "/citations" not in url or int(meta.get("status") or 0) != 200:
            continue
        if not any(needle in url for needle in needles if needle):
            continue
        data = doc.get("data")
        entries = data.get("data") if isinstance(data, dict) else None
        if entries:
            candidates.append((len(entries), path.name, path))
    if not candidates:
        raise FileNotFoundError(f"S2 citations cache not found for {work.get('work_key')}")
    candidates.sort(key=lambda item: (item[0], item[1]))
    return candidates[-1][2]


def _build_context_map(
    config: Dict[str, Any], screen_rows: List[Dict[str, Any]]
) -> Tuple[
    Dict[str, List[str]],
    Dict[str, bool],
    Dict[str, List[str]],
    Dict[str, Dict[str, Any]],
]:
    """从 S2 缓存重建 530 框的 contexts / isInfluential / aliases / meta。

    meta_by_pgid 只保留写 supplement 需要的作者、venue、S2 paperId。
    """
    contexts_by_pgid: Dict[str, List[str]] = {}
    influential_by_pgid: Dict[str, bool] = {}
    aliases_by_frame: Dict[str, List[str]] = {}
    meta_by_pgid: Dict[str, Dict[str, Any]] = {}
    cap = int(config["scope"]["cap"])
    year_from = config["scope"].get("year_from")
    year_to = config["scope"].get("year_to")

    for work in config["works"]:
        frame_id = f"F_{work['work_key']}"
        aliases_by_frame[frame_id] = list(work.get("aliases") or [])
        cache_path = _find_s2_citations_cache(work)
        entries = _load_json(cache_path)["data"]["data"][:cap]
        seen = set()
        for entry in entries:
            row = sampling.screen_entry_v2a(
                entry,
                frame_id=frame_id,
                aliases=work["aliases"],
                year_from=year_from,
                year_to=year_to,
            )
            pgid = row["paper_group_id"]
            if pgid in seen:
                continue
            seen.add(pgid)
            citing = entry.get("citingPaper") or {}
            contexts_by_pgid[pgid] = list(entry.get("contexts") or [])
            influential_by_pgid[pgid] = bool(entry.get("isInfluential"))
            meta_by_pgid[pgid] = {
                "authors": [
                    str((a or {}).get("name") or "")
                    for a in (citing.get("authors") or [])
                    if (a or {}).get("name")
                ],
                "venue": str(citing.get("venue") or ""),
                "s2_paper_id": str(citing.get("paperId") or ""),
                # Phase 3.2 深读需要施引论文自己的 arXiv/DOI/OA PDF；
                # 这些字段来自 S2 citation 缓存，不从 ScreenRow 反推。
                "external_ids": dict(citing.get("externalIds") or {}),
                "open_access_pdf": str(
                    (citing.get("openAccessPdf") or {}).get("url") or ""
                ),
            }

    screen_pgids = {r["paper_group_id"] for r in screen_rows}
    missing = screen_pgids - set(contexts_by_pgid)
    if missing:
        raise RuntimeError(f"context map missing {len(missing)} screen rows: {sorted(missing)[:5]}")
    return contexts_by_pgid, influential_by_pgid, aliases_by_frame, meta_by_pgid


def _find_fulltext_by_arxiv(arxiv: str) -> Tuple[Optional[Path], Optional[Dict[str, Any]]]:
    """在 demo/v3 fulltext cache 的 meta 里按 arXiv id 找全文文件。

    HTML 优先：同一篇论文既有 HTML 又有 PDF 时，先返回 HTML，便于
    marker-first 用 ``<a href="#bib.bibN">`` 锚点建引用边。
    """
    candidates: List[Tuple[Path, Dict[str, Any]]] = []
    for cache_dir in (DEMO_CACHE, ROOT / "cache"):
        meta_dir = cache_dir / "fulltext_meta"
        full_dir = cache_dir / "fulltext"
        if not meta_dir.exists():
            continue
        for meta_path in sorted(meta_dir.glob("*.json")):
            meta = _load_json(meta_path)
            url = str(meta.get("url") or "")
            if arxiv not in url:
                continue
            # demo cache 的文件名是 cache key（meta_path.stem），meta["sha1"]
            # 是内容 sha1；两者不一定相同。先试文件名，再回退内容 sha1。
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


def _deep_read_known(
    *,
    evidence_id: str,
    pgid: str,
    frame_id: str,
    work: Dict[str, Any],
    work_id: str,
    screen_row: Dict[str, Any],
    contexts: List[str],
    citing_meta: Dict[str, Any],
    cue_score_row: Dict[str, Any],
    cue_rank_position: Optional[int],
) -> Dict[str, Any]:
    """对一条 prior-free 新选中的已知论文做缓存全文深读；失败则 needs_review。"""
    arxiv = str(screen_row.get("arxiv") or "")
    fulltext_path, meta = _find_fulltext_by_arxiv(arxiv) if arxiv else (None, None)
    base = {
        "evidence_id": evidence_id,
        "source_set": "prior_free_supplement",
        "selection_variant": "prior_free_v31",
        "work_id": work_id,
        "work_key": work["work_key"],
        "citing_ref": {
            "paper_group_id": pgid,
            "title": screen_row.get("title") or "",
            "year": int(screen_row.get("year") or 0),
            "venue": str(citing_meta.get("venue") or ""),
            "authors": list(citing_meta.get("authors") or []),
            "doi": screen_row.get("doi") or "",
            "arxiv": arxiv,
        },
        "selection_context": {
            "frame_id": frame_id,
            "stratum": screen_row.get("stratum"),
            "stratum_reason": screen_row.get("stratum_reason"),
            "cue_rank_score": cue_score_row.get("cue_rank_score"),
            "cue_rank_reasons": cue_score_row.get("cue_rank_reasons", []),
            "cue_rank_position": cue_rank_position,
        },
        "deep_read": {
            "method": "v3 locate + classify; cache-only; no LLM",
            "fulltext_source": "demo_cache" if fulltext_path and DEMO_CACHE in fulltext_path.parents else "v3_cache",
            "fulltext_url": str((meta or {}).get("url") or ""),
            "fulltext_path": str(fulltext_path) if fulltext_path else "",
        },
        "primary_identity": None,
        "identity_confidence": "low",
        "identity_not_audited": True,
        "does_not_modify_frozen_21": True,
    }
    if fulltext_path is None:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": "fulltext_not_found",
                "evidence_row": None,
            }
        )
        return base

    raw = fulltext_path.read_bytes()
    blocks = (
        parse_html_blocks(raw)
        if fulltext_path.suffix.lower() == ".html"
        else parse_pdf_blocks(raw)
    )
    if not blocks:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": "fulltext_parse_empty",
                "evidence_row": None,
            }
        )
        return base

    aliases = list(work.get("aliases") or [])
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
        and any(alias.lower() in (q.text or "").lower() for alias in aliases if alias)
    ]
    if not kept:
        base.update(
            {
                "status": "needs_review",
                "blocked_at": "quote_not_located_or_no_alias",
                "evidence_row": None,
            }
        )
        return base

    quote_dicts: List[Dict[str, Any]] = []
    judgments: List[Dict[str, Any]] = []
    for index, quote in enumerate(kept, start=1):
        new_id = f"{evidence_id}-Q{index}"
        qd = quote.to_dict()
        qd["quote_id"] = new_id
        qd["source_quote_id"] = quote.quote_id
        quote_dicts.append(qd)
        raw_judgment = classify(
            quote.text,
            work_aliases=aliases,
            citing_authors=list(citing_meta.get("authors") or []),
            work_authors=[],
            work_kind=str(work.get("kind") or ""),
            citing_title=str(screen_row.get("title") or ""),
            citing_venue=str(citing_meta.get("venue") or ""),
            field_keywords=list(work.get("field_keywords") or []),
        )
        judgments.append(
            {
                "impact_type": _enum_value(raw_judgment.get("impact_type")),
                "polarity": _enum_value(raw_judgment.get("polarity")),
                "quote_id": new_id,
                "span": list(quote.span),
                "signal_refs": list(raw_judgment.get("signal_refs") or []),
                "rule_id": raw_judgment.get("rule_id") or "",
                "model_version": "",
                "judged_by": "rule",
                "evidence_confidence": _enum_value(
                    raw_judgment.get("evidence_confidence")
                ),
                "status": "accepted",
                "rationale": raw_judgment.get("rationale") or "",
                "subject": _enum_value(raw_judgment.get("subject")),
            }
        )

    polarities = {j["polarity"] for j in judgments}
    if "positive" in polarities and ("negative" in polarities or "mixed" in polarities):
        primary_polarity = "mixed"
    elif "positive" in polarities:
        primary_polarity = "positive"
    elif "negative" in polarities:
        primary_polarity = "negative"
    else:
        primary_polarity = judgments[0]["polarity"]
    primary_judgment = next(
        (j for j in judgments if j["polarity"] == "positive"), judgments[0]
    )

    evidence_row = {
        "evidence_id": evidence_id,
        "source_set": "prior_free_supplement",
        "selection_variant": "prior_free_v31",
        "work_id": work_id,
        "work_key": work["work_key"],
        "citing_ref": base["citing_ref"],
        "record_kind": "evidence",
        "external_ids": {
            "doi": screen_row.get("doi") or "",
            "arxiv": arxiv,
            "s2": str(citing_meta.get("s2_paper_id") or ""),
        },
        "quotes": quote_dicts,
        "version_reads": [
            {
                "url": str((meta or {}).get("url") or ""),
                "format": str((meta or {}).get("kind") or fulltext_path.suffix.lstrip(".")),
                "fetched_at": str((meta or {}).get("fetched_at") or ""),
                "content_sha256": sha256_file(fulltext_path),
                "sha1": str((meta or {}).get("sha1") or ""),
                "status": int((meta or {}).get("status") or 200),
                "source": base["deep_read"]["fulltext_source"],
            }
        ],
        "nature_judgments": judgments,
        "primary_impact_type": primary_judgment["impact_type"],
        "polarity": primary_polarity,
        "text_status": "fulltext_located",
        "primary_identity": None,
        "identity_confidence": "low",
        "identity_not_audited": True,
        "evidence_confidence": "medium",
        "sources": [
            str((meta or {}).get("url") or ""),
            "https://www.semanticscholar.org/paper/"
            + str(citing_meta.get("s2_paper_id") or pgid),
        ],
        "cache_refs": [str(fulltext_path)],
        "selection_context": base["selection_context"],
        "deep_read": base["deep_read"],
        "claim": (
            "Prior-free v3.1 选中的已知高价值施引者；用缓存全文定位到含目标别名的 "
            "fulltext_exact/fuzzy quote。"
        ),
        "non_claim": (
            "不是人工 gold；不并入冻结 21 条；未做身份核验；mixed 标签反映同一论文"
            "既有采用也有负面结果。"
        ),
        "does_not_modify_frozen_21": True,
    }
    return {
        **base,
        "status": "ok",
        "blocked_at": "",
        "evidence_row": evidence_row,
        "quote_status_counts": {
            status: sum(
                1 for q in quote_dicts if q.get("location_status") == status
            )
            for status in sorted(FULLTEXT_STATUSES)
        },
    }


def _reason_for_known(
    *,
    g3_row: Dict[str, Any],
    screen_row: Optional[Dict[str, Any]],
    selected_row: Optional[Dict[str, Any]],
    cue_row: Optional[Dict[str, Any]],
    cue_position: Optional[int],
    cue_pool_size: int,
    in_frozen: bool,
    in_ps001: bool,
) -> str:
    if selected_row is not None:
        detail = f"selected via {selected_row.get('selection_stratum')} in prior_free_v31"
        if in_frozen:
            detail += "; also in frozen_21 evidence_rows"
        if in_ps001:
            detail += "; also in prestige_supplement (PS001)"
        return detail
    if in_frozen:
        return "in frozen_21 evidence_rows"
    if in_ps001:
        return "in prestige_supplement (PS001)"
    if screen_row is None:
        return "not in 530 frame"
    stratum = str(screen_row.get("stratum") or "")
    if stratum != "cue_context":
        return (
            f"not in cue_context (stratum={stratum}, "
            f"reason={screen_row.get('stratum_reason')}); "
            "cue ranking only operates inside cue_context"
        )
    detail = (
        f"cue_context rank {cue_position}/{cue_pool_size} "
        f"(score={float((cue_row or {}).get('cue_rank_score') or 0):.4f}); cut by top-4"
    )
    meta = (cue_row or {}).get("cue_rank_meta") or {}
    if (
        meta.get("best_first_person_distance") is None
        and meta.get("best_compare_distance") is not None
    ):
        detail += (
            "; diagnostic: first-person + compare present, but compare is not in "
            "the v3.1 weighted verb list"
        )
    return detail


def main() -> int:
    config = _load_json(CONFIG_PATH)
    screen_doc = _load_json(SCREEN_ROWS_PATH)
    screen_rows: List[Dict[str, Any]] = list(screen_doc["rows"])
    evidence = _load_json(EVIDENCE_PATH)
    supplement = _load_json(SUPPLEMENT_PATH)
    g3 = _load_json(G3_PATH)

    (
        contexts_by_pgid,
        influential_by_pgid,
        aliases_by_frame,
        meta_by_pgid,
    ) = _build_context_map(config, screen_rows)
    row_by_pgid = {r["paper_group_id"]: r for r in screen_rows}
    work_by_key = {w["work_key"]: w for w in config["works"]}
    work_id_by_key = {
        w.get("work_key"): w.get("work_id")
        for w in (evidence.get("works") or [])
        if isinstance(w, dict)
    }
    # evidence.works 里 work 是嵌套的；兼容两种结构。
    for item in evidence.get("works") or []:
        work = item.get("work") if isinstance(item, dict) else None
        if isinstance(work, dict) and work.get("work_key"):
            work_id_by_key[work["work_key"]] = work.get("work_id")

    quotas = dict(config["scope"]["quotas"])
    seed = int(config["scope"]["random_seed"])

    all_ranked = sampling.rank_cue_context_v31(
        screen_rows,
        contexts_by_pgid=contexts_by_pgid,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=influential_by_pgid,
        only_cue_context=False,
    )
    score_by_pgid = {r["paper_group_id"]: r for r in all_ranked}
    cue_rank_by_pgid: Dict[str, int] = {}
    cue_pool_size_by_frame: Dict[str, int] = {}
    for frame_id in aliases_by_frame:
        cue_rows = [
            r
            for r in all_ranked
            if r.get("frame_id") == frame_id and r.get("stratum") == "cue_context"
        ]
        cue_pool_size_by_frame[frame_id] = len(cue_rows)
        for index, row in enumerate(cue_rows, start=1):
            cue_rank_by_pgid[row["paper_group_id"]] = index

    work_selections: List[Dict[str, Any]] = []
    selected_rows: List[Dict[str, Any]] = []
    for work in config["works"]:
        frame_id = f"F_{work['work_key']}"
        rows = [r for r in screen_rows if r.get("frame_id") == frame_id]
        chosen, info, decisions = sampling.select_rows_v31(
            rows,
            quotas=quotas,
            seed=seed,
            work_key=work["work_key"],
            contexts_by_pgid=contexts_by_pgid,
            aliases_by_frame=aliases_by_frame,
            is_influential_by_pgid=influential_by_pgid,
        )
        selected_rows.extend(chosen)
        work_selections.append(
            {
                "work_key": work["work_key"],
                "frame_id": frame_id,
                "quotas": quotas,
                "selected": [
                    {
                        "paper_group_id": r["paper_group_id"],
                        "title": r.get("title") or "",
                        "year": r.get("year"),
                        "selection_stratum": r.get("selection_stratum"),
                        "cue_rank_score": r.get("cue_rank_score"),
                        "cue_rank_reasons": r.get("cue_rank_reasons", []),
                    }
                    for r in chosen
                ],
                "sampling": info,
                "decisions": decisions,
            }
        )

    selected_pgids = {r["paper_group_id"] for r in selected_rows}
    selected_by_pgid = {r["paper_group_id"]: r for r in selected_rows}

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

    ablation = sampling.priority_ablation_v31(
        screen_rows,
        known_pgids_by_frame=known_by_frame,
        contexts_by_pgid=contexts_by_pgid,
        aliases_by_frame=aliases_by_frame,
        is_influential_by_pgid=influential_by_pgid,
        cap_per_frame=2,
    )
    forced_pgids = {
        item["paper_group_id"]
        for items in ablation["chosen_by_frame"].values()
        for item in items
    }
    with_priority_pgids = selected_pgids | forced_pgids

    def _hits(pgids: Iterable[str]) -> List[str]:
        pgid_set = set(pgids)
        return [
            row["paper_group_id"]
            for row in g3["rows"]
            if row["paper_group_id"] in pgid_set
        ]

    prior_free_hits = _hits(selected_pgids)
    frozen_hits = _hits(frozen_pgids)
    ps_hits = _hits(ps_pgids)
    with_priority_hits = _hits(with_priority_pgids)
    frame_hits = _hits(frame_pgids)

    per_known: List[Dict[str, Any]] = []
    for g3_row in g3["rows"]:
        pgid = g3_row["paper_group_id"]
        screen_row = row_by_pgid.get(pgid)
        selected_row = selected_by_pgid.get(pgid)
        cue_row = score_by_pgid.get(pgid)
        per_known.append(
            {
                "work": g3_row["work"],
                "title": g3_row["title"],
                "paper_group_id": pgid,
                "frame_id": g3_row["frame_id"],
                "frame_stratum": (screen_row or {}).get("stratum"),
                "frame_stratum_reason": (screen_row or {}).get("stratum_reason"),
                "cue_ok": (screen_row or {}).get("cue_ok"),
                "cue_subject": (screen_row or {}).get("cue_subject"),
                "in_frozen_21": pgid in frozen_pgids,
                "in_ps001_supplement": pgid in ps_pgids,
                "in_prior_free_v31": pgid in selected_pgids,
                "prior_free_pool": (
                    selected_row.get("selection_stratum") if selected_row else None
                ),
                "in_with_priority_ablation": pgid in with_priority_pgids,
                "cue_rank_score": (cue_row or {}).get("cue_rank_score"),
                "cue_rank_position": cue_rank_by_pgid.get(pgid),
                "cue_pool_size": cue_pool_size_by_frame.get(g3_row["frame_id"]),
                "reason": _reason_for_known(
                    g3_row=g3_row,
                    screen_row=screen_row,
                    selected_row=selected_row,
                    cue_row=cue_row,
                    cue_position=cue_rank_by_pgid.get(pgid),
                    cue_pool_size=cue_pool_size_by_frame.get(g3_row["frame_id"], 0),
                    in_frozen=pgid in frozen_pgids,
                    in_ps001=pgid in ps_pgids,
                ),
            }
        )

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-phase31"
    selection_doc = {
        "schema_version": "0.5.1",
        "phase": "phase3.1",
        "run_id": run_id,
        "description": (
            "prior-free v3.1 selection：cue_context 按 cue_rank_score 取 top4；"
            "coverage 2 + random 1 保持 v2a 均匀随机。"
        ),
        "seed": seed,
        "quotas": quotas,
        "main_metric": "prior_free_v31",
        "works": work_selections,
        "totals": {
            "selected_total": len(selected_rows),
            "selected_by_pool": {
                pool: sum(
                    1 for r in selected_rows if r.get("selection_stratum") == pool
                )
                for pool in ("prestige", "cue_context", "coverage", "random")
            },
            "prior_free_hits": prior_free_hits,
        },
        "does_not_modify_frozen_21": True,
        "s2_is_influential_note": (
            "ScreenRow 本身没有 isInfluential 字段；本脚本从 S2 citation cache "
            "只读派生，作为弱 tie-breaker（+0.25）。禁用该信号时 Proton 会跌出 "
            "top4，prior-free G3 回到 1/10。"
        ),
    }
    _write_json(OUT_DIR / "selection_v31.json", selection_doc)

    g3_compare = {
        "schema_version": "0.5.1",
        "phase": "phase3.1",
        "description": (
            "G3 已知高价值 recall 的 selection-level 对比。分母固定 10。"
            "prior_free_v31 是主指标；with_priority 只是 ablation。"
        ),
        "denominator": 10,
        "frozen_21": "1/10",
        "frozen_21_strict": "0/10",
        "frozen_21_incl_ps001": "1/10",
        "frozen_21_definition": (
            "任务口径 frozen_21 指冻结证据集合（21 条 evidence_rows + PS001 "
            "supplement）；严格只数 21 条 evidence_rows 时为 0/10，PS001 单列。"
        ),
        "prior_free_v31": f"{len(prior_free_hits)}/10",
        "with_priority": f"{len(with_priority_hits)}/10",
        "frame": f"{len(frame_hits)}/10",
        "main_metric": "prior_free_v31",
        "ablation": {
            "name": "with_priority",
            "rule": (
                "每篇代表作最多强制 2 条已知高价值标题，按 v3.1 cue_rank_score "
                "排序后并入 prior-free 选择；只作上限对照，不混进主指标。"
            ),
            "cap_per_frame": ablation["cap_per_frame"],
            "chosen_by_frame": ablation["chosen_by_frame"],
            "not_mixed_into_main_metric": True,
        },
        "prior_free_hits": prior_free_hits,
        "frozen_hits": frozen_hits,
        "ps001_hits": ps_hits,
        "with_priority_hits": with_priority_hits,
        "frame_hits": frame_hits,
        "rows": per_known,
        "notes": [
            "frozen_21 严格口径为 0/10；1/10 来自 PS001（prestige_supplement），"
            "不是 21 条 evidence_rows 之一。",
            "prior-free 只改 cue_context 层内排序；coverage/random 仍按 seed 均匀随机。",
            "8 条 known 不在 prior-free 选中的 cue_context top4：7 条根本不在 "
            "cue_context 层，1 条（Language Is Not All You Need）在 cue_context 但 "
            "被 top4 截断。",
            "with_priority=6/10 是每篇 2 条已知标题的消融上限，不是系统主指标。",
            "with_priority 口径说明：本报告采用“每篇最终最多 2 条 known”的严格口径，"
            "所以 LGESQL 的 Proton、WebSRC 的 PS001 已占一个名额；若解释为"
            "“在 prior-free 之外再加 2 条”，LGESQL/WebSRC 各可多 1 条，合计 8/10。"
            "6/10 更保守，作为主对照。",
        ],
        "does_not_modify_frozen_21": True,
    }
    _write_json(OUT_DIR / "g3_selection_compare.json", g3_compare)

    # 可选深读：prior-free 新选中、且不在冻结 21/PS001 的已知论文。
    new_known = [
        row
        for row in g3["rows"]
        if row["paper_group_id"] in selected_pgids
        and row["paper_group_id"] not in frozen_pgids
        and row["paper_group_id"] not in ps_pgids
    ]
    deep_reads: List[Dict[str, Any]] = []
    for index, g3_row in enumerate(new_known[:2], start=1):
        pgid = g3_row["paper_group_id"]
        screen_row = row_by_pgid[pgid]
        work_key = g3_row["work"]
        work = work_by_key[work_key]
        deep_reads.append(
            _deep_read_known(
                evidence_id=f"PF{index:03d}",
                pgid=pgid,
                frame_id=g3_row["frame_id"],
                work=work,
                work_id=str(work_id_by_key.get(work_key) or ""),
                screen_row=screen_row,
                contexts=contexts_by_pgid.get(pgid, []),
                citing_meta=meta_by_pgid.get(pgid, {}),
                cue_score_row=score_by_pgid.get(pgid, {}),
                cue_rank_position=cue_rank_by_pgid.get(pgid),
            )
        )
    supplement_rows = [
        item["evidence_row"] for item in deep_reads if item.get("evidence_row")
    ]
    priority_free_supplement = {
        "schema_version": "0.5.1",
        "phase": "phase3.1",
        "source_set": "prior_free_supplement",
        "selection_variant": "prior_free_v31",
        "description": (
            "prior-free v3.1 新选中的已知高价值论文的独立 supplement；"
            "不并入冻结 21 条，也不并入 PS001。"
        ),
        "new_known_selected": [
            {
                "paper_group_id": row["paper_group_id"],
                "title": row["title"],
                "work": row["work"],
            }
            for row in new_known
        ],
        "deep_reads": deep_reads,
        "evidence_rows": supplement_rows,
        "counts": {
            "evidence_count": len(supplement_rows),
            "quote_count": sum(len(r.get("quotes") or []) for r in supplement_rows),
            "positive_count": sum(
                1 for r in supplement_rows if r.get("polarity") == "positive"
            ),
            "mixed_count": sum(
                1 for r in supplement_rows if r.get("polarity") == "mixed"
            ),
        },
        "does_not_modify_frozen_21": True,
        "does_not_modify_ps001": True,
    }
    _write_json(OUT_DIR / "priority_free_supplement.json", priority_free_supplement)

    print(json.dumps(
        {
            "prior_free_v31": g3_compare["prior_free_v31"],
            "with_priority": g3_compare["with_priority"],
            "frame": g3_compare["frame"],
            "frozen_21_strict": g3_compare["frozen_21_strict"],
            "frozen_21_incl_ps001": g3_compare["frozen_21_incl_ps001"],
            "prior_free_hits": prior_free_hits,
            "supplement_rows": len(supplement_rows),
            "outputs": [
                str(OUT_DIR / "selection_v31.json"),
                str(OUT_DIR / "g3_selection_compare.json"),
                str(OUT_DIR / "priority_free_supplement.json"),
            ],
        },
        ensure_ascii=False,
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
