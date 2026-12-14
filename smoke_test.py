"""Offline smoke test: imports, input contract, selection helpers.

Run: python smoke_test.py
No network, no cache, no writes.
"""
from pathlib import Path

import run_input_only as rio
import run_phase4  # noqa: F401
from report.render_standard import build_report  # noqa: F401


def main() -> int:
    doc, meta = rio.load_input(Path(__file__).parent / "configs" / "input_example.json")
    assert doc["scholar"].get("name"), "scholar.name is required"
    assert doc["scope"].get("max_works"), "scope.max_works is required"
    assert meta.get("manual_config_items", 0) == 0

    assert rio._per_work_quotas(7) == (4, 2, 1)
    assert rio._per_work_quotas(12) == (8, 3, 1)

    method = rio.selection_score({"kind": "method", "cited_by_count": 100})
    dataset = rio.selection_score({"kind": "dataset", "cited_by_count": 100})
    assert method > dataset, "method/model should outrank dataset/benchmark at equal citations"

    print("smoke ok: imports, input contract, selection helpers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
