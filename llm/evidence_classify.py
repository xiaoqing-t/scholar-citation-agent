"""Evidence-level LLM annotation for citation contexts.

One call sees *all* located quotes for an evidence row, not only the first
one. The model first selects the quote that actually shows how the citing
paper uses the target, then names the relation. Deterministic guards keep
the taxonomy boundary explicit.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

from llm.classify import _extract_json, _norm

ALLOWED_RELATIONS = {
    "component",
    "extension",
    "resource_model",
    "resource_dataset",
    "resource_code",
    "testbed",
    "positive_evaluation",
    "baseline",
    "background",
    "no_use",
    "uncertain",
}

RELATION_TO_IMPACT = {
    "component": "method_adoption",
    "extension": "method_extension",
    "resource_model": "dataset_or_resource_reuse",
    "resource_dataset": "dataset_or_resource_reuse",
    "resource_code": "dataset_or_resource_reuse",
    "testbed": "dataset_or_resource_reuse",
    "positive_evaluation": "positive_evaluation",
    "baseline": "baseline_comparison",
    "background": "background_mention",
    "no_use": "unclear",
    "uncertain": "unclear",
}

RUBRIC = """You are annotating citation contexts for a citation-impact study.

The TARGET is one specific paper/work by the scholar. You get up to three
text windows located in the CITING paper. The citing paper may use the
target in several ways. Your job is to choose the single window that best
shows the relation, then label that relation.

First decide whether the target itself is actually being used, extended,
evaluated, or only mentioned. Do not infer use from the target's title or
from a citation marker alone; the window must support it.

Allowed relations:
- component: the citing paper uses the target as a method/model component,
  backbone, base model, initialization, or fine-tuning starting point.
  Examples: "we use X as our encoder", "we initialize from X", "we fine-tune
  X", "X serves as the backbone".
- extension: the citing paper explicitly extends, improves, adapts, or builds
  on the target. Examples: "we extend X", "building on X", "X is adapted to".
- resource_model: the citing paper uses the target *model* as an off-the-shelf
  tool to produce data/evaluation material for a DIFFERENT task, as a frozen
  testbed, or as an evaluation instrument. The citing paper is not building
  its own core system from the target.
  Examples: "we use X to generate training data for a deepfake detector",
  "four frozen models are tested, including X", "we assess TTS using X".
  If the citing paper is itself a TTS/speech system and uses the target as
  its own generator/backbone, that is component, not resource_model.
- resource_dataset: the citing paper trains/evaluates/ablates on the target
  dataset or benchmark. Examples: "we train on X", "we sample from X".
- resource_code: the citing paper uses the target's released code.
- testbed: the target is used as an experimental testbed/system to evaluate
  another method, with no claim that the target is only a baseline.
- positive_evaluation: the citing paper explicitly praises the target itself
  with qualitative language (effective, strong, promising, novel, superior).
  Pure numbers/table results are not positive_evaluation.
- baseline: the target is only a baseline/comparison/one of N systems, or the
  window only reports its number in a table. Neutral.
- background: related-work list, generic citation, or no use/evaluation.
- no_use: the target is not actually used or evaluated (e.g. the citation
  marker is attached to a dataset/benchmark list and the target is only one
  of several unrelated references).
- uncertain: the window is genuinely insufficient.

Critical distinctions:
1. A released model used to generate/synthesize data for another task is
   resource_model. A released model used as the citing paper's own
   TTS/speech backbone or core generator is component. Read the citing title
   and the clause around the target to decide which one this is.
2. "We use X as the backbone and the baseline" is component: the explicit
   backbone/use clause wins; the word baseline alone does not erase adoption.
3. Merely listing X among systems ("X, Y, and Z", "three models", "one of
   four models") is baseline/background, not adoption. A comparison table is
   baseline. But "we select X", "we adopt X", or "X is used as our backbone"
   is use.
4. If the target is one of several references attached to a dataset or
   benchmark name, and the window says nothing specific about the target,
   use no_use, not resource_dataset.
5. A work can be a method and still be reused as a model resource. Never
   force model resource reuse into component.
6. Do not use outside knowledge; use only the target metadata and windows.
7. "Build on X", "extend X", "adapt X", or "our framework is based on X" is
   extension, even when the same sentence also calls X a baseline.
8. Do not call the relation resource_model merely because the target is a
   model. The use must be data generation/evaluation/testbed, not the citing
   paper's core method.

Return exactly one JSON object, no markdown:
{"selected_quote_id": "...", "relation": "...", "polarity": "positive|neutral|negative|unclear",
 "resource_kind": "model|dataset|code|na", "evidence_span": "...",
 "rationale": "...", "confidence": "high|medium|low"}

The evidence_span must be copied verbatim from the selected window. If no
window supports a positive relation, choose background/baseline/no_use.
"""


def _clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    return text if len(text) <= limit else text[:limit].rstrip() + " ..."


def build_evidence_prompt(
    *,
    target_title: str,
    target_kind: str,
    aliases: Iterable[str],
    citing_title: str,
    citing_venue: str,
    quotes: List[Dict[str, Any]],
) -> str:
    alias_text = ", ".join(a for a in aliases if a) or "(none)"
    lines = [
        RUBRIC,
        "",
        "--- TARGET ---",
        f"title: {target_title or '(unknown)'}",
        f"kind: {target_kind or 'unknown'}",
        f"aliases: {alias_text}",
        "",
        "--- CITING PAPER ---",
        f"title: {citing_title or '(unknown)'}",
        f"venue: {citing_venue or '(unknown)'}",
        "",
        "--- WINDOWS ---",
    ]
    for quote in quotes[:3]:
        qid = str(quote.get("quote_id") or "")
        section = str(quote.get("section") or "")
        text = str(quote.get("text") or "")
        full = str(quote.get("full_text") or "")
        lines.append(f"[{qid}] section: {section or '(unknown)'}")
        lines.append("quote: " + _clip(text, 1200))
        if full and _norm(full) != _norm(text):
            lines.append("paragraph: " + _clip(full, 1600))
        lines.append("")
    lines.append("Return only the JSON object.")
    return "\n".join(lines)


def _canon(text: str) -> str:
    return re.sub(r"[‐-―−]", "-", (text or "")).lower()


def _near_alias(text: str, aliases: Iterable[str], width: int = 320) -> str:
    low = _canon(text)
    for alias in aliases:
        if not alias:
            continue
        idx = low.find(_canon(alias))
        if idx >= 0:
            return text[max(0, idx - width) : idx + width]
    return text or ""


def _has_marker_list(text: str) -> bool:
    markers = re.findall(r"\[[^\]]{1,40}\]", text or "")
    return len(markers) >= 2


def _contains_any(text: str, words: Iterable[str]) -> bool:
    low = (text or "").lower()
    return any(w in low for w in words)


def _sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    return [p.strip() for p in parts if p.strip()]


def _fallback_span(quote: str, aliases: Iterable[str]) -> str:
    for sentence in _sentences(quote):
        low = _canon(sentence)
        if any(_canon(a) in low for a in aliases if a):
            return sentence
    for sentence in _sentences(quote):
        if re.search(r"\[[^\]]{1,40}\]|\([A-Z][^)]{0,60}\d{4}[a-z]?\)", sentence):
            return sentence
    return _norm(quote)[:500]


def classify_evidence(
    *,
    row: Dict[str, Any],
    target: Dict[str, Any],
    client: Any,
) -> Dict[str, Any]:
    """Classify one evidence row with one LLM call + deterministic guards."""
    quotes = [q for q in (row.get("quotes") or []) if isinstance(q, dict)]
    aliases = [str(a) for a in (target.get("aliases") or []) if a]
    citing = row.get("citing_ref") or {}
    prompt = build_evidence_prompt(
        target_title=str(target.get("title") or ""),
        target_kind=str(target.get("kind") or target.get("type") or ""),
        aliases=aliases,
        citing_title=str(citing.get("title") or ""),
        citing_venue=str(citing.get("venue") or ""),
        quotes=quotes,
    )
    response = client.complete(prompt) if client is not None else None
    if response is None or not response.ok:
        # The endpoint occasionally returns an empty text block. Retry once
        # with a short JSON-only reminder before falling back.
        retry = (
            client.complete(prompt + "\n\nReturn only the JSON object.")
            if client is not None
            else None
        )
        if retry is None or not retry.ok:
            # Last resort: one short window, no paragraph. This avoids the
            # endpoint's occasional empty response on long prompts.
            short_quotes = [
                {
                    "quote_id": q.get("quote_id"),
                    "section": q.get("section"),
                    "text": str(q.get("text") or "")[:700],
                }
                for q in quotes[:1]
            ]
            short_prompt = build_evidence_prompt(
                target_title=str(target.get("title") or ""),
                target_kind=str(target.get("kind") or target.get("type") or ""),
                aliases=aliases,
                citing_title=str(citing.get("title") or ""),
                citing_venue=str(citing.get("venue") or ""),
                quotes=short_quotes,
            )
            short = client.complete(short_prompt) if client is not None else None
            if short is None or not short.ok:
                return {
                    "llm_mode": "fallback",
                    "error": getattr(short or retry or response, "error", "no_client"),
                    "prompt_sha256": getattr(
                        short or retry or response, "prompt_sha256", ""
                    ),
                    "model": getattr(short or retry or response, "model", "")
                    or getattr(client, "model", ""),
                    "judgment": None,
                }
            response = short
        else:
            response = retry
    try:
        value = _extract_json(response.text)
    except Exception as first_exc:  # noqa: BLE001
        repair_prompt = (
            prompt
            + "\n\nYour previous output was not valid JSON. Return ONLY the "
            "single JSON object described above, with no prose and no code fence."
        )
        retry = client.complete(repair_prompt) if client is not None else None
        if retry is not None and retry.ok:
            try:
                value = _extract_json(retry.text)
                response = retry
            except Exception as exc:  # noqa: BLE001
                return {
                    "llm_mode": "fallback",
                    "error": f"parse_error:{type(exc).__name__}:{exc}",
                    "prompt_sha256": getattr(retry, "prompt_sha256", ""),
                    "model": getattr(retry, "model", "") or getattr(client, "model", ""),
                    "judgment": None,
                }
        else:
            return {
                "llm_mode": "fallback",
                "error": f"parse_error:{type(first_exc).__name__}:{first_exc}",
                "prompt_sha256": getattr(response, "prompt_sha256", ""),
                "model": getattr(response, "model", "") or getattr(client, "model", ""),
                "judgment": None,
            }

    qid = str(value.get("selected_quote_id") or "").strip()
    quote = next((q for q in quotes if str(q.get("quote_id") or "") == qid), None)
    if quote is None and quotes:
        quote = quotes[0]
        qid = str(quote.get("quote_id") or "")
    relation = str(value.get("relation") or "uncertain").strip().lower()
    polarity = str(value.get("polarity") or "unclear").strip().lower()
    resource_kind = str(value.get("resource_kind") or "na").strip().lower()
    confidence = str(value.get("confidence") or "low").strip().lower()
    rationale = str(value.get("rationale") or "").strip()
    span = str(value.get("evidence_span") or "").strip()
    qtext = str((quote or {}).get("text") or "")
    signal = ""

    if relation not in ALLOWED_RELATIONS:
        relation = "uncertain"
        signal = "invalid_relation"
    if confidence not in ("high", "medium", "low"):
        confidence = "low"

    # Guard: exact span, otherwise use a sentence around the target.
    if not span or _norm(span).lower() not in _norm(qtext).lower():
        span = _fallback_span(qtext, aliases)
        signal = (signal + ";span_repaired").strip(";")

    window = _near_alias(f"{qtext}\n{quote.get('full_text') or ''}", aliases)
    has_alias = any(_canon(a) in _canon(qtext) for a in aliases if a)
    low_window = window.lower()

    # Guard 0: explicit extension language wins over generic "component".
    if relation in ("component", "baseline") and re.search(
        r"\b(?:we\s+)?(?:extend|extends|extended|building\s+on|build\s+on|"
        r"builds\s+on|built\s+upon|adapted\s+from|our\s+framework\s+is\s+based\s+on)\b",
        low_window,
        re.I,
    ):
        relation = "extension"
        polarity = "positive"
        signal = (signal + ";extension_cue").strip(";")

    # Guard 0b: pure comparison/list language is baseline, unless there is an
    # explicit own-system clause.
    list_like = bool(
        re.search(
            r"\b(?:one\s+of|two|three|four|five|among|such\s+as|including)\b"
            r"[^.]{0,50}\b(?:models?|systems?|tools?|baselines?)\b",
            low_window,
            re.I,
        )
        or re.search(r"\b(?:models?|systems?)\s*:", low_window, re.I)
    )
    own_use = _contains_any(
        low_window,
        [
            "as our backbone",
            "as the backbone",
            "our backbone",
            "initialize from",
            "initialized from",
            "we fine-tune",
            "we finetune",
            "selected for final",
            "we select",
            "we adopt",
            "we use",
            "we employ",
        ],
    )
    if relation in ("component", "resource_model") and list_like and not own_use:
        relation = "baseline"
        polarity = "neutral"
        signal = (signal + ";list_like_baseline").strip(";")

    # Guard 0c: a pointer to another paper for implementation details is not
    # adoption, even when the target name is present.
    if relation in {
        "component",
        "extension",
        "resource_model",
        "resource_dataset",
        "resource_code",
        "testbed",
        "positive_evaluation",
    } and re.search(
        r"\b(?:refer\s+to|see)\b.{0,180}\b(?:implementation\s+details|details|appendix)\b",
        qtext,
        re.I | re.S,
    ):
        relation = "background"
        polarity = "neutral"
        signal = (signal + ";pointer_to_details").strip(";")

    # Guard 0d: praise of a group/list ("many classic works such as X have
    # achieved excellent results") is background, not target evaluation.
    if relation == "positive_evaluation" and re.search(
        r"\b(?:many|several|classic works|prior works|such as|among)\b", qtext, re.I
    ):
        relation = "background"
        polarity = "neutral"
        signal = (signal + ";group_praise").strip(";")

    # Guard 1: a multi-reference bracket with no target name is usually a
    # dataset/benchmark list, not evidence about the target itself.
    if relation in {
        "resource_model",
        "resource_dataset",
        "resource_code",
        "testbed",
        "component",
        "extension",
        "positive_evaluation",
    } and not has_alias and _has_marker_list(qtext):
        relation = "no_use"
        polarity = "unclear"
        signal = (signal + ";multi_marker_no_alias").strip(";")

    # Guard 2: baseline-only language cannot be adoption unless an explicit
    # component/use clause is also present.
    component_cue = _contains_any(
        window,
        [
            "as our backbone",
            "as the backbone",
            "backbone",
            "base model",
            "initialize from",
            "initialized from",
            "fine-tune",
            "finetune",
            "we use",
            "we adopt",
            "we employ",
            "we select",
            "built upon",
            "build on",
            "builds on",
            "we choose",
        ],
    )
    baseline_cue = _contains_any(
        window,
        [
            "as a baseline",
            "as the baseline",
            "as baseline",
            "baseline model",
            "compared with",
            "comparison",
        ],
    )
    if relation == "component" and baseline_cue and not component_cue:
        relation = "baseline"
        polarity = "neutral"
        signal = (signal + ";baseline_only").strip(";")

    # Guard 3: resource reuse needs a use/evaluation/generation verb.
    resource_cue = _contains_any(
        window,
        [
            "we use",
            "we used",
            "we employ",
            "we utilized",
            "utilize",
            "train on",
            "trained on",
            "training on",
            "sample from",
            "sampled from",
            "generate",
            "synthesize",
            "synthesized",
            "frozen",
            "testbed",
            "evaluate",
            "evaluated",
            "assess",
            "test",
            "benchmark",
            "protocol",
            "are used",
            "is used",
            "employed",
            "used for",
            "synthesizer",
            "generator",
            "implementation is based on",
            "official code",
        ],
    )
    if relation in {
        "resource_model",
        "resource_dataset",
        "resource_code",
        "testbed",
    } and not resource_cue:
        # A high/medium-confidence LLM judgment with the target name present
        # is usually right; only downgrade a low-confidence bare list.
        if confidence == "low" or not has_alias:
            relation = "background"
            polarity = "neutral"
            signal = (signal + ";resource_without_use_cue").strip(";")

    # Guard 4: qualitative evaluation needs a qualitative word.
    if relation == "positive_evaluation" and not _contains_any(
        window,
        [
            "effective",
            "strong",
            "promising",
            "successful",
            "excellent",
            "superior",
            "novel",
            "impressive",
            "robust",
            "well-designed",
            "works well",
            "high quality",
            "state-of-the-art",
        ],
    ):
        relation = "baseline"
        polarity = "neutral"
        signal = (signal + ";evaluation_without_evaluative_word").strip(";")

    # Guard 5: extension needs an explicit extension/adaptation cue.
    if relation == "extension" and not _contains_any(
        window,
        [
            "extend",
            "extends",
            "extended",
            "building on",
            "build on",
            "builds on",
            "built upon",
            "adapt",
            "adapted",
            "improve",
            "improves",
            "improved",
        ],
    ):
        relation = "component" if component_cue else "background"
        polarity = "positive" if relation == "component" else "neutral"
        signal = (signal + ";extension_without_cue").strip(";")

    # Guard 6: a pure list of models/tools used for comparison is baseline,
    # unless an explicit generation/testbed clause appears later.
    comparison_use = list_like or (
        "default inference" in low_window
        and "base model" in low_window
        and "generate" not in low_window
    )
    if relation == "resource_model" and comparison_use and not _contains_any(
        low_window,
        [
            "frozen models are tested",
            "generated data using",
            "generate data using",
            "follow the cross-sentence protocol",
            "as the synthesizer",
            "as a synthesizer",
        ],
    ):
        relation = "baseline"
        polarity = "neutral"
        signal = (signal + ";model_list_baseline").strip(";")

    # Guard 7: recover explicit uses that the LLM under-called as background
    # or baseline. These are narrow, pattern-level corrections.
    if relation in ("no_use", "baseline", "background") and has_alias:
        if _contains_any(
            low_window,
            [
                "frozen models are tested",
                "generated data using",
                "generate data using",
                "follow the cross-sentence protocol",
                "as the synthesizer",
                "as a synthesizer",
                "utilize three advanced expressive tts systems",
            ],
        ):
            relation = (
                "resource_model"
                if str(target.get("kind") or target.get("type") or "").lower()
                in ("method", "model", "方法", "模型")
                else "resource_dataset"
            )
            polarity = "positive"
            signal = (signal + ";resource_use_recovered").strip(";")
        elif _contains_any(low_window, ["adopt its training setup"]):
            relation = "extension"
            polarity = "positive"
            signal = (signal + ";extension_recovered").strip(";")
        elif (
            "select" in low_window
            and "tools" in low_window
            and "systematic analysis" in low_window
        ) or (
            "select" in low_window
            and "pretrained" in low_window
            and ("fine-tun" in low_window or "finetun" in low_window)
        ):
            relation = "component"
            polarity = "positive"
            signal = (signal + ";component_recovered").strip(";")

    # Guard 8: if the selected window is only a list/comparison but another
    # located window contains a direct resource-use cue, use that window.
    if relation in ("baseline", "background", "no_use") and has_alias:
        all_text = "\n".join(str(q.get("text") or "") for q in quotes)
        for cue in (
            "follow the cross-sentence protocol",
            "for generating deepfake",
            "generating deepfake speech",
            "generated data using",
            "generate data using",
            "frozen models are tested",
        ):
            if cue in _canon(all_text):
                hit = next(
                    (
                        q
                        for q in quotes
                        if any(a and _canon(a) in _canon(str(q.get("text") or "")) for a in aliases)
                        and cue in _canon(str(q.get("text") or ""))
                    ),
                    None,
                )
                if hit is not None:
                    qid = str(hit.get("quote_id") or qid)
                    qtext = str(hit.get("text") or "")
                    span = _fallback_span(qtext, aliases)
                    relation = "resource_model"
                    polarity = "positive"
                    signal = (signal + ";other_window_resource").strip(";")
                    break

    impact = RELATION_TO_IMPACT.get(relation, "unclear")
    if impact in ("method_adoption", "method_extension", "positive_evaluation"):
        polarity = "positive"
    elif impact == "dataset_or_resource_reuse":
        polarity = "positive"
        if resource_kind not in ("model", "dataset", "code", "na"):
            resource_kind = "na"
        if resource_kind == "na":
            resource_kind = (
                "model" if relation in ("resource_model", "testbed") else "dataset"
            )
    elif impact in ("baseline_comparison", "background_mention"):
        polarity = "neutral"
        resource_kind = "na"
    else:
        polarity = "unclear"
        resource_kind = "na"

    return {
        "llm_mode": "llm",
        "error": "",
        "prompt_sha256": getattr(response, "prompt_sha256", ""),
        "model": getattr(response, "model", "") or getattr(client, "model", ""),
        "judgment": {
            "impact_type": impact,
            "polarity": polarity,
            "resource_kind": resource_kind,
            "quote_id": qid,
            "span": span,
            "rationale": rationale,
            "confidence": confidence,
            "relation": relation,
            "guard_signals": [s for s in signal.split(";") if s],
            "judged_by": "llm",
        },
    }
