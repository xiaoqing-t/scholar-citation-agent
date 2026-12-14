"""Roster schema 与校验（SPEC v0.4 §1）。

硬规则：
- T1/T2 必须有官方/可核验 `source_url` + 年份，且 `verification_status` 不能是 candidate；
- T3 必须有大学/机构主页；`honor_type` 不得写 Fellow/院士（只能叫「知名」）；
- 不编造头衔：字段缺失就报错，不用默认值补。
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

ROSTER_FIELDS = (
    "roster_id",
    "name",
    "aliases",
    "orcid",
    "institution",
    "honor_type",
    "tier",
    "source_url",
    "year",
    "verification_status",
    "field_keywords",
)

VALID_TIERS = {"T1", "T2", "T3"}
VALID_STATUS = {"verified_manual", "verified", "candidate"}
# T3 不能出现的“升级词”；T3 只能叫知名。
FORBIDDEN_T3_WORDS = ("fellow", "院士", "academician")


class RosterError(ValueError):
    """roster 校验失败。"""


def _require(entry: Dict[str, Any], key: str, ctx: str) -> Any:
    if key not in entry or entry[key] is None:
        raise RosterError(f"{ctx}: 缺少必填字段 {key!r}")
    return entry[key]


def validate_roster_entry(entry: Dict[str, Any], *, ctx: str = "roster") -> None:
    for key in ROSTER_FIELDS:
        _require(entry, key, ctx)
    if not isinstance(entry["aliases"], list):
        raise RosterError(f"{ctx}: aliases 必须是 list")
    if not isinstance(entry["field_keywords"], list):
        raise RosterError(f"{ctx}: field_keywords 必须是 list")
    tier = entry["tier"]
    if tier not in VALID_TIERS:
        raise RosterError(f"{ctx}: tier 非法 {tier!r}，允许 {sorted(VALID_TIERS)}")
    status = entry["verification_status"]
    if status not in VALID_STATUS:
        raise RosterError(
            f"{ctx}: verification_status 非法 {status!r}，允许 {sorted(VALID_STATUS)}"
        )
    if not str(entry["source_url"]).startswith(("http://", "https://")):
        raise RosterError(f"{ctx}: source_url 必须是 http(s) URL")
    if tier in ("T1", "T2"):
        if status == "candidate":
            raise RosterError(f"{ctx}: T1/T2 不能是 candidate")
        if not isinstance(entry["year"], int) or entry["year"] <= 0:
            raise RosterError(f"{ctx}: T1/T2 必须有可核验年份")
        if not str(entry["honor_type"]).strip():
            raise RosterError(f"{ctx}: T1/T2 必须有 honor_type")
    if tier == "T3":
        lowered = str(entry["honor_type"]).lower()
        for word in FORBIDDEN_T3_WORDS:
            if word in lowered:
                raise RosterError(
                    f"{ctx}: T3 不得写 {word!r}；T3 只能写「知名」"
                )
    if entry["orcid"]:
        orcid = str(entry["orcid"]).replace("https://orcid.org/", "").strip()
        parts = orcid.split("-")
        if len(parts) != 4 or not all(p.isdigit() for p in parts):
            raise RosterError(f"{ctx}: ORCID 格式非法 {entry['orcid']!r}")


def load_roster(path: Path | str) -> List[Dict[str, Any]]:
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = doc.get("entries") if isinstance(doc, dict) else doc
    if not isinstance(entries, list):
        raise RosterError("roster 文件必须是 list 或含 entries 的对象")
    seen = set()
    for i, entry in enumerate(entries):
        ctx = f"roster[{i}]"
        validate_roster_entry(entry, ctx=ctx)
        rid = entry["roster_id"]
        if rid in seen:
            raise RosterError(f"{ctx}: roster_id 重复 {rid!r}")
        seen.add(rid)
    return entries


def roster_counts(roster: List[Dict[str, Any]]) -> Dict[str, Any]:
    tier_counter = Counter(e["tier"] for e in roster)
    status_counter = Counter(e["verification_status"] for e in roster)
    domains = Counter()
    for entry in roster:
        url = str(entry.get("source_url") or "")
        host = url.split("://", 1)[-1].split("/", 1)[0].lower()
        domains[host] += 1
    return {
        "size": len(roster),
        "tier_counts": {t: tier_counter.get(t, 0) for t in ("T1", "T2", "T3")},
        "status_counts": dict(status_counter),
        "source_domains": dict(domains),
        "with_orcid": sum(1 for e in roster if e.get("orcid")),
    }
