"""Deterministic post-guards for LLM citation judgments.

The LLM is good at reading the paragraph, but it repeatedly labels
"use a released model to synthesize data / frozen testbed / evaluation
protocol" as method_adoption. These guards only enforce the taxonomy
boundary; they do not replace the LLM's reading.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List

POSITIVE = "positive"
METHOD = "method_adoption"
EXTENSION = "method_extension"
RESOURCE = "dataset_or_resource_reuse"
BASELINE = "baseline_comparison"
BACKGROUND = "background_mention"
NEGATIVE = "negative_critique"
UNCLEAR = "unclear"

USE_VERB = re.compile(
    r"\b(?:we|our)\b.{0,50}\b(?:use|used|using|utilize|utilized|leverage|"
    r"employ|employed|adopt|adopted|train|trained|fine-?tune|select|selected)\b",
    re.I,
)
LIST_VERB = re.compile(
    r"\b(?:one of|two|three|four|five|among|such as|including|"
    r"representative (?:systems|models|tools))\b",
    re.I,
)
CITE = re.compile(r"\[[^\]]{1,40}\]")
RESOURCE_USE = re.compile(
    r"\b(?:generate|generates|generated|generating|synthesize|synthesized|"
    r"synthesis|produce|produced|frozen|testbed|evaluation protocol|"
    r"evaluate|evaluated|test|tested|assess|assessed)\b",
    re.I,
)
MODEL_ADOPT = re.compile(
    r"\b(?:initialize(?:d|s)? from|build(?:s|ing)? (?:up)?on|built (?:up)?on|"
    r"fine-?tune(?:d|s)?|as (?:our |the )?(?:backbone|base model)|"
    r"base model|component)\b",
    re.I,
)
NEGATIVE_RESULT = re.compile(
    r"\b(?:worse|drops?|degrad(?:e|es|ed|ing)|underperform(?:s|ed)?|"
    r"fails?|failed|no improvement|lower)\b",
    re.I,
)


def _near(alias: str, text: str, width: int = 260) -> str:
    lower = text.lower()
    idx = lower.find(alias.lower())
    if idx < 0:
        return text[: width * 2]
    return text[max(0, idx - width) : idx + width]


def _has_alias(aliases: Iterable[str], text: str) -> bool:
    return any(a and a.lower() in text.lower() for a in aliases)


def guard_judgment(
    *,
    quote: str,
    context: str,
    work_kind: str,
    aliases: Iterable[str],
    llm: Dict[str, Any] | None,
    rule: Dict[str, Any] | None,
) -> Dict[str, Any]:
    """Return a guarded copy of the LLM judgment (or rule if no LLM).

    Adds ``guard_signals``; never invents an evidence span.
    """
    aliases = [a for a in aliases if a]
    text = f"{quote}\n{context}"
    base = dict(llm or rule or {})
    impact = str(base.get("impact_type") or UNCLEAR)
    polarity = str(base.get("polarity") or UNCLEAR)
    signals: List[str] = []
    alias = next((a for a in aliases if a.lower() in text.lower()), "")

    if not alias:
        return {**base, "guard_signals": []}

    window = _near(alias, text)
    has_use = bool(USE_VERB.search(window))
    cites = len(CITE.findall(window))

    # 1) list / one-of-N: only for LLM-only positives; do not flip
    #    rule-version positives that were already audited.
    rule_pos_for_list = str((rule or {}).get("polarity") or "") == POSITIVE
    if (
        polarity == POSITIVE
        and not rule_pos_for_list
        and (cites >= 2 or LIST_VERB.search(window))
        and not has_use
        and not MODEL_ADOPT.search(window)
        and not RESOURCE_USE.search(window)
    ):
        return {
            **base,
            "impact_type": BACKGROUND,
            "polarity": "neutral",
            "resource_kind": "na",
            "guard_signals": ["list_or_one_of_n"],
        }

    # 2) model resource reuse: generate/synthesize/frozen/testbed/protocol.
    model_like = str(work_kind or "").lower() in ("method", "model", "方法", "模型")
    if (
        polarity == POSITIVE
        and model_like
        and RESOURCE_USE.search(window)
        and not MODEL_ADOPT.search(window)
    ):
        negative = bool(NEGATIVE_RESULT.search(window))
        return {
            **base,
            "impact_type": RESOURCE,
            "polarity": "neutral" if negative else POSITIVE,
            "resource_kind": "model",
            "guard_signals": ["model_resource_use"],
        }

    # 3) explicit component / backbone / initialize / fine-tune.
    if model_like and MODEL_ADOPT.search(window):
        guarded = EXTENSION if re.search(r"\b(?:build|built|building) (?:up)?on\b|\bextend", window, re.I) else METHOD
        return {
            **base,
            "impact_type": guarded,
            "polarity": POSITIVE,
            "resource_kind": "model",
            "guard_signals": ["model_component_use"],
        }

    # 4) recall guard: rule says positive, LLM says otherwise, and the
    #    window has an explicit use/train/build cue.
    rule_pos = str((rule or {}).get("polarity") or "") == POSITIVE
    if rule_pos and polarity != POSITIVE and (
        USE_VERB.search(window) or MODEL_ADOPT.search(window)
    ):
        return {
            **(rule or base),
            "guard_signals": ["rule_positive_recovered"],
            "needs_review": True,
        }

    return {**base, "guard_signals": signals}
