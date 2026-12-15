"""LLM rubric：只读 quote + 前后一段 context，输出固定 JSON。

设计约束（SPEC v0.6）：
- LLM 不读整篇论文；输入只有 quote、context、work_type、aliases；
- 输出必须是纯 JSON；不是 JSON 就重试/回退，不猜；
- 没有 span → `unclear`；没有 quote → 不能 positive；
- baseline 语境优先于 SOTA；
- 失败时回退规则版，并标 `llm_mode=fallback`。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional

from extract.classify import classify as rule_classify

ALLOWED_IMPACT_TYPES = {
    "method_adoption",
    "method_extension",
    "dataset_or_resource_reuse",
    "positive_evaluation",
    "baseline_comparison",
    "background_mention",
    "negative_critique",
    "off_topic",
    "unclear",
}

RESOURCE_KINDS = {"dataset", "code", "model", "na"}
DATASET_WORK_KINDS = {"dataset", "benchmark", "resource", "数据集", "评测基准", "数据/基准"}
METHOD_WORK_KINDS = {"method", "model", "方法", "模型"}

POLARITY_BY_IMPACT = {
    "method_adoption": "positive",
    "method_extension": "positive",
    "dataset_or_resource_reuse": "positive",
    "positive_evaluation": "positive",
    "baseline_comparison": "neutral",
    "background_mention": "neutral",
    "negative_critique": "negative",
    "off_topic": "unclear",
    "unclear": "unclear",
}

RUBRIC = """You are an evidence classifier for citation context analysis.
Read ONLY the quote, the surrounding context, and the citing paper's title/venue.
Do not use outside knowledge beyond judging whether the citing paper's field matches.

Return exactly one JSON object, no markdown, with keys:
{"impact_type": "...", "polarity": "...", "resource_kind": "dataset|code|model|na",
 "quote_id": "...", "span": "...", "rationale": "...",
 "confidence": "high|medium|low"}

Allowed impact_type values and rules:
- method_adoption: the citing work uses the target method as a component,
  in first person or passive voice (e.g. "we use X", "X is used as the encoder").
  Exclude cases where X is only "as a baseline" or "as a benchmark".
- method_extension: the citing work explicitly extends/improves/builds on X.
- dataset_or_resource_reuse: the citing work uses/evaluates/trains/ablates/
  experiments on the target dataset, benchmark, code, or model resource. This
  includes "we use WebSRC" and "implementation is based on the official code
  provided by WebSRC". It does NOT include merely introducing or citing the
  dataset. Set resource_kind to dataset, code, or model accordingly.
- positive_evaluation: the citing work explicitly evaluates the target work
  itself with qualitative evaluative language: effective, strong, promising,
  successful, superior design, novel, robust. Numerical/table results such as
  "achieves the highest accuracy", "improves by 5.5 points", or a row of
  benchmark numbers are NOT positive_evaluation; use baseline_comparison or
  background_mention instead. Exclude "SOTA model X" when X is only a baseline
  or a compared system.
- baseline_comparison: the target is used as a baseline/benchmark/comparison,
  or the sentence only reports a performance number/table result without a
  qualitative evaluation. Even if the sentence also mentions SOTA or
  "outperforms", the polarity is neutral.
- background_mention: related-work list, general citation, no use or evaluation.
- negative_critique: limitation/fail/worse/inferior/cannot.
- off_topic: the citing paper is clearly from an unrelated field. Use the
  citing_title and venue: e.g. an accounting/sustainability/medical paper
  citing a science benchmark is off_topic even if the sentence looks like a
  baseline comparison.
- unclear: the context is insufficient.

Work-type guard:
- If work_type is a method/model (e.g. "method", "model"), then
  "use/evaluate with X" or "X as one of the models" is method_adoption or
  baseline_comparison, NEVER dataset_or_resource_reuse. Dataset/resource reuse
  is reserved for dataset/benchmark/resource works.

Polarity values: positive, neutral, negative, mixed, unclear.
Polarity rules:
- Reusing a dataset/code/model resource is positive when the citing work
  actually uses it and reports no negative result for the target.
- If the citing work uses the dataset but reports a negative/dropping result
  on it (worse, drops by, degrades, underperforms), polarity is neutral, or
  mixed if it also reports gains. Do NOT return positive just because the
  dataset is used.
- baseline_comparison and background_mention are neutral; off_topic and
  unclear are unclear.
Hard rules:
1. If you cannot quote an exact span from the quote, return impact_type=unclear.
2. If the quote is empty, never return positive.
3. Baseline context overrides SOTA: "as baseline/as benchmark/comparison"
   means baseline_comparison and neutral.
4. The span must be an exact substring of the quote (copy it verbatim).
"""


def build_prompt(
    quote: str,
    context: str,
    *,
    quote_id: str,
    work_type: str,
    aliases: Iterable[str],
    citing_title: str = "",
    citing_venue: str = "",
) -> str:
    alias_text = ", ".join(a for a in aliases if a) or "(none)"
    return (
        RUBRIC
        + "\n\n--- INPUT ---\n"
        + f"quote_id: {quote_id}\n"
        + f"work_type: {work_type or 'unknown'}\n"
        + f"citing_title: {citing_title or '(unknown)'}\n"
        + f"venue: {citing_venue or '(unknown)'}\n"
        + f"aliases: {alias_text}\n"
        + "quote:\n"
        + (quote or "")
        + "\n\ncontext:\n"
        + (context or "")
        + "\n\nReturn only the JSON object."
    )


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def _extract_json(text: str) -> Dict[str, Any]:
    """从模型输出里取第一个可解析的 JSON 对象。

    兼容三种情况：纯 JSON、```json 围栏、JSON 前后带解释文字；
    另外尝试去掉对象末尾的多余逗号。
    """
    raw = (text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.I)
        raw = re.sub(r"\s*```$", "", raw)
    candidates = [raw]
    for match in re.finditer(r"\{", raw):
        start = match.start()
        depth = 0
        in_str = False
        escape = False
        for i in range(start, len(raw)):
            ch = raw[i]
            if in_str:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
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
                        candidates.append(raw[start : i + 1])
                        break
    for candidate in candidates:
        for fixed in (
            candidate,
            re.sub(r",\s*([}\]])", r"\1", candidate),
        ):
            try:
                value = json.loads(fixed)
            except Exception:
                continue
            if isinstance(value, dict):
                return value
    raise ValueError("llm_output_not_json")


_BASELINE_CONTEXT = re.compile(
    r"(?<![\w-])(?:as\s+(?:the\s+|a\s+)?(?:baseline|benchmark|comparison)|"
    r"benchmark\s+approaches?|baseline\s+models?|baselines?)(?![\w-])",
    re.I,
)


def _baseline_near_alias(text: str, aliases: Iterable[str]) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text or "", re.I):
            window = (text or "")[max(0, match.start() - 220) : match.end() + 220]
            if _BASELINE_CONTEXT.search(window):
                return True
    return False


_EVALUATIVE_WORD = re.compile(
    r"\b(?:effective|strong|promising|successful|excellent|superior|novel|"
    r"impressive|robust|well-designed|works?\s+well)\b",
    re.I,
)
_METRIC_RESULT = re.compile(
    r"\b(?:accuracy|f1|em|ex|score|points?|percent|%|highest|best|"
    r"outperform(?:s|ed)?|surpass(?:es|ed)?)\b",
    re.I,
)
_NEGATIVE_RESULT = re.compile(
    r"\b(?:worse|drops?|dropped|decreas(?:e|es|ed|ing)|degrad(?:e|es|ed|ing)|"
    r"lower|underperform(?:s|ed|ing)?|fails?|failed|not\s+improve|"
    r"no\s+improvement|negative)\b",
    re.I,
)
_POSITIVE_RESULT = re.compile(
    r"\b(?:improv(?:e|es|ed|ing)|gain(?:s|ed)?|increas(?:e|es|ed|ing)|"
    r"boost(?:s|ed)?|higher|better|outperform(?:s|ed)?)\b",
    re.I,
)
_CODE_REUSE = re.compile(
    r"\b(?:official|source|released|public)\s+code\b|\bcodebase\b|"
    r"\bgithub\b|\brepositor(?:y|ies)\b|\bimplementation\s+(?:is\s+)?based\s+on\b|"
    r"\bbased\s+on\s+the\s+official\s+code\b",
    re.I,
)
_MODEL_RESOURCE = re.compile(
    r"\b(?:checkpoint|pre-?trained\s+(?:language\s+)?model|model\s+zoo|"
    r"pre-?trained\s+weights|weights)\b",
    re.I,
)
_DATASET_RESOURCE = re.compile(
    r"\b(?:dataset|data\s+set|benchmark|corpus|corpora|test\s+set)\b", re.I
)


def _work_kind_is_dataset(work_kind: str) -> bool:
    return (work_kind or "").strip().lower() in DATASET_WORK_KINDS


def _work_kind_is_method(work_kind: str) -> bool:
    return (work_kind or "").strip().lower() in METHOD_WORK_KINDS


def _has_evaluative_word(text: str) -> bool:
    return bool(_EVALUATIVE_WORD.search(text or ""))


def _has_negative_result(text: str) -> bool:
    return bool(_NEGATIVE_RESULT.search(text or ""))


def _has_positive_result(text: str) -> bool:
    return bool(_POSITIVE_RESULT.search(text or ""))


def _infer_resource_kind(text: str, *, work_kind: str = "") -> str:
    """从 quote/context 推断 dataset / code / model；推断不出时按工作类型。"""
    text = text or ""
    if _CODE_REUSE.search(text):
        return "code"
    if _MODEL_RESOURCE.search(text):
        return "model"
    if _DATASET_RESOURCE.search(text):
        return "dataset"
    return "dataset" if _work_kind_is_dataset(work_kind) else "na"


def _remap_method_resource(
    impact: str,
    *,
    quote: str,
    context: str,
    aliases: Iterable[str],
    work_kind: str,
) -> str:
    """方法类工作被写成 dataset_reuse 时的 work_type 守卫。

    方法/模型类代表作只可能是 method_adoption（把目标当组件）或
    baseline_comparison（把目标当对照/评测模型），不能是数据集复用。
    """
    if impact != "dataset_or_resource_reuse" or not _work_kind_is_method(work_kind):
        return impact
    text = (quote or "") + " " + (context or "")
    if _baseline_near_alias(text, aliases) or re.search(
        r"\bcompar(?:e|es|ed|ing|ison)\b", text, re.I
    ):
        return "baseline_comparison"
    return "method_adoption"


def _as_judgment(
    value: Dict[str, Any],
    *,
    quote: str,
    context: str,
    quote_id: str,
    aliases: Iterable[str],
    source: str,
    work_kind: str = "",
    citing_title: str = "",
    citing_venue: str = "",
) -> Dict[str, Any]:
    impact = str(value.get("impact_type") or "").strip()
    polarity = str(value.get("polarity") or "").strip()
    resource_kind = str(value.get("resource_kind") or "").strip().lower()
    span = value.get("span")
    rationale = str(value.get("rationale") or "").strip()
    confidence = str(value.get("confidence") or "").strip().lower()
    notes: List[str] = []
    judgement_text = (quote or "") + " " + (context or "")

    if impact not in ALLOWED_IMPACT_TYPES:
        notes.append("invalid_impact_type")
        impact = "unclear"
    if confidence not in ("high", "medium", "low"):
        confidence = "low"

    # 硬规则 1：没有 span → unclear。
    if not isinstance(span, str) or not span.strip():
        notes.append("no_span")
        impact = "unclear"
        polarity = "unclear"
    else:
        span = span.strip()
        # 硬规则 4：span 必须是 quote 的逐字子串（空白归一化后比较）。
        if not quote or _norm(span).lower() not in _norm(quote).lower():
            notes.append("span_not_in_quote")
            impact = "unclear"
            polarity = "unclear"

    # 硬规则 2：没有 quote → 不能 positive。
    if not _norm(quote):
        notes.append("empty_quote")
        impact = "unclear"
        polarity = "unclear"

    # 硬规则 3：baseline 语境优先于 SOTA / 正面评价 / 采用。
    if impact in ("positive_evaluation", "method_adoption", "method_extension"):
        if _baseline_near_alias(judgement_text, aliases):
            notes.append("baseline_overrides_positive")
            impact = "baseline_comparison"

    # v0.6.1 守卫 1：方法/模型类工作的 "use/evaluate with X" 不是数据集复用。
    remapped = _remap_method_resource(
        impact,
        quote=quote,
        context=context,
        aliases=aliases,
        work_kind=work_kind,
    )
    if remapped != impact:
        notes.append("work_type_guard:method_not_dataset")
        impact = remapped

    # v0.6.1 守卫 2：positive_evaluation 必须有定性评价词；
    # 纯数字/表格结果降为 baseline_comparison。
    if impact == "positive_evaluation" and not _has_evaluative_word(quote):
        notes.append("positive_evaluation_without_evaluative_word")
        if _METRIC_RESULT.search(quote or ""):
            notes.append("metric_result_not_qualitative_evaluation")
        impact = "baseline_comparison"

    # v0.6.1 守卫 3：resource_kind 只对资源复用有意义。
    if impact == "dataset_or_resource_reuse":
        if resource_kind not in RESOURCE_KINDS or resource_kind == "na":
            resource_kind = _infer_resource_kind(judgement_text, work_kind=work_kind)
        if resource_kind not in RESOURCE_KINDS:
            notes.append("invalid_resource_kind")
            resource_kind = _infer_resource_kind(judgement_text, work_kind=work_kind)
    else:
        resource_kind = "na"

    expected = POLARITY_BY_IMPACT.get(impact, "unclear")
    if impact in ("baseline_comparison", "background_mention", "off_topic", "unclear"):
        polarity = expected
    elif polarity not in ("positive", "neutral", "negative", "mixed", "unclear"):
        polarity = expected

    if impact in ("method_adoption", "method_extension", "positive_evaluation"):
        polarity = "positive"
    elif impact == "dataset_or_resource_reuse":
        # v0.6.1：资源复用不再无条件 positive。使用数据集但报告负向/下降结果
        # 时，neutral（同时有提升则 mixed）。
        if _has_negative_result(judgement_text):
            notes.append("negative_result_on_target")
            polarity = "mixed" if _has_positive_result(judgement_text) else "neutral"
        else:
            polarity = "positive"

    return {
        "impact_type": impact,
        "polarity": polarity,
        "resource_kind": resource_kind,
        "quote_id": quote_id,
        "span": span if isinstance(span, str) else "",
        "rationale": rationale,
        "confidence": confidence,
        "notes": notes,
        "judged_by": source,
        "citing_title": citing_title or "",
        "citing_venue": citing_venue or "",
    }


def parse_judgment(
    raw_text: str,
    *,
    quote: str,
    context: str,
    quote_id: str,
    aliases: Iterable[str],
    source: str = "llm",
    work_kind: str = "",
    citing_title: str = "",
    citing_venue: str = "",
) -> Dict[str, Any]:
    """解析 LLM 纯 JSON；失败抛 ValueError，由调用方回退。"""
    value = _extract_json(raw_text)
    return _as_judgment(
        value,
        quote=quote,
        context=context,
        quote_id=quote_id,
        aliases=aliases,
        source=source,
        work_kind=work_kind,
        citing_title=citing_title,
        citing_venue=citing_venue,
    )


_RULE_TO_RUBRIC = {
    "method_adoption": "method_adoption",
    # v1.0.1：规则层的第三方采用独立类型；rubric 仍归到 method_adoption。
    "third_party_adoption": "method_adoption",
    "method_extension": "method_extension",
    "dataset_or_resource_reuse": "dataset_or_resource_reuse",
    "model_reuse": "method_adoption",
    "positive_evaluation": "positive_evaluation",
    "baseline_comparison": "baseline_comparison",
    "background_mention": "background_mention",
    "negative_critique": "negative_critique",
    "off_topic_citation": "off_topic",
    "self_citation": "background_mention",
    "other": "unclear",
}


def _enum_value(value: Any) -> Any:
    return getattr(value, "value", value)


def rule_fallback(
    quote: str,
    *,
    quote_id: str,
    work_aliases: Iterable[str],
    work_kind: str = "",
    citing_authors: Iterable[str] = (),
    work_authors: Iterable[str] = (),
    citing_title: str = "",
    citing_venue: str = "",
    field_keywords: Iterable[str] = (),
    target_ref_id: str = "",
    marker: str = "",
    anchor_source: str = "",
) -> Dict[str, Any]:
    """规则版 baseline；映射到 rubric 的 impact_type / polarity。"""
    raw = rule_classify(
        quote,
        work_aliases=list(work_aliases),
        citing_authors=citing_authors,
        work_authors=work_authors,
        work_kind=work_kind,
        citing_title=citing_title,
        citing_venue=citing_venue,
        field_keywords=field_keywords,
        target_ref_id=target_ref_id,
        marker=marker,
        anchor_source=anchor_source,
    )
    impact_raw = str(_enum_value(raw.get("impact_type")) or "")
    impact = _RULE_TO_RUBRIC.get(impact_raw, "unclear")
    polarity = str(_enum_value(raw.get("polarity")) or "unclear")
    resource_kind = str(raw.get("resource_kind") or "").strip().lower()
    if impact == "dataset_or_resource_reuse":
        if resource_kind not in RESOURCE_KINDS or resource_kind == "na":
            resource_kind = _infer_resource_kind(
                quote + " " + (citing_title or "") + " " + (citing_venue or ""),
                work_kind=work_kind,
            )
    else:
        resource_kind = "na"
    if impact in ("method_adoption", "method_extension", "positive_evaluation"):
        polarity = "positive"
    elif impact == "dataset_or_resource_reuse":
        # 规则版也遵守 v0.6.1：负向结果不升 positive。
        if _has_negative_result(quote):
            polarity = "mixed" if _has_positive_result(quote) else "neutral"
        else:
            polarity = "positive"
    elif impact in ("baseline_comparison", "background_mention"):
        polarity = "neutral"
    elif impact == "off_topic":
        polarity = "unclear"
    return {
        "impact_type": impact,
        "polarity": polarity,
        "resource_kind": resource_kind,
        "quote_id": quote_id,
        "span": _norm(quote),
        "rationale": str(raw.get("rationale") or ""),
        "confidence": str(_enum_value(raw.get("evidence_confidence")) or "low"),
        "notes": [f"rule_id:{raw.get('rule_id') or ''}"],
        "judged_by": "rule",
        "raw_rule_impact_type": impact_raw,
        "signal_refs": list(raw.get("signal_refs") or []),
        "anchor_source": str(raw.get("anchor_source") or ""),
        "needs_review": bool(raw.get("needs_review")),
    }


def classify_quote(
    quote: str,
    context: str,
    *,
    quote_id: str,
    work_aliases: Iterable[str],
    work_kind: str = "",
    client=None,
    citing_authors: Iterable[str] = (),
    work_authors: Iterable[str] = (),
    citing_title: str = "",
    citing_venue: str = "",
    field_keywords: Iterable[str] = (),
    target_ref_id: str = "",
    marker: str = "",
    anchor_source: str = "",
) -> Dict[str, Any]:
    """LLM 判定 + 规则 baseline；返回含 `llm_vs_rule` 的组合结果。

    不抛异常：LLM 失败/非 JSON 时回退规则，标 `llm_mode=fallback`。
    """
    aliases = [a for a in work_aliases if a]
    rule = rule_fallback(
        quote,
        quote_id=quote_id,
        work_aliases=aliases,
        work_kind=work_kind,
        citing_authors=citing_authors,
        work_authors=work_authors,
        citing_title=citing_title,
        citing_venue=citing_venue,
        field_keywords=field_keywords,
        target_ref_id=target_ref_id,
        marker=marker,
        anchor_source=anchor_source,
    )
    prompt = build_prompt(
        quote,
        context,
        quote_id=quote_id,
        work_type=work_kind,
        aliases=aliases,
        citing_title=citing_title,
        citing_venue=citing_venue,
    )
    response = client.complete(prompt) if client is not None else None
    if response is None or not response.ok:
        if client is not None and hasattr(client, "record_fallback"):
            client.record_fallback()
        return {
            "llm_mode": "fallback",
            "llm_vs_rule": "fallback",
            "llm": None,
            "rule": rule,
            "primary": rule,
            "prompt_sha256": getattr(response, "prompt_sha256", ""),
            "model": getattr(response, "model", "") or getattr(client, "model", ""),
            "llm_error": getattr(response, "error", "") if response else "no_client",
        }
    try:
        llm = parse_judgment(
            response.text,
            quote=quote,
            context=context,
            quote_id=quote_id,
            aliases=aliases,
            source="llm",
            work_kind=work_kind,
            citing_title=citing_title,
            citing_venue=citing_venue,
        )
    except Exception as exc:  # noqa: BLE001
        if hasattr(client, "record_fallback"):
            client.record_fallback()
        return {
            "llm_mode": "fallback",
            "llm_vs_rule": "fallback",
            "llm": None,
            "rule": rule,
            "primary": rule,
            "prompt_sha256": response.prompt_sha256,
            "model": response.model,
            "llm_error": f"parse_error:{type(exc).__name__}:{exc}; raw={response.text[:180]!r}",
        }
    agree = llm["impact_type"] == rule["impact_type"]
    return {
        "llm_mode": "llm",
        "llm_vs_rule": "agree" if agree else "disagree",
        "llm": llm,
        "rule": rule,
        "primary": llm,
        "prompt_sha256": response.prompt_sha256,
        "model": response.model,
        "llm_cached": response.cached,
        "usage": dict(response.usage),
        "llm_error": "",
    }


def compare_judgments(llm: Optional[Dict[str, Any]], rule: Dict[str, Any], mode: str) -> str:
    """独立比较函数，便于测试与报告复算。"""
    if mode == "fallback" or not llm:
        return "fallback"
    return "agree" if llm.get("impact_type") == rule.get("impact_type") else "disagree"
