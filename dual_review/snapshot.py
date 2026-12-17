from pathlib import Path
import json
from . import compare, save, summary


def snapshot(root):
    rows = []
    for path in sorted(root.glob("*/evidence_finding.json")):
        folder = path.parent
        evidence = []
        for name in ["evidence_finding.json", "evidence_estimation.json"]:
            evidence += json.loads((folder / name).read_text(encoding="utf8"))[
                "evidence_rows"
            ]
        rows.extend(compare(folder.name, evidence)["rows"])
    if not rows:
        raise ValueError(f"No evidence in {root}")
    return dict(version="role-cls-1", summary=summary(rows), rows=rows)


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "out"
    data = snapshot(out / "phaseG_llm")
    save(out / "dual_review", data)
    print(data["summary"])
