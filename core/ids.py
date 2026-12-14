"""稳定 ID 与哈希：evidence_id / paper_group_id / run_id / code_sha。"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


def canonical_json(obj: Any) -> str:
    """稳定 JSON：sort_keys + 紧凑分隔符，用于哈希。"""
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def stable_hash(obj: Any) -> str:
    return sha256_text(canonical_json(obj))


def _ws(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip()).lower()


def _arxiv_key(value: str) -> str:
    # 去掉 arXiv 版本后缀 vN，使 v1/v2 落到同一个 group。
    return re.sub(r"v\d+$", "", _ws(value))


def evidence_id(index: int) -> str:
    return f"E{index:03d}"


def quote_id(evidence_id_value: str, index: int) -> str:
    return f"{evidence_id_value}-Q{index}"


def paper_group_id(
    *,
    doi: str = "",
    arxiv: str = "",
    s2: str = "",
    openalex: str = "",
    title: str = "",
    year: Optional[int] = None,
    first_author: str = "",
) -> str:
    """按 SPEC 3.1 的键优先级生成论文组 ID：DOI > arXiv > 源内 ID > 标题+年份+作者。"""
    if doi:
        key = "doi:" + _ws(doi)
    elif arxiv:
        key = "arxiv:" + _arxiv_key(arxiv)
    elif s2:
        key = "s2:" + _ws(s2)
    elif openalex:
        key = "openalex:" + _ws(openalex)
    else:
        key = "title:" + _ws(title) + "|" + str(year or "") + "|" + _ws(first_author)
    return "PG_" + sha256_text(key)[:12]


def work_id(
    *,
    doi: str = "",
    arxiv: str = "",
    title: str = "",
    year: Optional[int] = None,
) -> str:
    if doi:
        key = "doi:" + _ws(doi)
    elif arxiv:
        key = "arxiv:" + _arxiv_key(arxiv)
    else:
        key = "title:" + _ws(title) + "|" + str(year or "")
    return "W_" + sha256_text(key)[:12]


def _slug(value: str) -> str:
    ascii_slug = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    if ascii_slug:
        return ascii_slug
    return "s" + sha256_text(value or "scholar")[:6]


def run_id(now: datetime, scholar_name: str) -> str:
    return f"{now:%Y%m%d-%H%M%S}-{_slug(scholar_name)}"


def code_sha(root: Path) -> str:
    """对 Phase 0 代码文件做内容哈希；相对路径也参与，避免改名不换哈希。"""
    root = Path(root)
    files = []
    entry = root / "run_phase0.py"
    if entry.exists():
        files.append(entry)
    for sub in ("core", "sources", "extract", "report"):
        files.extend(sorted((root / sub).glob("*.py")))
    h = hashlib.sha256()
    for path in files:
        h.update(path.relative_to(root).as_posix().encode("utf-8"))
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


def input_hash(run_input: Dict[str, Any], fixture_hashes: Dict[str, str]) -> str:
    """输入哈希 = 内容型 RunInput + fixture 内容哈希。

    fixture_dir / source_config 只是定位字段，不参与哈希；换路径不换哈希，
    换内容必须换哈希。
    """
    locator_keys = {"fixture_dir", "source_config"}
    payload = {k: v for k, v in run_input.items() if k not in locator_keys}
    return stable_hash({"run_input": payload, "fixtures": fixture_hashes})
