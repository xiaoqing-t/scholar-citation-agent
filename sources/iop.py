"""IOPscience 适配器。

JNE 等 IOP 期刊在实测中直接返回 ``application/pdf``、无需登录；
这是「免费阅读」（IOP Standard），不是 CC-BY，不能当开放许可再分发。
"""

from __future__ import annotations

from typing import Any, Dict, List

import requests

from sources.s2 import normalize_doi

UA = "Mozilla/5.0 (compatible; scholar-cite-agent-v3/2.5)"


def pdf_url(doi: str) -> str:
    value = normalize_doi(doi)
    return f"https://iopscience.iop.org/article/{value}/pdf" if value else ""


def verify_pdf(url: str, *, timeout: int = 30) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "url": url,
        "status": None,
        "bytes": None,
        "content_type": "",
        "looks_pdf": False,
    }
    if not url:
        return out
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


def pdf_candidates(doi: str) -> List[str]:
    url = pdf_url(doi)
    return [url] if url else []
