"""本地 fixture 源：Phase 0 不联网，只读 scholar/work/citing_paper 三个 JSON。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from core.ids import sha256_file


FIXTURE_FILES = ("scholar.json", "work.json", "citing_paper.json")


def load_json(path: Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def load_fixture(fixture_dir: Path) -> Dict[str, Any]:
    """读取一条最小链路的 fixture，并检查必需字段。"""
    fixture_dir = Path(fixture_dir)
    data = {name: load_json(fixture_dir / name) for name in FIXTURE_FILES}

    scholar = data["scholar.json"]
    work = data["work.json"]
    citing = data["citing_paper.json"]

    for key in ("name", "institution"):
        if not scholar.get(key):
            raise ValueError(f"scholar.json 缺少 {key}")
    for key in ("title", "year"):
        if not work.get(key):
            raise ValueError(f"work.json 缺少 {key}")
    for key in ("title", "year", "fulltext_blocks", "target_quote", "version"):
        if not citing.get(key):
            raise ValueError(f"citing_paper.json 缺少 {key}")

    data["_dir"] = str(fixture_dir)
    return data


def fixture_hashes(fixture_dir: Path) -> Dict[str, str]:
    fixture_dir = Path(fixture_dir)
    return {name: sha256_file(fixture_dir / name) for name in FIXTURE_FILES}


def fulltext_blocks(citing_paper: Dict[str, Any]) -> List[Dict[str, Any]]:
    return list(citing_paper.get("fulltext_blocks") or [])
