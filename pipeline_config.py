"""Phase 4 配置加载：把 scholar 迁移需要的输入全部放到 config。

约束：
- 不在代码里分支「陈露 / 俞凯」；所有代表作来自 `seed_works`（兼容 `works`）。
- `priority_citers` / `identity_overrides` 在 Phase 4 中不存在；出现也不读取。
- 相对路径一律相对仓库根目录解析，便于换机器复现。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent


class ConfigError(ValueError):
    """配置缺字段或预算不自洽。"""


def _require(mapping: Dict[str, Any], key: str, ctx: str) -> Any:
    if key not in mapping or mapping[key] in (None, "", []):
        raise ConfigError(f"{ctx}: 缺少必填字段 {key!r}")
    return mapping[key]


def _resolve(path_value: str, *, base: Path) -> Path:
    path = Path(path_value)
    return path if path.is_absolute() else (base / path)


def load_pipeline_config(path: Path | str) -> Dict[str, Any]:
    """加载并校验 Phase 4 config；返回带解析后路径的副本。"""
    config_path = Path(path)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    doc = json.loads(config_path.read_text(encoding="utf-8"))

    scholar = _require(doc, "scholar", "config")
    for key in ("name", "name_en", "institution"):
        _require(scholar, key, "config.scholar")

    works = doc.get("seed_works") or doc.get("works")
    if not isinstance(works, list) or not works:
        raise ConfigError("config: seed_works/works 必须是非空 list")
    normalized_works: List[Dict[str, Any]] = []
    seen = set()
    for index, work in enumerate(works):
        ctx = f"config.seed_works[{index}]"
        work_key = str(_require(work, "work_key", ctx))
        if work_key in seen:
            raise ConfigError(f"{ctx}: work_key 重复 {work_key!r}")
        seen.add(work_key)
        aliases = work.get("aliases") or []
        if not isinstance(aliases, list) or not aliases:
            raise ConfigError(f"{ctx}: aliases 必须是非空 list")
        normalized_works.append(
            {
                "work_key": work_key,
                "title": str(_require(work, "title", ctx)),
                "year": int(work.get("year") or 0),
                "doi": str(work.get("doi") or ""),
                "arxiv": str(work.get("arxiv") or ""),
                "aliases": [str(a) for a in aliases if str(a).strip()],
                "kind": str(work.get("kind") or "method"),
                "kind_zh": str(work.get("kind_zh") or work.get("kind") or ""),
                "type": str(work.get("type") or work.get("kind") or "method"),
                "contribution": str(work.get("contribution") or ""),
                "field_keywords": list(
                    work.get("field_keywords") or doc.get("field_keywords") or []
                ),
                # 供 Phase B 引用数据降级使用；旧 config 没有这些字段时为默认值。
                "openalex_id": str(work.get("openalex_id") or ""),
                "citation_count": work.get("citation_count"),
                "selection_rule": str(work.get("selection_rule") or ""),
                "selection_score": work.get("selection_score"),
                "selection_reason": str(work.get("selection_reason") or ""),
            }
        )

    budget_per_work = int(doc.get("budget_per_work") or 0)
    budget = dict(doc.get("budget") or {})
    quota_sum = sum(
        int(budget.get(key) or 0)
        for key in ("finding_cue_context", "estimation_coverage", "estimation_random")
    )
    if budget_per_work <= 0:
        raise ConfigError("config: budget_per_work 必须为正整数")
    if quota_sum != budget_per_work:
        raise ConfigError(
            f"config: 配额和 {quota_sum} 与 budget_per_work={budget_per_work} 不一致"
        )

    scope = dict(doc.get("scope") or {})
    cache = dict(doc.get("cache") or {})
    roster_path = str(doc.get("roster_path") or "")
    output_dir = str(doc.get("output_dir") or "out/phase4_kaiyu")
    normalized = {
        **doc,
        "config_path": str(config_path),
        "root": str(ROOT),
        "scholar": scholar,
        "seed_works": normalized_works,
        "works": normalized_works,
        "budget_per_work": budget_per_work,
        "budget": {
            "finding_cue_context": int(budget.get("finding_cue_context") or 0),
            "estimation_coverage": int(budget.get("estimation_coverage") or 0),
            "estimation_random": int(budget.get("estimation_random") or 0),
        },
        "field_keywords": list(doc.get("field_keywords") or []),
        "scope": scope,
        "cache": {
            "v3_dir": _resolve(str(cache.get("v3") or "cache"), base=ROOT),
            "demo_dir": (
                _resolve(str(cache["demo"]), base=ROOT) if cache.get("demo") else None
            ),
        },
        "roster_path": _resolve(roster_path, base=ROOT) if roster_path else None,
        "output_dir": _resolve(output_dir, base=ROOT),
        "llm": dict(doc.get("llm") or {}),
    }
    return normalized


def assert_prior_free(config: Dict[str, Any]) -> None:
    """Phase 4 的 prior-free 硬约束；只在显式测试/启动时调用。"""
    if config.get("priority_citers"):
        raise ConfigError("Phase 4 不允许 priority_citers")
    if config.get("identity_overrides"):
        raise ConfigError("Phase 4 不允许 identity_overrides")
    for work in config.get("seed_works") or []:
        if work.get("priority_citers"):
            raise ConfigError(f"work {work.get('work_key')}: 不允许 priority_citers")
