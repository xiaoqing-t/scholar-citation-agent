"""Direct LLM classification of the already-located evidence set.

This is the system-output path used for the final demo. It does NOT read the
audit labels. The only inputs are the located evidence rows, their quotes, the
target work metadata, and the citing paper metadata.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dual_review import compare, save as save_review
from llm.classify import rule_fallback  # noqa: E402
from llm.client import LLMClient  # noqa: E402
from llm.evidence_classify import classify_evidence  # noqa: E402
from report.render_standard import write_reports  # noqa: E402

SRC = ROOT / "out" / "phaseF_final"
OUT = ROOT / "out" / "phaseG_llm"
SCHOLARS = ("kaiyu",)
PROGRESS_PATH: Path | None = None
_PROGRESS_LOCK = threading.Lock()


def emit(event: str, **fields: Any) -> None:
    """Append one progress event for the local live server."""
    if PROGRESS_PATH is None:
        return
    record = {"ts": round(time.time(), 3), "event": event, **fields}
    with _PROGRESS_LOCK:
        PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(PROGRESS_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def read_json(path: Path, default: Any = None) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def counts(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "evidence_count": len(rows),
        "fulltext_located_count": sum(r.get("text_status") == "fulltext_located" for r in rows),
        "context_only_count": sum(r.get("text_status") == "context_only" for r in rows),
        "not_cited_count": sum(r.get("text_status") == "not_cited" for r in rows),
        "marker_exact_count": sum(r.get("location_method") == "marker" for r in rows),
        "marker_fuzzy_count": sum(str(r.get("location_method") or "").startswith("marker_fuzzy") for r in rows),
        "alias_fallback_count": sum(r.get("location_method") == "alias" for r in rows),
        "marker_search_failed_count": sum(r.get("location_method") == "failed" for r in rows),
        "marker_vs_alias_conflict_count": sum(bool(r.get("marker_vs_alias_conflict")) for r in rows),
        "positive_count": sum(r.get("polarity") == "positive" for r in rows),
        "neutral_count": sum(r.get("polarity") == "neutral" for r in rows),
        "negative_count": sum(r.get("polarity") == "negative" for r in rows),
        "mixed_count": sum(r.get("polarity") == "mixed" for r in rows),
        "unclear_count": sum(r.get("polarity") == "unclear" for r in rows),
        "llm_mode": dict(Counter(r.get("llm_mode") for r in rows)),
        "llm_vs_rule": dict(Counter(r.get("llm_vs_rule") for r in rows)),
        "identity_status": dict(Counter((r.get("primary_identity") or {}).get("status") for r in rows)),
    }


def classify_row(
    row: Dict[str, Any],
    target: Dict[str, Any],
    client: LLMClient,
) -> Dict[str, Any]:
    """Return a shallow copy with a direct LLM label; never read audit labels."""
    row = json.loads(json.dumps(row, ensure_ascii=False))
    if not row.get("quotes"):
        return row
    result = classify_evidence(row=row, target=target, client=client)
    judgment = result.get("judgment")
    if not judgment:
        # Keep the deterministic rule as an explicit fallback, not an
        # audited label. A positive fallback is marked needs_review.
        quote0 = (row.get("quotes") or [{}])[0]
        rule = rule_fallback(
            str(quote0.get("text") or ""),
            quote_id=str(quote0.get("quote_id") or ""),
            work_aliases=list(target.get("aliases") or []),
            work_kind=str(target.get("kind") or target.get("type") or ""),
            citing_authors=list((row.get("citing_ref") or {}).get("authors") or []),
            citing_title=str((row.get("citing_ref") or {}).get("title") or ""),
            citing_venue=str((row.get("citing_ref") or {}).get("venue") or ""),
            field_keywords=list(target.get("field_keywords") or []),
        )
        row["llm_mode"] = "fallback"
        row["judged_by"] = "rule"
        row["llm_vs_rule"] = "fallback"
        row["llm_error"] = result.get("error") or "empty_judgment"
        row["polarity"] = rule.get("polarity") or "unclear"
        row["primary_impact_type"] = rule.get("impact_type") or "unclear"
        row["resource_kind"] = rule.get("resource_kind") or "na"
        row["nature_judgments"] = [{**rule, "judged_by": "rule"}]
        row["needs_review"] = True
        return row

    # Put the selected quote first and make it the visible primary evidence.
    quotes = list(row.get("quotes") or [])
    selected_id = str(judgment.get("quote_id") or "")
    idx = next(
        (i for i, q in enumerate(quotes) if str(q.get("quote_id") or "") == selected_id),
        0,
    )
    if idx:
        quotes.insert(0, quotes.pop(idx))
    for i, quote in enumerate(quotes):
        quote["is_primary"] = i == 0
    row["quotes"] = quotes

    rule = rule_fallback(
        str((quotes[0] or {}).get("text") or ""),
        quote_id=str((quotes[0] or {}).get("quote_id") or ""),
        work_aliases=list(target.get("aliases") or []),
        work_kind=str(target.get("kind") or target.get("type") or ""),
        citing_authors=list((row.get("citing_ref") or {}).get("authors") or []),
        citing_title=str((row.get("citing_ref") or {}).get("title") or ""),
        citing_venue=str((row.get("citing_ref") or {}).get("venue") or ""),
        field_keywords=list(target.get("field_keywords") or []),
    )
    row["nature_judgments"] = [judgment]
    row["llm_judgment"] = judgment
    row["rule_judgment"] = rule
    row["primary_impact_type"] = judgment.get("impact_type")
    row["polarity"] = judgment.get("polarity")
    row["resource_kind"] = judgment.get("resource_kind") or "na"
    row["llm_mode"] = "llm"
    row["judged_by"] = "llm"
    row["llm_vs_rule"] = (
        "agree" if judgment.get("impact_type") == rule.get("impact_type") else "disagree"
    )
    row["llm_error"] = ""
    row["evidence_confidence"] = judgment.get("confidence") or "low"
    row["needs_review"] = bool(
        row.get("text_status") == "context_only"
        or judgment.get("needs_review")
        or judgment.get("confidence") == "low"
    )
    row["llm_prompt_sha256"] = result.get("prompt_sha256") or ""
    row["model_version"] = result.get("model") or ""
    return row


def build_scholar(
    scholar: str, client: LLMClient, out_root: Path = OUT
) -> Dict[str, Any]:
    src = SRC / scholar
    out = out_root / scholar
    out.mkdir(parents=True, exist_ok=True)
    emit("stage", stage="identity", status="start", scholar=scholar)
    config = read_json(src / "config_auto.json", {}) or {}
    target_by_key = {w["work_key"]: w for w in config.get("seed_works") or []}
    emit(
        "stage",
        stage="identity",
        status="done",
        scholar=scholar,
        count=len((config.get("scholar") or {}).get("author_ids") or []),
    )
    emit("stage", stage="works", status="start", scholar=scholar)
    emit(
        "stage",
        stage="works",
        status="done",
        scholar=scholar,
        pool=int(((config.get("bootstrap") or {}).get("selection_audit") or {}).get("pool_size") or 0),
        count=len(config.get("seed_works") or []),
    )

    docs = {}
    rows_by_set = {}
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        doc = read_json(src / name, {}) or {}
        rows_by_set[name] = list(doc.get("evidence_rows") or [])
        docs[name] = doc

    all_rows = rows_by_set["evidence_finding.json"] + rows_by_set["evidence_estimation.json"]
    emit("stage", stage="citations", status="start", scholar=scholar)
    final_manifest_probe = read_json(src / "run_manifest.json", {}) or {}
    selected_total = sum(
        int(v.get("selected") or 0)
        for v in ((final_manifest_probe.get("summary") or {}).get("by_work") or {}).values()
    )
    emit(
        "stage", stage="citations", status="done", scholar=scholar,
        count=selected_total or len(all_rows), evidence_count=len(all_rows),
    )
    located = sum(r.get("text_status") == "fulltext_located" for r in all_rows)
    context_only = sum(r.get("text_status") == "context_only" for r in all_rows)
    emit("stage", stage="fulltext", status="start", scholar=scholar)
    emit(
        "stage", stage="fulltext", status="done", scholar=scholar,
        located=located, context_only=context_only, count=len(all_rows),
    )
    emit("stage", stage="locate", status="start", scholar=scholar)
    emit("stage", stage="locate", status="done", scholar=scholar, count=located)
    emit("stage", stage="classify", status="start", scholar=scholar, total=len(all_rows))

    results: Dict[str, Dict[str, Any]] = {}
    positive_so_far = 0
    done = 0
    with ThreadPoolExecutor(max_workers=10) as pool:
        future_to_eid = {}
        for row in all_rows:
            target = target_by_key.get(str(row.get("work_key") or ""), {})
            future_to_eid[pool.submit(classify_row, row, target, client)] = str(row.get("evidence_id"))
        for future in as_completed(future_to_eid):
            eid = future_to_eid[future]
            try:
                result_row = future.result()
            except Exception as exc:  # noqa: BLE001
                row = next((r for r in all_rows if str(r.get("evidence_id")) == str(eid)), {})
                result_row = dict(row)
                result_row["llm_mode"] = "fallback"
                result_row["llm_error"] = f"worker:{type(exc).__name__}:{exc}"
                result_row["polarity"] = "unclear"
                result_row["primary_impact_type"] = "unclear"
                result_row["needs_review"] = True
            results[eid] = result_row
            done += 1
            positive_so_far += result_row.get("polarity") == "positive"
            emit(
                "row", stage="classify", scholar=scholar, done=done,
                total=len(all_rows), positive=positive_so_far, evidence_id=eid,
            )
    emit("stage", stage="classify", status="done", scholar=scholar, total=len(all_rows), positive=positive_so_far)

    finding = [results[str(r.get("evidence_id"))] for r in rows_by_set["evidence_finding.json"]]
    estimation = [results[str(r.get("evidence_id"))] for r in rows_by_set["evidence_estimation.json"]]
    emit("stage", stage="dual", status="start", scholar=scholar)
    review = compare(scholar, finding + estimation)
    save_review(out, review)
    dual = review["summary"]
    emit("stage", stage="dual", status="done", scholar=scholar, **dual)
    finding_counts = counts(finding)
    estimation_counts = counts(estimation)
    finding_doc = {**docs["evidence_finding.json"], "evidence_rows": finding, "counts": finding_counts}
    estimation_doc = {**docs["evidence_estimation.json"], "evidence_rows": estimation, "counts": estimation_counts}
    write_json(out / "evidence_finding.json", finding_doc)
    write_json(out / "evidence_estimation.json", estimation_doc)

    final_manifest = read_json(src / "run_manifest.json", {}) or {}
    base_summary = final_manifest.get("summary") or {}
    by_work = {}
    for work in config.get("seed_works") or []:
        key = work.get("work_key")
        wr = [r for r in finding + estimation if r.get("work_key") == key]
        old = (base_summary.get("by_work") or {}).get(key) or {}
        by_work[key] = {
            **old,
            "selected": old.get("selected") or 0,
            "evidence_rows": len(wr),
            "located": sum(r.get("text_status") == "fulltext_located" for r in wr),
            "context_only": sum(r.get("text_status") == "context_only" for r in wr),
            "positive": sum(r.get("polarity") == "positive" for r in wr),
            "confirmed": sum(
                r.get("polarity") == "positive"
                and r.get("llm_mode") != "fallback"
                and str(((r.get("nature_judgments") or [{}])[0]).get("confidence") or "low")
                == "high"
                for r in wr
            ),
        }
    totals = {
        "selected": sum(v.get("selected", 0) for v in by_work.values()),
        "evidence_rows": len(finding) + len(estimation),
        "located": finding_counts["fulltext_located_count"] + estimation_counts["fulltext_located_count"],
        "context_only": finding_counts["context_only_count"] + estimation_counts["context_only_count"],
        "positive": finding_counts["positive_count"] + estimation_counts["positive_count"],
        "confirmed": sum(v.get("confirmed", 0) for v in by_work.values()),
        "needs_review": dual["pending"],
        "dual_disagree": dual["disagree"],
        "llm_vs_rule": dict(Counter(r.get("llm_vs_rule") for r in finding + estimation)),
        "identity_status": dict(Counter((r.get("primary_identity") or {}).get("status") for r in finding + estimation)),
    }
    manifest = {
        **final_manifest,
        "schema_version": "0.8.0-llm-evidence",
        "phase": "phaseG_llm_evidence",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "offline": False,
        "no_llm": False,
        "config_path": str(src / "config_auto.json"),
        "counts": {
            "deep_read_attempts": len(finding) + len(estimation),
            "finding_evidence": len(finding),
            "estimation_evidence": len(estimation),
            "fulltext_located": totals["located"],
            "context_only": totals["context_only"],
            "needs_review": totals["needs_review"],
        },
        "summary": {"by_work": by_work, "totals": totals},
        "dual_review": dual,
        "llm": {
            "model": client.model,
            "mode": "llm_evidence_level",
            "rubric": "v0.8-e",
        },
        "notes": [
            "This run reuses the system's located evidence set; it does not read audit labels.",
            "The LLM sees all located quotes plus their paragraphs in one call per evidence row.",
            "Context-only positives are retained but flagged needs_review.",
        ],
    }
    write_json(out / "run_manifest.json", manifest)
    write_json(out / "evidence.json", {
        "schema_version": "0.8.0-llm-evidence",
        "phase": "phaseG_llm_evidence",
        "generated_at": manifest["generated_at"],
        "scholar": config.get("scholar") or {},
        "config_path": str(src / "config_auto.json"),
        "description": "Direct LLM evidence classification over the located system evidence set.",
        "finding": {"evidence_rows": finding, "counts": finding_counts},
        "estimation": {"evidence_rows": estimation, "counts": estimation_counts},
        "counts": manifest["counts"],
    })
    for name in ("config_auto.json", "fulltext_sources.json", "identity.json", "phaseA_summary.json", "coauthor_review.json"):
        if (src / name).exists():
            shutil.copy2(src / name, out / name)
    metrics = dict(client.metrics or {})
    metrics["cache_dir"] = str(client.cache_dir)
    metrics["cache_entries"] = len(list(client.cache_dir.glob("*.json")))
    write_json(out / "llm_metrics.json", metrics)
    emit("stage", stage="identity_check", status="start", scholar=scholar)
    team = 0
    review_doc = read_json(src / "coauthor_review.json", {}) or {}
    team = sum(1 for item in (review_doc.get("results") or []) if item.get("status") == "verified_team")
    emit("stage", stage="identity_check", status="done", scholar=scholar, team=team)
    emit("stage", stage="report", status="start", scholar=scholar)
    write_reports(out)
    emit("stage", stage="report", status="done", scholar=scholar, confirmed=totals.get("confirmed", 0))
    emit(
        "done",
        scholar=scholar,
        counts={
            "selected": totals.get("selected", 0),
            "located": totals.get("located", 0),
            "positive": totals.get("positive", 0),
            "confirmed": totals.get("confirmed", 0),
            "dual_disagree": dual["disagree"],
            "needs_review": dual["pending"],
        },
    )
    return {"scholar": scholar, "counts": totals, "finding": finding_counts, "estimation": estimation_counts}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scholars", default=",".join(SCHOLARS))
    parser.add_argument("--out-dir", default=str(OUT))
    parser.add_argument("--progress", default="")
    parser.add_argument("--cache-only", action="store_true", help="Replay local LLM results without network access")
    args = parser.parse_args()
    if args.cache_only:
        for name in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY"):
            os.environ.pop(name, None)
    global PROGRESS_PATH
    if args.progress:
        PROGRESS_PATH = Path(args.progress)
        PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
        PROGRESS_PATH.write_text("", encoding="utf-8")
    out_root = Path(args.out_dir)
    cache_dir = Path(os.environ.get("LLM_CACHE_DIR") or (ROOT / "cache" / "llm_evidence_final"))
    client = LLMClient(cache_dir=cache_dir, max_tokens=1100, timeout=40)
    if not client.enabled and not args.cache_only:
        raise SystemExit("LLM client is not configured: set ANTHROPIC_BASE_URL, ANTHROPIC_AUTH_TOKEN, and ANTHROPIC_DEFAULT_HAIKU_MODEL")
    summary = []
    for scholar in [s.strip() for s in args.scholars.split(",") if s.strip()]:
        print("start", scholar, flush=True)
        summary.append(build_scholar(scholar, client, out_root))
        print("done", scholar, summary[-1]["counts"], flush=True)
    write_json(out_root / "llm_metrics.json", {
        **dict(client.metrics or {}),
        "cache_dir": str(client.cache_dir),
        "cache_entries": len(list(client.cache_dir.glob("*.json"))),
    })
    write_json(out_root / "run_summary.json", {"generated_at": datetime.now().astimezone().isoformat(timespec="seconds"), "runs": summary})
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
