"""L1 / L2 / L3 声望声明（SPEC v0.4 §3）。

- L1：作者名单里有 roster 匹配（candidate 不算）。
- L2：匹配者是 first/last/corresponding，且引用句是团队第一人称使用/肯定。
  身份只到 partial/候选时，L2 不成立；最多写「姓名匹配候选，未核验」。
- L3：直接引语/明确署名评价 + 身份核验；找不到就是 0，不硬凑。

声望是独立声明：本模块只读 polarity，不修改 `primary_impact_type` 或 `polarity`。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Sequence

from cues import cue_hits_in, subject_of

from .matching import RosterMatch

USE_IMPACT_TYPES = {
    "method_adoption",
    "method_extension",
    "model_reuse",
    "dataset_or_resource_reuse",
    "positive_evaluation",
    "baseline_comparison",
}

ENDORSEMENT_RE = re.compile(
    r"\b(?:we\s+thank|we\s+are\s+grateful|according\s+to|"
    r"as\s+(?:noted|stated|argued|observed)\s+by|"
    r"endorse[ds]?|recommend(?:s|ed)?|praise[ds]?|acclaim(?:s|ed)?)\b",
    re.I,
)


def _quote_texts(row: Dict[str, Any]) -> List[str]:
    return [str(q.get("text") or "") for q in (row.get("quotes") or []) if q.get("text")]


def _judgment_quotes(row: Dict[str, Any]) -> List[Dict[str, Any]]:
    by_id = {
        q.get("quote_id"): q
        for q in (row.get("quotes") or [])
        if q.get("quote_id")
    }
    result: List[Dict[str, Any]] = []
    for judgment in row.get("nature_judgments") or []:
        if judgment.get("status") not in ("accepted", "needs_review"):
            continue
        quote = by_id.get(judgment.get("quote_id"))
        if quote:
            result.append({"judgment": judgment, "quote": quote})
    return result


def team_first_person_use(text: str) -> bool:
    """第一人称 + 使用/评测 cue；L2 只认团队第一人称，不把第三方被动句算进来。"""
    if not text or not cue_hits_in(text):
        return False
    return subject_of(text, cue=True) == "first_person"


def explicit_endorsement(text: str) -> bool:
    return bool(ENDORSEMENT_RE.search(text or ""))


def _named_in_quote(name: str, text: str) -> bool:
    """L3 必须能在引语里找到被评价人的姓/名，避免把普通致谢当署名评价。"""
    tokens = [t for t in re.split(r"\s+", (name or "").strip()) if t]
    if not tokens:
        return False
    family = tokens[-1].lower()
    return bool(family) and family in (text or "").lower()


def _is_strong(match: RosterMatch) -> bool:
    # L1/L2 不接受仅姓名候选；L2 进一步要求 high（ORCID 或姓名+机构+领域）。
    return (not match.candidate) and match.confidence in ("high", "medium")


def _tier_phrase(match: RosterMatch) -> str:
    if match.tier == "T1":
        return f"院士（{match.honor_type}）{match.name}"
    if match.tier == "T2":
        return f"学会 Fellow（{match.honor_type}）{match.name}"
    return f"知名学者 {match.name}（T3，无 T1/T2 头衔核验）"


def assess_prestige(
    row: Dict[str, Any],
    matches: Sequence[RosterMatch],
) -> Dict[str, Any]:
    strong = [m for m in matches if _is_strong(m)]
    candidate_only = [m for m in matches if m.candidate]
    t1_t2 = [m for m in strong if m.tier in ("T1", "T2")]

    levels: List[str] = []
    statements: List[str] = []
    notes: List[str] = []

    # L1：作者名单里有可核验 roster 匹配。
    if strong:
        levels.append("L1")
        for match in strong:
            statements.append(
                f"L1：{_tier_phrase(match)} 参与合著（role={match.role}，"
                f"匹配依据={match.match_basis}，置信度={match.confidence}）。"
            )

    # L2：first/last/corresponding + 团队第一人称使用/肯定 + 身份 high。
    l2_quote: Optional[str] = None
    l2_match: Optional[RosterMatch] = None
    for item in _judgment_quotes(row):
        judgment = item["judgment"]
        if str(judgment.get("impact_type")) not in USE_IMPACT_TYPES:
            continue
        text = str(item["quote"].get("text") or "")
        if not team_first_person_use(text):
            continue
        for match in strong:
            if match.role not in ("first", "last", "corresponding"):
                continue
            if match.confidence != "high":
                continue
            l2_quote = text
            l2_match = match
            break
        if l2_match:
            break
    if l2_match and l2_quote:
        levels.append("L2")
        statements.append(
            f"L2：{_tier_phrase(l2_match)} 所在的团队在正文中使用/肯定了目标工作"
            f"（role={l2_match.role}，quote：{l2_quote[:180]}…）。"
        )
    elif any(m.role in ("first", "last", "corresponding") for m in matches):
        notes.append(
            "存在 first/last/corresponding 的姓名匹配，但身份未到 high 或"
            "引用句不是团队第一人称使用/肯定；L2 不成立，最多写「姓名匹配候选，未核验」。"
        )

    # L3：明确署名评价 + 身份核验；没有就 0。
    l3_text: Optional[str] = None
    l3_match: Optional[RosterMatch] = None
    for text in _quote_texts(row):
        if not explicit_endorsement(text):
            continue
        for match in strong:
            if match.confidence == "high" and _named_in_quote(match.name, text):
                l3_text = text
                l3_match = match
                break
        if l3_match:
            break
    if l3_match and l3_text:
        levels.append("L3")
        statements.append(
            f"L3（仍标可能）：{_tier_phrase(l3_match)} 有明确署名评价"
            f"（quote：{l3_text[:180]}…）。"
        )

    if candidate_only and not strong:
        notes.append(
            "只有仅姓名候选匹配，未核验；不能写成「已核验 Fellow/院士 参与」。"
        )
    if not matches:
        notes.append("作者名单未命中 roster；这是 0 命中，不是「不存在」。")

    top = "L3" if "L3" in levels else "L2" if "L2" in levels else "L1" if "L1" in levels else "none"
    return {
        "level": top,
        "levels": levels,
        "statements": statements,
        "notes": notes,
        "roster_match_count": len(matches),
        "verified_match_count": len(strong),
        "t1_t2_match_count": len(t1_t2),
        "candidate_match_count": len(candidate_only),
        "writes_verified_fellow_claim": bool(t1_t2),
    }


def prestige_counts(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    rows = list(rows)
    def has(row: Dict[str, Any], level: str) -> bool:
        prestige = row.get("prestige") or {}
        return level in (prestige.get("levels") or [])

    return {
        "evidence_count": len(rows),
        "roster_match_evidence_count": sum(
            1 for r in rows if (r.get("prestige") or {}).get("roster_match_count", 0) > 0
        ),
        "verified_match_evidence_count": sum(
            1 for r in rows if (r.get("prestige") or {}).get("verified_match_count", 0) > 0
        ),
        "t1_t2_match_evidence_count": sum(
            1 for r in rows if (r.get("prestige") or {}).get("t1_t2_match_count", 0) > 0
        ),
        "L1_count": sum(1 for r in rows if has(r, "L1")),
        "L2_count": sum(1 for r in rows if has(r, "L2")),
        "L3_count": sum(1 for r in rows if has(r, "L3")),
    }
