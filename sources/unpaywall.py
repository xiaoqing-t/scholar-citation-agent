"""Unpaywall 适配器：DOI -> 合法 OA 位置。

硬约束（SOURCE_ACCESS §3.1）：
- 邮箱必须来自配置/环境，且不是 ``*.example.com``；
- 示例邮箱返回 422 ``Please use your own email address``，此时显式标
  ``disabled_invalid_email``，不能静默写成「无 OA」；
- 没有真实邮箱时完全不发请求，标 ``disabled_no_email``。
"""

from __future__ import annotations

import os
import re
import subprocess
from typing import Any, Dict, Optional, Tuple

from sources.cache import CacheStore, is_paywalled_url
from sources.s2 import normalize_doi

EXAMPLE_DOMAINS = ("example.com", "example.org", "example.net")


def is_real_email(email: str) -> bool:
    text = str(email or "").strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        return False
    lowered = text.lower()
    return not any(lowered.endswith(domain) or f"@{domain}" in lowered for domain in EXAMPLE_DOMAINS)


def resolve_configured_email(explicit: str = "") -> Tuple[str, str]:
    """返回 (email, source)。只使用真实配置，不伪造。

    顺序：显式参数 -> 环境变量 -> git config user.email。
    """
    if explicit and is_real_email(explicit):
        return explicit.strip(), "explicit"
    for key in ("SCHOLAR_CITE_EMAIL", "UNPAYWALL_EMAIL"):
        value = os.environ.get(key, "").strip()
        if value and is_real_email(value):
            return value, f"env:{key}"
    try:
        value = subprocess.run(
            ["git", "config", "--global", "user.email"],
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
    except Exception:  # noqa: BLE001
        value = ""
    if value and is_real_email(value):
        return value, "git_config"
    return "", "none"


def get(
    store: CacheStore, doi: str, *, email: str = "", timeout: int = 30
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """返回 (unpaywall JSON, status)。不满足邮箱条件时零网络请求。"""
    address = str(email or getattr(store, "unpaywall_email", "") or "").strip()
    if not address:
        return None, {"status": "disabled_no_email"}
    if not is_real_email(address):
        return None, {"status": "disabled_invalid_email", "email_domain": "example"}
    doi = normalize_doi(doi)
    if not doi:
        return None, {"status": "no_doi"}
    data, meta, _ref, _hit = store.get_json(
        "unpaywall",
        f"/v2/{doi}",
        {"email": address},
        allow_404=True,
        timeout=timeout,
    )
    status = meta.get("status")
    if status == 422:
        return None, {"status": "disabled_invalid_email", "http_status": 422}
    if status == 404:
        return None, {"status": "not_found", "http_status": 404}
    if not data:
        return None, {"status": "error", "http_status": status}
    return data, {
        "status": "ok",
        "is_oa": bool(data.get("is_oa")),
        "oa_status": data.get("oa_status"),
        "best_oa_url": ((data.get("best_oa_location") or {}).get("url_for_pdf")
                        or (data.get("best_oa_location") or {}).get("url")),
        "best_oa_host": (data.get("best_oa_location") or {}).get("host_type"),
        "license": data.get("license"),
    }


def oa_pdf_urls(doc: Optional[Dict[str, Any]]) -> list:
    """从 Unpaywall 文档里取合法 PDF URL，拒绝付费墙主机。"""
    if not doc:
        return []
    urls = []
    locations = [doc.get("best_oa_location") or {}] + list(doc.get("oa_locations") or [])
    for location in locations:
        url = str(
            (location or {}).get("url_for_pdf") or (location or {}).get("url") or ""
        ).strip()
        if url and not is_paywalled_url(url) and url not in urls:
            urls.append(url)
    return urls
