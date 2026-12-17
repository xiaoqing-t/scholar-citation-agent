"""Non-destructive comparison of the role baseline with frozen SciBERT CLS."""

import hashlib
import re
import json
import os
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path
from .role import role
from .joint import judge, windows_for

HERE = Path(__file__).resolve().parent
DEFAULT_HOME = HERE
LABELS = "ABR"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def signature(work, text):
    return digest(work + "\0" + text)


def quote_text(row):
    return " ".join(dict.fromkeys(x.get("text") or "" for x in row.get("quotes") or []))


def predict_missing(pairs):
    """Only launch the isolated worker on new content. Never send the API key."""
    home = Path(os.environ.get("SCIBERT_HOME") or DEFAULT_HOME).resolve()
    exe = os.environ.get("SCIBERT_PYTHON") or home / ".venv" / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    if not (HERE / "classifier.npz").is_file():
        raise FileNotFoundError("classifier")
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "pairs.json", Path(tmp) / "scores.json"
        src.write_text(json.dumps(pairs), encoding="utf8")
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(("ANTHROPIC", "OPENAI", "LLM_"))
        }
        env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
        subprocess.run(
            [str(exe), "-I", str(HERE / "infer.py"), str(home), str(src), str(dst)],
            env=env,
            timeout=300,
            check=True,
            capture_output=True,
        )
        return json.loads(dst.read_text(encoding="utf8"))


def compact(values):
    return "".join(v for v in LABELS if v in values) or "-"


def summary(items):
    counts = Counter(x["state"] for x in items)
    return dict(
        total=len(items),
        joint_added=sum(bool(x.get('joint')) and x['joint']['added']!='-' for x in items),
        joint_tables=sum(bool(x.get('joint',{}).get('tables')) for x in items),
        comparable=counts["agree"] + counts["disagree"],
        agree=counts["agree"],
        disagree=counts["disagree"],
        missing_text=counts["missing_text"],
        missing_model=counts["missing_model"],
        fallback=counts["fallback"],
        pending=sum(x["needs_review"] for x in items),
        high_conflict=sum(
            x["was_confirmed"] and x["state"] == "disagree" for x in items
        ),
        non_train_disagree=sum(
            x["split"] == "other" and x["state"] == "disagree" for x in items
        ),
    )


def compare(scholar, rows, cache=None, worker=None):

    if cache is None:
        file = HERE / "scores.json"
        cache = json.loads(file.read_text(encoding="utf8")) if file.exists() else {}
    scores = dict(cache.get("scores", {}))
    jobs = {}
    batch = []
    for r in rows:
        r.setdefault("resource_kind", "na")
        r.setdefault("nature_judgments", [])
        r.setdefault("primary_impact_type", "unclear")
        text = quote_text(r)
        pair = (r["work_key"], text)
        sig = signature(*pair)
        batch.append((r, text, sig))
        if text.strip() and sig not in scores:
            jobs[sig] = pair
    failure = ""
    if jobs:
        try:
            new = (worker or predict_missing)(list(jobs.values()))
            if len(new) != len(jobs) or not all(
                len(p) == 3 and all(0 <= v <= 1 for v in p) for p in new
            ):
                raise ValueError("invalid local prediction")
            scores.update(zip(jobs, new))
        except (OSError, subprocess.SubprocessError, ValueError, TypeError) as exc:
            failure = type(exc).__name__
            print("SciBERT unavailable for new texts:", failure, file=sys.stderr)
    records = []
    for r, text, sig in batch:
        key = scholar + "-" + r["evidence_id"]
        title = (r.get("citing_ref") or {}).get("title") or ""
        title_hash = digest(re.sub(r"\W", "", title.lower()))
        split = "unknown" if not title or "training_titles" not in cache else "other"
        if title_hash in cache.get("training_titles", []):
            split = "train" if key in cache.get("training_ids", []) else "overlap"
        a = role({**r, "quotes": [{"text": text}]}) if text.strip() else set()
        p = scores.get(sig) if text.strip() else None
        b = {k for k, v in zip(LABELS, p) if v >= 0.5} if p is not None else set()
        if not text.strip():
            state = "missing_text"
        elif p is None:
            state = "missing_model"
        elif r.get("llm_mode") != "llm":
            state = "fallback"
        else:
            state = "agree" if a == b else "disagree"
        both = state in ("agree", "disagree")
        j = (r.get("nature_judgments") or [{}])[0]
        confidence = j.get("confidence", "")
        confirmed = (
            r.get("polarity") == "positive"
            and r.get("llm_mode") == "llm"
            and confidence == "high"
        )
        original = r.get("dual_review", {}).get(
            "original_review", bool(r.get("needs_review"))
        )
        pending = (
            original or state != "agree" or r.get("text_status") != "fulltext_located"
        )
        joint = judge(r["work_key"], compact(b if p is not None else a),
                      r.get("quotes") or [], windows_for(r),
                      located=r.get("text_status")=="fulltext_located" and bool(text.strip()))
        joint["base_source"] = "SciBERT" if p is not None else "role"
        pending = pending or joint["status"] in ("added", "conflict")
        d = dict(
            joint=joint,
            state=state,
            role=compact(a) if text.strip() else None,
            cls=compact(b) if p is not None else None,
            common=compact(a & b) if both else None,
            role_only=compact(a - b) if both else None,
            cls_only=compact(b - a) if both else None,
            needs_review=pending,
            original_review=original,
            was_confirmed=confirmed,
            split=split,
            scores=dict(zip(LABELS, p)) if p is not None else {},
            source=(
                ("cache" if sig not in jobs else "inference")
                if p is not None
                else failure if text.strip() else ""
            ),
            signature=sig,
        )
        r["dual_review"] = d
        r["needs_review"] = pending
        records.append(
            dict(
                **d,
                key=key,
                scholar=scholar,
                work=r["work_key"],
                title=title,
                layer="estimation" if r["evidence_id"].startswith("C") else "finding",
                text_status=r.get("text_status"),
                mode=r.get("llm_mode"),
                impact=r.get("primary_impact_type"),
                rationale=j.get("rationale") or "",
                doi=(r.get("citing_ref") or {}).get("doi"),
                quotes=[
                    {k: x.get(k) for k in ("text", "section", "page", "marker")}
                    for x in r.get("quotes") or []
                ]
            )
        )
    return {"version": "role-cls-1", "summary": summary(records), "rows": records}


def priority_records(rows):
    """Match the default disagreement tab with both paper filters enabled."""
    seen = set()
    for r in sorted(rows, key=lambda x: (not x["was_confirmed"], x["key"])):
        if r["split"] != "other" or r["state"] != "disagree":
            continue
        pair = (r["work"], re.sub(r"[\W_]", "", (r["title"] or r["key"]).lower()))
        if pair not in seen:
            seen.add(pair)
            yield r


def save(out, report):
    out.mkdir(exist_ok=True, parents=True)
    for name, data in [
        ("joint_review", [r for r in report["rows"] if r.get("joint",{}).get("status") in ("added","conflict")]),
        ("dual_review", report),
        ("priority_queue", list(priority_records(report["rows"]))),
        ("review_queue", [r for r in report["rows"] if r["needs_review"]]),
    ]:
        (out / (name + ".json")).write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
        )
