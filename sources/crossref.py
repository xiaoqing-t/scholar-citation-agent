"""Crossref 适配器：DOI 元数据、ORCID 作品列表。

Crossref 是 Phase C 的元数据主路径（P0）：
- IEEE/ACM 没有摘要时，用 Crossref 拿 title/venue/year/DOI/作者/被引数；
- 用 ``filter=orcid:`` 做作者身份的第二证据；
- 绝不把 Crossref ``link`` 里的 ``xplorestaging.ieee.org/ielx*`` 当全文源。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from sources.cache import CacheStore, is_paywalled_url
from sources.s2 import normalize_doi


def get_work(
    store: CacheStore, doi: str, *, timeout: int = 30
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], str]:
    """返回 (crossref message, meta, cache_ref)。"""
    doi = normalize_doi(doi)
    if not doi:
        return None, {"error": "no_doi"}, ""
    params: Dict[str, Any] = {}
    if store.mailto and "example.com" not in store.mailto:
        params["mailto"] = store.mailto
    data, meta, ref, _ = store.get_json(
        "crossref",
        f"/works/{doi}",
        params or None,
        allow_404=True,
        timeout=timeout,
    )
    message = (data or {}).get("message") if isinstance(data, dict) else None
    return message, meta, ref


def works_by_orcid(
    store: CacheStore, orcid: str, *, rows: int = 100, timeout: int = 30
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], str]:
    """``filter=orcid:`` 拉作者作品；返回 (items, meta, cache_ref)。"""
    value = str(orcid or "").strip()
    if not value:
        return [], {"error": "no_orcid"}, ""
    params: Dict[str, Any] = {
        "filter": f"orcid:{value}",
        "rows": max(1, min(int(rows), 1000)),
        "select": "DOI,title,container-title,issued,is-referenced-by-count,author,type",
    }
    if store.mailto and "example.com" not in store.mailto:
        params["mailto"] = store.mailto
    data, meta, ref, _ = store.get_json(
        "crossref", "/works", params, allow_404=True, timeout=timeout
    )
    items = list(((data or {}).get("message") or {}).get("items") or [])
    return items, meta, ref


def normalize_work(message: Dict[str, Any]) -> Dict[str, Any]:
    """把 Crossref message 归一成内部 work 结构。"""
    message = message or {}
    doi = normalize_doi(str(message.get("DOI") or ""))
    title = ""
    titles = message.get("title") or []
    if titles:
        title = str(titles[0] or "").strip()
    venue = ""
    containers = message.get("container-title") or []
    if containers:
        venue = str(containers[0] or "").strip()
    year = None
    for key in ("published-print", "published-online", "issued", "created"):
        parts = ((message.get(key) or {}).get("date-parts") or [[None]])[0]
        if parts and parts[0]:
            year = int(parts[0])
            break
    authors: List[Dict[str, Any]] = []
    for item in message.get("author") or []:
        name = " ".join(
            part
            for part in (item.get("given") or "", item.get("family") or "")
            if part
        ).strip()
        authors.append(
            {
                "name": name,
                "orcid": str(item.get("ORCID") or "").replace(
                    "http://orcid.org/", ""
                ),
                "affiliations": [
                    str((aff or {}).get("name") or "")
                    for aff in (item.get("affiliation") or [])
                    if (aff or {}).get("name")
                ],
            }
        )
    pdf_links: List[str] = []
    for link in message.get("link") or []:
        url = str(link.get("URL") or "").strip()
        if not url:
            continue
        if "xplorestaging" in url.lower():
            # IEEE staging 链接不是合法全文源。
            continue
        if is_paywalled_url(url):
            continue
        content_type = str(link.get("content-type") or "").lower()
        if "pdf" in content_type or url.lower().endswith(".pdf"):
            pdf_links.append(url)
    return {
        "doi": doi,
        "title": title,
        "venue": venue,
        "year": year,
        "type": str(message.get("type") or ""),
        "authors": authors,
        "cited_by_count": int(message.get("is-referenced-by-count") or 0),
        "references_count": int(message.get("reference-count") or 0),
        "license": [
            str((item or {}).get("URL") or "")
            for item in (message.get("license") or [])
        ],
        "pdf_links": pdf_links,
        "source": "crossref",
    }


def orcid_dois(items: List[Dict[str, Any]]) -> set:
    return {
        normalize_doi(str(item.get("DOI") or ""))
        for item in items
        if normalize_doi(str(item.get("DOI") or ""))
    }
