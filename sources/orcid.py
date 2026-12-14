"""ORCID 适配器：/person 姓名 + /employments 机构。

Phase 2a 的 `verified` 只认 ORCID API：
- person name 与引用者姓名匹配（允许姓 + 首字母）；
- 至少一条 employment 的机构 token 与 OpenAlex 机构 token 重合。
cache-first；0.2s 限速由 CacheStore 统一处理。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from sources.cache import CacheStore


def normalize_orcid(value: str) -> str:
    text = (value or "").strip()
    text = re.sub(r"^https?://(?:www\.)?orcid\.org/", "", text, flags=re.I)
    text = text.strip().strip("/")
    return text


def _get(store: CacheStore, path: str) -> Tuple[Optional[Dict[str, Any]], str]:
    data, _meta, ref, _hit = store.get_json("orcid", path, {}, allow_404=True)
    return (data if isinstance(data, dict) else None), ref


def person(store: CacheStore, orcid_id: str) -> Tuple[Optional[Dict[str, Any]], str]:
    oid = normalize_orcid(orcid_id)
    if not oid:
        return None, ""
    return _get(store, f"/{oid}/person")


def employments(store: CacheStore, orcid_id: str) -> Tuple[Optional[Dict[str, Any]], str]:
    oid = normalize_orcid(orcid_id)
    if not oid:
        return None, ""
    return _get(store, f"/{oid}/employments")


def parse_person_name(data: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """返回 {given, family, full}；ORCID 的 name 可能为空。"""
    if not data:
        return {"given": "", "family": "", "full": ""}
    name = data.get("name") or {}
    given = ((name.get("given-names") or {}).get("value") or "").strip()
    family = ((name.get("family-name") or {}).get("value") or "").strip()
    full = " ".join(x for x in (given, family) if x).strip()
    if not full:
        credit = name.get("credit-name") or {}
        full = (credit.get("value") or "").strip()
    return {"given": given, "family": family, "full": full}


def parse_employments(data: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    """返回 [{organization, department, role, start, end}]。"""
    out: List[Dict[str, str]] = []
    if not data:
        return out
    for group in data.get("affiliation-group") or []:
        for summary in group.get("summaries") or []:
            emp = summary.get("employment-summary") or {}
            org = emp.get("organization") or {}
            out.append(
                {
                    "organization": (org.get("name") or "").strip(),
                    "department": (emp.get("department-name") or "").strip(),
                    "role": (emp.get("role-title") or "").strip(),
                    "start": str(((emp.get("start-date") or {}).get("year") or {}).get("value") or ""),
                    "end": str(((emp.get("end-date") or {}).get("year") or {}).get("value") or ""),
                }
            )
    return out


def organization_names(data: Optional[Dict[str, Any]]) -> List[str]:
    return [e["organization"] for e in parse_employments(data) if e.get("organization")]
