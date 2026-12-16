"""Evaluate the saved phaseG snapshot against exploratory AI proxy labels."""

import json
from pathlib import Path

from .role import project
from .snapshot import snapshot


def labels(value):
    if value == "-":
        return set()
    if not value or not set(value) <= set("ABR"):
        raise ValueError(f"Invalid prediction or proxy label: {value}")
    return set(value)


def main():
    folder = Path(__file__).resolve().parent
    proxy = json.loads((folder / "proxy_labels.json").read_text(encoding="utf8"))
    report = snapshot(folder.parent / "out" / "phaseG_llm")
    lookup = {r["key"]: r for r in report["rows"]}
    rows = [lookup[k] for k in proxy]
    if any(
        r["split"] != "other" or r["state"] not in ("agree", "disagree") for r in rows
    ):
        raise ValueError("Expected comparable records outside the training papers")
    expected = [labels(proxy[r["key"]]) for r in rows]
    print("Exploratory AI proxy labels only. No independent human annotations.")
    for name, predictions in [
        ("Original ABR projection", [project({r["impact"]}) for r in rows]),
        ("Role", [labels(r["role"]) for r in rows]),
        ("SciBERT CLS", [labels(r["cls"]) for r in rows]),
    ]:
        correct = sum(x == y for x, y in zip(expected, predictions))
        hits = sum(len(x & y) for x, y in zip(expected, predictions))
        denom = sum(map(len, expected)) + sum(map(len, predictions))
        print(f"{name}: exact={correct}/{len(rows)}, micro-F1={2*hits/denom:.3f}")
    mismatches = {r["key"] for r, y in zip(rows, expected) if labels(r["role"]) != y}
    for name in ["original_review", "needs_review"]:
        flags = {r["key"] for r in rows if r[name]}
        print(
            f"{name}: flagged={len(flags)}, role mismatches flagged={len(flags & mismatches)}/{len(mismatches)}"
        )
    print("Snapshot:", report["summary"])


if __name__ == "__main__":
    main()
