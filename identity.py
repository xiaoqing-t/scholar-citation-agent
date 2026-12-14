"""Phase 2a 身份核验：ORCID API 姓名 + 机构。

规则（SPEC v0.3 §2.4.3 / §3.4）：
- `verified`：ORCID API /person 的姓名与引用者姓名匹配（允许姓 + 首字母），
  且至少一条 ORCID /employments 的机构 token 与 OpenAlex 机构 token 重合。
- ORCID 存在但姓名或机构不符 → `partial`。
- 只有 OpenAlex ORCID + 机构、没有 ORCID API 佐证 → `partial`。
- 只有 OpenAlex 作者记录 / 只有 S2 作者名单 → `partial`。
- 没有作者信息 → `unverified`。
- 身份与引用性质正交：本模块不改 `polarity`。
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

from core.schema import ConfidenceLevel, IdentityStatus, PrimaryIdentity
from sources import openalex as oa_mod
from sources import orcid as orcid_mod
from sources import s2 as s2_mod


# 机构名里的通用词：不拿它们做“重合”证据。
_GENERIC_ORG_TOKENS = {
    "university", "univ", "universite", "universitat", "universidad",
    "institute", "institut", "institution", "college", "school", "faculty",
    "department", "dept", "division", "office", "laboratory", "lab",
    "center", "centre", "of", "the", "and", "for", "in", "at", "on",
    "technology", "engineering", "research", "national", "key",
    # 国家/地区词不是机构身份证据，避免「都带 China」就误判重合。
    "china", "chinese", "japan", "japanese", "korea", "korean",
    "usa", "america", "american", "uk", "england", "british",
    "germany", "german", "france", "french", "canada", "canadian",
    "australia", "australian", "singapore", "switzerland", "swiss",
    "netherlands", "dutch",
}


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower()


def _name_tokens(name: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9]+", _fold(name)) if t]


def name_matches(
    orcid_name: Dict[str, str], author_name: str
) -> Tuple[bool, Dict[str, Any]]:
    """ORCID person name 与作者名匹配；允许 family + given 首字母。"""
    given = (orcid_name.get("given") or "").strip()
    family = (orcid_name.get("family") or "").strip()
    full = (orcid_name.get("full") or "").strip()
    author_tokens = _name_tokens(author_name)
    detail: Dict[str, Any] = {
        "orcid_name": full,
        "author_name": author_name,
        "author_tokens": author_tokens,
    }
    if not author_tokens:
        return False, {**detail, "reason": "author_name_empty"}
    if not (full or family or given):
        return False, {**detail, "reason": "orcid_name_empty"}

    family_norm = _fold(family).strip()
    given_norm = _fold(given).strip()
    full_norm = " ".join(_name_tokens(full))

    if full_norm and full_norm == " ".join(author_tokens):
        return True, {**detail, "reason": "full_name_exact"}

    # family 必须作为作者名的一个 token 出现（ORCID 与 S2/OpenAlex 顺序可能不同）。
    family_ok = bool(family_norm) and family_norm in author_tokens
    if not family_norm:
        # 没有 family 时退化为 full name 的 token 子集。
        family_ok = bool(full_norm) and set(_name_tokens(full)) <= set(author_tokens)

    remaining = [t for t in author_tokens if t != family_norm]
    if not given_norm:
        given_ok = bool(family_ok)
    else:
        given_ok = False
        for token in remaining or author_tokens:
            if token == given_norm:
                given_ok = True
                break
            # 首字母：ORCID "L" vs 作者 "Lu"；ORCID "Lu" vs 作者 "L"。
            if len(token) == 1 and given_norm.startswith(token):
                given_ok = True
                break
            if len(given_norm) == 1 and token.startswith(given_norm):
                given_ok = True
                break

    matched = family_ok and given_ok
    detail.update(
        {
            "family": family,
            "given": given,
            "family_match": family_ok,
            "given_match": given_ok,
            "reason": "family_and_given" if matched else "name_mismatch",
        }
    )
    return matched, detail


def _org_tokens(name: str) -> set:
    return {
        t
        for t in re.split(r"[^a-z0-9]+", _fold(name))
        if len(t) >= 3 and t not in _GENERIC_ORG_TOKENS
    }


def institution_overlap(
    openalex_institutions: List[str], orcid_employments: List[str]
) -> Tuple[bool, List[str], List[str]]:
    """至少一个具体机构 token 重合；返回 (ok, overlap_tokens, orcid_orgs)。"""
    oa_tokens = set()
    for name in openalex_institutions:
        oa_tokens |= _org_tokens(name)
    overlap: List[str] = []
    for name in orcid_employments:
        shared = oa_tokens & _org_tokens(name)
        for token in sorted(shared):
            if token not in overlap:
                overlap.append(token)
    return bool(overlap), overlap, list(orcid_employments)


def _confidence(status: str) -> ConfidenceLevel:
    if status in ("verified", "verified_manual"):
        return ConfidenceLevel.high
    if status == "partial":
        return ConfidenceLevel.medium
    return ConfidenceLevel.low


def _pick_author(authors: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], str]:
    chosen = next((a for a in authors if a.get("position") == "last"), authors[-1])
    role = "last" if chosen.get("position") == "last" or chosen is authors[-1] else "first"
    if chosen is authors[0] and len(authors) == 1:
        role = "first"
    return chosen, role


def resolve_identity(
    store,
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
    *,
    log=None,
) -> Tuple[Optional[PrimaryIdentity], ConfidenceLevel]:
    """返回 (PrimaryIdentity, identity_confidence)；身份不影响 polarity。"""
    authors = oa_mod.authorships(oa_work)
    if authors:
        chosen, role = _pick_author(authors)
        name = chosen.get("name") or ""
        orcid = orcid_mod.normalize_orcid(chosen.get("orcid") or "")
        insts = list(chosen.get("institutions") or [])
        author_id = chosen.get("id") or ""
        sources: List[str] = []
        if author_id:
            sources.append(f"https://openalex.org/{author_id}")

        evidence: Dict[str, Any] = {
            "route": "openalex_authorship",
            "orcid": orcid,
            "openalex_author": name,
            "openalex_institutions": insts,
            "name_match": None,
            "institution_match": None,
            "steps": [],
        }

        if orcid:
            sources.append(f"https://orcid.org/{orcid}")
            person_data, person_ref = orcid_mod.person(store, orcid)
            emp_data, emp_ref = orcid_mod.employments(store, orcid)
            orcid_name = orcid_mod.parse_person_name(person_data)
            orcid_orgs = orcid_mod.organization_names(emp_data)
            name_ok, name_detail = name_matches(orcid_name, name)
            inst_ok, overlap_tokens, _ = institution_overlap(insts, orcid_orgs)
            evidence.update(
                {
                    "orcid_person_cache": person_ref,
                    "orcid_employments_cache": emp_ref,
                    "orcid_person_name": orcid_name.get("full", ""),
                    "orcid_employments": orcid_orgs,
                    "name_match": name_ok,
                    "name_match_detail": name_detail,
                    "institution_match": inst_ok,
                    "institution_overlap_tokens": overlap_tokens,
                }
            )
            evidence["steps"].append(
                "orcid_person: " + ("ok" if person_data is not None else "unavailable")
            )
            evidence["steps"].append(
                "orcid_employments: " + ("ok" if emp_data is not None else "unavailable")
            )
            evidence["steps"].append("name_match: " + ("pass" if name_ok else "fail"))
            evidence["steps"].append(
                "institution_match: " + ("pass" if inst_ok else "fail")
            )
            if name_ok and inst_ok:
                status = IdentityStatus.verified
                reason = "orcid_name_and_institution"
                text = (
                    "ORCID API 姓名与作者名匹配，且 employment 机构与 OpenAlex 机构 token 重合。"
                )
            elif not name_ok and not inst_ok:
                status = IdentityStatus.partial
                reason = "orcid_name_and_institution_mismatch"
                text = "ORCID 存在，但姓名与机构均未通过核验；降为 partial。"
            elif not name_ok:
                status = IdentityStatus.partial
                reason = "orcid_name_mismatch"
                text = "ORCID 存在且机构重合，但 ORCID 姓名与作者名不匹配；降为 partial。"
            else:
                status = IdentityStatus.partial
                reason = "orcid_institution_mismatch"
                text = "ORCID 姓名匹配，但 employment 机构与 OpenAlex 机构无 token 重合；降为 partial。"
            evidence["reason"] = reason
        elif insts:
            status = IdentityStatus.partial
            evidence["reason"] = "openalex_orcid_absent"
            evidence["steps"].append("orcid: absent")
            text = "OpenAlex 有作者与机构，但没有 ORCID；只到 partial。"
        elif author_id:
            status = IdentityStatus.partial
            evidence["reason"] = "openalex_only"
            evidence["steps"].append("orcid: absent")
            text = "只有 OpenAlex 作者 ID，没有 ORCID/机构；只到 partial。"
        else:
            status = IdentityStatus.unverified
            evidence["reason"] = "no_persistent_id"
            evidence["steps"].append("openalex_author_fields: empty")
            text = "OpenAlex 作者记录缺少持久标识与机构。"

        return (
            PrimaryIdentity(
                author=name,
                role=role,
                status=status,
                orcid=orcid,
                institution="; ".join(insts),
                evidence=text,
                sources=sources,
                identity_evidence=evidence,
            ),
            _confidence(status.value),
        )

    names = s2_mod.author_names(citing)
    if names:
        evidence = {
            "route": "s2_authorship_only",
            "orcid": "",
            "openalex_author": "",
            "openalex_institutions": [],
            "name_match": None,
            "institution_match": None,
            "steps": ["openalex_authorship: absent", "s2_author_names: ok", "orcid: absent"],
            "reason": "s2_only_name",
        }
        return (
            PrimaryIdentity(
                author=names[-1],
                role="last",
                status=IdentityStatus.partial,
                orcid="",
                institution="",
                evidence="只有 S2 作者名单，没有 OpenAlex/ORCID 核验；只到 partial。",
                sources=[s2_mod.paper_url(s2_mod.s2_paper_id(citing))],
                identity_evidence=evidence,
            ),
            ConfidenceLevel.medium,
        )

    evidence = {
        "route": "none",
        "steps": ["openalex_authorship: absent", "s2_author_names: absent"],
        "reason": "no_author_information",
    }
    return (
        PrimaryIdentity(
            author="（S2/OpenAlex 未提供作者）",
            role="unknown",
            status=IdentityStatus.unverified,
            orcid="",
            institution="",
            evidence="S2 与 OpenAlex 都没有作者名单。",
            sources=[],
            identity_evidence=evidence,
        ),
        ConfidenceLevel.low,
    )
