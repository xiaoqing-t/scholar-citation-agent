"""作者主页 PDF 适配器（BCMI / GitHub Pages）。

规则（SOURCE_ACCESS §3.4）：
- 抓 HTML，提取 ``href``，解析相对路径；
- 只接受返回体以 ``%PDF`` 开头的 URL；
- 只做 Range/HEAD 验证，不整篇下载；记录 URL / 状态 / 字节数 / 主机。
- robots 允许：bcmi.sjtu.edu.cn ``Allow: /``；GitHub Pages 公开自存档。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import requests

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None


UA = "Mozilla/5.0 (compatible; scholar-cite-agent-v3/2.5)"
TITLE_STOP = {
    "a", "an", "the", "of", "for", "with", "and", "in", "on", "to", "by",
    "from", "via", "using", "based", "over", "time", "towards", "toward",
}


@dataclass
class HomepagePdfAdapter:
    timeout: int = 30
    max_links: int = 300

    def fetch_html(self, url: str) -> Tuple[str, Dict[str, Any]]:
        try:
            resp = requests.get(
                url, headers={"User-Agent": UA}, timeout=self.timeout
            )
        except requests.RequestException as exc:  # noqa: BLE001
            return "", {"url": url, "status": None, "error": f"{type(exc).__name__}: {exc}"}
        meta = {
            "url": url,
            "status": resp.status_code,
            "bytes": len(resp.content),
            "content_type": resp.headers.get("Content-Type", ""),
        }
        if resp.status_code != 200:
            return "", meta
        return resp.text, meta

    def pdf_links(self, homepage_url: str) -> Tuple[List[Dict[str, str]], Dict[str, Any]]:
        """返回 [{url, anchor_text, context}]，按出现顺序去重。"""
        html, meta = self.fetch_html(homepage_url)
        if not html:
            return [], meta
        links: List[Dict[str, str]] = []
        seen = set()

        def add(href: str, text: str, context: str) -> None:
            if not href or href.lower().startswith(("mailto:", "javascript:")):
                return
            absolute = urljoin(homepage_url, href)
            if not absolute.lower().split("?")[0].endswith(".pdf"):
                return
            if absolute in seen or len(links) >= self.max_links:
                return
            seen.add(absolute)
            links.append(
                {
                    "url": absolute,
                    "anchor_text": re.sub(r"\s+", " ", text or "").strip(),
                    "context": re.sub(r"\s+", " ", context or "").strip()[:400],
                }
            )

        if BeautifulSoup is not None:
            soup = BeautifulSoup(html, "html.parser")
            for anchor in soup.find_all("a", href=True):
                href = str(anchor.get("href") or "")
                text = anchor.get_text(" ", strip=True)
                parent = anchor.find_parent(["li", "p", "div", "tr"]) or anchor
                context = parent.get_text(" ", strip=True)
                add(href, text, context)
        else:  # pragma: no cover
            for match in re.finditer(r'<a[^>]+href="([^"]+)"[^>]*>(.*?)</a>', html, re.I | re.S):
                add(match.group(1), re.sub(r"<[^>]+>", " ", match.group(2)), "")
        meta["pdf_links"] = len(links)
        return links, meta

    def verify_pdf(self, url: str) -> Dict[str, Any]:
        """Range 取前 1024 字节，验证 ``%PDF``；不落盘。"""
        out: Dict[str, Any] = {
            "url": url,
            "source_host": urlparse(url).netloc,
            "status": None,
            "bytes": None,
            "content_type": "",
            "looks_pdf": False,
            "error": None,
        }
        try:
            resp = requests.get(
                url,
                headers={"User-Agent": UA, "Range": "bytes=0-1023"},
                timeout=self.timeout,
                stream=True,
            )
            head = next(resp.iter_content(1024), b"") or b""
            out.update(
                {
                    "status": resp.status_code,
                    "bytes": resp.headers.get("Content-Range") or len(head),
                    "content_type": resp.headers.get("Content-Type", ""),
                    "looks_pdf": head.startswith(b"%PDF"),
                }
            )
            resp.close()
        except requests.RequestException as exc:  # noqa: BLE001
            out["error"] = f"{type(exc).__name__}: {exc}"
        return out

    def find_for_title(
        self, homepage_urls: Iterable[str], title: str
    ) -> List[Dict[str, Any]]:
        """按标题 token 匹配主页链接，再验证 ``%PDF``。"""
        title_tokens = {
            token
            for token in re.findall(r"[a-z0-9]+", (title or "").lower())
            if token not in TITLE_STOP and len(token) > 2
        }
        matches: List[Dict[str, Any]] = []
        verified = set()
        for homepage in homepage_urls:
            links, _meta = self.pdf_links(homepage)
            for link in links:
                haystack = f"{link['anchor_text']} {link['context']} {link['url']}".lower()
                hit = sum(1 for token in title_tokens if token in haystack)
                if hit < min(3, max(1, len(title_tokens) // 3)):
                    continue
                url = link["url"]
                if url in verified:
                    continue
                verified.add(url)
                check = self.verify_pdf(url)
                check.update(
                    {
                        "source": "author_homepage",
                        "homepage": homepage,
                        "anchor_text": link["anchor_text"],
                        "title_token_hits": hit,
                    }
                )
                matches.append(check)
        return matches


def looks_like_pdf(head: bytes) -> bool:
    return bytes(head or b"").startswith(b"%PDF")
