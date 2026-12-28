"""ReAct / tool-calling controller over the existing deterministic stages.

The heavy lifting remains deterministic (evidence tables, coauthor review,
joint table rules).  This module exposes those stages as tools and lets a
controller decide the next action from the observation:

    Thought -> Action -> Observation -> ... -> Finish

Controllers
-----------
- ``llm``: uses ``llm.client.LLMClient`` (Anthropic-compatible endpoint from
  environment variables) with a JSON ReAct protocol; cache-first.
- ``scripted``: deterministic demo trace (no network) used for offline
  reproduction when no LLM endpoint is configured.

Every step is written to a trace JSON file; no API key/token is logged.

Usage (project root):
    PYTHONUTF8=1 python agent_loop.py --task f047 --controller scripted
    PYTHONUTF8=1 python agent_loop.py --task magic --controller llm --out docs/agent_runs/magic.json
"""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent


# ---------------------------------------------------------------------------
# Data lookup
# ---------------------------------------------------------------------------
def _first_existing(*paths: Path) -> Optional[Path]:
    for path in paths:
        if path.exists():
            return path
    return None


def _out_root() -> Path:
    found = _first_existing(ROOT / "out" / "phaseG_llm", ROOT / "dist" / "public_repo" / "out" / "phaseG_llm")
    if found is None:
        raise FileNotFoundError("out/phaseG_llm not found")
    return found


def _joint_root() -> Path:
    found = _first_existing(ROOT / "joint_data", ROOT / "dist" / "public_repo" / "joint_data")
    if found is None:
        raise FileNotFoundError("joint_data not found")
    return found


class EvidenceStore:
    def __init__(self) -> None:
        self._rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._configs: Dict[str, Dict[str, Any]] = {}
        self._coauthor: Dict[str, Dict[str, Dict[str, Any]]] = {}

    def scholars(self) -> List[str]:
        root = _out_root()
        return sorted(p.name for p in root.iterdir() if (p / "evidence_finding.json").exists())

    def rows(self, scholar: str) -> Dict[str, Dict[str, Any]]:
        if scholar not in self._rows:
            base = _out_root() / scholar
            rows: Dict[str, Dict[str, Any]] = {}
            for name in ("evidence_finding.json", "evidence_estimation.json"):
                path = base / name
                if not path.exists():
                    continue
                doc = json.loads(path.read_text(encoding="utf-8"))
                for row in doc.get("evidence_rows") or []:
                    row = dict(row)
                    row["_layer"] = "finding" if "finding" in name else "estimation"
                    rows[row.get("evidence_id") or ""] = row
            self._rows[scholar] = rows
        return self._rows[scholar]

    def config(self, scholar: str) -> Dict[str, Any]:
        if scholar not in self._configs:
            path = _out_root() / scholar / "config_auto.json"
            self._configs[scholar] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        return self._configs[scholar]

    def coauthor(self, scholar: str) -> Dict[str, Dict[str, Any]]:
        if scholar not in self._coauthor:
            path = _out_root() / scholar / "coauthor_review.json"
            doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            self._coauthor[scholar] = {item["id"]: item for item in doc.get("results") or []}
        return self._coauthor[scholar]

    def find_location(self, evidence_id: str, scholar: Optional[str] = None) -> Tuple[str, Dict[str, Any]]:
        candidates = [scholar] if scholar else self.scholars()
        for key in candidates:
            if not key:
                continue
            rows = self.rows(key)
            if evidence_id in rows:
                return key, rows[evidence_id]
        raise KeyError(f"evidence not found: {evidence_id}")


STORE = EvidenceStore()


def _compact_quote(row: Dict[str, Any], limit: int = 220) -> str:
    quotes = row.get("quotes") or []
    primary = next((q for q in quotes if q.get("is_primary")), quotes[0] if quotes else {})
    text = re.sub(r"\s+", " ", str(primary.get("text") or "")).strip()
    return text if len(text) <= limit else text[:limit] + " ..."


def _compact_evidence(row: Dict[str, Any]) -> Dict[str, Any]:
    citing = row.get("citing_ref") or {}
    judgment = row.get("llm_judgment") or (row.get("nature_judgments") or [{}])[0]
    return {
        "evidence_id": row.get("evidence_id"),
        "work_key": row.get("work_key"),
        "title": citing.get("title"),
        "year": citing.get("year"),
        "authors": citing.get("authors") or [],
        "polarity": row.get("polarity"),
        "impact_type": row.get("primary_impact_type"),
        "confidence": row.get("evidence_confidence"),
        "llm_mode": row.get("llm_mode"),
        "text_status": row.get("text_status"),
        "location_method": row.get("location_method"),
        "marker": row.get("marker"),
        "quote": _compact_quote(row),
        "rationale": judgment.get("rationale") or "",
        "needs_review": bool(row.get("needs_review")),
    }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------
@dataclass
class Tool:
    name: str
    description: str
    parameters: Dict[str, Any]
    fn: Callable[..., Dict[str, Any]]


class AgentContext:
    def __init__(self, scholar: str = "kaiyu") -> None:
        self.scholar = scholar
        self.review_requests: List[Dict[str, Any]] = []
        self.tool_calls = 0


def tool_overview(ctx: AgentContext) -> Dict[str, Any]:
    """Return per-scholar snapshot totals."""
    root = _out_root()
    out: Dict[str, Any] = {"scholars": {}, "default_scholar": ctx.scholar}
    for scholar in STORE.scholars():
        manifest_path = root / scholar / "run_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        totals = ((manifest.get("summary") or {}).get("totals") or {})
        out["scholars"][scholar] = {
            "selected": totals.get("selected"),
            "evidence_rows": totals.get("evidence_rows"),
            "located": totals.get("located"),
            "positive": totals.get("positive"),
            "confirmed": totals.get("confirmed"),
        }
    return out


def tool_find_evidence(
    ctx: AgentContext,
    query: str = "",
    scholar: str = "",
    work_key: str = "",
    polarity: str = "",
    limit: int = 8,
) -> Dict[str, Any]:
    """Search evidence rows by title/quote/id/work/polarity."""
    target_scholar = scholar or ctx.scholar
    rows = STORE.rows(target_scholar).values()
    query_l = (query or "").lower()
    results = []
    for row in rows:
        if work_key and row.get("work_key") != work_key:
            continue
        if polarity and row.get("polarity") != polarity:
            continue
        blob = " ".join(
            [
                str(row.get("evidence_id") or ""),
                str((row.get("citing_ref") or {}).get("title") or ""),
                _compact_quote(row, 500),
            ]
        ).lower()
        if query_l and query_l not in blob:
            continue
        results.append(_compact_evidence(row))
    results.sort(key=lambda x: str(x.get("evidence_id")))
    total = len(results)
    return {"scholar": target_scholar, "total_matches": total, "items": results[: max(1, int(limit))]}


def tool_get_evidence(ctx: AgentContext, evidence_id: str, scholar: str = "") -> Dict[str, Any]:
    """Get one evidence row with quote and LLM judgment."""
    key, row = STORE.find_location(evidence_id, scholar or None)
    out = _compact_evidence(row)
    out["scholar"] = key
    out["layer"] = row.get("_layer")
    out["quotes"] = [
        {
            "quote_id": q.get("quote_id"),
            "section": q.get("section"),
            "page": q.get("page"),
            "text": q.get("text"),
            "is_primary": bool(q.get("is_primary")),
        }
        for q in (row.get("quotes") or [])[:3]
    ]
    return out


def tool_get_identity(ctx: AgentContext, evidence_id: str, scholar: str = "") -> Dict[str, Any]:
    """Get primary_identity (last author) verification for an evidence row."""
    key, row = STORE.find_location(evidence_id, scholar or None)
    return {
        "scholar": key,
        "evidence_id": evidence_id,
        "identity_confidence": row.get("identity_confidence"),
        "primary_identity": row.get("primary_identity") or {},
    }


def tool_get_coauthor_review(ctx: AgentContext, evidence_id: str, scholar: str = "") -> Dict[str, Any]:
    """Get Phase F coauthor review record for an evidence row."""
    key, _row = STORE.find_location(evidence_id, scholar or None)
    review = STORE.coauthor(key).get(evidence_id)
    if review is None:
        return {"scholar": key, "evidence_id": evidence_id, "found": False}
    return {"scholar": key, "evidence_id": evidence_id, "found": True, **review}


def _joint_rows() -> List[Dict[str, Any]]:
    path = _joint_root() / "review.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc.get("rows") or []


def tool_get_joint_review(ctx: AgentContext, key_or_query: str) -> Dict[str, Any]:
    """Look up a 206-paper joint-judgment record by key (e.g. add-090) or title query."""
    query = (key_or_query or "").strip().lower()
    rows = _joint_rows()
    found = None
    for row in rows:
        if str(row.get("key") or "").lower() == query or query in str(row.get("title") or "").lower():
            found = row
            break
    if found is None:
        return {"found": False, "query": key_or_query}
    joint = found.get("joint") or {}
    needs_review = joint.get("status") in ("added", "conflict") or bool(joint.get("blocked"))
    return {
        "found": True,
        "key": found.get("key"),
        "work": found.get("work"),
        "title": found.get("title"),
        "baseline": found.get("baseline"),
        "reference": found.get("reference"),
        "requires_human_review": bool(needs_review),
        "note": "added/conflict 只进入复核队列，不自动改写原判；表格对比不等于正面评价。",
        "joint": {
            "before": joint.get("before"),
            "after": joint.get("after"),
            "added": joint.get("added"),
            "status": joint.get("status"),
            "blocked": joint.get("blocked"),
            "tables": joint.get("tables"),
            "evidence": [
                {
                    "kind": e.get("kind"),
                    "label": e.get("label"),
                    "page": e.get("page"),
                    "reason": e.get("reason"),
                    "text": e.get("text"),
                }
                for e in (joint.get("evidence") or [])
            ],
        },
    }


def tool_get_dual_review(ctx: AgentContext, evidence_id: str, scholar: str = "") -> Dict[str, Any]:
    """Look up dual-review (main ABR vs SciBERT) row for the default scholar snapshot."""
    target_scholar = scholar or ctx.scholar
    path = _first_existing(ROOT / "ui_demo" / "data.json", ROOT / "dist" / "public_repo" / "ui_demo" / "data.json")
    if path is None:
        return {"found": False, "reason": "ui_demo/data.json not found"}
    data = json.loads(path.read_text(encoding="utf-8"))
    key = f"{target_scholar}-{evidence_id}"
    for row in ((data.get("dual") or {}).get("rows") or []):
        if row.get("key") == key:
            return {
                "found": True,
                "key": key,
                "state": row.get("state"),
                "role": row.get("role"),
                "cls": row.get("cls"),
                "scores": row.get("scores"),
                "was_confirmed": row.get("was_confirmed"),
                "needs_review": row.get("needs_review"),
                "joint": row.get("joint"),
            }
    return {"found": False, "key": key}


def tool_request_human_review(ctx: AgentContext, evidence_id: str, reason: str) -> Dict[str, Any]:
    """Queue an item for human review instead of auto-upgrading the judgment."""
    item = {"evidence_id": evidence_id, "reason": reason}
    ctx.review_requests.append(item)
    return {"queued": True, **item, "queue_size": len(ctx.review_requests)}


TOOLS: List[Tool] = [
    Tool(
        "get_overview",
        "Overview of the loaded scholar snapshots and counts (selected/evidence/located/positive/confirmed).",
        {"type": "object", "properties": {}, "required": []},
        lambda ctx, **kw: tool_overview(ctx),
    ),
    Tool(
        "find_evidence",
        "Search evidence rows in one scholar snapshot by text/title/quote, work_key, or polarity. Returns compact rows.",
        {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "scholar": {"type": "string"},
                "work_key": {"type": "string"},
                "polarity": {"type": "string"},
                "limit": {"type": "integer"},
            },
            "required": [],
        },
        tool_find_evidence,
    ),
    Tool(
        "get_evidence",
        "Get one evidence row (quote, location, polarity, impact_type, confidence, rationale).",
        {
            "type": "object",
            "properties": {"evidence_id": {"type": "string"}, "scholar": {"type": "string"}},
            "required": ["evidence_id"],
        },
        tool_get_evidence,
    ),
    Tool(
        "get_identity",
        "Get row-level quoting-author identity (last author, OpenAlex + ORCID).",
        {
            "type": "object",
            "properties": {"evidence_id": {"type": "string"}, "scholar": {"type": "string"}},
            "required": ["evidence_id"],
        },
        tool_get_identity,
    ),
    Tool(
        "get_coauthor_review",
        "Get the coauthor verification decision record (steps/matches/status) for an evidence row.",
        {
            "type": "object",
            "properties": {"evidence_id": {"type": "string"}, "scholar": {"type": "string"}},
            "required": ["evidence_id"],
        },
        tool_get_coauthor_review,
    ),
    Tool(
        "get_joint_review",
        "Look up a 206-paper joint-judgment record by key (e.g. add-090) or title substring; returns before/after/added/evidence.",
        {
            "type": "object",
            "properties": {"key_or_query": {"type": "string"}},
            "required": ["key_or_query"],
        },
        tool_get_joint_review,
    ),
    Tool(
        "get_dual_review",
        "Compare the main ABR projection with the SciBERT CLS prediction for one evidence row of the default scholar.",
        {
            "type": "object",
            "properties": {"evidence_id": {"type": "string"}, "scholar": {"type": "string"}},
            "required": ["evidence_id"],
        },
        tool_get_dual_review,
    ),
    Tool(
        "request_human_review",
        "Queue an evidence row for human review with a reason; do not auto-upgrade or overwrite the original judgment.",
        {
            "type": "object",
            "properties": {"evidence_id": {"type": "string"}, "reason": {"type": "string"}},
            "required": ["evidence_id", "reason"],
        },
        tool_request_human_review,
    ),
]
TOOL_MAP = {t.name: t for t in TOOLS}


# ---------------------------------------------------------------------------
# ReAct loop
# ---------------------------------------------------------------------------
SYSTEM_TEMPLATE = """You are a ReAct-style controller for a citation-impact research agent.
You must gather evidence with tools before answering. You can call ONE tool per step.
Reply with a single JSON object, no markdown:
{{"thought": "why this next step", "action": "tool_name", "action_input": {{...}}}}

Available tools:
{tools}

Task:
{task}

Rules:
- Use only the observations returned by tools; never invent evidence IDs, quotes, or numbers.
- Keep evidence_ids exactly as returned (e.g. F047, add-090).
- Coauthor verification only supports "team paper uses the work"; it never proves personal endorsement or independent gain.
- Any joint-judgment added/conflict, coauthor stop/unresolved, or insufficient evidence must go to review: call request_human_review(evidence_id, reason) before finishing. Never claim a pending review was already applied or that no review is needed.
- A table comparison only means baseline comparison (neutral); it is not a positive evaluation.
- When done, call action "finish" with action_input {{"answer": "concise Chinese answer with key facts/limits"}}.
- Keep thought brief. Use at most {max_steps} tool steps.
"""


def _tool_catalog() -> str:
    lines = []
    for tool in TOOLS:
        cols = ", ".join((tool.parameters.get("properties") or {}).keys())
        lines.append(f"- {tool.name}({cols}): {tool.description}")
    lines.append("- finish(answer): end the task and return the final Chinese answer.")
    return "\n".join(lines)


def _parse_json_object(text: str) -> Dict[str, Any]:
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        value = json.loads(raw)
        if isinstance(value, dict):
            return value
    except Exception:
        pass
    start = raw.find("{")
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(raw)):
        ch = raw[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
        else:
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        value = json.loads(raw[start : i + 1])
                        if isinstance(value, dict):
                            return value
                    except Exception:
                        break
                    break
    raise ValueError("no JSON object in model output")


def _trim_observation(value: Any, limit: int = 6000) -> str:
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[:limit] + ' ..."'


def run_react(
    task: str,
    *,
    scholar: str = "kaiyu",
    max_steps: int = 6,
    client: Any = None,
) -> Dict[str, Any]:
    """Run the LLM ReAct loop. ``client`` is an ``llm.client.LLMClient``-like object."""
    if client is None:
        from llm.client import LLMClient

        client = LLMClient(cache_dir=ROOT / "cache" / "llm_agent", max_tokens=900, temperature=0.0)
    ctx = AgentContext(scholar=scholar)
    trace: List[Dict[str, Any]] = []
    prompt = SYSTEM_TEMPLATE.format(tools=_tool_catalog(), task=task, max_steps=max_steps)
    history: List[str] = []
    final_answer = ""
    status = "max_steps"
    for step in range(1, max_steps + 1):
        step_prompt = prompt + "\n\nHistory:\n" + ("\n".join(history) if history else "(empty)")
        response = client.complete(step_prompt)
        if not response.ok:
            trace.append({"step": step, "error": response.error or "llm_error"})
            status = "llm_error"
            break
        try:
            action_doc = _parse_json_object(response.text)
        except Exception as exc:
            trace.append({"step": step, "error": f"parse_error: {exc}", "raw": response.text[:400]})
            status = "parse_error"
            break
        action = str(action_doc.get("action") or "").strip()
        action_input = action_doc.get("action_input")
        if not isinstance(action_input, dict):
            action_input = {}
        thought = str(action_doc.get("thought") or "").strip()
        record: Dict[str, Any] = {
            "step": step,
            "thought": thought,
            "action": action,
            "action_input": action_input,
            "cached": bool(getattr(response, "cached", False)),
        }
        if action == "finish":
            final_answer = str(action_input.get("answer") or "").strip()
            record["observation"] = {"finished": True}
            trace.append(record)
            status = "finished"
            break
        tool = TOOL_MAP.get(action)
        if tool is None:
            observation: Any = {"error": f"unknown tool: {action}"}
        else:
            try:
                ctx.tool_calls += 1
                observation = tool.fn(ctx, **action_input)
            except Exception as exc:  # noqa: BLE001
                observation = {"error": f"{type(exc).__name__}: {exc}"}
        record["observation"] = observation
        trace.append(record)
        history.append(
            "Step %d:\nThought: %s\nAction: %s(%s)\nObservation: %s"
            % (step, thought, action, json.dumps(action_input, ensure_ascii=False), _trim_observation(observation))
        )
    metrics = dict(getattr(client, "metrics", {}) or {})
    return {
        "task": task,
        "controller": "llm",
        "scholar": scholar,
        "model": getattr(client, "model", ""),
        "status": status,
        "final_answer": final_answer,
        "review_requests": ctx.review_requests,
        "steps": trace,
        "llm_metrics": {
            k: metrics.get(k)
            for k in ("requests", "cache_hits", "successful_calls", "errors", "input_tokens", "output_tokens")
            if k in metrics
        },
    }


# ---------------------------------------------------------------------------
# Scripted traces (offline reproducibility; same trace schema)
# ---------------------------------------------------------------------------
TASKS = {
    "f047": "核验俞凯 F5-TTS 证据 F047 的共同作者身份：引用句怎么说？共同作者能否核实？可以得出什么结论、不能得出什么结论？",
    "magic": "查看 206 篇联合判断实验中的 MAGIC-TTS（add-090）：正文证据是什么？表格证据是什么？是否应该补 B？是否需要人工复核？",
}


def run_scripted(task_name: str, scholar: str = "kaiyu") -> Dict[str, Any]:
    ctx = AgentContext(scholar=scholar)
    task = TASKS.get(task_name, task_name)
    steps: List[Dict[str, Any]] = []

    def call(step: int, thought: str, action: str, args: Dict[str, Any]) -> Dict[str, Any]:
        tool = TOOL_MAP[action]
        ctx.tool_calls += 1
        observation = tool.fn(ctx, **args)
        steps.append({"step": step, "thought": thought, "action": action, "action_input": args, "observation": observation})
        return observation

    if task_name == "f047":
        call(1, "先读取 F047 的引用句和判定，确认它是否属于采用/复用线索。", "get_evidence", {"evidence_id": "F047"})
        obs = call(2, "看最后作者行级身份，再查共同作者补查记录。", "get_coauthor_review", {"evidence_id": "F047", "scholar": "kaiyu"})
        call(3, "共同作者补查给出 verified_team，核对结论边界。", "get_identity", {"evidence_id": "F047", "scholar": "kaiyu"})
        answer = (
            "F047（Data Augmentation for Spoken Grammatical Error Correction）正文写明 "
            "“Our chosen TTS is a pretrained F5-TTS model [20]”，属于预训练模型复用。"
            "补查把缩写 M. Gales 对齐全名 Mark J. F. Gales，回读 PDF 首页确认单一机构 University of Cambridge，"
            "并在 ISCA 名录与 Emmanuel 学院主页交叉确认 IEEE Fellow / ISCA Fellow，状态为 verified_team。"
            "结论只能限定为“团队论文采用/使用了 F5-TTS”，不能写成 Gales 个人推荐、个人评价或独立增益。"
        )
        steps.append({"step": 4, "thought": "证据闭环，输出限定结论。", "action": "finish", "action_input": {"answer": answer}, "observation": {"finished": True}})
        return {
            "task": task,
            "controller": "scripted",
            "scholar": scholar,
            "model": "",
            "status": "finished",
            "final_answer": answer,
            "review_requests": ctx.review_requests,
            "steps": steps,
        }
    if task_name == "magic":
        obs = call(1, "查找联合判断记录 add-090。", "get_joint_review", {"key_or_query": "add-090"})
        joint = (obs.get("joint") or {}) if isinstance(obs, dict) else {}
        answer = (
            f"MAGIC-TTS（add-090）原判 {joint.get('before')}：正文第 6 页把 F5-TTS Base 作为 zero-shot TTS backbone（A），"
            f"并从官方 F5-TTS Base checkpoint 继续训练（R）。第 7 页表 1 中 F5-TTS Base 目标行有连续数值，"
            f"同表有 Baseline CPT final / MAGIC CPT final 等对照行，表头有 C-MAE/P-MAE/C-Corr/P-Corr/F1 等指标，"
            f"联合规则建议补 B，得到 {joint.get('after')}（status={joint.get('status')}）。"
            "表格对比只说明它被作为基线比较，不等于正面评价；补判只进入复核，不自动改写原判。"
        )
        steps.append({"step": 2, "thought": "规则返回 added B，输出并保留复核要求。", "action": "finish", "action_input": {"answer": answer}, "observation": {"finished": True}})
        return {
            "task": task,
            "controller": "scripted",
            "scholar": scholar,
            "model": "",
            "status": "finished",
            "final_answer": answer,
            "review_requests": ctx.review_requests,
            "steps": steps,
        }
    raise SystemExit(f"unknown scripted task: {task_name}; choose from {sorted(TASKS)}")


def to_markdown(trace: Dict[str, Any]) -> str:
    lines = [
        "# ReAct trace",
        "",
        f"- task: {trace.get('task')}",
        f"- controller: {trace.get('controller')}",
        f"- model: {trace.get('model')}",
        f"- status: {trace.get('status')}",
        f"- tools called: {sum(1 for s in trace.get('steps', []) if s.get('action') not in ('finish', None))}",
        "",
    ]
    for step in trace.get("steps") or []:
        lines.append(f"## Step {step.get('step')}")
        if step.get("error"):
            lines.append(f"- error: {step.get('error')}")
            continue
        lines.append(f"**Thought**：{step.get('thought')}")
        lines.append("")
        lines.append(f"**Action**：`{step.get('action')}` `{json.dumps(step.get('action_input'), ensure_ascii=False)}`")
        lines.append("")
        obs = step.get("observation")
        obs_text = json.dumps(obs, ensure_ascii=False)
        if len(obs_text) > 1500:
            obs_text = obs_text[:1500] + " ..."
        lines.append(f"**Observation**：`{obs_text}`")
        lines.append("")
    lines.append("## Final answer")
    lines.append("")
    lines.append(trace.get("final_answer") or "")
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="ReAct / tool-calling agent over existing evidence")
    parser.add_argument("--task", default="f047", help="f047 | magic | or a custom Chinese task description for llm controller")
    parser.add_argument("--controller", choices=["llm", "scripted"], default="llm")
    parser.add_argument("--scholar", default="kaiyu")
    parser.add_argument("--max-steps", type=int, default=6)
    parser.add_argument("--out", type=Path, default=None, help="trace JSON path")
    args = parser.parse_args(argv)

    if args.controller == "scripted":
        trace = run_scripted(args.task, args.scholar)
    else:
        task = TASKS.get(args.task, args.task)
        trace = run_react(task, scholar=args.scholar, max_steps=args.max_steps)
    trace["generated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")

    out_path = args.out
    if out_path is None:
        out_path = ROOT / "docs" / "agent_runs" / f"{args.task}_{args.controller}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(trace, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_path = out_path.with_suffix(".md")
    md_path.write_text(to_markdown(trace), encoding="utf-8")
    print(json.dumps({"status": trace.get("status"), "steps": len(trace.get("steps") or []),
                      "out": str(out_path), "md": str(md_path)}, ensure_ascii=False))
    return 0 if trace.get("status") == "finished" else 1


if __name__ == "__main__":
    raise SystemExit(main())
