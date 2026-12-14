"""Europe PMC / PMC 适配器。

实测单次 43.1 s，30/45 s 会超时；Phase C 统一 >=60 s，并最多重试 1 次。
没有命中/没有 PMC 全文都只是 ``not_available``，不是错误。
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from sources.cache import CacheStore
from sources.s2 import normalize_doi


def search_by_doi(
    store: CacheStore, doi: str, *, timeout: int = 60
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any], str]:
    doi = normalize_doi(doi)
    if not doi:
        return None, {"status": "no_doi"}, ""
    data, meta, ref, _ = store.get_json(
        "europepmc",
        "/search",
        {"query": f"DOI:{doi}", "format": "json", "resultType": "lite"},
        allow_404=True,
        max_retries=1,
        timeout=timeout,
    )
    results = list(((data or {}).get("resultList") or {}).get("result") or [])
    info: Dict[str, Any] = {
        "status": "ok" if data else "error",
        "http_status": meta.get("status") if meta else None,
        "hit_count": int(((data or {}).get("hitCount") or 0)),
        "results": results,
    }
    return (results[0] if results else None), info, ref


def pmcid(record: Optional[Dict[str, Any]]) -> str:
    return str((record or {}).get("pmcid") or "").strip()


def fulltext_pdf_url(record: Optional[Dict[str, Any]]) -> str:
    """只有 ``isOpenAccess=Y`` 且 ``hasPDF=Y`` 才给 PDF；否则空字符串。"""
    record = record or {}
    if str(record.get("isOpenAccess") or "").upper() != "Y":
        return ""
    if str(record.get("hasPDF") or "").upper() != "Y":
        return ""
    pid = pmcid(record)
    if not pid:
        return ""
    return f"https://europepmc.org/articles/{pid}?pdf=render"


def pdf_candidates(record: Optional[Dict[str, Any]]) -> List[str]:
    url = fulltext_pdf_url(record)
    return [url] if url else []
