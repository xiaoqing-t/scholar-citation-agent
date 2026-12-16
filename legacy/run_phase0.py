"""Phase 0 walking skeleton 入口。

一条链：一个学者 → 一篇代表作 → 一篇施引论文 → 一条证据行 → 一页 HTML。
不联网、不调用 LLM、只读本地 fixture。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from core.ids import code_sha, evidence_id, input_hash, quote_id, run_id
from core.schema import (
    ConfidenceLevel,
    EvidenceRow,
    ImpactType,
    NatureJudgment,
    Polarity,
    PrimaryIdentity,
    RecordKind,
    RunInput,
    RunManifest,
    TextStatus,
    ValidationError,
    VersionRead,
    evidence_counts,
    validate,
)
from extract.classify import classify
from extract.locate import locate_in_blocks
from report.render import render_report
from sources.fixture import fixture_hashes, fulltext_blocks, load_fixture


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FIXTURE_DIR = ROOT / "fixtures"
DEFAULT_OUT_DIR = ROOT / "out"
SPEC_VERSION = "0.2"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _log(path: Path, event: str, **fields: Any) -> None:
    record = {"ts": _now(), "event": event}
    record.update(fields)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _identity_confidence(status: str) -> ConfidenceLevel:
    if status in ("verified_manual", "verified"):
        return ConfidenceLevel.high
    if status == "partial":
        return ConfidenceLevel.medium
    return ConfidenceLevel.low


def _evidence_confidence(location_status: str, base: ConfidenceLevel) -> ConfidenceLevel:
    if location_status == "fulltext_exact":
        return base
    if location_status == "fulltext_fuzzy":
        return ConfidenceLevel.medium if base == ConfidenceLevel.high else ConfidenceLevel.low
    return ConfidenceLevel.low


def run(
    *,
    fixture_dir: Optional[Path] = None,
    out_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """执行 Phase 0 全链路，返回 manifest / evidence / paths 供测试断言。"""
    fixture_dir = Path(fixture_dir or DEFAULT_FIXTURE_DIR)
    out_dir = Path(out_dir or DEFAULT_OUT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)

    started_at = _now()
    now = datetime.now().astimezone()
    run_log_path = out_dir / "run_log.jsonl"
    run_log_path.write_text("", encoding="utf-8")

    run_id_value = run_id(now, "scholar")
    input_hash_value = "unavailable"
    manifest_counts: Dict[str, int] = {}
    outputs: Dict[str, str] = {}
    rows = []

    try:
        _log(run_log_path, "run_started", spec_version=SPEC_VERSION)

        # 1) 读 fixture。
        data = load_fixture(fixture_dir)
        scholar = data["scholar.json"]
        work = data["work.json"]
        citing = data["citing_paper.json"]
        run_id_value = run_id(now, scholar["name"])

        run_input = RunInput(
            scholar_name=scholar["name"],
            institution=scholar["institution"],
            fixture_dir=str(fixture_dir),
            max_works=1,
            max_citing_per_work=1,
            spec_version=SPEC_VERSION,
        )
        validate(run_input)
        input_hash_value = input_hash(run_input.to_dict(), fixture_hashes(fixture_dir))
        _log(
            run_log_path,
            "fixture_loaded",
            paper_group_id=citing["paper_group_id"],
            work_id=work["work_id"],
        )

        # 2) 定位 quote。
        ev_id = evidence_id(1)
        target_quote = citing["target_quote"]["text"]
        quote = locate_in_blocks(
            fulltext_blocks(citing),
            target_quote,
            quote_id_value=quote_id(ev_id, 1),
        )
        if quote.location_status.value == "not_located":
            raise ValidationError("quote 未能在 fixture 全文中定位")
        _log(
            run_log_path,
            "quote_located",
            quote_id=quote.quote_id,
            location_status=quote.location_status.value,
            section=quote.section,
            page=quote.page,
        )

        # 3) 分类。
        result = classify(
            quote.text,
            work_aliases=work.get("aliases") or [work["title"]],
            citing_authors=citing.get("authors") or [],
            work_authors=[a["name"] for a in work.get("authors") or []],
        )
        _log(
            run_log_path,
            "quote_classified",
            impact_type=result["impact_type"].value,
            polarity=result["polarity"].value,
            signals=result["signal_refs"],
        )

        # 4) 构造 EvidenceRow。
        nature = NatureJudgment(
            impact_type=result["impact_type"],
            polarity=result["polarity"],
            quote_id=quote.quote_id,
            span=quote.span,
            signal_refs=result["signal_refs"],
            rule_id=result["rule_id"],
            judged_by="rule",
            evidence_confidence=result["evidence_confidence"],
            rationale=result["rationale"],
        )
        identity_data = citing["identity"]
        identity = PrimaryIdentity.from_dict(identity_data)
        version_data = citing["version"]
        version = VersionRead(
            url=version_data["url"],
            format=version_data["format"],
            fetched_at=version_data["fetched_at"],
            content_sha256=version_data.get("content_sha256", ""),
            status=version_data.get("status"),
        )

        row = EvidenceRow(
            evidence_id=ev_id,
            work_id=work["work_id"],
            citing_ref={
                "paper_group_id": citing["paper_group_id"],
                "title": citing["title"],
                "year": citing["year"],
                "venue": citing.get("venue", ""),
                "authors": citing.get("authors") or [],
                "doi": citing.get("doi", ""),
            },
            record_kind=RecordKind.evidence,
            external_ids=citing.get("external_ids") or {},
            quotes=[quote],
            version_reads=[version],
            nature_judgments=[nature],
            primary_impact_type=result["impact_type"],
            polarity=result["polarity"],
            text_status=TextStatus.fulltext_located,
            primary_identity=identity,
            prestige_matches=[],
            evidence_confidence=_evidence_confidence(
                quote.location_status.value, result["evidence_confidence"]
            ),
            identity_confidence=_identity_confidence(identity_data.get("status", "")),
            manual_override=None,
            sources=[citing.get("url", "")] + list(identity.sources),
            cache_refs=[],
            decision_ref="D_phase0_001",
            claim=(
                f"{citing['title']} 在 {quote.section} 采用了 {work['aliases'][0]}；"
                f"impact_type={result['impact_type'].value}，"
                f"polarity={result['polarity'].value}。"
            ),
            non_claim=(
                "不能证明该论文整体正面评价该工作；也不能证明引用者身份已核验"
                "（fixture 身份仅 partial）。"
            ),
        )
        validate(row)
        rows = [row]
        manifest_counts = evidence_counts(rows)
        _log(run_log_path, "evidence_validated", evidence_id=row.evidence_id)

        # 5) 写证据表。
        ended_at = _now()
        evidence_doc = {
            "schema_version": SPEC_VERSION,
            "run_id": run_id_value,
            "generated_at": ended_at,
            "scholar": scholar,
            "work": work,
            "evidence_rows": [r.to_dict() for r in rows],
            "counts": manifest_counts,
        }
        evidence_path = out_dir / "evidence.json"
        _write_json(evidence_path, evidence_doc)

        # 6) 写 manifest + HTML。报告数字由 evidence_counts 现算。
        report_path = out_dir / "report.html"
        manifest_path = out_dir / "run_manifest.json"
        outputs = {
            "evidence": str(evidence_path),
            "report": str(report_path),
            "run_log": str(run_log_path),
        }
        manifest = RunManifest(
            run_id=run_id_value,
            spec_version=SPEC_VERSION,
            input_hash=input_hash_value,
            code_sha=code_sha(ROOT),
            started_at=started_at,
            ended_at=ended_at,
            exit_status="success",
            counts=manifest_counts,
            outputs=outputs,
            notes="Phase 0 walking skeleton：本地 fixture、单条证据、不联网、不调用 LLM。",
        )
        validate(manifest)
        report_html = render_report(
            scholar=scholar,
            work=work,
            citing_papers={citing["paper_group_id"]: citing},
            evidence_rows=rows,
            manifest=manifest.to_dict(),
        )
        report_path.write_text(report_html, encoding="utf-8")
        _write_json(manifest_path, manifest.to_dict())

        _log(run_log_path, "run_finished", exit_status="success", counts=manifest_counts)
        return {
            "manifest": manifest.to_dict(),
            "evidence": evidence_doc,
            "counts": manifest_counts,
            "paths": outputs,
        }

    except Exception as exc:
        ended_at = _now()
        failed = RunManifest(
            run_id=run_id_value,
            spec_version=SPEC_VERSION,
            input_hash=input_hash_value,
            code_sha=code_sha(ROOT),
            started_at=started_at,
            ended_at=ended_at,
            exit_status="failed",
            counts=manifest_counts,
            outputs=outputs,
            notes=f"{type(exc).__name__}: {exc}",
        )
        _write_json(out_dir / "run_manifest.json", failed.to_dict())
        _log(
            run_log_path,
            "run_finished",
            exit_status="failed",
            error=f"{type(exc).__name__}: {exc}",
        )
        raise


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 0 walking skeleton")
    parser.add_argument(
        "--fixture-dir", default=str(DEFAULT_FIXTURE_DIR), help="fixture 目录"
    )
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="输出目录")
    args = parser.parse_args(argv)

    result = run(fixture_dir=Path(args.fixture_dir), out_dir=Path(args.out_dir))
    counts = result["counts"]
    print(f"run_id: {result['manifest']['run_id']}")
    print(f"exit_status: {result['manifest']['exit_status']}")
    print(
        "counts: "
        + ", ".join(f"{k}={v}" for k, v in counts.items())
    )
    for name, path in result["paths"].items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
