"""Phase 2a：修采样 + 修身份 + coverage 正式层。

真实联网/缓存；S2 主抓被引/contexts，OpenAlex 主抓作者/机构，
ORCID API 主抓姓名/机构（cache-first，0.2s 限速）。
产出 out/phase2a/{report.html,evidence.json,screen_rows.json,frames.json,
run_manifest.json,run_log.jsonl}。

Phase 2a 不做声望/roster；不调用 LLM；分类用确定性规则。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from core.ids import evidence_id, paper_group_id, quote_id, run_id, stable_hash, work_id
from core.schema import (
    ConfidenceLevel,
    EvidenceRow,
    ImpactType,
    JudgmentStatus,
    LocationStatus,
    LocationType,
    NatureJudgment,
    Polarity,
    PrimaryIdentity,
    Quote,
    RecordKind,
    RunManifest,
    TextStatus,
    ValidationError,
    VersionRead,
    evidence_counts,
    validate,
)
from extract.classify import classify
from extract.locate import extract_quotes
from identity import resolve_identity
from report.quote_select import first_quote, positive_quote
from report.render_phase2a import render_report
from sampling import build_frame_v2a, select_rows_v2a, stratify_v2a
from sources import fulltext as fulltext_mod
from sources import openalex as oa_mod
from sources import s2 as s2_mod
from sources.cache import CacheStore, now_iso


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "configs" / "chenlu_phase2a.json"
DEFAULT_OUT = ROOT / "out" / "phase2a"
SPEC_VERSION = "0.3"
STRATA = ["prestige", "cue_context", "coverage", "random"]

IMPACT_PRIORITY = [
    ImpactType.method_adoption,
    ImpactType.method_extension,
    ImpactType.model_reuse,
    ImpactType.dataset_or_resource_reuse,
    ImpactType.positive_evaluation,
    ImpactType.negative_critique,
    ImpactType.baseline_comparison,
    ImpactType.self_citation,
    ImpactType.off_topic_citation,
    ImpactType.background_mention,
    ImpactType.other,
]


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _log(path: Path, event: str, **fields: Any) -> None:
    record = {"ts": now_iso(), "event": event}
    record.update(fields)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _strip_private(row: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in row.items() if not k.startswith("_")}


def _enum_value(value: Any) -> str:
    return getattr(value, "value", str(value))


def _identity_confidence(status: str) -> ConfidenceLevel:
    if status in ("verified_manual", "verified"):
        return ConfidenceLevel.high
    if status == "partial":
        return ConfidenceLevel.medium
    return ConfidenceLevel.low


def _identity_status_of(row: Dict[str, Any]) -> str:
    identity = row.get("primary_identity") or {}
    return str(identity.get("status") or "none")


def _comparison_metrics(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    return {
        "evidence": len(rows),
        "positive": sum(1 for r in rows if r.get("polarity") == "positive"),
        "background": sum(
            1 for r in rows if r.get("primary_impact_type") == "background_mention"
        ),
        "off_topic": sum(
            1 for r in rows if r.get("primary_impact_type") == "off_topic_citation"
        ),
        "unclear": sum(1 for r in rows if r.get("polarity") == "unclear"),
        "needs_review": sum(
            1
            for r in rows
            if any(
                j.get("status") == "needs_review"
                for j in (r.get("nature_judgments") or [])
            )
        ),
        "mixed": sum(1 for r in rows if r.get("polarity") == "mixed"),
        "fulltext_located": sum(
            1 for r in rows if r.get("text_status") == "fulltext_located"
        ),
        "citation_only": sum(
            1 for r in rows if r.get("record_kind") == "citation_only"
        ),
        "verified": sum(
            1 for r in rows if _identity_status_of(r) in ("verified", "verified_manual")
        ),
        "partial": sum(1 for r in rows if _identity_status_of(r) == "partial"),
        "unverified": sum(
            1
            for r in rows
            if _identity_status_of(r)
            in ("unverified", "openalex_only", "s2_only", "none")
        ),
    }


def _phase1_comparison(
    phase1_path: Path, current_rows: List[EvidenceRow]
) -> Dict[str, Any]:
    """读取 Phase 1 冻结输出，与本次 Phase 2a 做同口径对比。"""
    result: Dict[str, Any] = {"phase1": None, "phase2a": None}
    if phase1_path.exists():
        try:
            doc = json.loads(phase1_path.read_text(encoding="utf-8"))
            result["phase1"] = _comparison_metrics(doc.get("evidence_rows") or [])
        except Exception:  # noqa: BLE001
            result["phase1"] = None
    result["phase2a"] = _comparison_metrics(
        [r.to_dict() for r in current_rows]
    )
    return result


def _load_frozen_selection(path: Path) -> Tuple[Dict[str, List[str]], Dict[str, str]]:
    """读取 Phase 2a 冻结输出：work_id -> 有序纸组 id，以及纸组 -> 2a 层标签。"""
    by_work: Dict[str, List[str]] = {}
    strata: Dict[str, str] = {}
    if not path.exists():
        return by_work, strata
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return by_work, strata
    for row in doc.get("evidence_rows") or []:
        wid = row.get("work_id") or ""
        pgid = (row.get("citing_ref") or {}).get("paper_group_id") or ""
        if wid and pgid:
            by_work.setdefault(wid, []).append(pgid)
    sibling = path.parent / "screen_rows.json"
    if sibling.exists():
        try:
            screen = json.loads(sibling.read_text(encoding="utf-8"))
            for row in screen.get("rows") or []:
                pgid = row.get("paper_group_id")
                if pgid and row.get("stratum"):
                    strata[pgid] = row["stratum"]
        except Exception:  # noqa: BLE001
            pass
    return by_work, strata


def _load_baseline_rows(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return list(doc.get("evidence_rows") or [])
    except Exception:  # noqa: BLE001
        return []


def _primary_reason(row: Dict[str, Any]) -> str:
    judgments = row.get("nature_judgments") or []
    for judgment in judgments:
        if judgment.get("status") in ("accepted", "needs_review"):
            return str(judgment.get("rationale") or "")
    return ""


def _first_quote(row: Dict[str, Any]) -> str:
    return first_quote(row)


def _positive_quote(row: Dict[str, Any]) -> str:
    return positive_quote(row)


def _build_audit(
    baseline_rows: List[Dict[str, Any]],
    current_rows: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Phase 2a vs 2a.1：逐条对比影响，并单列 off_topic / positive / needs_review。"""
    base_by_key = {
        (r.get("work_id"), (r.get("citing_ref") or {}).get("paper_group_id")): r
        for r in baseline_rows
    }
    changes: List[Dict[str, Any]] = []
    positives: List[Dict[str, Any]] = []
    off_topic: List[Dict[str, Any]] = []
    needs_review: List[Dict[str, Any]] = []
    for row in current_rows:
        key = (row.get("work_id"), (row.get("citing_ref") or {}).get("paper_group_id"))
        base = base_by_key.get(key) or {}
        before = {
            "impact_type": base.get("primary_impact_type"),
            "polarity": base.get("polarity"),
        }
        after = {
            "impact_type": row.get("primary_impact_type"),
            "polarity": row.get("polarity"),
        }
        item = {
            "evidence_id": row.get("evidence_id"),
            "work_id": row.get("work_id"),
            "title": (row.get("citing_ref") or {}).get("title", ""),
            "paper_group_id": key[1],
            "before": before,
            "after": after,
            "quote": (
                _positive_quote(row)
                if after.get("polarity") == "positive"
                else _first_quote(row)
            ),
            "reason": _primary_reason(row),
        }
        if before != after:
            item["change"] = (
                "downgrade"
                if before.get("polarity") == "positive"
                and after.get("polarity") != "positive"
                else "upgrade"
                if after.get("polarity") == "positive"
                and before.get("polarity") != "positive"
                else "reclassify"
            )
            changes.append(item)
        if after.get("polarity") == "positive":
            positives.append(item)
        if after.get("impact_type") == "off_topic_citation":
            off_topic.append(item)
        if any(
            j.get("status") == "needs_review"
            for j in (row.get("nature_judgments") or [])
        ):
            needs_review.append(item)
    return {
        "baseline": "phase2a",
        "counts_before": _comparison_metrics(baseline_rows),
        "counts_after": _comparison_metrics(current_rows),
        "changes": changes,
        "positives": positives,
        "off_topic": off_topic,
        "needs_review": needs_review,
        "all_compared": len(current_rows),
    }


def _config_hash(cfg: Dict[str, Any]) -> str:
    payload = json.loads(json.dumps(cfg, ensure_ascii=False))
    payload.pop("cache", None)
    payload.pop("outputs", None)
    return stable_hash(payload)


def code_sha_phase2a(root: Path) -> str:
    files = []
    entry = root / "run_phase2.py"
    if entry.exists():
        files.append(entry)
    for sub in ("core", "sources", "extract", "report"):
        files.extend(sorted((root / sub).glob("*.py")))
    files.append(root / "sampling.py")
    files.append(root / "cues.py")
    files.append(root / "identity.py")
    h = hashlib.sha256()
    for path in files:
        if not path.exists():
            continue
        h.update(path.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def _priority(impact: ImpactType) -> int:
    try:
        return IMPACT_PRIORITY.index(impact)
    except ValueError:
        return len(IMPACT_PRIORITY)


def _aggregate_judgments(
    judgments: List[NatureJudgment], quotes: List[Quote], text_status: TextStatus
) -> Tuple[ImpactType, Polarity, ConfidenceLevel]:
    accepted = [j for j in judgments if j.status.value == "accepted"]
    # Phase 2a.1：off_topic 等 needs_review 判断仍要作为 primary 输出，
    # 但不能进入 positive 分子。
    considered = [
        j
        for j in judgments
        if j.status.value in ("accepted", "needs_review")
    ]
    if not considered:
        return ImpactType.other, Polarity.unclear, ConfidenceLevel.low
    primary = sorted(considered, key=lambda j: _priority(j.impact_type))[0].impact_type
    if not accepted:
        # 只有 needs_review，没有 accepted：保留 primary，但 polarity 不升级。
        return primary, Polarity.unclear, ConfidenceLevel.low

    positives = [j for j in accepted if j.polarity == Polarity.positive]
    negatives = [j for j in accepted if j.polarity == Polarity.negative]
    neutrals = [j for j in accepted if j.polarity == Polarity.neutral]

    if positives and negatives:
        polarity = Polarity.mixed
    elif positives:
        polarity = Polarity.positive
    elif negatives:
        polarity = Polarity.negative
    elif neutrals:
        polarity = Polarity.neutral
    else:
        polarity = Polarity.unclear

    # 硬不变量：positive 只能来自 fulltext_located + exact/fuzzy quote。
    has_fulltext_quote = any(
        q.location_status in (LocationStatus.fulltext_exact, LocationStatus.fulltext_fuzzy)
        for q in quotes
    )
    if polarity in (Polarity.positive, Polarity.mixed) and not (
        text_status == TextStatus.fulltext_located and has_fulltext_quote
    ):
        polarity = Polarity.negative if negatives else (
            Polarity.neutral if neutrals else Polarity.unclear
        )
        for j in positives:
            j.polarity = Polarity.unclear
            j.status = j.status.__class__.needs_review
            j.rationale = (j.rationale + " 已降级：缺少全文 exact/fuzzy quote。").strip()

    exact = any(q.location_status == LocationStatus.fulltext_exact for q in quotes)
    fuzzy = any(q.location_status == LocationStatus.fulltext_fuzzy for q in quotes)
    strong = any(
        j.impact_type
        not in (ImpactType.background_mention, ImpactType.other, ImpactType.self_citation)
        for j in accepted
    )
    if exact and strong:
        confidence = ConfidenceLevel.high
    elif exact or fuzzy:
        confidence = ConfidenceLevel.medium
    else:
        confidence = ConfidenceLevel.low
    return primary, polarity, confidence


def _identity(
    store: CacheStore,
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
    logger,
) -> Tuple[Optional[PrimaryIdentity], ConfidenceLevel]:
    """Phase 2a：ORCID API 姓名 + 机构才 verified；其余 partial/unverified。

    身份与 polarity 正交：这里只返回身份，不参与性质判断。
    """
    return resolve_identity(store, oa_work, citing, log=logger)


def _context_quote(context: str, qid: str, aliases: List[str]) -> Quote:
    text = context.strip()
    location_type = LocationType.body
    lower = text.lower()
    if lower.startswith("table") or lower.startswith("tab."):
        location_type = LocationType.table
    elif lower.startswith("figure") or lower.startswith("fig."):
        location_type = LocationType.caption
    return Quote(
        quote_id=qid,
        text=text,
        span=(0, len(text)),
        location_status=LocationStatus.context_only,
        location_type=location_type,
        section="",
        page=None,
        block_id="",
        matched_by="S2 context",
    )


def _classify_quotes(
    quotes: List[Quote],
    work: Dict[str, Any],
    citing: Dict[str, Any],
    *,
    off_topic_keywords: List[str] = None,
) -> List[NatureJudgment]:
    judgments: List[NatureJudgment] = []
    for quote in quotes:
        result = classify(
            quote.text,
            work_aliases=list(work.get("aliases") or [work.get("title", "")]),
            citing_authors=s2_mod.author_names(citing),
            work_authors=list(work.get("authors") or []),
            work_kind=str(work.get("kind") or ""),
            citing_title=str(citing.get("title") or ""),
            citing_venue=str(citing.get("venue") or ""),
            field_keywords=list(work.get("field_keywords") or []),
            off_topic_keywords=off_topic_keywords,
        )
        judgments.append(
            NatureJudgment(
                impact_type=result["impact_type"],
                polarity=result["polarity"],
                quote_id=quote.quote_id,
                span=quote.span,
                signal_refs=result.get("signal_refs") or [],
                rule_id=result.get("rule_id", ""),
                judged_by="rule",
                evidence_confidence=result["evidence_confidence"],
                status=(
                    JudgmentStatus.needs_review
                    if result.get("needs_review")
                    else JudgmentStatus.accepted
                ),
                rationale=result.get("rationale", ""),
            )
        )
    return judgments


# ---------------------------------------------------------------------------
# main run
# ---------------------------------------------------------------------------

def run(
    *,
    config_path: Path = DEFAULT_CONFIG,
    out_dir: Path = DEFAULT_OUT,
    allow_network: bool = True,
    cache_dirs: Optional[List[Path]] = None,
) -> Dict[str, Any]:
    config_path = Path(config_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cfg = json.loads(config_path.read_text(encoding="utf-8"))
    spec_version = str(cfg.get("spec_version") or SPEC_VERSION)
    phase_label = str(cfg.get("phase") or "phase2a")
    phase_display = str(
        cfg.get("phase_display")
        or ("Phase 2a.1" if phase_label == "phase2a1" else phase_label)
    )

    started_at = now_iso()
    now = datetime.now().astimezone()
    run_id_value = run_id(now, cfg["scholar"]["name"])
    run_log_path = out_dir / "run_log.jsonl"
    run_log_path.write_text("", encoding="utf-8")
    logger = lambda event, **fields: _log(run_log_path, event, run_id=run_id_value, **fields)

    cache_cfg = cfg.get("cache") or {}
    v3_cache = ROOT / (cache_cfg.get("v3") or "cache")
    demo_cache = ROOT / (cache_cfg.get("demo") or "../scholar_cite_agent_v2/cache")
    if not demo_cache.exists():
        demo_cache = None
    if cache_dirs is not None:
        demo_cache = Path(cache_dirs[0]) if cache_dirs else None

    scope = cfg.get("scope") or {}
    freeze_cfg = scope.get("freeze_selection") or cfg.get("freeze_selection") or ""
    freeze_path = (ROOT / freeze_cfg) if freeze_cfg else None
    frozen_by_work, frozen_strata = (
        _load_frozen_selection(freeze_path) if freeze_path else ({}, {})
    )
    baseline_cfg = (
        scope.get("baseline_evidence") or cfg.get("baseline_evidence") or ""
    )
    baseline_path = (ROOT / baseline_cfg) if baseline_cfg else None
    baseline_rows = _load_baseline_rows(baseline_path) if baseline_path else []
    off_topic_keywords = list(cfg.get("off_topic_keywords") or [])
    store = CacheStore(
        v3_dir=v3_cache,
        demo_dir=demo_cache,
        log=logger,
        allow_network=allow_network,
        mailto=scope.get("openalex_mailto", "citation-demo@example.com"),
        s2_min_interval_sec=float(scope.get("s2_min_interval_sec", 3.0)),
        openalex_min_interval_sec=float(scope.get("openalex_min_interval_sec", 0.2)),
        max_fulltext_downloads=int(scope.get("max_fulltext_downloads", 30)),
    )

    decisions: List[Dict[str, Any]] = []
    frames: List[Dict[str, Any]] = []
    screen_rows: List[Dict[str, Any]] = []
    evidence_rows: List[EvidenceRow] = []
    work_reports: List[Dict[str, Any]] = []
    work_failures: List[str] = []
    ev_index = 0
    decision_index = 0
    openalex_degraded = False

    def add_decision(**fields: Any) -> Dict[str, Any]:
        nonlocal decision_index
        decision_index += 1
        decision = {
            "decision_id": f"D{decision_index:03d}",
            "run_id": run_id_value,
            **fields,
        }
        decisions.append(decision)
        return decision

    logger("run_started", spec_version=spec_version, config=str(config_path))
    if freeze_path:
        add_decision(
            stage="sampling",
            trigger="freeze_selection",
            candidates=str(freeze_path),
            rule=(
                "Phase 2a.1 只审计分类器：冻结 2a 的 paper_group_id 与层标签，"
                "不重抽；采样 cue 池 N_h 仍按 0.3.1 重算。"
            ),
            chosen="frozen_sample",
            confidence="high",
            reversible=True,
            evidence_refs=[str(freeze_path)],
        )

    for work_index, work in enumerate(cfg.get("works") or [], start=1):
        work_key = work.get("work_key") or f"W{work_index}"
        wid = work_id(
            doi=work.get("doi", ""),
            arxiv=work.get("arxiv", ""),
            title=work.get("title", ""),
            year=work.get("year"),
        )
        work["work_id"] = wid
        frame_id = f"F_{work_key}"
        logger("work_started", work_id=wid, work_key=work_key, title=work.get("title", ""))

        try:
            cit = s2_mod.citations(store, work)
            if not cit.entries:
                raise RuntimeError(
                    "no_citations_found: " + "; ".join(cit.errors[-3:])
                )
            logger(
                "source_loaded",
                source="s2",
                work_id=wid,
                route=cit.route,
                entries=len(cit.entries),
            )

            frame, rows, frame_meta, frame_decisions = build_frame_v2a(
                work,
                cit.entries,
                frame_id=frame_id,
                cap=int(scope.get("cap", 200)),
                year_from=scope.get("year_from"),
                year_to=scope.get("year_to"),
                aliases=list(work.get("aliases") or []),
            )
            frame["retrieved_at"] = now_iso()
            frames.append(frame)
            screen_rows.extend(rows)
            for dec in frame_decisions:
                add_decision(
                    stage=dec["stage"],
                    trigger=dec["trigger"],
                    candidates=dec["candidates"],
                    rule=dec["rule"],
                    chosen=dec["chosen"],
                    confidence=dec["confidence"],
                    reversible=dec["reversible"],
                    evidence_refs=dec["evidence_refs"],
                )

            stratification = stratify_v2a(rows)
            quotas = {
                stratum: int((scope.get("quotas") or {}).get(stratum, 0))
                for stratum in STRATA
            }
            selected, sampling_info, sampling_decisions = select_rows_v2a(
                rows,
                quotas=quotas,
                seed=int(scope.get("random_seed", 20261209)),
                work_key=work_key,
                frozen_pgids=frozen_by_work.get(wid),
                frozen_strata=frozen_strata,
            )
            for dec in sampling_decisions:
                add_decision(
                    stage=dec["stage"],
                    trigger=dec["trigger"],
                    candidates=dec["candidates"],
                    rule=dec["rule"],
                    chosen=dec["chosen"],
                    confidence=dec["confidence"],
                    reversible=dec["reversible"],
                    evidence_refs=dec["evidence_refs"],
                )
            logger(
                "sample_selected",
                work_id=wid,
                selected=len(selected),
                pool_sizes=sampling_info["pool_sizes"],
                empty_stratum=sampling_info["empty_stratum"],
            )

            entry_by_pgid = {}
            for entry in cit.entries[: int(scope.get("cap", 200))]:
                paper = entry.get("citingPaper") or {}
                external = paper.get("externalIds") or {}
                pgid = paper_group_id(
                    doi=(external.get("DOI") or ""),
                    arxiv=(external.get("ArXiv") or ""),
                    s2=(paper.get("paperId") or ""),
                    title=(paper.get("title") or ""),
                    year=paper.get("year"),
                    first_author=(
                        ((paper.get("authors") or [{}])[0].get("name") or "")
                        if paper.get("authors")
                        else ""
                    ),
                )
                entry_by_pgid.setdefault(pgid, entry)

            work_rows: List[EvidenceRow] = []
            located_count = 0
            unavailable_count = 0
            for row in selected:
                entry = entry_by_pgid.get(row["paper_group_id"])
                if not entry:
                    row["status"] = "unreachable"
                    row["exclusion_reason"] = "no_s2_entry"
                    continue
                citing = s2_mod.citing_paper(entry)
                title = (citing.get("title") or row.get("title") or "").strip()
                doi = s2_mod.doi(entry)
                arxiv = s2_mod.arxiv_id(entry)
                oa_work = None
                oa_refs: List[str] = []
                if not openalex_degraded:
                    try:
                        oa_work, oa_meta, oa_refs = oa_mod.work_for_citing(
                            store,
                            doi=doi,
                            title=title,
                            year=citing.get("year"),
                        )
                        if not oa_work and not openalex_degraded:
                            oa_429 = (
                                store.stats.get("by_source", {})
                                .get("openalex", {})
                                .get("429", 0)
                            )
                            if oa_429:
                                openalex_degraded = True
                                logger(
                                    "openalex_degraded",
                                    reason="429",
                                    count=oa_429,
                                )
                                add_decision(
                                    stage="identity",
                                    trigger="openalex_rate_limited",
                                    candidates=title,
                                    rule="OpenAlex 429 后降级为 S2 作者名单；身份置信度记 low",
                                    chosen="s2_only",
                                    confidence="low",
                                    reversible=True,
                                    evidence_refs=[row["paper_group_id"]],
                                )
                        if oa_work:
                            row["first_author"], row["last_author"] = oa_mod.first_last(oa_work)
                            row["corresponding_authors"] = oa_mod.corresponding_authors(oa_work)
                            row["oa_status"] = oa_mod.oa_status(
                                oa_work, fallback_pdf=s2_mod.oa_pdf(entry)
                            )
                            if oa_mod.arxiv_id(oa_work) and not row.get("arxiv"):
                                row["arxiv"] = oa_mod.arxiv_id(oa_work)
                    except Exception as exc:  # noqa: BLE001
                        if "429" in str(exc) or "rate" in str(exc).lower():
                            openalex_degraded = True
                        logger("openalex_degraded", error=f"{type(exc).__name__}: {exc}")
                        add_decision(
                            stage="identity",
                            trigger="openalex_unavailable",
                            candidates=title,
                            rule="降级为 S2 作者名单；身份置信度记 low",
                            chosen="s2_only",
                            confidence="low",
                            reversible=True,
                            evidence_refs=[row["paper_group_id"]],
                        )

                ft = fulltext_mod.fetch_fulltext(
                    store, work, oa_work, entry, log=logger
                )
                contexts = s2_mod.contexts(entry)
                quotes: List[Quote] = []
                if ft.ok:
                    temp_eid = evidence_id(ev_index + 1)
                    quotes = extract_quotes(
                        ft.blocks,
                        contexts,
                        list(work.get("aliases") or []),
                        quote_id_prefix=temp_eid,
                        max_quotes=3,
                    )
                    if quotes:
                        logger(
                            "quote_located",
                            evidence_id=temp_eid,
                            location_status=_enum_value(quotes[0].location_status),
                            section=quotes[0].section,
                            page=quotes[0].page,
                            url=ft.url,
                        )
                    else:
                        logger(
                            "quote_not_located",
                            evidence_id=temp_eid,
                            url=ft.url,
                            contexts=len(contexts),
                        )
                else:
                    unavailable_count += 1
                    logger(
                        "fulltext_unavailable",
                        paper_group_id=row["paper_group_id"],
                        errors=ft.errors[:2],
                    )

                # 没有全文 quote 时，保留 S2 context 作为 context_only。
                if not quotes and contexts:
                    quotes = [
                        _context_quote(
                            contexts[0],
                            quote_id(evidence_id(ev_index + 1), 1),
                            list(work.get("aliases") or []),
                        )
                    ]

                identity, id_conf = _identity(store, oa_work, citing, logger)

                record_kind = RecordKind.evidence if ft.ok else RecordKind.citation_only
                judgments: List[NatureJudgment] = []
                if ft.ok and any(
                    q.location_status
                    in (LocationStatus.fulltext_exact, LocationStatus.fulltext_fuzzy)
                    for q in quotes
                ):
                    judgments = _classify_quotes(
                        quotes,
                        work,
                        citing,
                        off_topic_keywords=off_topic_keywords or None,
                    )
                    text_status = TextStatus.fulltext_located
                elif quotes:
                    # 有全文但未定位，或只有 S2 context：只能 context_only。
                    judgments = [
                        NatureJudgment(
                            impact_type=ImpactType.background_mention,
                            polarity=Polarity.neutral,
                            quote_id=quotes[0].quote_id,
                            span=quotes[0].span,
                            signal_refs=["context_only"],
                            rule_id="phase1.rule.v2:context_only",
                            judged_by="rule",
                            evidence_confidence=ConfidenceLevel.low,
                            status=JudgmentStatus.accepted,
                            rationale="只有 S2 上下文或全文未定位，不能支撑正向判断。",
                        )
                    ]
                    text_status = (
                        TextStatus.fulltext_not_located if ft.ok else TextStatus.context_only
                    )
                else:
                    text_status = TextStatus.no_context_no_fulltext

                primary_impact, polarity, ev_conf = _aggregate_judgments(
                    judgments, quotes, text_status
                )
                if record_kind == RecordKind.citation_only:
                    # citation_only 不进入正向分子；仍保留背景/未判定。
                    primary_impact = (
                        ImpactType.background_mention if contexts else ImpactType.other
                    )
                    polarity = Polarity.unclear
                    ev_conf = ConfidenceLevel.low
                    judgments = []
                    quotes = quotes if contexts else []
                    text_status = (
                        TextStatus.context_only if contexts else TextStatus.no_context_no_fulltext
                    )

                if any(
                    q.location_status
                    in (LocationStatus.fulltext_exact, LocationStatus.fulltext_fuzzy)
                    for q in quotes
                ):
                    located_count += 1

                ev_index += 1
                eid = evidence_id(ev_index)
                # quote_id 需要与最终 evidence_id 对齐。
                for i, quote in enumerate(quotes, start=1):
                    quote.quote_id = quote_id(eid, i)
                for judgment, quote in zip(judgments, quotes):
                    judgment.quote_id = quote.quote_id
                    judgment.span = quote.span

                version_reads: List[VersionRead] = []
                if ft.ok:
                    meta = ft.meta or {}
                    version_reads.append(
                        VersionRead(
                            url=ft.url,
                            format=ft.format,
                            fetched_at=meta.get("fetched_at") or now_iso(),
                            content_sha256=meta.get("sha256", ""),
                            status=meta.get("status"),
                        )
                    )

                citing_ref = {
                    "paper_group_id": row["paper_group_id"],
                    "title": title,
                    "year": int(citing.get("year") or row.get("year") or 0),
                    "venue": citing.get("venue") or "",
                    "authors": s2_mod.author_names(entry),
                    "doi": doi,
                }
                external_ids = {
                    "doi": doi,
                    "arxiv": arxiv,
                    "s2": s2_mod.s2_paper_id(entry),
                    "openalex": (oa_work or {}).get("id", ""),
                }
                sources = [ft.url] if ft.url else []
                if s2_mod.paper_url(s2_mod.s2_paper_id(entry)):
                    sources.append(s2_mod.paper_url(s2_mod.s2_paper_id(entry)))
                if (oa_work or {}).get("id"):
                    sources.append(oa_work["id"])
                if identity:
                    sources.extend(identity.sources)
                cache_refs = [x for x in [ft.cache_ref] + oa_refs if x]

                evidence_row = EvidenceRow(
                    evidence_id=eid,
                    work_id=wid,
                    citing_ref=citing_ref,
                    record_kind=record_kind,
                    external_ids=external_ids,
                    quotes=quotes,
                    version_reads=version_reads,
                    nature_judgments=judgments if record_kind == RecordKind.evidence else [],
                    primary_impact_type=primary_impact,
                    polarity=polarity,
                    text_status=text_status,
                    primary_identity=identity,
                    prestige_matches=[],
                    evidence_confidence=ev_conf,
                    identity_confidence=id_conf,
                    manual_override=None,
                    sources=[s for s in sources if s],
                    cache_refs=cache_refs,
                    decision_ref=f"D_{work_key}_sampling",
                    claim=(
                        f"{title} 在 {quotes[0].section if quotes and quotes[0].section else '（未定位章节）'}"
                        f"出现 {(work.get('aliases') or [work.get('title', '目标')])[0]} 的 {_enum_value(primary_impact)} 引用。"
                        if quotes
                        else f"{title} 在 S2 被引框中引用 {(work.get('aliases') or [work.get('title', '目标')])[0]}，本次没有可回查全文。"
                    ),
                    non_claim=(
                        "不能证明该论文对目标工作的整体评价；身份核验只覆盖作者名单；"
                        "结论只代表 S2 框内样本，不代表全部引用。"
                    ),
                )

                # 最后一道保险：不合法就降级为 citation_only，不硬造正向。
                try:
                    validate(evidence_row)
                except ValidationError as exc:
                    logger(
                        "evidence_downgraded",
                        evidence_id=eid,
                        error=str(exc),
                    )
                    evidence_row.record_kind = RecordKind.citation_only
                    evidence_row.nature_judgments = []
                    evidence_row.polarity = Polarity.unclear
                    evidence_row.text_status = (
                        TextStatus.context_only
                        if evidence_row.quotes
                        else TextStatus.no_context_no_fulltext
                    )
                    evidence_row.evidence_confidence = ConfidenceLevel.low
                    validate(evidence_row)

                add_decision(
                    stage="evidence",
                    trigger="sampling_selected",
                    candidates=row["paper_group_id"],
                    rule="按分层配额抽样；全文不可得时保留 citation_only",
                    chosen=eid,
                    confidence="high" if ft.ok else "low",
                    reversible=True,
                    evidence_refs=[eid, row["paper_group_id"]],
                )
                work_rows.append(evidence_row)
                row["status"] = (
                    "evidence_created"
                    if evidence_row.record_kind == RecordKind.evidence
                    else "deep_read"
                )
                logger(
                    "evidence_validated",
                    evidence_id=eid,
                    work_id=wid,
                    record_kind=_enum_value(evidence_row.record_kind),
                    polarity=_enum_value(evidence_row.polarity),
                    text_status=_enum_value(evidence_row.text_status),
                    quotes=len(evidence_row.quotes),
                )

            frame["N_unreachable"] = sum(
                1 for r in rows if r["status"] == "unreachable"
            )
            frame["fulltext_unavailable"] = unavailable_count
            evidence_rows.extend(work_rows)

            evidence_by_pgid = {
                r.citing_ref.get("paper_group_id"): r for r in work_rows
            }
            stratum_stats: Dict[str, Dict[str, int]] = {}
            for stratum in STRATA:
                selected_h = [r for r in selected if r["stratum"] == stratum]
                rows_h = [
                    evidence_by_pgid[r["paper_group_id"]]
                    for r in selected_h
                    if r["paper_group_id"] in evidence_by_pgid
                ]
                stratum_stats[stratum] = {
                    "N_h": int(sampling_info["N_h"].get(stratum, 0)),
                    "n_h": int(sampling_info["selected_by_pool"].get(stratum, 0)),
                    "positive": sum(
                        1 for r in rows_h if r.polarity == Polarity.positive
                    ),
                    "unknown": sum(
                        1
                        for r in rows_h
                        if r.text_status
                        in (
                            TextStatus.no_context_no_fulltext,
                            TextStatus.context_only,
                            TextStatus.fulltext_not_located,
                        )
                    ),
                    "evidence": len(rows_h),
                }

            work_reports.append(
                {
                    "work": {k: v for k, v in work.items() if k != "authors"},
                    "frame": frame,
                    "sampling": {
                        **sampling_info,
                        "stratification": stratification,
                        "stratum_stats": stratum_stats,
                        "frame_meta": frame_meta,
                    },
                    "stratum_stats": stratum_stats,
                    "counts": {
                        "selected": len(selected),
                        "located": located_count,
                        "positive": sum(
                            1 for r in work_rows if r.polarity == Polarity.positive
                        ),
                        "mixed": sum(
                            1 for r in work_rows if r.polarity == Polarity.mixed
                        ),
                        "background": sum(
                            1
                            for r in work_rows
                            if r.primary_impact_type == ImpactType.background_mention
                        ),
                        "unknown": sum(
                            1
                            for r in work_rows
                            if r.text_status
                            in (
                                TextStatus.no_context_no_fulltext,
                                TextStatus.context_only,
                                TextStatus.fulltext_not_located,
                            )
                        ),
                        "fulltext_unavailable": unavailable_count,
                    },
                    "evidence_ids": [r.evidence_id for r in work_rows],
                }
            )
            if cit.route != "DOI":
                add_decision(
                    stage="source",
                    trigger="primary_route_unavailable",
                    candidates=work.get("doi", ""),
                    rule="S2 DOI → arXiv → title 降级",
                    chosen=cit.route,
                    confidence="medium",
                    reversible=True,
                    evidence_refs=[work_key],
                )
            logger(
                "work_finished",
                work_id=wid,
                work_key=work_key,
                selected=len(selected),
                located=located_count,
                positive=work_reports[-1]["counts"]["positive"],
            )

        except Exception as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
            work_failures.append(f"{work_key}: {message}")
            logger("work_failed", work_key=work_key, error=message)
            add_decision(
                stage="work",
                trigger="work_failed",
                candidates=work_key,
                rule="单篇失败不拖垮整次运行；记失败状态",
                chosen="continue",
                confidence="high",
                reversible=True,
                evidence_refs=[work_key],
            )
            work_reports.append(
                {
                    "work": {k: v for k, v in work.items() if k != "authors"},
                    "frame": {
                        "frame_id": frame_id,
                        "work_id": wid,
                        "source": "semantic_scholar",
                        "N_source_reported": 0,
                        "cap": int(scope.get("cap", 200)),
                        "N_frame": 0,
                        "N_after_exclusion": 0,
                        "N_unreachable": 0,
                        "truncated": False,
                        "retrieved_at": now_iso(),
                    },
                    "sampling": {},
                    "stratum_stats": {},
                    "counts": {
                        "selected": 0,
                        "located": 0,
                        "positive": 0,
                        "mixed": 0,
                        "background": 0,
                        "unknown": 0,
                    },
                    "evidence_ids": [],
                    "error": message,
                }
            )

    ended_at = now_iso()
    counts = evidence_counts(evidence_rows) if evidence_rows else {
        "evidence_count": 0,
        "quote_count": 0,
        "positive_count": 0,
        "fulltext_located_count": 0,
        "fulltext_exact_count": 0,
        "fulltext_fuzzy_count": 0,
        "evidence_record_count": 0,
        "citation_only_count": 0,
    }
    screen_status_counts: Dict[str, int] = {}
    for row in screen_rows:
        screen_status_counts[row["status"]] = screen_status_counts.get(row["status"], 0) + 1

    identity_status_counts: Dict[str, int] = {}
    for row in evidence_rows:
        status = (
            row.primary_identity.status.value
            if row.primary_identity is not None
            else "none"
        )
        identity_status_counts[status] = identity_status_counts.get(status, 0) + 1

    counts.update(
        {
            "screen_row_count": len(screen_rows),
            "selected_count": sum(1 for r in screen_rows if r["status"] in ("selected", "deep_read", "evidence_created")),
            "frame_count": len(frames),
            "work_count": len(cfg.get("works") or []),
            "background_count": sum(
                1
                for r in evidence_rows
                if r.primary_impact_type == ImpactType.background_mention
            ),
            "mixed_count": sum(
                1 for r in evidence_rows if r.polarity == Polarity.mixed
            ),
            "verified_count": identity_status_counts.get("verified", 0)
            + identity_status_counts.get("verified_manual", 0),
            "partial_count": identity_status_counts.get("partial", 0),
            "unverified_count": identity_status_counts.get("unverified", 0)
            + identity_status_counts.get("openalex_only", 0)
            + identity_status_counts.get("s2_only", 0),
            "cache_hits": store.stats["cache_hits"],
            "network_requests": store.stats["network_requests"],
            "retries": store.stats["retries"],
            "rate_limited": store.stats["rate_limited"],
            "fulltext_downloads": store.stats["fulltext_downloads"],
        }
    )

    phase1_comparison = _phase1_comparison(
        ROOT / "out" / "phase1" / "evidence.json", evidence_rows
    )
    current_dicts = [r.to_dict() for r in evidence_rows]
    audit = (
        _build_audit(baseline_rows, current_dicts) if baseline_rows else None
    )

    evidence_doc = {
        "schema_version": spec_version,
        "phase": phase_label,
        "run_id": run_id_value,
        "generated_at": ended_at,
        "scholar": cfg.get("scholar") or {},
        "works": work_reports,
        "evidence_rows": [r.to_dict() for r in evidence_rows],
        "counts": counts,
        "identity_status_counts": identity_status_counts,
        "phase1_comparison": phase1_comparison,
        "phase2a_comparison": audit,
        "cache_stats": store.stats,
        "decisions": decisions,
    }
    evidence_path = out_dir / "evidence.json"
    _write_json(evidence_path, evidence_doc)

    screen_path = out_dir / "screen_rows.json"
    _write_json(
        screen_path,
        {
            "schema_version": spec_version,
            "run_id": run_id_value,
            "rows": [_strip_private(r) for r in screen_rows],
            "status_counts": screen_status_counts,
        },
    )

    frames_path = out_dir / "frames.json"
    _write_json(
        frames_path,
        {
            "schema_version": spec_version,
            "run_id": run_id_value,
            "frames": frames,
            "decisions": decisions,
            "work_reports": [
                {
                    "work_key": (wr.get("work") or {}).get("work_key"),
                    "frame_id": (wr.get("frame") or {}).get("frame_id"),
                    "sampling": wr.get("sampling"),
                    "counts": wr.get("counts"),
                }
                for wr in work_reports
            ],
        },
    )

    exit_status = "success"
    if not evidence_rows:
        exit_status = "failed"
    elif work_failures:
        exit_status = "partial"

    manifest = {
        "run_id": run_id_value,
        "spec_version": spec_version,
        "phase": phase_label,
        "input_hash": _config_hash(cfg),
        "code_sha": code_sha_phase2a(ROOT),
        "started_at": started_at,
        "ended_at": ended_at,
        "exit_status": exit_status,
        "counts": counts,
        "outputs": {
            "evidence": str(evidence_path),
            "screen_rows": str(screen_path),
            "frames": str(frames_path),
            "report": str(out_dir / "report.html"),
            "run_log": str(run_log_path),
        },
        "notes": (
            f"{phase_label} 单学者 3 篇代表作；S2 主抓被引/contexts，OpenAlex 主抓作者/机构，"
            "ORCID API 主抓姓名/机构；cache-first；四层抽样 "
            "prestige/cue_context/coverage/random；prestige 为空；"
            "不接 roster/声望；不调用 LLM；G1/G2/G3 未做。"
            + (" 审计轮冻结 2a 样本。" if frozen_by_work else "")
            + (" 失败：" + " | ".join(work_failures) if work_failures else "")
        ),
        "cache_stats": store.stats,
        "work_failures": work_failures,
    }
    validate(RunManifest(
        run_id=manifest["run_id"],
        spec_version=manifest["spec_version"],
        input_hash=manifest["input_hash"],
        code_sha=manifest["code_sha"],
        started_at=manifest["started_at"],
        ended_at=manifest["ended_at"],
        exit_status=manifest["exit_status"],
        counts=manifest["counts"],
        outputs=manifest["outputs"],
        notes=manifest["notes"],
    ))
    _write_json(out_dir / "run_manifest.json", manifest)

    report_html = render_report(
        scholar=cfg.get("scholar") or {},
        work_reports=work_reports,
        evidence_rows=evidence_rows,
        screen_rows=[_strip_private(r) for r in screen_rows],
        manifest=manifest,
        cache_stats=store.stats,
        decisions=decisions,
        phase1_comparison=phase1_comparison,
        phase_label=phase_display,
        audit=audit,
    )
    (out_dir / "report.html").write_text(report_html, encoding="utf-8")

    logger("run_finished", exit_status=exit_status, counts=counts)
    return {
        "manifest": manifest,
        "evidence": evidence_doc,
        "screen_rows": [_strip_private(r) for r in screen_rows],
        "frames": frames,
        "work_reports": work_reports,
        "paths": manifest["outputs"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2a pipeline")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--offline", action="store_true", help="只读缓存，不联网")
    args = parser.parse_args(argv)
    result = run(
        config_path=Path(args.config),
        out_dir=Path(args.out_dir),
        allow_network=not args.offline,
    )
    print(f"run_id: {result['manifest']['run_id']}")
    print(f"exit_status: {result['manifest']['exit_status']}")
    print(
        "counts: "
        + ", ".join(f"{k}={v}" for k, v in result["manifest"]["counts"].items())
    )
    for name, path in result["paths"].items():
        print(f"{name}: {path}")
    return 0 if result["manifest"]["exit_status"] in ("success", "partial") else 1


if __name__ == "__main__":
    sys.exit(main())
