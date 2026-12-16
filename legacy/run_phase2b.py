"""Phase 2b：声望层（roster + L1/L2/L3），不重抽冻结的 21 条。

输入：
- `out/phase2a1/evidence.json`（冻结，21 条，不重新抽样）
- `configs/roster_v0.4.json`（30 人，T1/T2/T3）
- `cache/openalex_*.json`（完整作者列表，cache-first）

输出：
- `out/phase2b/evidence.json`：原 21 条 + `roster_matches[]` + `prestige`
- `out/phase2b/roster.json`
- `out/phase2b/prestige_supplement.json`
- `out/phase2b/report.html`
- `out/phase2b/run_manifest.json` / `run_log.jsonl`

不调用 LLM；不联网；不写密钥。
"""

from __future__ import annotations

import argparse
import json
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from core.ids import run_id as make_run_id
from core.ids import sha256_file, stable_hash
from prestige.levels import assess_prestige, prestige_counts
from prestige.matching import (
    AuthorRecord,
    match_evidence_row,
    match_roster_to_authors,
)
from prestige.roster import load_roster, roster_counts
from report.render_phase2b import render_report

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EVIDENCE = ROOT / "out" / "phase2a1" / "evidence.json"
DEFAULT_ROSTER = ROOT / "configs" / "roster_v0.4.json"
DEFAULT_OUT = ROOT / "out" / "phase2b"
DEFAULT_CACHE = ROOT / "cache"
SPEC_VERSION = "0.4"

ADDITIVE_FIELDS = ("roster_matches", "prestige")
PRESTIGE_FIELD = "prestige_matches"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _log(path: Path, event: str, **fields: Any) -> None:
    record = {"ts": _now(), "event": event}
    record.update(fields)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _keys_unique(rows: Sequence[Dict[str, Any]]) -> bool:
    keys = [
        (row.get("work_id"), (row.get("citing_ref") or {}).get("paper_group_id"))
        for row in rows
    ]
    return len(keys) == len(set(keys))


def _counts_from_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    return {
        "evidence_count": len(rows),
        "positive_count": sum(1 for r in rows if r.get("polarity") == "positive"),
        "background_count": sum(
            1 for r in rows if r.get("primary_impact_type") == "background_mention"
        ),
        "off_topic_count": sum(
            1 for r in rows if r.get("primary_impact_type") == "off_topic_citation"
        ),
        "fulltext_located_count": sum(
            1 for r in rows if r.get("text_status") == "fulltext_located"
        ),
        "citation_only_count": sum(
            1 for r in rows if r.get("record_kind") == "citation_only"
        ),
        "verified_count": sum(
            1
            for r in rows
            if ((r.get("primary_identity") or {}).get("status"))
            in ("verified", "verified_manual")
        ),
        "partial_count": sum(
            1
            for r in rows
            if ((r.get("primary_identity") or {}).get("status")) == "partial"
        ),
    }


def build_prestige_supplement(
    frozen_doc: Dict[str, Any],
    roster: Sequence[Dict[str, Any]],
    *,
    l1_count: int,
    max_candidates: int = 3,
) -> Dict[str, Any]:
    """Task D：仅当冻结 21 条 L1=0 时做 prestige-first 粗查。

    只从 ScreenRow 已有 first/last author 粗匹配 roster T1/T2；命中的候选
    放独立集合，不混进冻结 21 条。这里不深读全文，只登记候选，避免硬凑。
    """
    if l1_count > 0:
        return {
            "triggered": False,
            "reason": f"冻结 21 条已有 {l1_count} 条 L1，无需 prestige-first 补查。",
            "max_candidates": max_candidates,
            "candidates": [],
            "evidence_rows": [],
        }

    screen_path = Path(frozen_doc.get("_screen_path") or "")
    screen_rows: List[Dict[str, Any]] = []
    if screen_path.exists():
        try:
            doc = json.loads(screen_path.read_text(encoding="utf-8"))
            screen_rows = list(doc.get("rows") or [])
        except Exception:  # noqa: BLE001
            screen_rows = []

    candidates: List[Dict[str, Any]] = []
    for row in screen_rows:
        if len(candidates) >= max_candidates:
            break
        title = str(row.get("title") or "")
        venue = ""
        for label, name, position in (
            ("first", row.get("first_author") or "", "first"),
            ("last", row.get("last_author") or "", "last"),
        ):
            if not name:
                continue
            author = AuthorRecord(name=str(name), position=position, source="screen_row")
            matches = match_roster_to_authors(
                [e for e in roster if e["tier"] in ("T1", "T2")],
                [author],
                paper_text=f"{title} {venue}",
            )
            for match in matches:
                if match.candidate:
                    continue
                candidates.append(
                    {
                        "paper_group_id": row.get("paper_group_id"),
                        "title": title,
                        "year": row.get("year"),
                        "author": name,
                        "author_slot": label,
                        "roster_id": match.roster_id,
                        "roster_name": match.name,
                        "tier": match.tier,
                        "match_basis": match.match_basis,
                        "confidence": match.confidence,
                        "source_url": match.source_url,
                        "deep_read": False,
                        "evidence_created": False,
                        "status": "candidate_not_read",
                    }
                )
                if len(candidates) >= max_candidates:
                    break
            if len(candidates) >= max_candidates:
                break

    return {
        "triggered": True,
        "reason": "冻结 21 条 L1=0；对 ScreenRow first/last author 做 roster T1/T2 粗查。",
        "max_candidates": max_candidates,
        "candidates": candidates,
        "evidence_rows": [],
        "note": (
            "候选未深读全文、未生成证据；不能写成已确认声望引用。"
            if candidates
            else "粗查仍为 0：本次 roster 未命中；声望层需要扩大 roster/样本。"
        ),
    }


def run(
    *,
    evidence_path: Path = DEFAULT_EVIDENCE,
    roster_path: Path = DEFAULT_ROSTER,
    out_dir: Path = DEFAULT_OUT,
    cache_dir: Path = DEFAULT_CACHE,
    screen_path: Optional[Path] = None,
) -> Dict[str, Any]:
    started_at = _now()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run_log.jsonl"
    if log_path.exists():
        log_path.unlink()

    frozen = json.loads(evidence_path.read_text(encoding="utf-8"))
    frozen_rows = list(frozen.get("evidence_rows") or [])
    if len(frozen_rows) != 21:
        raise ValueError(f"冻结证据必须是 21 条，实际 {len(frozen_rows)}")
    if not _keys_unique(frozen_rows):
        raise ValueError("(work_id, paper_group_id) 不唯一")
    source_sha = sha256_file(evidence_path)

    roster = load_roster(roster_path)
    counts_roster = roster_counts(roster)
    if counts_roster["size"] < 20:
        raise ValueError(f"roster 至少 20 人，实际 {counts_roster['size']}")

    _log(log_path, "phase2b_started", evidence=str(evidence_path), roster=str(roster_path))
    _log(log_path, "frozen_loaded", evidence_count=len(frozen_rows), sha256=source_sha)
    _log(log_path, "roster_loaded", **counts_roster)

    augmented: List[Dict[str, Any]] = []
    row_hashes_before: Dict[str, str] = {}
    frozen_unchanged = True
    for row in frozen_rows:
        eid = row.get("evidence_id")
        row_hashes_before[eid] = stable_hash(row)
        _authors, matches = match_evidence_row(row, roster, cache_dir)
        match_dicts = [m.to_dict() for m in matches]
        assessment = assess_prestige(row, matches)

        new_row = deepcopy(row)
        new_row["roster_matches"] = match_dicts
        new_row["prestige_matches"] = match_dicts
        new_row["prestige"] = assessment

        # 除明确新增/填充字段外，原字段逐项保持不变。
        for key, value in row.items():
            if key in ADDITIVE_FIELDS or key == PRESTIGE_FIELD:
                continue
            if new_row.get(key) != value:
                frozen_unchanged = False
                raise ValueError(f"{eid}: 冻结字段 {key} 被改动")
        augmented.append(new_row)
        _log(
            log_path,
            "evidence_matched",
            evidence_id=eid,
            authors=len(_authors),
            roster_matches=len(match_dicts),
            level=assessment["level"],
        )

    prestige = prestige_counts(augmented)
    counts = dict(frozen.get("counts") or {})
    counts.update(_counts_from_rows(augmented))
    counts.update(
        {
            "roster_size": counts_roster["size"],
            "roster_tier_T1": counts_roster["tier_counts"]["T1"],
            "roster_tier_T2": counts_roster["tier_counts"]["T2"],
            "roster_tier_T3": counts_roster["tier_counts"]["T3"],
            "roster_match_evidence_count": prestige["roster_match_evidence_count"],
            "verified_match_evidence_count": prestige["verified_match_evidence_count"],
            "t1_t2_match_evidence_count": prestige["t1_t2_match_evidence_count"],
            "L1_count": prestige["L1_count"],
            "L2_count": prestige["L2_count"],
            "L3_count": prestige["L3_count"],
        }
    )

    supplement_doc = deepcopy(frozen)
    supplement_doc["_screen_path"] = str(
        screen_path or (evidence_path.parent / "screen_rows.json")
    )
    supplement = build_prestige_supplement(
        supplement_doc, roster, l1_count=prestige["L1_count"]
    )
    # T1/T2 声望命中为 0 时，额外做一次诊断性粗查（不生成证据、不混入 21 条）。
    if prestige["t1_t2_match_evidence_count"] == 0:
        diagnostic = build_prestige_supplement(
            supplement_doc, roster, l1_count=0
        )
        supplement["t1_t2_diagnostic"] = {
            "note": "T1/T2 声望命中 0；对 ScreenRow first/last author 额外粗查，结果仅作诊断。",
            "candidates": diagnostic.get("candidates") or [],
            "result": "0 命中" if not diagnostic.get("candidates") else "candidate",
        }

    run_id_value = make_run_id(datetime.now(), str((frozen.get("scholar") or {}).get("name") or "scholar"))
    generated_at = _now()

    evidence_doc = {
        "schema_version": SPEC_VERSION,
        "phase": "phase2b",
        "run_id": run_id_value,
        "generated_at": generated_at,
        "baseline_phase": "phase2a1",
        "scholar": frozen.get("scholar") or {},
        "works": frozen.get("works") or [],
        "evidence_rows": augmented,
        "counts": counts,
        "identity_status_counts": frozen.get("identity_status_counts") or {},
        "roster": roster,
        "roster_stats": counts_roster,
        "prestige_supplement": supplement,
        "frozen_integrity": {
            "source_path": str(evidence_path),
            "source_sha256": source_sha,
            "evidence_count": len(frozen_rows),
            "work_paper_group_unique": _keys_unique(frozen_rows),
            "frozen_fields_unchanged": frozen_unchanged,
            "additive_fields": list(ADDITIVE_FIELDS) + [PRESTIGE_FIELD],
            "note": (
                "原 21 条的分类、polarity、quotes、work_id、paper_group_id 均未改动；"
                "仅新增 roster_matches/prestige，并把原本为空的 prestige_matches "
                "填充为同一批匹配（声望不改变 polarity）。"
            ),
        },
        "decisions": [
            {
                "decision_id": "D2B001",
                "stage": "prestige",
                "trigger": "freeze_2a1_evidence",
                "rule": "冻结 21 条，不重抽；roster 作为额外层/额外一遍。",
                "chosen": "frozen_21_plus_roster",
                "confidence": "high",
                "reversible": True,
            },
            {
                "decision_id": "D2B002",
                "stage": "prestige",
                "trigger": "roster_scope",
                "rule": "先用官方名单/大学主页建 30 人 roster，再匹配；不从样本作者反推。",
                "chosen": f"roster_{counts_roster['size']}",
                "confidence": "high",
                "reversible": True,
            },
            {
                "decision_id": "D2B003",
                "stage": "prestige",
                "trigger": "prestige_first",
                "rule": "仅当冻结 21 条 L1=0 时补查；最多 3 条，独立集合。",
                "chosen": "skipped_l1_positive" if prestige["L1_count"] else "run_supplement",
                "confidence": "high",
                "reversible": True,
            },
        ],
    }

    evidence_out = out_dir / "evidence.json"
    _write_json(evidence_out, evidence_doc)
    _write_json(
        out_dir / "roster.json",
        {
            "schema_version": SPEC_VERSION,
            "run_id": run_id_value,
            "stats": counts_roster,
            "entries": roster,
        },
    )
    _write_json(out_dir / "prestige_supplement.json", supplement)

    manifest = {
        "run_id": run_id_value,
        "spec_version": SPEC_VERSION,
        "phase": "phase2b",
        "input_hash": stable_hash(
            {
                "evidence_sha256": source_sha,
                "roster": roster,
            }
        ),
        "code_sha": stable_hash(
            {
                name: sha256_file(path)
                for name, path in {
                    "run_phase2b.py": ROOT / "run_phase2b.py",
                    "prestige/roster.py": ROOT / "prestige" / "roster.py",
                    "prestige/matching.py": ROOT / "prestige" / "matching.py",
                    "prestige/levels.py": ROOT / "prestige" / "levels.py",
                    "report/render_phase2b.py": ROOT / "report" / "render_phase2b.py",
                }.items()
            }
        ),
        "started_at": started_at,
        "ended_at": _now(),
        "exit_status": "success",
        "counts": counts,
        "outputs": {
            "evidence": str(evidence_out),
            "roster": str(out_dir / "roster.json"),
            "prestige_supplement": str(out_dir / "prestige_supplement.json"),
            "report": str(out_dir / "report.html"),
            "run_log": str(log_path),
        },
        "notes": (
            "Phase 2b 声望层：冻结 2a.1 的 21 条，不重抽；roster 30 人"
            "（T1=院士、T2=学会 Fellow、T3=主页可核验知名学者）；"
            "cache-first 读 OpenAlex 作者；不调用 LLM；L1/L2/L3 是独立声明，"
            "不改变 polarity。"
        ),
        "cache_stats": frozen.get("cache_stats") or {},
    }
    _write_json(out_dir / "run_manifest.json", manifest)

    report_html = render_report(
        evidence_doc=evidence_doc,
        roster=roster,
        roster_stats=counts_roster,
        counts=counts,
        prestige=prestige,
        supplement=supplement,
        manifest=manifest,
    )
    (out_dir / "report.html").write_text(report_html, encoding="utf-8")
    _log(log_path, "phase2b_finished", **prestige)

    return {
        "manifest": manifest,
        "evidence": evidence_doc,
        "roster": roster,
        "supplement": supplement,
        "prestige": prestige,
        "paths": manifest["outputs"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2b prestige pipeline")
    parser.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    parser.add_argument("--roster", default=str(DEFAULT_ROSTER))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE))
    parser.add_argument("--screen", default="")
    args = parser.parse_args(argv)
    result = run(
        evidence_path=Path(args.evidence),
        roster_path=Path(args.roster),
        out_dir=Path(args.out_dir),
        cache_dir=Path(args.cache_dir),
        screen_path=Path(args.screen) if args.screen else None,
    )
    print(f"run_id: {result['manifest']['run_id']}")
    print(f"exit_status: {result['manifest']['exit_status']}")
    print(
        "counts: "
        + ", ".join(f"{k}={v}" for k, v in result["manifest"]["counts"].items())
    )
    for name, path in result["paths"].items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
