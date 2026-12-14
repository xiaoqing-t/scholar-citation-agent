"""arXiv 适配器：按标题/DOI 找 green 版，PDF 只验 header。"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import requests

UA = "Mozilla/5.0 (compatible; scholar-cite-agent-v3/2.5)"
ATOM = "{http://www.w3.org/2005/Atom}"


def search_by_title(title: str, *, timeout: int = 30, max_results: int = 5) -> List[Dict[str, Any]]:
    title = (title or "").strip()
    if not title:
        return []
    query = 'ti:"' + re.sub(r'["\\]', " ", title)[:180] + '"'
    url = "https://export.arxiv.org/api/query"
    try:
        resp = requests.get(
            url,
            params={"search_query": query, "start": 0, "max_results": max_results},
            headers={"User-Agent": UA},
            timeout=timeout,
        )
    except requests.RequestException:
        return []
    if resp.status_code != 200:
        return []
    try:
        root = ET.fromstring(resp.content)
    except ET.ParseError:
        return []
    out = []
    for entry in root.findall(f"{ATOM}entry"):
        ident = (entry.findtext(f"{ATOM}id") or "").strip()
        arxiv_id = ident.rstrip("/").split("/")[-1]
        if not arxiv_id:
            continue
        out.append(
            {
                "arxiv_id": arxiv_id,
                "title": re.sub(r"\s+", " ", entry.findtext(f"{ATOM}title") or "").strip(),
                "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
                "abs_url": f"https://arxiv.org/abs/{arxiv_id}",
            }
        )
    return out


def verify_pdf(url: str, *, timeout: int = 30) -> Dict[str, Any]:
    out: Dict[str, Any] = {"url": url, "status": None, "bytes": None, "looks_pdf": False}
    try:
        resp = requests.get(
            url,
            headers={"User-Agent": UA, "Range": "bytes=0-1023"},
            timeout=timeout,
            stream=True,
        )
        head = next(resp.iter_content(1024), b"") or b""
        out.update(
            {
                "status": resp.status_code,
                "content_type": resp.headers.get("Content-Type", ""),
                "looks_pdf": head.startswith(b"%PDF"),
            }
        )
        resp.close()
    except requests.RequestException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    return out


def pdf_candidates(arxiv_id: str) -> List[str]:
    value = str(arxiv_id or "").strip()
    return [f"https://arxiv.org/pdf/{value}"] if value else []
