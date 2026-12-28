#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""构建三位老师的调研快照、双模型审核、联合判断与 ReAct 回放视图。"""
from __future__ import annotations

import json
import csv
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out" / "phaseG_llm"
UI = ROOT / "ui_demo"

sys.path.insert(0, str(ROOT))
from dual_review import compare, save, summary as dual_summary

SCHOLARS = [
    ("chenlu", "陈露", "上海交通大学"),
    ("kaiyu", "俞凯", "上海交通大学"),
    ("wangrui", "王瑞", "上海交通大学"),
]


def agent_runs() -> list[dict]:
    """Load saved ReAct traces (docs/agent_runs/*.json) for the workbench ReAct page."""
    folder = ROOT / "docs" / "agent_runs"
    labels = {
        "f047_llm": ("F047 · Gales 共同作者核验", "llm"),
        "magic_llm": ("MAGIC-TTS · 表格补判与复核", "llm"),
        "f047_scripted": ("F047 · 离线脚本基线", "scripted"),
        "magic_scripted": ("MAGIC-TTS · 离线脚本基线", "scripted"),
    }
    order = ["f047_llm", "magic_llm", "f047_scripted", "magic_scripted"]
    files = {p.stem: p for p in sorted(folder.glob("*.json"))} if folder.exists() else {}
    ordered = [files[k] for k in order if k in files] + [files[k] for k in sorted(files) if k not in order]
    runs: list[dict] = []
    for path in ordered:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        doc["id"] = path.stem
        title, controller = labels.get(path.stem, (path.stem, doc.get("controller")))
        doc["short_title"] = title
        if controller:
            doc["controller"] = controller
        runs.append(doc)
    return runs
def read_json(path: Path, default=None):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def rows_of(out: Path) -> list[dict]:
    rows = []
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        doc = read_json(out / name, {}) or {}
        for row in doc.get("evidence_rows") or []:
            row["_layer"] = "finding" if "finding" in name else "estimation"
            rows.append(row)
    return rows


def first_url(row: dict) -> str:
    for url in row.get("sources") or []:
        if str(url or "").startswith("http"):
            return str(url)
    return ""


def identity_of(row: dict) -> dict:
    ident = row.get("primary_identity") or {}
    return {
        "author": ident.get("author") or "",
        "role": ident.get("role") or "",
        "status": ident.get("status") or "",
        "orcid": ident.get("orcid") or "",
        "institution": ident.get("institution") or "",
        "evidence": ident.get("evidence") or "",
    }


def quotes_of(row: dict) -> list[dict]:
    out = []
    for q in row.get("quotes") or []:
        text = str(q.get("text") or "").strip()
        if not text:
            continue
        out.append(
            {
                "text": text,
                "section": q.get("section") or "",
                "page": q.get("page"),
                "span": q.get("span") or [],
                "matched_by": q.get("matched_by") or "",
                "anchor": bool(q.get("anchor")),
                "location_status": q.get("location_status") or "",
            }
        )
    return out


def roster_of(out: Path) -> dict:
    doc = read_json(out / "roster" / "roster_candidates.json")
    if not doc:
        return {"status": "not_run", "candidates": 0, "tiers": {}, "hits": 0, "top": []}
    top = []
    for cand in doc.get("candidates") or []:
        if cand.get("tier") not in ("T1", "T2", "T3"):
            continue
        top.append(
            {
                "tier": cand.get("tier"),
                "name": cand.get("name"),
                "honor": cand.get("honor_type") or "",
                "source_url": cand.get("source_url") or "",
                "year": cand.get("year"),
                "evidence_ids": [
                    m.get("evidence_id")
                    for m in (cand.get("matched_citing_papers") or [])
                    if m.get("evidence_id")
                ],
            }
        )
    return {
        "status": "done",
        "candidates": int(doc.get("candidate_count") or 0),
        "tiers": doc.get("tier_counts") or {},
        "hits": int(doc.get("evidence_rows_with_roster_hit") or 0),
        "top": top,
    }


def build_run(key: str, label: str, domain: str) -> dict | None:
    out = OUT / key
    if not out.exists():
        return None
    config = read_json(out / "config_auto.json", {}) or {}
    manifest = read_json(out / "run_manifest.json", {}) or {}
    summary = manifest.get("summary") or {}
    totals = summary.get("totals") or {}
    by_work = summary.get("by_work") or {}
    counts = manifest.get("counts") or {}
    rows = rows_of(out)
    dual = compare(key, rows)
    review = read_json(out / "coauthor_review.json", {}) or {}
    checks = {x["id"]: x for x in review.get("results", [])}
    roster = roster_of(out)
    def system_audit(row: dict) -> dict:
        if row.get("polarity") != "positive":
            return {"status": "not_positive", "reason": ""}
        judgment = (row.get("nature_judgments") or [{}])[0]
        status = (
            "confirmed"
            if row.get("llm_mode") != "fallback"
            and str(judgment.get("confidence") or "low") == "high"
            else "uncertain"
        )
        return {
            "status": status,
            "reason": judgment.get("rationale") or "",
            "source": "llm",
        }

    seed = {w.get("work_key"): w for w in config.get("seed_works") or []}
    roster_by_ev: dict[str, list[dict]] = {}
    for cand in roster.get("top") or []:
        for eid in cand.get("evidence_ids") or []:
            roster_by_ev.setdefault(eid, []).append(
                {"name": cand["name"], "tier": cand["tier"], "honor": cand["honor"]}
            )

    works = []
    for work_key, stats in by_work.items():
        meta = seed.get(work_key) or {}
        work_rows = [r for r in rows if r.get("work_key") == work_key]
        works.append(
            {
                "key": work_key,
                "title": meta.get("title") or work_key,
                "year": meta.get("year"),
                "kind": meta.get("kind") or "",
                "selected": stats.get("selected") or 0,
                "evidence": stats.get("evidence_rows") or 0,
                "located": stats.get("located") or 0,
                "positive": stats.get("positive") or 0,
                "rows": [
                    {
                        "id": r.get("evidence_id") or "",
                        "layer": r.get("_layer"),
                        "work": work_key,
                        "title": (r.get("citing_ref") or {}).get("title") or "",
                        "year": (r.get("citing_ref") or {}).get("year"),
                        "venue": (r.get("citing_ref") or {}).get("venue") or "",
                        "doi": (r.get("citing_ref") or {}).get("doi") or "",
                        "arxiv": (r.get("citing_ref") or {}).get("arxiv") or "",
                        "authors": (r.get("citing_ref") or {}).get("authors") or [],
                        "polarity": r.get("polarity") or "unclear",
                        "impact": r.get("primary_impact_type") or "unclear",
                        "resource_kind": r.get("resource_kind") or "",
                        "text_status": r.get("text_status") or "",
                        "location_method": r.get("location_method") or "",
                        "anchor": r.get("anchor_source") or "",
                        "marker": r.get("marker") or "",
                        "target_ref": r.get("target_ref_id") or "",
                        "needs_review": bool(r.get("needs_review")),
                        "confidence": r.get("evidence_confidence") or "",
                        "fulltext_source": r.get("fulltext_source") or "",
                        "source_url": first_url(r),
                        "identity": identity_of(r),
                        "quotes": quotes_of(r),
                        "roster": roster_by_ev.get(r.get("evidence_id") or "", []),
                        "audit": system_audit(r),
                        "check": checks.get(r.get("evidence_id")),
                        "claim": ("本次使用规则判定。" + str((r.get("rule_judgment") or {}).get("rationale") or "")) if manifest.get("no_llm") and "LLM rubric" in (r.get("claim") or "") else r.get("claim") or "",
                        "non_claim": r.get("non_claim") or "",
                    }
                    for r in work_rows
                ],
            }
        )

    pos_rows = [r for r in rows if r.get("polarity") == "positive"]
    seen: dict[str, set] = {}
    titles: dict[str, str] = {}
    for r in pos_rows:
        citing = r.get("citing_ref") or {}
        k = (
            citing.get("paper_group_id")
            or str(citing.get("doi") or "").lower()
            or str(citing.get("title") or "").lower()
        )
        seen.setdefault(k, set()).add(r.get("work_key") or "")
        titles[k] = citing.get("title") or ""
    dup = [
        {"title": titles[k], "works": sorted(v)}
        for k, v in seen.items()
        if len(v) > 1
    ]

    return {
        "id": key,
        "_dual": dual["rows"],
        "label": label,
        "in_report": True,
        "domain": domain,
        "scholar": {k:v for k,v in (config.get("scholar") or {}).items() if k in ("name","name_en","institution","homepage","orcid","author_ids")},
        "stats": {
            "selected": totals.get("selected") or 0,
            "evidence": totals.get("evidence_rows") or 0,
            "located": totals.get("located") or 0,
            "positive": totals.get("positive") or 0,
            "unique_positive": len(seen),
            "team": review.get("verified_papers"),
            "confirmed": sum(
                bool(
                    r.get("polarity") == "positive"
                    and r.get("llm_mode") != "fallback"
                    and str(((r.get("nature_judgments") or [{}])[0]).get("confidence") or "low")
                    == "high"
                )
                for r in rows
            ),
            "verified": (totals.get("identity_status") or {}).get("verified", 0),
            "context_only": counts.get("context_only") or 0,
            "needs_review": dual["summary"]["pending"],
            "audit_positive": sum(1 for r in rows if r.get("polarity") == "positive"),
            "audit_downgraded": sum(
                1 for r in rows
                if r.get("polarity") == "positive" and r.get("needs_review")
            ),
            "pool": int(
                ((config.get("bootstrap") or {}).get("selection_audit") or {}).get(
                    "pool_size"
                )
                or 0
            ),
            "works": len(config.get("seed_works") or []),
        },
        "scope": config.get("scope") or {},
        "works": works,
        "roster": roster,
        "duplicates": dup,
        "notes": [
            "分母是选样，不是全部施引文献；比例只在本次核查范围内成立。",
            "positive 行来自 LLM 逐条判定；不是人工 gold。",
            "roster 只做身份/头衔匹配，不改变证据行的 polarity。",
        ],
    }


def main() -> int:
    runs = []
    for key, label, domain in SCHOLARS:
        run = build_run(key, label, domain)
        if run:
            runs.append(run)
    items = [r for run in runs for r in run.pop("_dual")]
    dual = {"version": "role-cls-1", "summary": dual_summary(items), "rows": items}
    save(ROOT / "out" / "dual_review", dual)
    joint = read_json(ROOT / "joint_data" / "review.json")
    repeated = ROOT / "joint_data" / "repeated.csv"
    if joint and repeated.exists():
        with repeated.open(encoding="utf-8-sig") as f:
            joint["repeated"] = list(csv.DictReader(f))
    payload = {
        "dual": dual,
        "joint": joint,
        "agent": {"runs": agent_runs()},
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "out/phaseG_llm",
        "runs": runs,
    }
    UI.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, ensure_ascii=False, indent=1)
    (UI / "data.json").write_text(text, encoding="utf-8")
    (UI / "data.js").write_text("window.DATA = " + text + ";\n", encoding="utf-8")
    template = (UI / "index.html").read_text(encoding="utf-8")
    standalone = template.replace(
        '<script src="data.js"></script>',
        "<script>window.DATA = " + text.replace("<", r"\u003c") + ";</script>",
    )
    standalone = standalone.replace(
        '<script src="dual.js"></script>',
        "<script>" + (UI / "dual.js").read_text(encoding="utf-8") + "</script>",
    ).replace(
        '<link rel="stylesheet" href="dual.css">',
        "<style>" + (UI / "dual.css").read_text(encoding="utf-8") + "</style>",
    )
    standalone = standalone.replace(
        '<link rel="stylesheet" href="dashboard.css">',
        "<style>" + (UI / "dashboard.css").read_text(encoding="utf-8") + "</style>",
    ).replace(
        '<script src="dashboard.js"></script>',
        "<script>" + (UI / "dashboard.js").read_text(encoding="utf-8") + "</script>",
    )
    standalone = standalone.replace('<script src="joint.js"></script>',
        '<script>' + (UI / "joint.js").read_text(encoding="utf8") + '</script>').replace(
        '<link rel="stylesheet" href="joint.css">',
        '<style>' + (UI / "joint.css").read_text(encoding="utf8") + '</style>')
    if (UI / "react.css").exists():
        standalone = standalone.replace(
            '<link rel="stylesheet" href="react.css">',
            "<style>" + (UI / "react.css").read_text(encoding="utf-8") + "</style>",
        )
    if (UI / "react.js").exists():
        standalone = standalone.replace(
            '<script src="react.js"></script>',
            "<script>" + (UI / "react.js").read_text(encoding="utf-8") + "</script>",
        )
    (UI / "standalone.html").write_text(standalone, encoding="utf-8")
    (OUT.parent / "dual_review" / "双模型审核.html").write_text(
        standalone.replace('show(location.hash==="#joint"?"joint":location.hash==="#dual"?"dual":"home");', 'show("dual");'),
        encoding="utf-8",
    )
    print(json.dumps({"runs": len(runs), "out": str(UI / "standalone.html")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
