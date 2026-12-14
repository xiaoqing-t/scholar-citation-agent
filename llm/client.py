"""Anthropic 兼容端点的最小客户端：cache-first、重试一次、不记录密钥。

环境变量：
- `ANTHROPIC_BASE_URL`
- `ANTHROPIC_AUTH_TOKEN`（或 `ANTHROPIC_API_KEY`）
- `ANTHROPIC_DEFAULT_HAIKU_MODEL`

只把 `model / prompt_sha256 / input_tokens / output_tokens / cached`
写进指标；不写 key、不写 Authorization、不打印请求头。
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import requests

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "cache" / "llm"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class LLMResponse:
    text: str = ""
    model: str = ""
    prompt_sha256: str = ""
    cached: bool = False
    usage: Dict[str, Any] = field(default_factory=dict)
    error: str = ""
    status: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.text) and not self.error


class LLMClient:
    """同步客户端；同一 prompt 的响应缓存到 `cache/llm/`。"""

    def __init__(
        self,
        *,
        cache_dir: Optional[Path] = None,
        base_url: Optional[str] = None,
        token: Optional[str] = None,
        model: Optional[str] = None,
        timeout: int = 90,
        max_tokens: int = 600,
        temperature: float = 0.0,
    ) -> None:
        self.base_url = (base_url or os.environ.get("ANTHROPIC_BASE_URL") or "").rstrip("/")
        self.token = (
            token
            or os.environ.get("ANTHROPIC_AUTH_TOKEN")
            or os.environ.get("ANTHROPIC_API_KEY")
            or ""
        )
        self.model = model or os.environ.get("ANTHROPIC_DEFAULT_HAIKU_MODEL") or ""
        self.timeout = timeout
        self.max_tokens = max_tokens
        self.temperature = temperature
        self.cache_dir = Path(cache_dir or DEFAULT_CACHE_DIR)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.metrics: Dict[str, Any] = {
            "enabled": self.enabled,
            "model": self.model,
            "requests": 0,
            "successful_calls": 0,
            "cache_hits": 0,
            "fallbacks": 0,
            "retries": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            "errors": [],
            "prompt_sha256": [],
        }

    @property
    def enabled(self) -> bool:
        return bool(self.base_url and self.token and self.model)

    def prompt_sha256(self, prompt: str) -> str:
        return hashlib.sha256((self.model + "\n" + prompt).encode("utf-8")).hexdigest()

    def _cache_path(self, sha: str) -> Path:
        return self.cache_dir / f"{sha}.json"

    def _read_cache(self, sha: str) -> Optional[LLMResponse]:
        path = self._cache_path(sha)
        if not path.exists():
            return None
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not doc.get("text"):
            return None
        return LLMResponse(
            text=str(doc.get("text") or ""),
            model=str(doc.get("model") or self.model),
            prompt_sha256=sha,
            cached=True,
            usage=dict(doc.get("usage") or {}),
            status=int(doc.get("status") or 200),
        )

    def _write_cache(self, sha: str, response: LLMResponse) -> None:
        doc = {
            "model": response.model,
            "prompt_sha256": sha,
            "created_at": _now(),
            "status": response.status,
            "text": response.text,
            "usage": response.usage,
        }
        self._cache_path(sha).write_text(
            json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    def _record_tokens(self, usage: Dict[str, Any]) -> None:
        for key in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        ):
            self.metrics[key] += int(usage.get(key) or 0)

    def complete(self, prompt: str) -> LLMResponse:
        sha = self.prompt_sha256(prompt)
        if sha not in self.metrics["prompt_sha256"]:
            self.metrics["prompt_sha256"].append(sha)
        cached = self._read_cache(sha)
        if cached is not None:
            self.metrics["cache_hits"] += 1
            self._record_tokens(cached.usage)
            return cached
        if not self.enabled:
            self.metrics["errors"].append("llm_not_configured")
            return LLMResponse(prompt_sha256=sha, error="llm_not_configured")

        url = self.base_url + "/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": self.token,
            "anthropic-version": "2023-06-01",
        }
        body = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": [{"role": "user", "content": prompt}],
        }
        last_error = ""
        for attempt in range(2):  # 初次 + 重试 1 次
            self.metrics["requests"] += 1
            if attempt:
                self.metrics["retries"] += 1
                time.sleep(1.0)
            try:
                resp = requests.post(url, headers=headers, json=body, timeout=self.timeout)
            except Exception as exc:  # noqa: BLE001
                last_error = f"{type(exc).__name__}: {exc}"
                continue
            if resp.status_code != 200:
                last_error = f"HTTP {resp.status_code}"
                # 429/403 不硬重试太多次；仍按任务要求重试 1 次。
                continue
            try:
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                last_error = f"response_not_json: {exc}"
                continue
            content = data.get("content") or []
            text = "".join(
                str(block.get("text") or "")
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ).strip()
            if not text:
                last_error = "empty_text_content"
                continue
            usage = dict(data.get("usage") or {})
            response = LLMResponse(
                text=text,
                model=str(data.get("model") or self.model),
                prompt_sha256=sha,
                cached=False,
                usage=usage,
                status=resp.status_code,
            )
            self._write_cache(sha, response)
            self.metrics["successful_calls"] += 1
            self._record_tokens(usage)
            return response

        self.metrics["errors"].append(last_error or "unknown_error")
        return LLMResponse(
            model=self.model,
            prompt_sha256=sha,
            error=last_error or "unknown_error",
        )

    def record_fallback(self) -> None:
        self.metrics["fallbacks"] += 1
