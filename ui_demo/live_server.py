"""Local live-run service for the evidence workbench.

Run:
    PYTHONUTF8=1 python ui_demo/live_server.py

Open:
    http://127.0.0.1:8765/

The page posts the form to `/api/run`; the server starts
`run_llm_system.py` with a progress JSONL file and the browser polls
`/api/status/<run_id>`. The model calls are real; the located evidence set
comes from the system's saved Phase F output so the demo does not re-download
papers.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
UI = Path(__file__).resolve().parent
RUN_ROOT = ROOT / "out" / "live"
SCHOLARS = {
    "陈露": "chenlu",
    "lu chen": "chenlu",
    "chenlu": "chenlu",
    "俞凯": "kaiyu",
    "kai yu": "kaiyu",
    "kaiyu": "kaiyu",
    "王瑞": "wangrui",
    "rui wang": "wangrui",
    "wangrui": "wangrui",
}
RUNS: Dict[str, Dict[str, Any]] = {}
LOCK = threading.Lock()
LLM_ENV = bool(
    os.environ.get("ANTHROPIC_BASE_URL")
    and (os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_API_KEY"))
    and os.environ.get("ANTHROPIC_DEFAULT_HAIKU_MODEL")
)


def _json(handler: SimpleHTTPRequestHandler, status: int, value: Any) -> None:
    body = json.dumps(value, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def _scholar_id(text: str) -> str:
    return SCHOLARS.get((text or "").strip().lower(), "")


def _read_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    events = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            value = json.loads(line)
        except Exception:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


def _status(run_id: str) -> Dict[str, Any]:
    with LOCK:
        run = RUNS.get(run_id)
    if not run:
        return {"error": "unknown_run"}
    events = _read_events(run["progress"])
    done = next((e for e in events if e.get("event") == "done"), None)
    proc: Optional[subprocess.Popen] = run.get("proc")
    exited = proc.poll() is not None if proc else True
    counts = (done or {}).get("counts") or {}
    if not counts:
        for event in reversed(events):
            if event.get("event") == "stage" and event.get("stage") == "classify" and event.get("status") == "done":
                counts = {"positive": event.get("positive")}
                break
    error = ""
    review = None
    if done:
        report = run["progress"].parent / run["scholar"] / "dual_review.json"
        if report.is_file():
            review = json.loads(report.read_text(encoding="utf-8"))
    if exited and done is None:
        error = run.get("stderr") or "process_exited"
    return {
        "run_id": run_id,
        "scholar": run["scholar"],
        "label": run["label"],
        "events": events,
        "dual": review,
        "counts": counts,
        "done": done is not None,
        "error": error,
        "elapsed": round(time.time() - run["started"], 1),
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI), **kwargs)

    def log_message(self, format: str, *args):  # noqa: A003
        return

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path == "/api/health":
            _json(self, 200, {"ok": True, "service": "citation-live", "llm_configured": LLM_ENV})
            return
        if path.startswith("/api/status/"):
            _json(self, 200, _status(path.rsplit("/", 1)[-1]))
            return
        if path == "/api/run":
            _json(self, 405, {"error": "use_post"})
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        if path != "/api/run":
            _json(self, 404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:
            _json(self, 400, {"error": "bad_json"})
            return
        scholar_id = _scholar_id(str(payload.get("scholar") or payload.get("name") or ""))
        if not scholar_id:
            _json(self, 400, {"error": "unsupported_scholar", "supported": ["陈露", "俞凯", "王瑞"]})
            return
        env = os.environ.copy()
        base_url = str(payload.get("llm_base_url") or "").strip()
        model = str(payload.get("llm_model") or "").strip()
        token = str(payload.get("llm_token") or "").strip()
        if base_url:
            env["ANTHROPIC_BASE_URL"] = base_url
        if model:
            env["ANTHROPIC_DEFAULT_HAIKU_MODEL"] = model
        if token:
            env["ANTHROPIC_AUTH_TOKEN"] = token
        configured = bool(
            env.get("ANTHROPIC_BASE_URL")
            and (env.get("ANTHROPIC_AUTH_TOKEN") or env.get("ANTHROPIC_API_KEY"))
            and env.get("ANTHROPIC_DEFAULT_HAIKU_MODEL")
        )
        if not configured:
            _json(self, 503, {"error": "llm_not_configured", "message": "Fill the LLM fields or set the three ANTHROPIC_* variables on the server."})
            return
        run_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
        run_dir = RUN_ROOT / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        progress = run_dir / "progress.jsonl"
        progress.write_text("", encoding="utf-8")
        cmd = [
            sys.executable,
            "-X",
            "utf8",
            str(ROOT / "run_llm_system.py"),
            "--scholars",
            scholar_id,
            "--out-dir",
            str(run_dir),
            "--progress",
            str(progress),
        ]
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        labels = {"chenlu": "陈露", "kaiyu": "俞凯", "wangrui": "王瑞"}
        with LOCK:
            RUNS[run_id] = {
                "run_id": run_id,
                "scholar": scholar_id,
                "label": labels[scholar_id],
                "progress": progress,
                "proc": proc,
                "started": time.time(),
                "stderr": "",
            }
        _json(self, 200, {
            "run_id": run_id,
            "scholar": scholar_id,
            "label": labels[scholar_id],
            "status": "started",
            "llm_source": "request" if (base_url or model or token) else "server_env",
        })
        # Drain stdout/stderr in the background so the child never blocks.
        def drain() -> None:
            try:
                out, err = proc.communicate()
                with LOCK:
                    RUNS[run_id]["stderr"] = (err or "")[-4000:]
            except Exception:
                pass

        threading.Thread(target=drain, daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    RUN_ROOT.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"citation live server: http://127.0.0.1:{args.port}/")
    print("supported: 陈露 / 俞凯 / 王瑞")
    print("LLM env:", "configured" if LLM_ENV else "MISSING (live run will refuse)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
