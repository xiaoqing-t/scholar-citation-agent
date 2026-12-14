"""Semantic Scholar 适配器：被引列表与 contexts。

Phase 1 主抓 S2。降级顺序：DOI → arXiv → title match。
参数与 demo 保持一致，以便命中 `scholar_cite_agent_v2/cache/s2_*.json`。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from sources.cache import CacheStore


S2_CITE_FIELDS = (
    "contexts,intents,isInfluential,"
    "citingPaper.paperId,citingPaper.title,citingPaper.year,"
    "citingPaper.externalIds,citingPaper.authors,citingPaper.venue,"
    "citingPaper.citationCount,citingPaper.openAccessPdf"
)


@dataclass
class CitationResult:
    entries: List[Dict[str, Any]] = field(default_factory=list)
    route: str = ""
    total: int = 0
    errors: List[str] = field(default_factory=list)
    cache_refs: List[str] = field(default_factory=list)


def normalize_doi(value: str) -> str:
    text = (value or "").strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "doi:"):
        if text.lower().startswith(prefix):
            text = text[len(prefix) :]
    return text.strip().lower()


def citations(
    store: CacheStore, work: Dict[str, Any], *, force_refresh: bool = False
) -> CitationResult:
    """按 DOI → arXiv → title match 取被引列表。空结果也继续降级。"""
    result = CitationResult()
    doi = normalize_doi(work.get("doi", ""))
    arxiv = (work.get("arxiv") or "").strip()

    if doi:
        result.errors.append("tried:DOI")
        data, meta, ref, _ = store.get_json(
            "s2",
            f"/paper/DOI:{doi}/citations",
            {"fields": S2_CITE_FIELDS, "limit": 1000},
            allow_404=True,
            force_refresh=force_refresh,
        )
        result.cache_refs.append(ref) if ref else None
        if data and data.get("data"):
            result.entries = list(data["data"])
            result.route = "DOI"
            result.total = len(result.entries)
            return result
        result.errors.append(f"DOI empty/status={meta.get('status')}")

    if arxiv:
        result.errors.append("tried:ARXIV")
        data, meta, ref, _ = store.get_json(
            "s2",
            f"/paper/ARXIV:{arxiv}/citations",
            {"fields": S2_CITE_FIELDS, "limit": 1000},
            allow_404=True,
            force_refresh=force_refresh,
        )
        result.cache_refs.append(ref) if ref else None
        if data and data.get("data"):
            result.entries = list(data["data"])
            result.route = f"ARXIV:{arxiv}"
            result.total = len(result.entries)
            return result
        result.errors.append(f"ARXIV empty/status={meta.get('status')}")

    title = work.get("title", "")
    if title:
        result.errors.append("tried:title_match")
        match, _, ref, _ = store.get_json(
            "s2",
            "/paper/search/match",
            {"query": title, "fields": "paperId,title,year,externalIds"},
            allow_404=True,
            force_refresh=force_refresh,
        )
        result.cache_refs.append(ref) if ref else None
        pid = (match or {}).get("paperId")
        if pid:
            data, meta2, ref2, _ = store.get_json(
                "s2",
                f"/paper/{pid}/citations",
                {"fields": S2_CITE_FIELDS, "limit": 1000},
                allow_404=True,
            )
            result.cache_refs.append(ref2) if ref2 else None
            if data and data.get("data"):
                result.entries = list(data["data"])
                result.route = f"paperId:{pid}"
                result.total = len(result.entries)
                return result
            result.errors.append(f"paperId empty/status={meta2.get('status')}")
        else:
            result.errors.append("title match failed")

    result.errors.append("no_citations_found")
    return result


# ---------------------------------------------------------------------------
# citing paper helpers
# ---------------------------------------------------------------------------

def citing_paper(entry: Dict[str, Any]) -> Dict[str, Any]:
    return entry.get("citingPaper") or {}


def external_ids(entry: Dict[str, Any]) -> Dict[str, str]:
    return dict((citing_paper(entry).get("externalIds") or {}))


def arxiv_id(entry: Dict[str, Any]) -> str:
    return (external_ids(entry).get("ArXiv") or "").strip()


def doi(entry: Dict[str, Any]) -> str:
    return normalize_doi(external_ids(entry).get("DOI") or "")


def s2_paper_id(entry: Dict[str, Any]) -> str:
    return (citing_paper(entry).get("paperId") or "").strip()


def oa_pdf(entry: Dict[str, Any]) -> str:
    return ((citing_paper(entry).get("openAccessPdf") or {}).get("url") or "").strip()


def author_names(entry: Dict[str, Any]) -> List[str]:
    return [
        (a.get("name") or "").strip()
        for a in (citing_paper(entry).get("authors") or [])
        if (a.get("name") or "").strip()
    ]


def contexts(entry: Dict[str, Any]) -> List[str]:
    return [c.strip() for c in (entry.get("contexts") or []) if c and c.strip()]


def is_influential(entry: Dict[str, Any]) -> bool:
    return bool(entry.get("isInfluential"))


def paper_url(paper_id: str) -> str:
    return f"https://www.semanticscholar.org/paper/{paper_id}" if paper_id else ""
