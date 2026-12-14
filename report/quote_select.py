"""Quote selection helpers shared by Phase 2a.1 report and Phase 2b.

Phase 2a.1 的 positive 展示 bug：报告取 `quotes[0]`，而 positive 判断可能落在
`quotes[2]`（例如 E021：Q1 是背景定义句，Q3 才是 “We investigate ... WebSRC”）。
这里统一按 `nature_judgments[].quote_id` 回指选择支撑 quote，避免展示背景句。
"""

from __future__ import annotations

from typing import Any, Dict, Optional


def _quotes(row: Dict[str, Any]):
    return list(row.get("quotes") or [])


def first_quote(row: Dict[str, Any]) -> str:
    """第一条 quote 的文本；没有则空串。仅用于非 positive 行。"""
    quotes = _quotes(row)
    return str(quotes[0].get("text") or "") if quotes else ""


def quote_for_judgment(row: Dict[str, Any], judgment: Dict[str, Any]) -> Optional[str]:
    """按 judgment.quote_id 找回对应 quote 文本。"""
    qid = judgment.get("quote_id")
    for quote in _quotes(row):
        if quote.get("quote_id") == qid:
            return str(quote.get("text") or "")
    return None


def positive_quote(row: Dict[str, Any]) -> str:
    """返回支撑 positive 判断的 quote，而不是 quotes[0]。

    顺序：
    1. 第一条 accepted/needs_review 且 polarity=positive 的 judgment 的 quote；
    2. 第一条全文 exact/fuzzy quote；
    3. quotes[0]；
    4. 空串。
    """
    for judgment in row.get("nature_judgments") or []:
        if judgment.get("polarity") == "positive" and judgment.get("status") in (
            "accepted",
            "needs_review",
        ):
            text = quote_for_judgment(row, judgment)
            if text:
                return text
    for quote in _quotes(row):
        if quote.get("location_status") in ("fulltext_exact", "fulltext_fuzzy"):
            return str(quote.get("text") or "")
    return first_quote(row)


def positive_judgment(row: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """返回支撑 positive 的第一条 judgment（用于理由展示）。"""
    for judgment in row.get("nature_judgments") or []:
        if judgment.get("polarity") == "positive" and judgment.get("status") in (
            "accepted",
            "needs_review",
        ):
            return judgment
    return None
