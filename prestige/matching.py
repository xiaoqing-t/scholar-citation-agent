"""Roster ↔ 施引论文作者匹配（SPEC v0.4 §2）。

匹配顺序固定：
1. ORCID 精确；
2. 姓名 + 机构 + 领域；
3. 仅姓名 → `candidate=true`，只作线索，不作 L2/L3 证据。

同名但机构、领域都不重合 → reject，不写入 roster_matches。
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

# 机构缩写 → 全称；只用于 token 化，不改变 roster 原文。
INSTITUTION_ALIASES = {
    "mit": "massachusetts institute of technology",
    "uc berkeley": "university of california berkeley",
    "berkeley": "university of california berkeley",
    "uiuc": "university of illinois urbana champaign",
    "upenn": "university of pennsylvania",
    "penn": "university of pennsylvania",
    "cmu": "carnegie mellon university",
    "columbia": "columbia university",
}

INSTITUTION_STOPWORDS = {
    "university", "of", "the", "at", "in", "for", "and",
    "institute", "technology", "college", "school", "department",
    "dept", "national", "state", "research", "center", "centre",
}

FIELD_STOPWORDS = {
    "and", "of", "the", "for", "in", "on", "with", "based",
    "learning", "systems", "system", "science", "engineering",
}


def _strip_accents(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", value or "")
        if not unicodedata.combining(c)
    )


def normalize_name(value: str) -> str:
    text = _strip_accents(value or "").lower()
    text = re.sub(r"[^a-z0-9一-鿿]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def compact_name(value: str) -> str:
    return normalize_name(value).replace(" ", "")


def _core_tokens(value: str) -> List[str]:
    """去掉单字母 middle initial，保留 family/given。"""
    return [t for t in normalize_name(value).split() if len(t) > 1]


def names_match(roster_name: str, author_name: str) -> bool:
    if not roster_name or not author_name:
        return False
    if normalize_name(roster_name) == normalize_name(author_name):
        return True
    if compact_name(roster_name) == compact_name(author_name):
        return True
    a = _core_tokens(roster_name)
    b = _core_tokens(author_name)
    return bool(a and b and a == b)


def normalize_orcid(value: str) -> str:
    return re.sub(r"[^0-9Xx]", "", (value or "").replace("https://orcid.org/", "")).upper()


def orcid_matches(roster_orcid: str, author_orcid: str) -> bool:
    left = normalize_orcid(roster_orcid)
    right = normalize_orcid(author_orcid)
    return bool(left and right and left == right)


def institution_tokens(value: str) -> set:
    text = normalize_name(value)
    for short, full in INSTITUTION_ALIASES.items():
        if text == short or text.startswith(short + " "):
            text = full
            break
    return {t for t in text.split() if t and t not in INSTITUTION_STOPWORDS and len(t) > 1}


def institution_overlap(roster_institution: str, author_institutions: Sequence[str]) -> bool:
    left = institution_tokens(roster_institution)
    if not left:
        return False
    for inst in author_institutions or []:
        right = institution_tokens(inst)
        if left & right:
            return True
    return False


def field_overlap(field_keywords: Sequence[str], paper_text: str) -> bool:
    text = " " + normalize_name(paper_text) + " "
    for keyword in field_keywords or []:
        norm = normalize_name(keyword)
        if not norm:
            continue
        if " " + norm + " " in text:
            return True
        tokens = [
            t for t in norm.split()
            if len(t) >= 4 and t not in FIELD_STOPWORDS
        ]
        if tokens and all((" " + t + " ") in text for t in tokens):
            return True
    return False


@dataclass
class AuthorRecord:
    name: str
    orcid: str = ""
    position: str = "coauthor"
    is_corresponding: bool = False
    institutions: List[str] = field(default_factory=list)
    source: str = "openalex"

    def role(self) -> str:
        if self.position == "first":
            return "first"
        if self.position == "last":
            return "last"
        if self.is_corresponding:
            return "corresponding"
        return "coauthor"


@dataclass
class RosterMatch:
    roster_id: str
    name: str
    tier: str
    role: str
    match_basis: str
    confidence: str
    source_url: str
    orcid: str = ""
    institution: str = ""
    is_corresponding: bool = False
    candidate: bool = False
    honor_type: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "roster_id": self.roster_id,
            "name": self.name,
            "tier": self.tier,
            "role": self.role,
            "match_basis": self.match_basis,
            "confidence": self.confidence,
            "source_url": self.source_url,
            "orcid": self.orcid,
            "institution": self.institution,
            "is_corresponding": self.is_corresponding,
            "candidate": self.candidate,
            "honor_type": self.honor_type,
        }


def _authors_from_openalex_doc(doc: Dict[str, Any]) -> List[AuthorRecord]:
    results = (doc.get("data") or {}).get("results") or []
    if not results:
        return []
    authorships = results[0].get("authorships") or []
    records: List[AuthorRecord] = []
    for item in authorships:
        author = item.get("author") or {}
        name = str(author.get("display_name") or "").strip()
        if not name:
            continue
        position = str(item.get("author_position") or "middle")
        position = "first" if position == "first" else "last" if position == "last" else "middle"
        records.append(
            AuthorRecord(
                name=name,
                orcid=str(author.get("orcid") or ""),
                position=position,
                is_corresponding=bool(item.get("is_corresponding")),
                institutions=[
                    str(i.get("display_name") or "")
                    for i in (item.get("institutions") or [])
                    if i.get("display_name")
                ],
                source="openalex",
            )
        )
    return records


def _authors_from_citing_ref(row: Dict[str, Any]) -> List[AuthorRecord]:
    raw = (row.get("citing_ref") or {}).get("authors") or []
    names: List[str] = []
    for item in raw:
        if isinstance(item, str):
            name = item.strip()
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("author") or "").strip()
        else:
            name = ""
        if name:
            names.append(name)
    records: List[AuthorRecord] = []
    for i, name in enumerate(names):
        position = "first" if i == 0 else "last" if i == len(names) - 1 else "middle"
        records.append(AuthorRecord(name=name, position=position, source="s2"))
    return records


def author_records_from_row(row: Dict[str, Any], cache_dir: Path | str) -> List[AuthorRecord]:
    """优先读 OpenAlex 缓存；缓存缺失时退回 citing_ref.authors（只有姓名）。"""
    cache_dir = Path(cache_dir)
    for ref in row.get("cache_refs") or []:
        path = Path(ref)
        if not path.exists() and path.name:
            path = cache_dir / path.name
        if not path.exists() or not path.name.startswith("openalex_"):
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        records = _authors_from_openalex_doc(doc)
        if records:
            return records
    return _authors_from_citing_ref(row)


def _paper_text(row: Dict[str, Any]) -> str:
    citing = row.get("citing_ref") or {}
    parts = [
        str(citing.get("title") or ""),
        str(citing.get("venue") or ""),
        str(citing.get("doi") or ""),
    ]
    return " ".join(parts)


def _match_reason(
    entry: Dict[str, Any],
    author: AuthorRecord,
    *,
    paper_text: str,
    has_affiliations: bool,
) -> Optional[Tuple[str, str, bool]]:
    """返回 (match_basis, confidence, candidate)；None = reject。"""
    if orcid_matches(entry.get("orcid", ""), author.orcid):
        return ("orcid_exact", "high", False)
    if not names_match(entry.get("name", ""), author.name) and not any(
        names_match(alias, author.name) for alias in (entry.get("aliases") or [])
    ):
        return None

    inst_ok = institution_overlap(entry.get("institution", ""), author.institutions)
    field_ok = field_overlap(entry.get("field_keywords") or [], paper_text)

    if inst_ok and field_ok:
        return ("name_institution_field", "high", False)
    if inst_ok:
        return ("name_institution", "medium", False)
    # 同名但已知机构/领域都不重合 → reject，不污染 roster_matches。
    if has_affiliations and not inst_ok and not field_ok:
        return None
    if field_ok:
        return ("name_field", "low", True)
    return ("name_only", "low", True)


def match_roster_to_authors(
    roster: Sequence[Dict[str, Any]],
    authors: Sequence[AuthorRecord],
    *,
    paper_text: str = "",
) -> List[RosterMatch]:
    matches: List[RosterMatch] = []
    has_affiliations = any(a.institutions for a in authors)
    for entry in roster:
        for author in authors:
            reason = _match_reason(
                entry, author, paper_text=paper_text, has_affiliations=has_affiliations
            )
            if reason is None:
                continue
            basis, confidence, candidate = reason
            matches.append(
                RosterMatch(
                    roster_id=entry["roster_id"],
                    name=entry["name"],
                    tier=entry["tier"],
                    role=author.role(),
                    match_basis=basis,
                    confidence=confidence,
                    source_url=entry["source_url"],
                    orcid=entry.get("orcid", ""),
                    institution=entry.get("institution", ""),
                    is_corresponding=author.is_corresponding,
                    candidate=candidate,
                    honor_type=entry.get("honor_type", ""),
                )
            )
    # 同一 roster 同一条证据只保留最强的一条（ORCID > 姓名+机构 > 候选）。
    rank = {"orcid_exact": 4, "name_institution_field": 3, "name_institution": 2,
            "name_field": 1, "name_only": 0}
    best: Dict[str, RosterMatch] = {}
    for match in matches:
        current = best.get(match.roster_id)
        if current is None or rank[match.match_basis] > rank[current.match_basis]:
            best[match.roster_id] = match
    return sorted(
        best.values(),
        key=lambda m: (-rank[m.match_basis], m.roster_id, m.name),
    )


def match_evidence_row(
    row: Dict[str, Any],
    roster: Sequence[Dict[str, Any]],
    cache_dir: Path | str,
) -> Tuple[List[AuthorRecord], List[RosterMatch]]:
    authors = author_records_from_row(row, cache_dir)
    matches = match_roster_to_authors(roster, authors, paper_text=_paper_text(row))
    return authors, matches
