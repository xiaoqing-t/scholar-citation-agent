"""Generate per-work summaries from audited evidence, with a schema + validator.

Usage:
    python -X utf8 -m report.work_summary --out-dir out/phaseF_orcid/chenlu

The LLM only writes prose. All facts (counts, IDs, impact types) come from
evidence files and the audit labels; the validator rejects any summary that
cites unknown IDs or drops a confirmed positive.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from llm.classify import _extract_json
from llm.client import LLMClient

EXAMPLE = """Example style (from the assignment):
该长文本压缩方法在后续研究中获得了明确的实质采用、方法扩展与高影响力同行认可：
ACL Fellow 所在团队在模型流程中直接引入了该方法，对其简洁性给出了明确正面评价并在标准测试集上报告了性能提升 [E01]；
另一项后续工作在其基础上对核心压缩模块进行了扩展，成功拓展至多模态长上下文场景 [E02]。
此外，有一篇文献复用了配套发布的评测数据集，但未采用原方法本身 [E03]。
本次核查的其余文献中，2 篇分别属于局限性对比讨论与背景性提及，已按规则过滤未计入正向影响力证据 [E04、E05]；
1 篇因缺少正文未能确认用途，未纳入上述统计 [E06]。
本次结论严格限定于实际核查材料。"""

SCHEMA = """Return exactly one JSON object:
{
  "work_key": "LGESQL",
  "checked": 14,
  "located": 11,
  "positive": [{"evidence_id": "F001", "impact_type": "method_adoption", "sentence": "..."}],
  "filtered": [{"evidence_id": "F003", "reason": "baseline_comparison"}],
  "unknown": [{"evidence_id": "C001", "status": "context_only"}],
  "summary": "3-5 Chinese sentences, each claim followed by [Fxxx]."
}
Rules:
- Use ONLY the evidence listed in INPUT. Never invent IDs or papers.
- positive IDs must come from INPUT.positive.
- Do not call dataset reuse method adoption.
- Do not call a baseline a positive evaluation.
- Cite at least 3 representative positive IDs if available; do not list all positives.
- Mention filtered/unknown counts, not every ID if too many.
- Last sentence: 本次结论严格限定于实际核查材料。"""


def _load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(out: Path) -> List[Dict[str, Any]]:
    rows = []
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        rows.extend((_load_json(out / name, {}) or {}).get("evidence_rows") or [])
    return rows


def build_inputs(out: Path) -> List[Dict[str, Any]]:
    manifest = _load_json(out / "run_manifest.json", {}) or {}
    summary = manifest.get("summary") or {}
    by_work = summary.get("by_work") or {}
    rows = _rows(out)
    scholar = ((_load_json(out / "config_auto.json", {}) or {}).get("scholar") or {}).get("name", "")
    root = Path(__file__).resolve().parents[1]
    audit_doc = {}
    for base in (out.parent, out.parent.parent, root / "out" / "phaseF"):
        candidate = base / "audit" / "positive_labels.json"
        if candidate.exists():
            audit_doc = _load_json(candidate, {}) or {}
            break
    audit_rows = audit_doc.get("rows") or []
    audit = {r["evidence_id"]: r for r in audit_rows if r.get("scholar") == out.name or not r.get("scholar")}

    works = []
    for work_key, stats in by_work.items():
        work_rows = [r for r in rows if r.get("work_key") == work_key]
        positives, downgraded, filtered, unknown = [], [], [], []
        for r in work_rows:
            eid = r.get("evidence_id") or ""
            audit_row = audit.get(eid) or {}
            gold = audit_row.get("gold_polarity")
            if r.get("polarity") == "positive" and gold != "not_positive":
                positives.append(
                    {
                        "evidence_id": eid,
                        "impact_type": r.get("primary_impact_type"),
                        "audit_status": audit_row.get("status") or "unknown",
                        "title": (r.get("citing_ref") or {}).get("title") or "",
                        "quote": ((r.get("quotes") or [{}])[0].get("text") or "")[:300],
                    }
                )
            elif r.get("polarity") == "positive" and gold == "not_positive":
                downgraded.append(
                    {
                        "evidence_id": eid,
                        "system": f"{r.get('polarity')}/{r.get('primary_impact_type')}",
                        "audit": f"{gold}/{audit_row.get('gold_impact')}",
                        "reason": (audit_row.get("reason") or "")[:250],
                    }
                )
            elif r.get("polarity") in ("neutral", "negative"):
                filtered.append(
                    {
                        "evidence_id": eid,
                        "impact_type": r.get("primary_impact_type"),
                    }
                )
            else:
                unknown.append(
                    {
                        "evidence_id": eid,
                        "status": r.get("text_status"),
                    }
                )
        works.append(
            {
                "work_key": work_key,
                "checked": int(stats.get("selected") or 0),
                "evidence_rows": int(stats.get("evidence_rows") or 0),
                "located": int(stats.get("located") or 0),
                "positive": positives,
                "downgraded": downgraded,
                "filtered": filtered,
                "unknown": unknown,
            }
        )
    return [{"scholar": scholar, **w} for w in works]


def build_prompt(item: Dict[str, Any]) -> str:
    payload = {k: item[k] for k in ("scholar", "work_key", "checked", "located", "downgraded", "filtered", "unknown")}
    payload["positive"] = item["positive"][:5]
    payload["positive_total"] = len(item["positive"])
    return (
        "You write one short Chinese impact summary for a representative paper.\n"
        + EXAMPLE
        + "\n\n"
        + SCHEMA
        + "\n\n--- INPUT ---\n"
        + json.dumps(payload, ensure_ascii=False, indent=1)
    )


def validate(item: Dict[str, Any], result: Dict[str, Any]) -> List[str]:
    errors = []
    allowed = {x["evidence_id"] for x in item["positive"]}
    allowed |= {x["evidence_id"] for x in item["filtered"]}
    allowed |= {x["evidence_id"] for x in item["unknown"]}
    allowed |= {x["evidence_id"] for x in item["downgraded"]}
    if result.get("work_key") != item["work_key"]:
        errors.append("work_key mismatch")
    if int(result.get("checked") or -1) != item["checked"]:
        errors.append("checked mismatch")
    if int(result.get("located") or -1) != item["located"]:
        errors.append("located mismatch")
    pos_allowed = {x["evidence_id"] for x in item["positive"]}
    used = [x.get("evidence_id") for x in result.get("positive") or []]
    if set(used) - allowed:
        errors.append("positive contains unknown id")
    if pos_allowed - set(used):
        errors.append("positive missing confirmed ids")
    summary = str(result.get("summary") or "")
    cited = set(re.findall(r"\[([A-Z]\d+)\]", summary))
    if cited - allowed:
        errors.append("summary cites unknown id")
    required = [x["evidence_id"] for x in item["positive"][: min(3, len(item["positive"]))]]
    for eid in required:
        if f"[{eid}]" not in summary:
            errors.append(f"representative positive {eid} not cited")
    return errors


def fallback(item: Dict[str, Any]) -> str:
    impact_zh = {
        "method_adoption": "方法采用",
        "method_extension": "方法扩展",
        "dataset_or_resource_reuse": "数据/资源复用",
        "positive_evaluation": "正面评价",
        "baseline_comparison": "基线对比",
        "background_mention": "背景提及",
        "negative_critique": "负向批评",
        "off_topic": "领域不符",
        "unclear": "未判定",
    }
    def one(x: Dict[str, Any]) -> str:
        title = str(x.get("title") or "").strip()
        label = (f"{title[:55]}… " if len(title) > 55 else f"{title} ") if title else ""
        return (
            f"{label}[{x['evidence_id']}]"
            f"（{impact_zh.get(str(x['impact_type']), x['impact_type'])}）"
        )

    shown = item["positive"][:4]
    pos = "；".join(one(x) for x in shown)
    text = f"{item['work_key']} 本次核查 {item['checked']} 篇，{item['located']} 篇完成正文定位。"
    if pos:
        more = f"等 {len(item['positive'])} 条" if len(item["positive"]) > len(shown) else ""
        confirmed = sum(1 for x in item["positive"] if x.get("audit_status") == "confirmed")
        uncertain = len(item["positive"]) - confirmed
        detail = f"（确认 {confirmed}、存疑 {uncertain}）" if uncertain else "（均为 confirmed）"
        text += f"审计成立 {len(item['positive'])} 条{detail}：{pos}{more}。"
    else:
        text += "没有确认正向。"
    text += (
        f"其余记录中，过滤 {len(item['filtered'])} 条（基线/背景/负向），"
        f"未知 {len(item['unknown'])} 条，审计降级 {len(item['downgraded'])} 条。"
    )
    text += "本次结论严格限定于实际核查材料。"
    return text


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--template", action="store_true", help="只用模板，不调用 LLM")
    args = parser.parse_args()
    out = Path(args.out_dir)
    items = build_inputs(out)
    client = LLMClient()
    results = []
    for item in items:
        if args.template or not item["positive"]:
            results.append(
                {
                    "work_key": item["work_key"],
                    "status": "template",
                    "errors": [],
                    "summary": fallback(item),
                }
            )
            continue
        prompt = build_prompt(item)
        response = client.complete(prompt)
        result: Optional[Dict[str, Any]] = None
        errors: List[str] = []
        if response.ok:
            try:
                result = _extract_json(response.text)
                errors = validate(item, result)
            except Exception as exc:  # noqa: BLE001
                errors = [f"parse:{type(exc).__name__}:{exc}"]
        else:
            errors = [f"llm:{response.error or 'unavailable'}"]
        if result is None or errors:
            results.append({"work_key": item["work_key"], "status": "fallback", "errors": errors, "summary": fallback(item)})
        else:
            results.append({"work_key": item["work_key"], "status": "llm", "errors": [], **result})
    (out / "work_summaries.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [f"# {out.name} · 代表作摘要", ""]
    for r in results:
        lines += [f"## {r['work_key']}", "", r.get("summary") or "", ""]
    (out / "work_summaries.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({"works": len(results), "llm": sum(1 for r in results if r["status"] == "llm")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
