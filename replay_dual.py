"""Run the existing pipeline with local caches only, isolated from live settings."""

import os
import runpy
import socket
import sys
from pathlib import Path
from unittest.mock import patch


def offline(*args, **kwargs):
    raise RuntimeError("Network disabled during cache replay")


def main():
    root = Path(__file__).resolve().parent
    out = root / "out" / "dual_smoke"
    args = [
        str(root / "run_llm_system.py"),
        "--cache-only",
        "--out-dir",
        str(out),
        "--progress",
        str(out / "events.jsonl"),
    ]
    settings = dict(
        ANTHROPIC_AUTH_TOKEN="",
        ANTHROPIC_API_KEY="",
        ANTHROPIC_BASE_URL="",
        ANTHROPIC_DEFAULT_HAIKU_MODEL="DeepSeek-V4.1-Flash-1017",
        LLM_CACHE_DIR=str(root / "cache" / "llm_evidence_final"),
    )
    with (
        patch.dict(os.environ, settings),
        patch.object(sys, "argv", args),
        patch.object(socket.socket, "connect", offline),
        patch.object(socket, "getaddrinfo", offline),
    ):
        runpy.run_path(args[0], run_name="__main__")


if __name__ == "__main__":
    main()
