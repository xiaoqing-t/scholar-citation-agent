"""OpenAlex 适配器：被引论文元数据、作者、机构、ORCID。

Phase 1 用 OpenAlex 主抓作者/机构；S2 已提供标题/年份/DOI/arXiv。
参数与 demo 保持一致，便于命中 demo cache。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from sources.cache import CacheStore
from sources.s2 import normalize_doi


WORK_SELECT = (
    "id,doi,title,display_name,publication_year,cited_by_count,authorships,"
    "open_access,best_oa_location,primary_location,locations,ids,type"
)
AUTHOR_SELECT = (
    "id,display_name,orcid,cited_by_count,works_count,summary_stats,last_known_institutions"
)


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def work_by_doi(
    store: CacheStore, doi: str
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], str]:
    doi = normalize_doi(doi)
    if not doi:
        return None, {"error": "no_doi"}, ""
    data, meta, ref, _ = store.get_json(
        "openalex",
        "/works",
        {"filter": f"doi:{doi}", "per-page": 1, "select": WORK_SELECT},
        allow_404=True,
    )
    results = (data or {}).get("results") or []
    return (results[0] if results else None), meta, ref


def work_by_title(
    store: CacheStore, title: str, year: Optional[int] = None
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], str]:
    if not title:
        return None, {"error": "no_title"}, ""
    data, meta, ref, _ = store.get_json(
        "openalex",
        "/works",
        {"search": title, "per-page": 8, "select": WORK_SELECT},
        allow_404=True,
    )
    results = (data or {}).get("results") or []
    target = _norm(title)
    best = None
    for item in results:
        item_title = item.get("display_name") or item.get("title") or ""
        n = _norm(item_title)
        if n == target:
            return item, meta, ref
        if target and (target in n or n in target):
            if year is None or abs((item.get("publication_year") or 0) - year) <= 1:
                best = best or item
    return best, meta, ref


def work_for_citing(
    store: CacheStore,
    *,
    doi: str = "",
    title: str = "",
    year: Optional[int] = None,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], List[str]]:
    refs: List[str] = []
    work, meta, ref = work_by_doi(store, doi)
    if ref:
        refs.append(ref)
    if work:
        return work, meta, refs
    work, meta, ref = work_by_title(store, title, year)
    if ref:
        refs.append(ref)
    return work, meta, refs


def citing_works(
    store: CacheStore,
    work_id: str,
    *,
    per_page: int = 200,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], List[str]]:
    """OpenAlex 被引列表：``/works?filter=cites:<work_id>``。

    作为 S2 citations 429/空结果时的降级源。返回 (works, info, refs)。
    """
    wid = str(work_id or "").strip()
    if "/" in wid:
        wid = wid.rstrip("/").split("/")[-1]
    if not wid:
        return [], {"error": "no_openalex_work_id"}, []
    params = {
        "filter": f"cites:{wid}",
        "per-page": max(1, min(int(per_page), 200)),
        "sort": "cited_by_count:desc",
        "select": WORK_SELECT,
    }
    try:
        data, meta, ref, hit = store.get_json(
            "openalex", "/works", params, allow_404=True
        )
    except Exception as exc:  # noqa: BLE001
        return [], {
            "route": "openalex_cites",
            "work_id": wid,
            "error": f"{type(exc).__name__}: {exc}",
        }, []
    results = list((data or {}).get("results") or [])
    info = {
        "route": "openalex_cites",
        "work_id": wid,
        "count": len(results),
        "total": int(((data or {}).get("meta") or {}).get("count") or len(results)),
        "status": meta.get("status"),
        "cache_hit": hit,
        "cache_ref": ref,
        "url": meta.get("url", ""),
    }
    return results, info, ([ref] if ref else [])


def citing_entry(work: Dict[str, Any]) -> Dict[str, Any]:
    """把 OpenAlex work 转成与 S2 citations entry 同构的结构。

    OpenAlex 不给 contexts / intents，故 contexts 为空；下游会落到 coverage/random。
    """
    title = str(work.get("display_name") or work.get("title") or "").strip()
    doi = normalize_doi(str(work.get("doi") or ""))
    arxiv = arxiv_id(work)
    source = (work.get("primary_location") or {}).get("source") or {}
    venue = str(source.get("display_name") or "").strip()
    authors = [{"name": item["name"]} for item in authorships(work) if item.get("name")]
    external: Dict[str, str] = {}
    if doi:
        external["DOI"] = doi
    if arxiv:
        external["ArXiv"] = arxiv
    pdf = best_pdf_url(work)
    return {
        "contexts": [],
        "intents": [],
        "isInfluential": False,
        "citingPaper": {
            "paperId": "",
            "title": title,
            "year": work.get("publication_year"),
            "externalIds": external,
            "authors": authors,
            "venue": venue,
            "citationCount": int(work.get("cited_by_count") or 0),
            "openAccessPdf": {"url": pdf} if pdf else {},
        },
        "_source": "openalex_cites",
        "_openalex_id": str(work.get("id") or "").rstrip("/").split("/")[-1],
    }


def oa_status(work: Optional[Dict[str, Any]], fallback_pdf: str = "") -> str:
    if work:
        oa = work.get("open_access") or {}
        status = (oa.get("oa_status") or "").lower()
        if status in ("gold", "hybrid", "green", "bronze", "diamond"):
            return "oa"
        if status == "closed":
            return "closed"
        if oa.get("is_oa") is True:
            return "oa"
    return "oa" if fallback_pdf else "unknown"


def best_pdf_url(work: Optional[Dict[str, Any]]) -> str:
    if not work:
        return ""
    loc = work.get("best_oa_location") or {}
    if loc.get("pdf_url"):
        return loc["pdf_url"]
    for item in work.get("locations") or []:
        if item.get("pdf_url"):
            return item["pdf_url"]
    return ""


def arxiv_id(work: Optional[Dict[str, Any]]) -> str:
    if not work:
        return ""
    ids = work.get("ids") or {}
    for key, value in ids.items():
        if str(key).lower() == "arxiv" and value:
            match = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})", str(value))
            if match:
                return match.group(1)
            return str(value).strip()
    return ""


def authorships(work: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not work:
        return []
    out: List[Dict[str, Any]] = []
    for item in work.get("authorships") or []:
        author = item.get("author") or {}
        name = (author.get("display_name") or "").strip()
        if not name:
            continue
        insts = [
            (i.get("display_name") or "").strip()
            for i in (item.get("institutions") or [])
            if (i.get("display_name") or "").strip()
        ]
        out.append(
            {
                "name": name,
                "id": (author.get("id") or "").split("/")[-1],
                "orcid": (author.get("orcid") or "").strip(),
                "position": (item.get("author_position") or "").strip(),
                "corresponding": bool(item.get("is_corresponding")),
                "institutions": insts,
                "raw_affiliation": (item.get("raw_affiliation_strings") or [""])[0]
                if item.get("raw_affiliation_strings")
                else "",
            }
        )
    return out


def corresponding_authors(work: Optional[Dict[str, Any]]) -> List[str]:
    return [a["name"] for a in authorships(work) if a.get("corresponding")]


def first_last(work: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    names = [a["name"] for a in authorships(work)]
    if not names:
        return "", ""
    return names[0], names[-1]


def author_record(store: CacheStore, author_id: str) -> Tuple[Optional[Dict[str, Any]], str]:
    if not author_id:
        return None, ""
    data, _, ref, _ = store.get_json(
        "openalex",
        f"/authors/{author_id}",
        {"select": AUTHOR_SELECT},
        allow_404=True,
    )
    return data, ref
