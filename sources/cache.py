"""Phase 1 cache-first 访问层。

顺序：v3 cache → demo cache（只读）→ 网络。
cache key 与 demo 完全一致：
    sha1(source + path + json.dumps(params, sort_keys=True, ensure_ascii=False))[:24]
全文原始文件用 sha1(url) 命名，命中 demo 的 cache/fulltext 与 cache/fulltext_meta。

每次请求都写 run_log 事件，至少包含 source / url / status / cache_hit；
429、重试、网络错误单独记事件。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import requests


BASES = {
    "openalex": "https://api.openalex.org",
    "s2": "https://api.semanticscholar.org/graph/v1",
    "orcid": "https://pub.orcid.org/v3.0",
    "crossref": "https://api.crossref.org",
    "unpaywall": "https://api.unpaywall.org",
    "europepmc": "https://www.ebi.ac.uk/europepmc/webservices/rest",
    "arxiv": "https://export.arxiv.org/api",
}

# 付费墙/反爬主机：Phase C 明确拒绝，不进入全文候选。
PAYWALL_HOSTS = (
    "ieeexplore.ieee.org",
    "xplorestaging.ieee.org",
    "dl.acm.org",
    "kns.cnki.net",
    "wanfangdata.com.cn",
    "cqvip.com",
)


def is_paywalled_url(url: str) -> bool:
    text = str(url or "").lower()
    return any(host in text for host in PAYWALL_HOSTS)


class OfflineCacheMiss(RuntimeError):
    """离线模式下缓存未命中。"""


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha1_text(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def cache_key(source: str, path: str, params: Dict[str, Any]) -> str:
    payload = source + path + json.dumps(
        params, sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:24]


class CacheStore:
    def __init__(
        self,
        *,
        v3_dir: Path,
        demo_dir: Optional[Path] = None,
        log: Optional[Callable[..., None]] = None,
        allow_network: bool = True,
        mailto: str = "citation-demo@example.com",
        unpaywall_email: str = "",
        s2_min_interval_sec: float = 3.0,
        openalex_min_interval_sec: float = 0.2,
        fulltext_min_interval_sec: float = 0.3,
        max_fulltext_downloads: int = 30,
        cache_ttl_days: Optional[float] = None,
        refresh_cache: Optional[bool] = None,
    ) -> None:
        self.v3_dir = Path(v3_dir)
        self.demo_dir = Path(demo_dir) if demo_dir else None
        self.v3_dir.mkdir(parents=True, exist_ok=True)
        self.fulltext_dir = self.v3_dir / "fulltext"
        self.fulltext_meta_dir = self.v3_dir / "fulltext_meta"
        self.fulltext_dir.mkdir(parents=True, exist_ok=True)
        self.fulltext_meta_dir.mkdir(parents=True, exist_ok=True)
        self.log = log
        self.allow_network = allow_network
        self.mailto = mailto
        self.unpaywall_email = unpaywall_email
        self.max_fulltext_downloads = max_fulltext_downloads
        if cache_ttl_days is None:
            try:
                cache_ttl_days = float(os.environ.get("CITATION_CACHE_TTL_DAYS") or 0)
            except (TypeError, ValueError):
                cache_ttl_days = 0.0
        self.cache_ttl_days = max(0.0, float(cache_ttl_days or 0.0))
        if refresh_cache is None:
            refresh_cache = str(os.environ.get("CITATION_REFRESH_CACHE") or "").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
        self.refresh_cache = bool(refresh_cache)
        self.gap = {
            "s2": s2_min_interval_sec,
            "openalex": openalex_min_interval_sec,
            "orcid": 0.2,
            "fulltext": fulltext_min_interval_sec,
        }
        self.last: Dict[str, float] = {}
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": f"scholar-cite-agent-v3/1.0 (mailto:{mailto})",
                "Accept": "application/json",
            }
        )
        self.stats: Dict[str, Any] = {
            "cache_hits": 0,
            "network_requests": 0,
            "retries": 0,
            "rate_limited": 0,
            "fulltext_downloads": 0,
            "by_source": {},
        }

    # ------------------------------------------------------------------ log
    def _log(self, event: str, **fields: Any) -> None:
        if self.log:
            self.log(event, **fields)

    def _stat(self, source: str, key: str, delta: int = 1) -> None:
        bucket = self.stats["by_source"].setdefault(
            source,
            {"cache_hits": 0, "network_requests": 0, "retries": 0, "429": 0},
        )
        bucket[key] = bucket.get(key, 0) + delta

    def _meta_fresh(self, meta: Optional[Dict[str, Any]]) -> bool:
        """TTL 检查：cache_ttl_days<=0 表示永不过期；缺少 fetched_at 视为新鲜。"""
        if self.cache_ttl_days <= 0:
            return True
        raw = str((meta or {}).get("fetched_at") or "").strip()
        if not raw:
            return True
        try:
            fetched = datetime.fromisoformat(raw)
        except ValueError:
            return True
        if fetched.tzinfo is None:
            fetched = fetched.replace(tzinfo=timezone.utc)
        age = datetime.now(timezone.utc) - fetched
        return age <= timedelta(days=self.cache_ttl_days)

    def _throttle(self, source: str) -> None:
        gap = self.gap.get(source, 0.2)
        wait = self.last.get(source, 0.0) + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self.last[source] = time.time()

    # ------------------------------------------------------------------ json
    def _json_candidates(self, filename: str) -> List[Path]:
        paths = [self.v3_dir / filename]
        if self.demo_dir:
            paths.append(self.demo_dir / filename)
        return paths

    def get_json(
        self,
        source: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        *,
        allow_404: bool = True,
        max_retries: int = 2,
        timeout: int = 90,
        force_refresh: bool = False,
    ) -> Tuple[Any, Dict[str, Any], str, bool]:
        """返回 (data, meta, cache_ref, cache_hit)。

        data 可能为 None（缓存 404 或网络失败）；meta 里保留 status/url/error。
        ``force_refresh=True`` 跳过缓存读取，强制走一次网络（仍会写回缓存）。
        """
        params = dict(params or {})
        if source == "openalex":
            params.setdefault("mailto", self.mailto)
        key = cache_key(source, path, params)
        filename = f"{source}_{key}.json"
        url = BASES[source] + path

        candidates = (
            [] if (force_refresh or self.refresh_cache) else list(self._json_candidates(filename))
        )
        for candidate in candidates:
            if candidate.exists():
                try:
                    rec = json.loads(candidate.read_text(encoding="utf-8"))
                except Exception:
                    continue
                meta = dict(rec.get("meta") or {})
                meta.setdefault("url", url)
                if not self._meta_fresh(meta):
                    self._log(
                        "cache_stale",
                        source=source,
                        url=url,
                        cache=str(candidate),
                        fetched_at=meta.get("fetched_at"),
                        ttl_days=self.cache_ttl_days,
                    )
                    continue
                self.stats["cache_hits"] += 1
                self._stat(source, "cache_hits")
                self._log(
                    "cache_hit",
                    source=source,
                    url=url,
                    cache=str(candidate),
                    status=meta.get("status"),
                )
                return rec.get("data"), meta, str(candidate), True

        if not self.allow_network:
            self._log("cache_miss_offline", source=source, url=url)
            raise OfflineCacheMiss(f"offline cache miss: {source} {path}")

        last_err = ""
        for attempt in range(max_retries + 1):
            self._throttle(source)
            self.stats["network_requests"] += 1
            self._stat(source, "network_requests")
            try:
                resp = self.session.get(url, params=params, timeout=timeout)
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                self._log(
                    "network_error",
                    source=source,
                    url=url,
                    attempt=attempt + 1,
                    error=last_err,
                )
                if attempt < max_retries:
                    self.stats["retries"] += 1
                    self._stat(source, "retries")
                    time.sleep(2 * (2 ** attempt))
                continue

            meta = {
                "url": resp.url,
                "status": resp.status_code,
                "fetched_at": now_iso(),
                "bytes": len(resp.content),
                "source": source,
            }
            self._log(
                "fetch",
                source=source,
                url=url,
                status=resp.status_code,
                cache_hit=False,
                bytes=len(resp.content),
                attempt=attempt + 1,
            )

            if resp.status_code == 429 or 500 <= resp.status_code < 600:
                last_err = f"HTTP {resp.status_code}"
                if resp.status_code == 429:
                    self.stats["rate_limited"] += 1
                    self._stat(source, "429")
                    self._log(
                        "rate_limited",
                        source=source,
                        url=url,
                        status=429,
                        attempt=attempt + 1,
                        body=resp.text[:200],
                    )
                if attempt < max_retries:
                    self.stats["retries"] += 1
                    self._stat(source, "retries")
                    # 指数退避：429 从 4s 起（4s、8s），其他 5xx 从 2s 起。
                    base = 4 if resp.status_code == 429 else 2
                    time.sleep(base * (2 ** attempt))
                continue

            if resp.status_code == 404:
                data = None
                self._write_json_cache(filename, meta, data)
                return data, meta, str(self.v3_dir / filename), False

            if resp.status_code != 200:
                last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
                self._log(
                    "http_error",
                    source=source,
                    url=url,
                    status=resp.status_code,
                    body=resp.text[:300],
                )
                if attempt < max_retries:
                    self.stats["retries"] += 1
                    self._stat(source, "retries")
                    time.sleep(2 * (2 ** attempt))
                continue

            try:
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                last_err = f"JSONDecodeError: {exc}"
                self._log("parse_error", source=source, url=url, error=last_err)
                continue
            self._write_json_cache(filename, meta, data)
            return data, meta, str(self.v3_dir / filename), False

        meta = {"url": url, "status": None, "error": last_err, "fetched_at": now_iso()}
        self._log("request_failed", source=source, url=url, error=last_err)
        return None, meta, "", False

    def _write_json_cache(self, filename: str, meta: Dict[str, Any], data: Any) -> None:
        path = self.v3_dir / filename
        path.write_text(
            json.dumps({"meta": meta, "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------ raw
    def _raw_names(self, url: str, kind: str) -> Tuple[str, str]:
        digest = sha1_text(url)
        ext = "pdf" if kind == "pdf" else "html"
        return f"{digest}.{ext}", f"{digest}.json"

    def get_raw(
        self,
        url: str,
        kind: str,
        *,
        max_retries: int = 1,
    ) -> Tuple[Optional[bytes], Dict[str, Any], str, bool]:
        """全文原始文件；返回 (bytes, meta, cache_ref, cache_hit)。"""
        raw_name, meta_name = self._raw_names(url, kind)
        raw_candidates = [self.fulltext_dir / raw_name]
        meta_candidates = [self.fulltext_meta_dir / meta_name]
        if self.demo_dir:
            raw_candidates.append(self.demo_dir / "fulltext" / raw_name)
            meta_candidates.append(self.demo_dir / "fulltext_meta" / meta_name)

        if self.refresh_cache:
            raw_candidates = []
        for raw_path in raw_candidates:
            if not raw_path.exists():
                continue
            for meta_path in meta_candidates:
                if meta_path.exists():
                    try:
                        meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    except Exception:
                        meta = {}
                    break
            else:
                meta = {}
            meta.setdefault("url", url)
            meta.setdefault("kind", kind)
            if not self._meta_fresh(meta):
                self._log(
                    "cache_stale",
                    source="fulltext",
                    url=url,
                    cache=str(raw_path),
                    fetched_at=meta.get("fetched_at"),
                    ttl_days=self.cache_ttl_days,
                )
                continue
            self.stats["cache_hits"] += 1
            self._stat("fulltext", "cache_hits")
            self._log(
                "cache_hit",
                source="fulltext",
                url=url,
                cache=str(raw_path),
                status=meta.get("status"),
            )
            return raw_path.read_bytes(), meta, str(raw_path), True

        if not self.allow_network:
            self._log("cache_miss_offline", source="fulltext", url=url)
            return None, {"url": url, "status": None, "error": "offline"}, "", False

        if self.stats["fulltext_downloads"] >= self.max_fulltext_downloads:
            self._log(
                "fulltext_budget_exhausted",
                source="fulltext",
                url=url,
                used=self.stats["fulltext_downloads"],
                limit=self.max_fulltext_downloads,
            )
            return None, {"url": url, "status": None, "error": "budget"}, "", False

        last_err = ""
        for attempt in range(max_retries + 1):
            self._throttle("fulltext")
            self.stats["network_requests"] += 1
            self._stat("fulltext", "network_requests")
            self.stats["fulltext_downloads"] += 1
            try:
                resp = self.session.get(
                    url,
                    timeout=90,
                    headers={"User-Agent": "Mozilla/5.0 (compatible; scholar-cite-agent-v3)"},
                )
            except Exception as exc:  # noqa: BLE001
                last_err = f"{type(exc).__name__}: {exc}"
                self._log(
                    "network_error",
                    source="fulltext",
                    url=url,
                    attempt=attempt + 1,
                    error=last_err,
                )
                continue

            meta = {
                "url": resp.url,
                "status": resp.status_code,
                "fetched_at": now_iso(),
                "kind": kind,
                "bytes": len(resp.content),
                "sha256": sha256_bytes(resp.content),
                "sha1": sha1_text(resp.url),
            }
            self._log(
                "fetch",
                source="fulltext",
                url=url,
                status=resp.status_code,
                cache_hit=False,
                bytes=len(resp.content),
                attempt=attempt + 1,
            )
            if resp.status_code == 429:
                self.stats["rate_limited"] += 1
                self._stat("fulltext", "429")
                self._log(
                    "rate_limited",
                    source="fulltext",
                    url=url,
                    status=429,
                    attempt=attempt + 1,
                )
                if attempt < max_retries:
                    self.stats["retries"] += 1
                    self._stat("fulltext", "retries")
                    time.sleep(8 * (attempt + 1))
                continue
            if resp.status_code != 200 or not resp.content:
                last_err = f"HTTP {resp.status_code}"
                self._log(
                    "http_error",
                    source="fulltext",
                    url=url,
                    status=resp.status_code,
                    bytes=len(resp.content),
                )
                if attempt < max_retries:
                    self.stats["retries"] += 1
                    self._stat("fulltext", "retries")
                    time.sleep(3 * (attempt + 1))
                continue

            raw_path = self.fulltext_dir / raw_name
            meta_path = self.fulltext_meta_dir / meta_name
            raw_path.write_bytes(resp.content)
            meta_path.write_text(
                json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            return resp.content, meta, str(raw_path), False

        meta = {"url": url, "status": None, "error": last_err, "kind": kind}
        self._log("request_failed", source="fulltext", url=url, error=last_err)
        return None, meta, "", False
