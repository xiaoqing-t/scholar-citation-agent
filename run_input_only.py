"""input-only 自动配置入口。

用户只提供「学者信息 + 调查范围」，系统自动生成：
- 作者消歧（author id 优先；姓名+机构多候选则停止，不静默选）
- author id 身份质量门（accepted / suspect / rejected；不静默丢弃脏 id）
- work-level gate（作品作者列表/机构署名/topic 与来源 id 可信度）
- 代表作（年份过滤 / 去重 / 排除非研究条目 / 被引 + 类型多样性）
- 别名（标题冒号前、首字母缩写、摘要 propose/introduce/present；通用词黑名单）
- field keywords（标题 + 摘要 + OpenAlex topics + venue，去停用词，最多 10 个）
- roster 可以不提供（roster_path 为空，报告写「本次未做 / 0 命中」）

然后调用 run_phase4 的 pipeline：每篇 7 条、marker-first、规则判定（--no-llm）。

用法：
    PYTHONUTF8=1 python run_input_only.py \
      --input configs/input_kaiyu.json --out-dir out/phaseA/kaiyu

只生成 config、不跑 pipeline：
    PYTHONUTF8=1 python run_input_only.py \
      --input configs/input_kaiyu.json --out-dir out/phaseA/kaiyu --config-only --offline
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import bootstrap_config as bc  # noqa: E402
from sources import openalex as oa_mod  # noqa: E402
from sources.cache import CacheStore, OfflineCacheMiss  # noqa: E402
from sources.s2 import normalize_doi  # noqa: E402
from report.render_standard import write_reports  # noqa: E402

SPEC_VERSION = "2.3"
IDENTITY_GATE_VERSION = "identity_gate_v1"
SELECTION_RULE = "auto_top_cited_soft_diverse"

# --- AUTHOR ID 身份质量门 -----------------------------------------------
# 输入机构名 -> OpenAlex 常见英文名。中文机构名经过 bc._norm 后 token 为空，
# 必须映射；未收录的机构名仍可用于英文原名匹配。
INSTITUTION_ALIASES = {
    "上海交通大学": [
        "Shanghai Jiao Tong University",
        "Shanghai Jiao Tong Univ",
        "SJTU",
    ],
}
# 多 id 学者：领域剖面取「跨 id 出现最多」的前 3 个 OpenAlex topics。
# 单 id 学者：没有跨 id 证据，退化为按作品数取前 5。
TOPIC_PROFILE_MULTI_ID_SIZE = 3
TOPIC_PROFILE_SINGLE_ID_SIZE = 5
# topic_outlier：top 10 作品中，主题与领域剖面有重合的作品占比低于 20%。
TOPIC_OUTLIER_TOP_WORKS = 10
TOPIC_OUTLIER_MIN_WORKS_WITH_TOPICS = 5
TOPIC_OUTLIER_OVERLAP_RATIO = 0.20
# work-level institution 证据：至少 3 篇且占比 >= 25%，或占比 >= 50%。
# 单纯「有 3 篇」不够——高产的同名他人 id 也会偶然带上 3 篇目标机构论文。
WORK_AFFILIATION_SUPPORT_MIN = 3
WORK_AFFILIATION_SUPPORT_RATIO = 0.25
WORK_AFFILIATION_SUPPORT_STRONG_RATIO = 0.50
# 身份门状态。
STATUS_ACCEPTED = "accepted"
STATUS_SUSPECT = "suspect"
STATUS_REJECTED = "rejected"
# 候选池 = 按被引降序的前 max_works * 3 篇。
SELECTION_POOL_FACTOR = 3
# 软替换阈值：替代论文的被引至少是被替换者的 0.75 倍。
SOFT_REPLACE_RATIO = 0.75
# 软多样性配额：dataset + benchmark 合计最多 1 篇；至少 1 篇 method/model。
DATASET_LIKE = {"dataset", "benchmark"}
METHOD_LIKE = {"method", "model"}
# selection_score = cited_by_count * (1 + type bonus)。
# bonus 只用于同被引附近的排序/替换候选比较，不改变「先按被引降序」的主顺序。
TYPE_BONUS_RATE = {
    "method": 0.05,
    "model": 0.05,
    "dataset": 0.02,
    "benchmark": 0.02,
    "survey": 0.0,
}
AUTO_ALIAS_SOURCES = {"auto:title_prefix", "auto:acronym", "auto:abstract"}
CATEGORY_ORDER = ("dataset", "benchmark", "method", "model", "survey")
CATEGORY_ZH = {
    "dataset": "数据集",
    "benchmark": "评测基准",
    "method": "方法",
    "model": "模型/系统",
    "survey": "综述",
}
# 摘要里 propose/introduce/present 后面常跟「a new task of ...」这类短语；
# 不是方法名，直接丢弃，避免把描述性短语当别名。
ALIAS_BAD_PREFIXES = {
    "task", "tasks", "problem", "problems", "challenge", "challenges",
    "study", "analysis", "paper", "work", "method", "methods", "approach",
    "approaches", "framework", "frameworks", "system", "systems", "model",
    "models", "dataset", "datasets", "benchmark", "benchmarks", "technique",
    "techniques", "strategy", "strategies", "new", "novel", "large", "small",
}
# 关键词层面额外过滤的通用词（bootstrap 的 GENERIC_KEYWORDS 之外）。
EXTRA_KEYWORD_BLOCK = {
    "each", "evaluate", "evaluates", "evaluated", "evaluating", "challenging",
    "various", "multiple", "including", "across", "within", "also", "used",
    "use", "using", "two", "three", "one", "first", "second", "novel", "new",
    "large", "small", "high", "low", "better", "best", "results", "result",
    "performance", "approach", "approaches", "method", "methods", "model",
    "models", "system", "systems", "framework", "frameworks", "dataset",
    "datasets", "benchmark", "benchmarks", "task", "tasks", "paper", "work",
    "study", "propose", "proposed", "introduce", "introduced", "present",
    "presented", "via", "towards", "toward", "based",
}
INPUT_SCHOLAR_FIELDS = {
    "name", "name_en", "institution", "homepage", "orcid", "author_ids",
    "s2_author_id", "rejected_author_ids",
}
INPUT_SCOPE_FIELDS = {
    "year_from", "year_to", "sources", "max_works", "max_citing_per_work",
    "budget", "focus",
}
# 这些字段允许作为 optional override 出现，但 input-only 不要求、也不主动读取。
OPTIONAL_OVERRIDE_KEYS = {
    "seed_works", "works", "aliases", "field_keywords", "roster",
    "roster_path", "priority_citers", "off_topic_keywords", "alias_overrides",
    "identity_overrides",
}
DEFAULT_BUDGET = {
    "max_requests_per_source": 40,
    "max_fulltext_downloads": 60,
    "max_minutes": 60,
}


class InputContractError(ValueError):
    """输入不符合 input-only 合同。"""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _json_read(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _json_write(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


# ---------------------------------------------------------------------------
# 输入合同
# ---------------------------------------------------------------------------
def load_input(path: Path | str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """加载 input-only 输入；返回 (normalized_input, meta)。

    只允许 scholar + scope 作为必需输入。可选 override 字段存在时计入
    `manual_config_items`，但不影响主流程。
    """
    doc = _json_read(Path(path))
    if not isinstance(doc, dict):
        raise InputContractError("input JSON 顶层必须是 object")

    allowed_top = {"scholar", "scope"} | OPTIONAL_OVERRIDE_KEYS
    unknown = set(doc) - allowed_top
    if unknown:
        raise InputContractError(
            f"input 只接受 scholar/scope（可选 override: {sorted(OPTIONAL_OVERRIDE_KEYS)}）；"
            f"未知字段 {sorted(unknown)}"
        )

    scholar = doc.get("scholar")
    if not isinstance(scholar, dict):
        raise InputContractError("缺少 scholar object")
    unknown_scholar = set(scholar) - INPUT_SCHOLAR_FIELDS - {"note"}
    if unknown_scholar:
        raise InputContractError(f"scholar 含未知字段 {sorted(unknown_scholar)}")
    name = str(scholar.get("name") or "").strip()
    name_en = str(scholar.get("name_en") or "").strip()
    if not (name or name_en):
        raise InputContractError("scholar 至少需要 name 或 name_en")
    institution = str(scholar.get("institution") or "").strip()
    if not institution:
        raise InputContractError("scholar.institution 必填（用于消歧）")
    author_ids = scholar.get("author_ids") or []
    if isinstance(author_ids, str):
        author_ids = [author_ids]
    author_ids = [str(item).strip() for item in author_ids if str(item).strip()]

    scope = doc.get("scope")
    if not isinstance(scope, dict):
        raise InputContractError("缺少 scope object")
    unknown_scope = set(scope) - INPUT_SCOPE_FIELDS
    if unknown_scope:
        raise InputContractError(f"scope 含未知字段 {sorted(unknown_scope)}")
    budget = dict(DEFAULT_BUDGET)
    budget.update(scope.get("budget") or {})

    normalized = {
        "scholar": {
            "name": name or name_en,
            "name_en": name_en or name,
            "institution": institution,
            "homepage": str(scholar.get("homepage") or ""),
            "orcid": str(scholar.get("orcid") or ""),
            "author_ids": author_ids,
            "s2_author_id": str(scholar.get("s2_author_id") or "").strip(),
            "rejected_author_ids": [
                str(item).strip()
                for item in (scholar.get("rejected_author_ids") or [])
                if str(item).strip()
            ],
        },
        "scope": {
            "year_from": int(scope.get("year_from") or 2015),
            "year_to": int(scope.get("year_to") or 2026),
            "sources": list(scope.get("sources") or ["openalex", "semantic_scholar"]),
            "max_works": max(1, int(scope.get("max_works") or 3)),
            "max_citing_per_work": max(1, int(scope.get("max_citing_per_work") or 7)),
            "budget": {
                "max_requests_per_source": int(
                    budget.get("max_requests_per_source") or 40
                ),
                "max_fulltext_downloads": int(
                    budget.get("max_fulltext_downloads") or 60
                ),
                "max_minutes": int(budget.get("max_minutes") or 60),
            },
            "focus": [str(item).strip() for item in (scope.get("focus") or []) if str(item).strip()],
        },
    }
    override_keys = sorted(set(doc) & OPTIONAL_OVERRIDE_KEYS)
    meta = {
        "input_path": str(path),
        "override_keys": override_keys,
        "manual_config_items": len(override_keys),
        "used_seed_works": False,
        "used_aliases": False,
        "used_field_keywords": False,
        "used_roster": False,
    }
    return normalized, meta


# ---------------------------------------------------------------------------
# 作者消歧
# ---------------------------------------------------------------------------
def _author_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    return {
        key: value
        for key, value in bc._author_candidate(record).items()
        if key != "record"
    }


def decide_identity(
    candidates: Sequence[Dict[str, Any]], scholar: str, institution: str
) -> Tuple[str, List[Dict[str, Any]]]:
    """纯规则：返回 ("selected"|"ambiguous"|"unresolved", 可信候选列表)。

    机构匹配走 `_institution_matches`，因此中文机构名（上海交通大学）
    也能命中 OpenAlex 的英文机构名。
    """
    credible: List[Dict[str, Any]] = []
    for candidate in candidates:
        if not bc._name_matches(scholar, str(candidate.get("name") or "")):
            continue
        if institution and not any(
            _institution_matches(institution, str(inst or ""))
            for inst in (candidate.get("institutions") or [])
        ):
            continue
        credible.append(candidate)
    credible.sort(key=lambda item: (item.get("works_count") or 0), reverse=True)
    if len(credible) == 1:
        return "selected", credible
    if len(credible) > 1:
        return "ambiguous", credible
    return "unresolved", []


def resolve_identity(
    store: CacheStore,
    scholar: Dict[str, Any],
    *,
    offline: bool,
) -> Dict[str, Any]:
    """author id 优先；无 id 时姓名+机构搜索，多个可信候选直接停止。"""
    identity: Dict[str, Any] = {
        "input": dict(scholar),
        "route": "",
        "status": "unresolved",
        "selected": None,
        "candidates": [],
        "notes": [],
        "needs_manual_choice": False,
    }

    author_ids = list(scholar.get("author_ids") or [])
    if author_ids:
        records: List[Dict[str, Any]] = []
        for author_id in author_ids:
            try:
                record, ref = oa_mod.author_record(store, author_id)
            except OfflineCacheMiss:
                record, ref = None, ""
                identity["notes"].append(f"offline：author {author_id} 记录未缓存")
            except Exception as exc:  # noqa: BLE001
                record, ref = None, ""
                identity["notes"].append(
                    f"author {author_id} 记录读取失败：{type(exc).__name__}: {exc}"
                )
            if record:
                candidate = _author_candidate(record)
                candidate["cache_ref"] = ref
                records.append(candidate)
            else:
                records.append(
                    {
                        "id": author_id,
                        "name": scholar.get("name_en") or scholar.get("name"),
                        "orcid": scholar.get("orcid") or "",
                        "works_count": None,
                        "cited_by_count": None,
                        "institutions": [scholar.get("institution") or ""],
                        "unverified": True,
                    }
                )
        identity["route"] = (
            "author_id" if any(not r.get("unverified") for r in records)
            else "author_id_unverified"
        )
        identity["status"] = "resolved"
        identity["candidates"] = records
        identity["selected"] = {
            "ids": [r["id"] for r in records],
            "names": sorted({r.get("name") or "" for r in records} - {""}),
            "orcid": next(
                (r.get("orcid") for r in records if r.get("orcid")),
                scholar.get("orcid") or "",
            ),
            "institutions": sorted(
                {
                    inst
                    for r in records
                    for inst in (r.get("institutions") or [])
                    if inst
                }
            ),
            "works_count": sum(int(r.get("works_count") or 0) for r in records),
            "cited_by_count": sum(int(r.get("cited_by_count") or 0) for r in records),
        }
        identity["notes"].append(
            f"已用输入 author id 消歧（{len(records)} 个 id，合并作者作品）"
        )
        return identity

    query = scholar.get("name_en") or scholar.get("name") or ""
    candidates_raw, info = bc._search_author_candidates(
        store, query, scholar.get("institution") or ""
    )
    identity["search"] = info
    identity["candidates"] = [_author_candidate(item) for item in candidates_raw]
    status, credible = decide_identity(
        identity["candidates"],
        query,
        scholar.get("institution") or "",
    )
    identity["credible_count"] = len(credible)
    if status == "ambiguous":
        identity["status"] = "ambiguous"
        identity["needs_manual_choice"] = True
        identity["candidates"] = credible
        identity["notes"].append("姓名+机构命中多个可信候选；按规则停止，不静默选择。")
        return identity
    if status == "unresolved":
        identity["status"] = "unresolved"
        identity["notes"].append("未找到唯一可信作者；请补充 author id/ORCID/主页。")
        return identity

    candidate = credible[0]
    identity["status"] = "resolved"
    identity["route"] = "name+institution_search"
    identity["selected"] = {
        "ids": [candidate["id"]],
        "names": [candidate.get("name") or ""],
        "orcid": candidate.get("orcid") or scholar.get("orcid") or "",
        "institutions": list(candidate.get("institutions") or []),
        "works_count": candidate.get("works_count"),
        "cited_by_count": candidate.get("cited_by_count"),
    }
    identity["notes"].append("姓名+机构唯一可信候选；自动选择。")
    return identity


def fallback_identity_search(
    store: CacheStore, scholar: Dict[str, Any], *, offline: bool
) -> Dict[str, Any]:
    """所有输入 author id 都被 rejected 时的兜底：name + institution 搜索。

    多个可信候选 -> ambiguous_identity，停止，不静默选择；
    0 候选 -> author_not_found。
    """
    query = scholar.get("name_en") or scholar.get("name") or ""
    institution = scholar.get("institution") or ""
    candidates_raw, info = bc._search_author_candidates(store, query, institution)
    candidates = [_author_candidate(item) for item in candidates_raw]
    status, credible = decide_identity(candidates, query, institution)
    result: Dict[str, Any] = {
        "route": "name+institution_search_fallback",
        "status": "",
        "search": info,
        "candidates": [dict(item) for item in credible],
        "all_candidates_count": len(candidates),
        "needs_manual_choice": False,
        "selected": None,
        "notes": [],
    }
    if status == "selected":
        candidate = credible[0]
        result["status"] = "resolved"
        result["selected"] = {
            "ids": [candidate["id"]],
            "names": [candidate.get("name") or ""],
            "orcid": candidate.get("orcid") or scholar.get("orcid") or "",
            "institutions": list(candidate.get("institutions") or []),
            "works_count": candidate.get("works_count"),
            "cited_by_count": candidate.get("cited_by_count"),
        }
        result["notes"].append("所有输入 author id 均被拒绝；name+institution 唯一候选")
    elif status == "ambiguous":
        result["status"] = "ambiguous_identity"
        result["needs_manual_choice"] = True
        result["notes"].append(
            "所有输入 author id 均被拒绝；name+institution 命中多个可信候选，停止，不静默选择。"
        )
    else:
        result["status"] = "author_not_found"
        result["notes"].append(
            "所有输入 author id 均被拒绝；name+institution 未找到可信候选。"
        )
    return result


# ---------------------------------------------------------------------------
# 身份质量门：author id 校验 + topic 剖面
# ---------------------------------------------------------------------------
def _norm_orcid(value: str) -> str:
    text = str(value or "").strip()
    text = re.sub(r"^https?://orcid\.org/", "", text, flags=re.I)
    return text.strip()


def _input_orcid(scholar: Dict[str, Any]) -> str:
    return _norm_orcid(scholar.get("orcid") or "")


def _institution_names(institution: str) -> List[str]:
    names: List[str] = []
    if institution:
        names.append(institution)
    for alias in INSTITUTION_ALIASES.get(institution or "", []):
        if alias not in names:
            names.append(alias)
    return names


def _institution_matches(institution: str, candidate_name: str) -> bool:
    """目标机构与 OpenAlex 机构/署名串是否匹配。

    不能只共用一个城市 token：``Shanghai Artificial Intelligence Laboratory``
    与 ``Shanghai Jiao Tong University`` 只共有 ``shanghai``，不是同一机构。
    因此多 token 机构名要求至少 2 个 token 重合；单 token 机构名（如
    Tsinghua / Peking）才允许 1 个。
    """
    if not institution or not candidate_name:
        return False
    for name in _institution_names(institution):
        name_tokens = bc._institution_tokens(name)
        candidate_tokens = bc._institution_tokens(candidate_name)
        if not name_tokens:
            if bc._institution_overlap(name, candidate_name):
                return True
            continue
        needed = 2 if len(name_tokens) >= 2 else 1
        if len(name_tokens & candidate_tokens) >= needed:
            return True
    return False


def _scholar_name_matches(scholar: Dict[str, Any], candidate_name: str) -> bool:
    for name in (scholar.get("name"), scholar.get("name_en")):
        if name and bc._name_matches(str(name), str(candidate_name or "")):
            return True
    return False


def _target_authorships(
    work: Dict[str, Any], scholar: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """作品作者列表里与目标姓名匹配的 authorship。"""
    entries: List[Dict[str, Any]] = []
    for authorship in work.get("authorships") or []:
        author = (authorship or {}).get("author") or {}
        display = str(author.get("display_name") or "").strip()
        if not display or not _scholar_name_matches(scholar, display):
            continue
        institutions = [
            str((item or {}).get("display_name") or "")
            for item in ((authorship or {}).get("institutions") or [])
            if (item or {}).get("display_name")
        ]
        raw_affiliations = [
            str(item)
            for item in ((authorship or {}).get("raw_affiliation_strings") or [])
            if str(item).strip()
        ]
        entries.append(
            {
                "author_id": bc._openalex_id(author),
                "display_name": display,
                "institutions": institutions,
                "raw_affiliations": raw_affiliations,
            }
        )
    return entries


def _entry_affiliations(entry: Dict[str, Any]) -> List[str]:
    out: List[str] = []
    for item in (entry.get("institutions") or []) + (entry.get("raw_affiliations") or []):
        text = str(item or "").strip()
        if text and text not in out:
            out.append(text)
    return out


def _entry_matches_institution(entry: Dict[str, Any], institution: str) -> bool:
    return any(
        _institution_matches(institution, affiliation)
        for affiliation in _entry_affiliations(entry)
    )


def _work_topics(
    work: Dict[str, Any], enrich: Dict[str, Dict[str, Any]]
) -> List[str]:
    extra = enrich.get(bc._openalex_id(work)) or {}
    raw_topics = extra.get("topics") or work.get("topics") or []
    out: List[str] = []
    for topic in raw_topics:
        name = str((topic or {}).get("display_name") or "").strip()
        if name and name not in out:
            out.append(name)
    return out


def _source_ids(work: Dict[str, Any]) -> List[str]:
    ids = [str(item) for item in (work.get("_source_author_ids") or []) if item]
    single = str(work.get("_source_author_id") or "")
    if single and single not in ids:
        ids.append(single)
    return sorted(set(ids))


def _identity_strong_works(
    works_by_author: Dict[str, List[Dict[str, Any]]], scholar: Dict[str, Any]
) -> List[Tuple[str, Dict[str, Any]]]:
    """目标姓名在作品作者列表中且署名目标机构的作品。"""
    out: List[Tuple[str, Dict[str, Any]]] = []
    institution = scholar.get("institution") or ""
    for author_id, works in works_by_author.items():
        for work in works:
            entries = _target_authorships(work, scholar)
            if any(_entry_matches_institution(entry, institution) for entry in entries):
                out.append((author_id, work))
    return out


def build_topic_profile(
    works_by_author: Dict[str, List[Dict[str, Any]]],
    enrich: Dict[str, Dict[str, Any]],
    scholar: Dict[str, Any],
) -> Dict[str, Any]:
    """从「目标姓名 + 目标机构」作品归纳领域 topics。

    多 id：取跨 id 出现最多的前 3 个 topic（跨 id 一致性优先）。
    单 id：取作品数最多的前 5 个 topic。
    """
    strong = _identity_strong_works(works_by_author, scholar)
    work_counts: Counter = Counter()
    id_sets: Dict[str, set] = {}
    topic_works = 0
    for author_id, work in strong:
        topics = _work_topics(work, enrich)
        if topics:
            topic_works += 1
        for topic in topics:
            work_counts[topic] += 1
            id_sets.setdefault(topic, set()).add(author_id)
    distinct_ids = {author_id for author_id, _ in strong}
    if len(distinct_ids) >= 2:
        method = "cross_id"
        ranked = sorted(
            work_counts, key=lambda item: (-len(id_sets[item]), -work_counts[item], item)
        )
        selected = ranked[:TOPIC_PROFILE_MULTI_ID_SIZE]
    else:
        method = "single_id"
        ranked = sorted(work_counts, key=lambda item: (-work_counts[item], item))
        selected = ranked[:TOPIC_PROFILE_SINGLE_ID_SIZE]
    return {
        "version": IDENTITY_GATE_VERSION,
        "method": method,
        "topics": selected,
        "topic_id_counts": {topic: len(id_sets[topic]) for topic in ranked},
        "topic_work_counts": {topic: work_counts[topic] for topic in ranked},
        "identity_strong_works": len(strong),
        "topic_works": topic_works,
        "source_ids": sorted(distinct_ids),
    }


def _top_works(works: Sequence[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
    return sorted(
        works,
        key=lambda work: (
            bc._citations(work),
            bc._year(work),
            bc._openalex_id(work),
        ),
        reverse=True,
    )[:limit]


def _work_audit_item(
    work: Dict[str, Any], *, status: str, reasons: Sequence[str], code: str,
    entries: Sequence[Dict[str, Any]], topics: Sequence[str],
    source_ids: Sequence[str],
) -> Dict[str, Any]:
    title = str(work.get("display_name") or work.get("title") or "").strip()
    return {
        "title": title,
        "year": bc._year(work),
        "cited_by_count": bc._citations(work),
        "openalex_id": bc._openalex_id(work),
        "doi": bc._doi(work),
        "source_author_ids": list(source_ids),
        "status": status,
        "code": code,
        "work_rejected_reason": "; ".join(reasons) if status != STATUS_ACCEPTED else "",
        "reasons": list(reasons),
        "topics": list(topics),
        "authorships": [
            {
                "author_id": entry.get("author_id") or "",
                "display_name": entry.get("display_name") or "",
                "institutions": _entry_affiliations(entry),
            }
            for entry in entries
        ],
    }


def audit_author_ids(
    *,
    scholar: Dict[str, Any],
    records: Sequence[Dict[str, Any]],
    works_by_author: Dict[str, List[Dict[str, Any]]],
    enrich: Dict[str, Dict[str, Any]],
    topic_profile: Dict[str, Any],
    forced_accepted_ids: Sequence[str] = (),
) -> List[Dict[str, Any]]:
    """逐 author id 输出 accepted / suspect / rejected 与证据。"""
    institution = scholar.get("institution") or ""
    input_orcid = _input_orcid(scholar)
    profile_topics = list(topic_profile.get("topics") or [])
    forced = set(forced_accepted_ids)
    audit: List[Dict[str, Any]] = []
    for record in records:
        author_id = str(record.get("id") or "")
        display_name = str(record.get("name") or "")
        record_orcid = _norm_orcid(record.get("orcid") or "")
        institutions = [str(item) for item in (record.get("institutions") or []) if item]
        works = list(works_by_author.get(author_id) or [])
        name_match = _scholar_name_matches(scholar, display_name)
        orcid_match: Optional[bool]
        if input_orcid:
            orcid_match = bool(record_orcid) and record_orcid == input_orcid
        else:
            orcid_match = None
        last_known_match = any(
            _institution_matches(institution, item) for item in institutions
        )

        accepted_works: List[Dict[str, Any]] = []
        for work in works:
            entries = _target_authorships(work, scholar)
            if any(
                _entry_matches_institution(entry, institution) for entry in entries
            ):
                accepted_works.append(
                    {
                        "title": str(
                            work.get("display_name") or work.get("title") or ""
                        ).strip(),
                        "year": bc._year(work),
                        "cited_by_count": bc._citations(work),
                        "openalex_id": bc._openalex_id(work),
                    }
                )
        support_count = len(accepted_works)
        support_ratio = (support_count / len(works)) if works else 0.0
        work_affiliation_support = (
            support_count >= WORK_AFFILIATION_SUPPORT_MIN
            and support_ratio >= WORK_AFFILIATION_SUPPORT_RATIO
        ) or support_ratio >= WORK_AFFILIATION_SUPPORT_STRONG_RATIO
        institution_match = last_known_match or work_affiliation_support

        top = _top_works(works, TOPIC_OUTLIER_TOP_WORKS)
        topic_counts: Counter = Counter()
        works_with_topics = 0
        overlap_works = 0
        for work in top:
            topics = _work_topics(work, enrich)
            if not topics:
                continue
            works_with_topics += 1
            topic_counts.update(topics)
            if profile_topics and set(topics) & set(profile_topics):
                overlap_works += 1
        overlap_ratio = (
            overlap_works / works_with_topics if works_with_topics else 0.0
        )
        topic_outlier = bool(
            profile_topics
            and works_with_topics >= TOPIC_OUTLIER_MIN_WORKS_WITH_TOPICS
            and overlap_ratio < TOPIC_OUTLIER_OVERLAP_RATIO
        )

        reasons: List[str] = []
        if name_match:
            reasons.append(f"display_name={display_name!r} 与输入姓名匹配")
        else:
            reasons.append(f"display_name={display_name!r} 与输入姓名不匹配")
        if input_orcid:
            reasons.append(
                f"ORCID 输入 {input_orcid}，record {record_orcid or '—'}："
                f"{'一致' if orcid_match else '不一致'}"
            )
        else:
            reasons.append("输入无 ORCID，跳过 ORCID 校验")
        if last_known_match:
            reasons.append(
                f"last_known_institutions 含目标机构：{'; '.join(institutions)}"
            )
        else:
            reasons.append(
                f"last_known_institutions 不含目标机构："
                f"{'; '.join(institutions) or '—'}"
            )
        reasons.append(
            f"作品级机构证据：{support_count}/{len(works)} 篇的目标姓名署名目标机构"
            f"（{support_ratio:.0%}；阈值：至少 {WORK_AFFILIATION_SUPPORT_MIN} 篇且 "
            f"≥{WORK_AFFILIATION_SUPPORT_RATIO:.0%}，或 ≥"
            f"{WORK_AFFILIATION_SUPPORT_STRONG_RATIO:.0%}）"
        )
        if profile_topics:
            reasons.append(
                f"top {len(top)} 作品中 {works_with_topics} 篇有 topics，"
                f"与领域剖面 {profile_topics} 有重合的 {overlap_works} 篇"
                f"（{overlap_ratio:.0%}；outlier 阈值 < "
                f"{TOPIC_OUTLIER_OVERLAP_RATIO:.0%}）"
            )

        if not name_match:
            status = STATUS_REJECTED
            reasons.append("判定 rejected：姓名不匹配")
        elif author_id in forced:
            status = STATUS_ACCEPTED
            reasons.append("判定 accepted：name+institution 兜底搜索唯一候选")
        elif orcid_match:
            status = STATUS_ACCEPTED
            reasons.append("判定 accepted：ORCID 与输入一致")
        elif input_orcid and record_orcid and not orcid_match:
            if topic_outlier and not last_known_match and not institution_match:
                status = STATUS_REJECTED
                reasons.append(
                    "判定 rejected：ORCID 不一致、机构不符且 top 作品主题属于另一领域"
                )
            else:
                status = STATUS_SUSPECT
                reasons.append(
                    "判定 suspect：ORCID 与输入不一致；作品保留给 work-level 复核"
                )
        elif input_orcid and not record_orcid:
            status = STATUS_SUSPECT
            reasons.append("判定 suspect：输入有 ORCID，但 record 无 ORCID；作品保留给 work-level 复核")
        elif last_known_match:
            status = STATUS_ACCEPTED
            reasons.append("判定 accepted：last_known_institutions 与输入机构一致")
        elif institution_match:
            status = STATUS_ACCEPTED
            reasons.append("判定 accepted：作品级机构证据达到阈值")
        elif topic_outlier:
            status = STATUS_REJECTED
            reasons.append(
                "判定 rejected：机构不符且 top 作品主题明显属于另一领域"
            )
        else:
            status = STATUS_SUSPECT
            reasons.append(
                "判定 suspect：姓名匹配，但机构/ORCID 均不匹配，主题不足以判为另一领域"
            )

        top_topics = [
            {"topic": topic, "count": count}
            for topic, count in topic_counts.most_common(8)
        ]
        audit.append(
            {
                "id": author_id,
                "status": status,
                "reasons": reasons,
                "display_name": display_name,
                "orcid": record_orcid,
                "orcid_match": orcid_match,
                "institutions": institutions,
                "works_count": record.get("works_count"),
                "cited_by_count": record.get("cited_by_count"),
                "name_match": name_match,
                "institution_match": institution_match,
                "last_known_institution_match": last_known_match,
                "work_affiliation_support": work_affiliation_support,
                "work_affiliation_count": support_count,
                "work_affiliation_ratio": round(support_ratio, 4),
                "topic_outlier": topic_outlier,
                "topic_overlap_ratio": round(overlap_ratio, 4),
                "top_topics": top_topics,
                "accepted_works": accepted_works[:20],
                "accepted_works_total": len(accepted_works),
                "accepted_works_truncated": len(accepted_works) > 20,
            }
        )
    return audit


def selected_from_audit(
    audit: Sequence[Dict[str, Any]],
    accepted_ids: Sequence[str],
    scholar: Dict[str, Any],
) -> Dict[str, Any]:
    accepted = [
        item for item in audit if item.get("id") in set(accepted_ids)
    ]
    return {
        "ids": [item["id"] for item in accepted],
        "names": sorted(
            {str(item.get("display_name") or "") for item in accepted} - {""}
        ),
        "orcid": next(
            (str(item.get("orcid") or "") for item in accepted if item.get("orcid")),
            scholar.get("orcid") or "",
        ),
        "institutions": sorted(
            {
                institution
                for item in accepted
                for institution in (item.get("institutions") or [])
                if institution
            }
        ),
        "works_count": sum(int(item.get("works_count") or 0) for item in accepted),
        "cited_by_count": sum(
            int(item.get("cited_by_count") or 0) for item in accepted
        ),
    }


def build_identity_gate(
    *,
    scholar: Dict[str, Any],
    identity: Dict[str, Any],
    works_by_author: Dict[str, List[Dict[str, Any]]],
    enrich: Dict[str, Dict[str, Any]],
    forced_accepted_ids: Sequence[str] = (),
) -> Dict[str, Any]:
    topic_profile = build_topic_profile(works_by_author, enrich, scholar)
    records = list(identity.get("candidates") or [])
    audit = audit_author_ids(
        scholar=scholar,
        records=records,
        works_by_author=works_by_author,
        enrich=enrich,
        topic_profile=topic_profile,
        forced_accepted_ids=forced_accepted_ids,
    )
    status_by_id = {item["id"]: item["status"] for item in audit}
    accepted_ids = [
        item["id"] for item in audit if item["status"] == STATUS_ACCEPTED
    ]
    return {
        "version": IDENTITY_GATE_VERSION,
        "topic_profile": topic_profile,
        "author_id_audit": audit,
        "status_by_id": status_by_id,
        "accepted_ids": accepted_ids,
        "suspect_ids": [
            item["id"] for item in audit if item["status"] == STATUS_SUSPECT
        ],
        "rejected_ids": [
            item["id"] for item in audit if item["status"] == STATUS_REJECTED
        ],
    }


def gate_works(
    *,
    works: Sequence[Dict[str, Any]],
    scholar: Dict[str, Any],
    enrich: Dict[str, Dict[str, Any]],
    gate: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """work-level 身份门：姓名 + 作品机构署名 + 主题一致性 + 来源 id 可信度。"""
    institution = scholar.get("institution") or ""
    profile_topics = list((gate.get("topic_profile") or {}).get("topics") or [])
    status_by_id = gate.get("status_by_id") or {}
    accepted_works: List[Dict[str, Any]] = []
    audit: List[Dict[str, Any]] = []
    counts = {
        "works_total": len(works),
        "accepted": 0,
        "rejected": 0,
        "rejected_author_missing": 0,
        "rejected_affiliation_mismatch": 0,
        "rejected_topic_outlier": 0,
        "rejected_untrusted_source": 0,
        "accepted_work_affiliation": 0,
        "accepted_source_topic": 0,
        "accepted_no_affiliation_field": 0,
    }
    for work in works:
        source_ids = _source_ids(work)
        entries = _target_authorships(work, scholar)
        topics = _work_topics(work, enrich)
        topic_overlap = sorted(set(topics) & set(profile_topics))
        source_statuses = [
            status_by_id[author_id]
            for author_id in source_ids
            if author_id in status_by_id
        ]
        source_untrusted = bool(source_statuses) and all(
            status in (STATUS_SUSPECT, STATUS_REJECTED)
            for status in source_statuses
        )
        matched_entries = [
            entry
            for entry in entries
            if _entry_matches_institution(entry, institution)
        ]
        known_entries = [
            entry for entry in entries if _entry_affiliations(entry)
        ]
        known_affiliations = sorted(
            {
                affiliation
                for entry in known_entries
                for affiliation in _entry_affiliations(entry)
            }
        )

        if not entries:
            status, code = STATUS_REJECTED, "author_missing"
            reasons = ["作者列表不含目标 name/name_en"]
        elif matched_entries:
            if topics and profile_topics and not topic_overlap:
                status, code = STATUS_REJECTED, "topic_outlier"
                reasons = [
                    "目标姓名署名目标机构，但作品 topics 与学者领域剖面不重合",
                    f"topics={topics}",
                    f"profile={profile_topics}",
                ]
            else:
                status, code = STATUS_ACCEPTED, "ok_work_affiliation"
                reasons = [
                    "目标姓名在作品中署名目标机构",
                    f"affiliations={_entry_affiliations(matched_entries[0])}",
                ]
        elif known_entries:
            status, code = STATUS_REJECTED, "affiliation_mismatch"
            reasons = [
                "目标姓名在作品中的机构不是目标机构",
                f"affiliations={known_affiliations}",
            ]
        elif source_untrusted:
            status, code = STATUS_REJECTED, "untrusted_source_no_affiliation"
            reasons = [
                "作品无机构字段，来源 author id 全部为 suspect/rejected",
                f"source_ids={source_ids}",
            ]
        elif topics and profile_topics and not topic_overlap:
            status, code = STATUS_REJECTED, "topic_outlier"
            reasons = [
                "作品无机构字段，且 topics 与学者领域剖面不重合",
                f"topics={topics}",
                f"profile={profile_topics}",
            ]
        elif topics and topic_overlap:
            status, code = STATUS_ACCEPTED, "ok_source_topic"
            reasons = [
                "作品无机构字段；来源 id 可信，topics 与领域剖面重合",
                f"topics={topic_overlap}",
            ]
        else:
            status, code = STATUS_ACCEPTED, "ok_no_affiliation_field"
            reasons = [
                "作品无机构字段，也没有 topics 可判定；来源 id 可信，保留",
            ]

        item = _work_audit_item(
            work,
            status=status,
            reasons=reasons,
            code=code,
            entries=entries,
            topics=topics,
            source_ids=source_ids,
        )
        item["topic_overlap"] = topic_overlap
        item["known_affiliations"] = known_affiliations
        item["source_statuses"] = source_statuses
        audit.append(item)
        counts["accepted" if status == STATUS_ACCEPTED else "rejected"] += 1
        if status == STATUS_REJECTED:
            key = {
                "author_missing": "rejected_author_missing",
                "affiliation_mismatch": "rejected_affiliation_mismatch",
                "topic_outlier": "rejected_topic_outlier",
                "untrusted_source_no_affiliation": "rejected_untrusted_source",
            }.get(code, "rejected_topic_outlier")
            counts[key] += 1
        else:
            counts[
                {
                    "ok_work_affiliation": "accepted_work_affiliation",
                    "ok_source_topic": "accepted_source_topic",
                    "ok_no_affiliation_field": "accepted_no_affiliation_field",
                }.get(code, "accepted_work_affiliation")
            ] += 1
        if status == STATUS_ACCEPTED:
            accepted_works.append(work)

    counts["gate_version"] = IDENTITY_GATE_VERSION
    return accepted_works, audit, counts


# ---------------------------------------------------------------------------
# 作品收集
# ---------------------------------------------------------------------------
def _openalex_works_for_author(
    store: CacheStore, author_id: str
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    params = {
        "filter": f"author.id:{author_id}",
        "per-page": 200,
        "sort": "cited_by_count:desc",
        "select": oa_mod.WORK_SELECT,
    }
    try:
        data, meta, ref, hit = store.get_json(
            "openalex", "/works", params, allow_404=True
        )
    except OfflineCacheMiss as exc:
        return [], {"author_id": author_id, "error": str(exc), "route": "offline_miss"}
    except Exception as exc:  # noqa: BLE001
        return [], {
            "author_id": author_id,
            "error": f"{type(exc).__name__}: {exc}",
            "route": "error",
        }
    works = list((data or {}).get("results") or [])
    for work in works:
        work["_source_author_id"] = author_id
    return works, {
        "author_id": author_id,
        "count": len(works),
        "cache_hit": hit,
        "cache_ref": ref,
        "route": "cache" if hit else "network",
        "url": (meta or {}).get("url", ""),
    }


def _s2_external_id(paper: Dict[str, Any], key: str) -> str:
    return str((paper.get("externalIds") or {}).get(key) or "")


def _s2_author_fallback(
    store: CacheStore, scholar: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """OpenAlex author works 全失败时的降级：S2 author search + papers。"""
    info: Dict[str, Any] = {"route": "s2_fallback", "errors": []}
    query = scholar.get("name_en") or scholar.get("name") or ""
    try:
        data, _meta, _ref, _hit = store.get_json(
            "s2",
            "/author/search",
            {
                "query": query,
                "fields": "name,affiliations,paperCount,citationCount,externalIds",
                "limit": 10,
            },
            allow_404=True,
        )
    except Exception as exc:  # noqa: BLE001
        info["errors"].append(f"author_search: {type(exc).__name__}: {exc}")
        return [], info
    candidates = list((data or {}).get("data") or [])
    institution = scholar.get("institution") or ""
    credible = [
        item
        for item in candidates
        if bc._name_matches(query, str(item.get("name") or ""))
        and (
            not institution
            or any(
                bc._institution_overlap(institution, str(aff or ""))
                for aff in (item.get("affiliations") or [])
            )
        )
    ]
    info["candidates"] = [
        {
            "authorId": item.get("authorId"),
            "name": item.get("name"),
            "affiliations": item.get("affiliations"),
            "paperCount": item.get("paperCount"),
            "citationCount": item.get("citationCount"),
        }
        for item in candidates
    ]
    if len(credible) != 1:
        info["error"] = (
            "s2_author_ambiguous" if len(credible) > 1 else "s2_author_not_found"
        )
        return [], info

    s2_author_id = str(credible[0].get("authorId") or "")
    info["selected_author_id"] = s2_author_id
    try:
        data, _meta, _ref, _hit = store.get_json(
            "s2",
            f"/author/{s2_author_id}/papers",
            {
                "fields": "title,year,citationCount,externalIds,venue,authors",
                "limit": 200,
            },
            allow_404=True,
        )
    except Exception as exc:  # noqa: BLE001
        info["errors"].append(f"author_papers: {type(exc).__name__}: {exc}")
        return [], info
    papers = list((data or {}).get("data") or [])
    works: List[Dict[str, Any]] = []
    for paper in papers:
        works.append(
            {
                "id": "",
                "display_name": paper.get("title") or "",
                "publication_year": paper.get("year"),
                "cited_by_count": paper.get("citationCount") or 0,
                "doi": f"https://doi.org/{_s2_external_id(paper, 'DOI')}"
                if _s2_external_id(paper, "DOI")
                else "",
                "ids": {
                    "arxiv": _s2_external_id(paper, "ArXiv"),
                },
                "type": "article",
                "_s2_paper_id": paper.get("paperId") or "",
                "_source_author_id": s2_author_id,
                "_source": "s2",
            }
        )
    info["count"] = len(works)
    return works, info


def collect_works(
    store: CacheStore,
    identity: Dict[str, Any],
    scholar: Dict[str, Any],
    *,
    offline: bool,
    author_ids: Optional[Sequence[str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any], Dict[str, List[Dict[str, Any]]]]:
    selected = identity.get("selected") or {}
    ids = list(author_ids or selected.get("ids") or scholar.get("author_ids") or [])
    all_works: List[Dict[str, Any]] = []
    per_author: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    works_by_author: Dict[str, List[Dict[str, Any]]] = {}
    for author_id in ids:
        works, info = _openalex_works_for_author(store, author_id)
        per_author.append(info)
        if info.get("error"):
            failures.append(info)
        works_by_author[author_id] = list(works)
        all_works.extend(works)

    route = "openalex_author_works"
    s2_info: Dict[str, Any] = {}
    if not all_works:
        route = "s2_fallback"
        fallback_works, s2_info = _s2_author_fallback(store, scholar)
        all_works.extend(fallback_works)
        s2_author_id = str(s2_info.get("selected_author_id") or "s2_unknown")
        works_by_author[s2_author_id] = list(fallback_works)

    # 多个 author id 的作品先按 openalex id / 标题去重，再全局按被引排序。
    # 否则 enrich 只覆盖「第一个 author id 的前 30 篇」，会漏掉其他 id 的代表作。
    # 去重时合并 source ids：同一篇作品可能被多个（含错误）author id 关联。
    deduped: Dict[str, Dict[str, Any]] = {}
    for work in all_works:
        key = bc._openalex_id(work) or _norm_title(
            str(work.get("display_name") or work.get("title") or "")
        )
        if not key:
            continue
        source_id = str(work.get("_source_author_id") or "")
        existing = deduped.get(key)
        if existing is None:
            work["_source_author_ids"] = [source_id] if source_id else []
            deduped[key] = work
            continue
        merged_ids = set(existing.get("_source_author_ids") or [])
        if source_id:
            merged_ids.add(source_id)
        if bc._citations(work) > bc._citations(existing):
            work["_source_author_ids"] = sorted(merged_ids)
            deduped[key] = work
        else:
            existing["_source_author_ids"] = sorted(merged_ids)
    unique_works = sorted(
        deduped.values(),
        key=lambda w: (bc._citations(w), bc._year(w), bc._openalex_id(w)),
        reverse=True,
    )

    report = {
        "route": route,
        "author_ids": ids,
        "per_author": per_author,
        "failures": failures,
        "works_collected": len(unique_works),
        "works_before_dedupe": len(all_works),
        "works_by_author_counts": {
            author_id: len(works) for author_id, works in works_by_author.items()
        },
        "s2_fallback": s2_info,
    }
    return unique_works, report, works_by_author


# ---------------------------------------------------------------------------
# 代表作：被引 + 类型多样性
# ---------------------------------------------------------------------------
def classify_kind(title: str, abstract: str = "") -> Tuple[str, str]:
    text = (title or "").lower()
    abstract_head = (abstract or "")[:400].lower()
    if re.search(r"\b(survey|review)\b", text):
        return "survey", CATEGORY_ZH["survey"]
    if re.search(r"\b(benchmark|benchmarks|leaderboard)\b", text) or re.search(
        r"\bbenchmark\b", abstract_head
    ):
        return "benchmark", CATEGORY_ZH["benchmark"]
    if re.search(r"\b(dataset|datasets|corpus|corpora)\b", text):
        return "dataset", CATEGORY_ZH["dataset"]
    if re.search(
        r"\b(model|models|network|networks|system|systems|framework|architecture)\b",
        text,
    ):
        return "model", CATEGORY_ZH["model"]
    return "method", CATEGORY_ZH["method"]


def _venue(work: Dict[str, Any]) -> str:
    primary = work.get("primary_location") or {}
    source = primary.get("source") or {}
    name = str(source.get("display_name") or "").strip()
    if name:
        return name
    host = primary.get("landing_page_url") or ""
    match = re.search(r"https?://([^/]+)", str(host))
    return match.group(1) if match else ""


def candidate_records(
    works: Sequence[Dict[str, Any]],
    enrich: Dict[str, Dict[str, Any]],
    *,
    year_from: int,
    year_to: int,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    seen: Dict[str, Dict[str, Any]] = {}
    excluded: List[Dict[str, Any]] = []
    for work in works:
        title = str(work.get("display_name") or work.get("title") or "").strip()
        if not title:
            continue
        key = _norm_title(title)
        if not key:
            continue
        existing = seen.get(key)
        if existing is not None:
            if bc._citations(work) > bc._citations(existing):
                seen[key] = work
            excluded.append(
                {
                    "title": title,
                    "year": bc._year(work),
                    "cited_by_count": bc._citations(work),
                    "reason": "按标题去重，保留被引更高的版本",
                }
            )
            continue
        seen[key] = work

    candidates: List[Dict[str, Any]] = []
    for work in seen.values():
        title = str(work.get("display_name") or work.get("title") or "").strip()
        year = bc._year(work)
        if year_from and year < year_from:
            excluded.append(
                {
                    "title": title,
                    "year": year,
                    "cited_by_count": bc._citations(work),
                    "reason": f"年份 {year} < {year_from}",
                }
            )
            continue
        if year_to and year > year_to:
            excluded.append(
                {
                    "title": title,
                    "year": year,
                    "cited_by_count": bc._citations(work),
                    "reason": f"年份 {year} > {year_to}",
                }
            )
            continue
        extra = enrich.get(bc._openalex_id(work)) or {}
        abstract = bc._abstract_text(extra.get("abstract_inverted_index"))
        non_research, reason = bc._is_non_research(
            work,
            abstract,
            abstract_checked=bool(extra),
            include_non_research=False,
        )
        if non_research:
            excluded.append(
                {
                    "title": title,
                    "year": year,
                    "cited_by_count": bc._citations(work),
                    "reason": reason,
                }
            )
            continue
        topics = [
            str((topic or {}).get("display_name") or "")
            for topic in (extra.get("topics") or [])
            if (topic or {}).get("display_name")
        ]
        kind, kind_zh = classify_kind(title, abstract)
        candidates.append(
            {
                "work": work,
                "title": title,
                "year": year,
                "cited_by_count": bc._citations(work),
                "doi": bc._doi(work),
                "arxiv": bc._arxiv(work),
                "openalex_id": bc._openalex_id(work),
                "abstract": abstract,
                "topics": topics,
                "venue": _venue(work),
                "kind": kind,
                "kind_zh": kind_zh,
                "source_author_id": str(work.get("_source_author_id") or ""),
                "source": str(work.get("_source") or "openalex"),
            }
        )

    candidates.sort(
        key=lambda item: (
            item["cited_by_count"],
            item["year"],
            item["openalex_id"],
            item["title"],
        ),
        reverse=True,
    )
    for rank, item in enumerate(candidates, start=1):
        item["global_rank"] = rank
    return candidates, excluded


def selection_score(item: Dict[str, Any]) -> float:
    """被引 + 类型加分；仅用于软多样性替换候选的比较与记录。"""
    rate = TYPE_BONUS_RATE.get(str(item.get("kind") or ""), 0.0)
    return round(float(item.get("cited_by_count") or 0) * (1.0 + rate), 2)


def _chosen(item: Dict[str, Any], reason: str, round_name: str) -> Dict[str, Any]:
    item = dict(item)
    item["selection_rule"] = SELECTION_RULE
    item["selection_reason"] = reason
    item["selection_score"] = selection_score(item)
    item["diversity_round"] = round_name
    return item


def select_soft_diverse_works(
    candidates: Sequence[Dict[str, Any]], max_works: int
) -> List[Dict[str, Any]]:
    """被引优先 + 软多样性。

    规则：
    1. 候选池 = 按 cited_by_count 降序的前 ``max_works * 3`` 篇；
    2. 先取池内前 N 篇（纯被引顺序）；
    3. 软约束：dataset + benchmark 合计最多 1 篇；至少 1 篇 method/model；
       只有替代候选的被引 >= 被替换者 * 0.75 时才替换。
    4. 低被引 dataset/benchmark 不允许无条件挤掉高被引 method/model。
    """
    if max_works <= 0 or not candidates:
        return []
    pool = list(candidates[: max_works * SELECTION_POOL_FACTOR])
    target = min(max_works, len(pool))

    chosen: List[Dict[str, Any]] = []
    for item in pool[:target]:
        chosen.append(
            _chosen(
                item,
                (
                    f"被引优先（{SELECTION_RULE}）：候选池按 cited_by_count 降序，"
                    f"取前 {target} 篇；全局第 {item['global_rank']}，"
                    f"type={item['kind']}（{CATEGORY_ZH.get(item['kind'], item['kind'])}），"
                    f"cited_by_count={item['cited_by_count']}，year={item['year']}"
                ),
                "top_cited",
            )
        )
    chosen_titles = {item["title"] for item in chosen}

    def replacement(*, forbid_dataset_like: bool = False) -> Optional[Dict[str, Any]]:
        """候选池中下一个未被选中的论文；池本身已按被引降序。"""
        for item in pool:
            if item["title"] in chosen_titles:
                continue
            if forbid_dataset_like and item["kind"] in DATASET_LIKE:
                continue
            return item
        return None

    def replace_at(index: int, repl: Dict[str, Any], victim: Dict[str, Any], why: str) -> None:
        nonlocal chosen_titles
        chosen_titles.discard(victim["title"])
        chosen[index] = _chosen(
            repl,
            (
                f"软多样性替换（{SELECTION_RULE}）：{why}；"
                f"替代者全局第 {repl['global_rank']}，type={repl['kind']}"
                f"（{CATEGORY_ZH.get(repl['kind'], repl['kind'])}），"
                f"cited_by_count={repl['cited_by_count']}；"
                f"被替换者 cited_by_count={victim['cited_by_count']}，"
                f"阈值 {SOFT_REPLACE_RATIO:.2f}× = "
                f"{SOFT_REPLACE_RATIO * victim['cited_by_count']:.2f}"
            ),
            "soft_replace",
        )
        chosen_titles.add(repl["title"])

    # 约束 1：dataset + benchmark 合计最多 1 篇。保留被引最高的那篇；
    # 其余只有在存在「被引 >= 0.75×」的非 dataset/benchmark 候选时才替换。
    dataset_indices = [
        index for index, item in enumerate(chosen) if item["kind"] in DATASET_LIKE
    ]
    for index in reversed(dataset_indices[1:]):
        victim = chosen[index]
        repl = replacement(forbid_dataset_like=True)
        if repl is not None and repl["cited_by_count"] >= (
            SOFT_REPLACE_RATIO * victim["cited_by_count"]
        ):
            replace_at(
                index,
                repl,
                victim,
                "dataset/benchmark 超过 1 篇，用同量级非 dataset/benchmark 论文替换",
            )
        else:
            victim["selection_reason"] += (
                f"；软约束未触发：候选池中没有 cited_by_count ≥ "
                f"{SOFT_REPLACE_RATIO * victim['cited_by_count']:.2f} 的"
                f"非 dataset/benchmark 论文，保留第 2 篇 dataset/benchmark"
            )
            victim["diversity_round"] = "soft_keep"

    # 约束 2：至少 1 篇 method/model。若池中有同量级候选，替换被引最低的一篇。
    if not any(item["kind"] in METHOD_LIKE for item in chosen):
        victim = min(chosen, key=lambda item: (item["cited_by_count"], item["global_rank"]))
        # 池已按被引降序；取第一个未入选的 method/model。
        repl = next(
            (
                item
                for item in pool
                if item["title"] not in chosen_titles and item["kind"] in METHOD_LIKE
            ),
            None,
        )
        if repl is not None and repl["cited_by_count"] >= (
            SOFT_REPLACE_RATIO * victim["cited_by_count"]
        ):
            index = chosen.index(victim)
            replace_at(
                index,
                repl,
                victim,
                "缺少 method/model，用同量级 method/model 替换被引最低的一篇",
            )
        else:
            chosen[0]["selection_reason"] += (
                "；至少 1 篇 method/model 未满足：候选池中没有 "
                f"cited_by_count ≥ {SOFT_REPLACE_RATIO * victim['cited_by_count']:.2f} "
                "的 method/model 候选（如实记录，不硬补）"
            )

    chosen.sort(
        key=lambda item: (
            item["cited_by_count"],
            item.get("selection_score") or 0.0,
            item["global_rank"],
        ),
        reverse=True,
    )
    return chosen[:target]


# ---------------------------------------------------------------------------
# 别名 / 关键词
# ---------------------------------------------------------------------------
ALIAS_SOURCE_MAP = {
    "title_colon_prefix": "auto:title_prefix",
    "title_leading_phrase": "auto:title_prefix",
    "title_fallback": "auto:title_prefix",
    "title_acronym": "auto:acronym",
    "parenthetical_acronym": "auto:acronym",
    "proposed_name": "auto:abstract",
    "proposed_architecture": "auto:abstract",
}


def is_generic_alias(alias: str) -> bool:
    return bc._is_blacklisted_alias(alias)


def _alias_quality_ok(alias: str, source: str) -> bool:
    words = alias.split()
    if not words:
        return False
    if words[0].lower() in ALIAS_BAD_PREFIXES:
        return False
    if source == "auto:abstract":
        if len(words) > 6:
            return False
        # 全小写且 4 词以上的长短语通常不是方法名。
        if len(words) >= 4 and not re.search(r"[A-Z0-9\-]", alias):
            return False
    return True


def derive_aliases_auto(title: str, abstract: str) -> List[Dict[str, Any]]:
    raw = bc.derive_aliases(title, abstract)
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for meta in raw:
        alias = bc._clean_alias(str(meta.get("alias") or ""))
        key = bc._alias_key(alias)
        if not key or key in seen or is_generic_alias(alias):
            continue
        source = ALIAS_SOURCE_MAP.get(
            str(meta.get("alias_source") or ""), "auto:title_prefix"
        )
        if not _alias_quality_ok(alias, source):
            continue
        seen.add(key)
        confidence = str(meta.get("alias_confidence") or "low")
        item = {
            "alias": alias,
            "alias_source": source,
            "alias_confidence": confidence,
        }
        if confidence == "low":
            item["low_confidence"] = True
        out.append(item)
    if not out:
        fallback = bc._title_leading_phrase(title) or " ".join(title.split()[:4])
        if fallback and not is_generic_alias(fallback):
            out.append(
                {
                    "alias": fallback,
                    "alias_source": "auto:title_prefix",
                    "alias_confidence": "low",
                    "low_confidence": True,
                }
            )
    return out


def derive_keywords(
    title: str,
    abstract: str,
    topics: Sequence[str],
    venue: str,
    *,
    forbidden: Optional[set] = None,
    limit: int = 10,
) -> List[str]:
    topic_list = [topic for topic in topics if topic]
    text = f"{abstract} {venue}".strip()
    keywords = bc._keywords(
        title,
        text,
        topic_list,
        forbidden=forbidden,
        limit=limit * 2,
    )
    out: List[str] = []
    seen: set = set()
    for keyword in keywords:
        key = bc._alias_key(keyword)
        if not key or key in seen or key in EXTRA_KEYWORD_BLOCK:
            continue
        if bc._is_blacklisted_alias(keyword):
            continue
        seen.add(key)
        out.append(keyword)
        if len(out) >= limit:
            break
    if not out:
        fallback = bc._clean_alias(title)
        if fallback and not bc._is_blacklisted_alias(fallback):
            out.append(fallback)
    return out


# ---------------------------------------------------------------------------
# 自动 config
# ---------------------------------------------------------------------------

def _per_work_quotas(total: int) -> tuple:
    """把「每篇代表作核查数」拆成 finding / coverage / random 三档。

    7 与 12 是两档已用过的预算；其他值按 4:2:1 的比例近似，并保证总数不变。
    """
    total = max(1, int(total))
    if total == 7:
        return 4, 2, 1
    if total == 12:
        return 8, 3, 1
    finding = max(1, round(total * 4 / 7))
    coverage = max(0, round(total * 2 / 7))
    random_quota = max(0, total - finding - coverage)
    return finding, coverage, random_quota


def build_auto_config(
    *,
    input_doc: Dict[str, Any],
    input_meta: Dict[str, Any],
    identity: Dict[str, Any],
    works_report: Dict[str, Any],
    selected: Sequence[Dict[str, Any]],
    candidates: Sequence[Dict[str, Any]],
    excluded: Sequence[Dict[str, Any]],
    enrich_info: Dict[str, Any],
    out_dir: Path,
    cache_dir: str,
    demo_cache: str,
    identity_gate: Optional[Dict[str, Any]] = None,
    work_gate_summary: Optional[Dict[str, Any]] = None,
    works_insufficient: bool = False,
) -> Dict[str, Any]:
    scholar = input_doc["scholar"]
    scope = input_doc["scope"]
    used_keys: set = set()
    seed_works: List[Dict[str, Any]] = []
    all_topics: List[str] = []
    all_work_keywords: List[str] = []
    selected_titles = {item["title"] for item in selected}
    pool = list(candidates[: max(1, int(scope["max_works"])) * SELECTION_POOL_FACTOR])

    for item in selected:
        aliases = derive_aliases_auto(item["title"], item["abstract"])
        work_key = bc._work_key(item["title"], aliases, used_keys)
        keywords = derive_keywords(
            item["title"],
            item["abstract"],
            item["topics"],
            item["venue"],
            forbidden={meta["alias"] for meta in aliases},
        )
        all_topics.extend(item["topics"])
        all_work_keywords.extend(keywords)
        seed_works.append(
            {
                "work_key": work_key,
                "title": item["title"],
                "year": item["year"],
                "doi": item["doi"],
                "arxiv": item["arxiv"],
                "aliases": [meta["alias"] for meta in aliases],
                "alias_meta": aliases,
                "kind": item["kind"],
                "kind_zh": item["kind_zh"],
                "type": item["kind"],
                "contribution": bc._contribution(item["abstract"], item["title"]),
                "field_keywords": keywords,
                "selection_rule": SELECTION_RULE,
                "selection_reason": item["selection_reason"],
                "selection_score": item.get("selection_score", selection_score(item)),
                "citation_count": item["cited_by_count"],
                "openalex_id": item["openalex_id"],
                "global_rank": item.get("global_rank"),
                "diversity_round": item.get("diversity_round") or "",
                "venue": item["venue"],
            }
        )

    global_keywords: List[str] = []
    seen_keywords: set = set()
    for keyword in list(scope.get("focus") or []) + all_topics + all_work_keywords:
        key = bc._alias_key(keyword)
        if not key or key in seen_keywords:
            continue
        seen_keywords.add(key)
        global_keywords.append(keyword)
        if len(global_keywords) >= 10:
            break

    selected_meta = identity.get("selected") or {}
    author_ids = list(selected_meta.get("ids") or scholar.get("author_ids") or [])
    budget = dict(scope.get("budget") or DEFAULT_BUDGET)
    per_work = max(1, int(scope.get("max_citing_per_work") or 7))
    finding_quota, coverage_quota, random_quota = _per_work_quotas(per_work)
    config = {
        "schema_version": SPEC_VERSION,
        "phase": "phaseA_input_only",
        "description": (
            "由 run_input_only.py 从「学者信息 + 调查范围」自动生成的 config；"
            "代表作/别名/field keywords 全部自动；roster 候选由 roster_bootstrap.py 单独生成。"
        ),
        "generated_at": _now(),
        "input": {
            "path": input_meta.get("input_path"),
            "manual_config_items": input_meta.get("manual_config_items", 0),
            "override_keys": input_meta.get("override_keys") or [],
        },
        "bootstrap": {
            "tool": "run_input_only.py",
            "identity": identity,
            "works": works_report,
            "enrich": enrich_info,
            "identity_gate": {
                "version": IDENTITY_GATE_VERSION,
                "topic_profile": (identity_gate or {}).get("topic_profile") or {},
                "author_id_audit": (identity_gate or {}).get("author_id_audit") or [],
                "accepted_ids": (identity_gate or {}).get("accepted_ids") or [],
                "suspect_ids": (identity_gate or {}).get("suspect_ids") or [],
                "rejected_ids": (identity_gate or {}).get("rejected_ids") or [],
                "work_gate": work_gate_summary or {},
            },
            "works_insufficient": bool(works_insufficient),
            "works_insufficient_reason": (
                f"身份门后只剩 {len(selected)} 篇可入选，少于 max_works="
                f"{int(scope['max_works'])}；不保留可疑 id 凑数。"
                if works_insufficient
                else ""
            ),
            "selection_rule": SELECTION_RULE,
            "selection_audit": {
                "rule": SELECTION_RULE,
                "pool_factor": SELECTION_POOL_FACTOR,
                "soft_replace_ratio": SOFT_REPLACE_RATIO,
                "dataset_like_quota": 1,
                "method_like_min": 1,
                "pool_size": len(pool),
                "pool": [
                    {
                        "global_rank": item.get("global_rank"),
                        "title": item["title"],
                        "type": item["kind"],
                        "cited_by_count": item["cited_by_count"],
                        "selection_score": selection_score(item),
                        "selected": item["title"] in selected_titles,
                    }
                    for item in pool
                ],
                "not_selected_in_pool": [
                    {
                        "global_rank": item.get("global_rank"),
                        "title": item["title"],
                        "type": item["kind"],
                        "cited_by_count": item["cited_by_count"],
                        "reason": "未进入 top N：被引低于已选论文，且未触发软多样性替换",
                    }
                    for item in pool
                    if item["title"] not in selected_titles
                ],
            },
            "candidates_considered": len(selected) + len(excluded),
            "excluded": list(excluded),
            "warnings": [
                "自动别名可能漏掉领域社区昵称（例如 VGG）；通用词黑名单会主动排除 VGG/CNN/LLM 等。",
                "自动关键词只是候选；报告中的方向性判断仍需人工确认。",
                "自动代表作按被引优先 + 软多样性，不等于组内认可的代表作。",
                "homepage selected publications 本轮未解析；代表作选择只依赖 citations。",
            ],
        },
        "scholar": {
            "name": scholar["name"],
            "name_en": scholar["name_en"],
            "institution": scholar["institution"],
            "homepage": scholar.get("homepage") or "",
            "orcid": selected_meta.get("orcid") or scholar.get("orcid") or "",
            "s2_author_id": scholar.get("s2_author_id") or "",
            "author_ids": author_ids,
            "author_ids_input": list(scholar.get("author_ids") or []),
            "author_id_audit": identity.get("author_id_audit") or [],
            "disambiguation": {
                "route": identity.get("route") or "",
                "status": identity.get("status") or "",
                "evidence": identity.get("notes") or [],
                "candidates_considered": identity.get("candidates") or [],
                "needs_manual_confirmation": identity.get("status") != "resolved",
                "accepted_ids": identity.get("accepted_ids") or [],
                "suspect_ids": identity.get("suspect_ids") or [],
                "rejected_ids": identity.get("rejected_ids") or [],
                "identity_gate_version": IDENTITY_GATE_VERSION,
            },
        },
        "scope": {
            "cap": 1000,
            "year_from": int(scope["year_from"]),
            "year_to": int(scope["year_to"]),
            "max_works": int(scope["max_works"]),
            "max_citing_per_work": int(scope["max_citing_per_work"]),
            "random_seed": 20261209,
            "max_requests_per_source": int(budget["max_requests_per_source"]),
            "max_fulltext_downloads": int(budget["max_fulltext_downloads"]),
            "max_minutes": int(budget["max_minutes"]),
            "s2_min_interval_sec": 3.0,
            "openalex_min_interval_sec": 0.2,
            "orcid_min_interval_sec": 0.2,
            "openalex_mailto": "citation-demo@example.com",
            "selection_rule": SELECTION_RULE,
            "selection_notes": [
                "按 cited_by_count 降序；年份过滤；标题去重；排除非研究条目。",
                f"候选池：前 max_works×{SELECTION_POOL_FACTOR} 篇；先取被引最高的 max_works 篇。",
                "软多样性：dataset+benchmark 合计最多 1 篇；至少 1 篇 method/model；"
                f"只有替代者被引 ≥ 被替换者×{SOFT_REPLACE_RATIO} 时才替换。",
                "selection_score = cited_by_count × (1 + type bonus)，用于同量级候选比较。",
                "homepage selected publications 本轮未解析；没有就纯 citations。",
                "自动结果需人工确认，尤其是社区昵称、中文姓名与机构。",
            ],
        },
        "selection_mode": "cue_first_all",
        "cue_cap": 200,
        "budget_per_work": per_work,
        "budget": {
            "finding_cue_context": finding_quota,
            "estimation_coverage": coverage_quota,
            "estimation_random": random_quota,
        },
        "focus_areas": list(scope.get("focus") or []),
        "field_keywords": global_keywords[:10],
        "roster_path": "",
        "llm": {
            "enabled": False,
            "rubric": "v0.6.1",
            "input_fields": [
                "quote", "context", "citing_title", "venue", "work_type", "aliases",
            ],
            "fallback": "rule",
            "mode": "rule_only_phaseA",
        },
        "cache": {
            "v3": cache_dir,
            "demo": demo_cache,
        },
        "output_dir": str(out_dir),
        "seed_works": seed_works,
    }
    return config


# ---------------------------------------------------------------------------
# 审阅文件
# ---------------------------------------------------------------------------
def render_review(
    *,
    input_doc: Dict[str, Any],
    input_meta: Dict[str, Any],
    identity: Dict[str, Any],
    works_report: Dict[str, Any],
    config: Dict[str, Any],
    excluded: Sequence[Dict[str, Any]],
) -> str:
    scholar = input_doc["scholar"]
    scope = input_doc["scope"]
    lines: List[str] = []
    lines.append(f"# Input-only 自动配置审阅：{scholar['name']}\n")
    lines.append(f"生成时间：{config['generated_at']}\n")
    lines.append(
        "> 用户只提供 scholar + scope。本文件中的代表作、别名、field keywords "
        "全部由系统自动生成；没有要求人工填 seed_works / aliases / field_keywords / roster。\n"
    )
    lines.append("## 1. 输入\n")
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 学者 | {scholar['name']}（{scholar['name_en']}） |")
    lines.append(f"| 机构 | {scholar['institution']} |")
    lines.append(f"| author ids | {', '.join(scholar.get('author_ids') or []) or '—'} |")
    lines.append(f"| 年份 | {scope['year_from']}–{scope['year_to']} |")
    lines.append(f"| 代表作数 | {scope['max_works']} |")
    lines.append(
        f"| 预算 | {config['budget_per_work']} 条/篇（finding {config['budget']['finding_cue_context']} + coverage {config['budget']['estimation_coverage']} + random {config['budget']['estimation_random']}） |"
    )
    lines.append(f"| 人工配置项 | {input_meta.get('manual_config_items', 0)} |")
    lines.append(
        f"| optional override | {', '.join(input_meta.get('override_keys') or []) or '无'} |"
    )
    lines.append(f"| roster | 本次未做 / 0 命中（roster_path 为空） |")
    lines.append("")

    lines.append("## 2. 作者消歧\n")
    selected = identity.get("selected") or {}
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 状态 | {identity.get('status')} |")
    lines.append(f"| 路线 | {identity.get('route') or '—'} |")
    lines.append(f"| 选中 id | {', '.join(selected.get('ids') or []) or '—'} |")
    lines.append(f"| 姓名 | {', '.join(selected.get('names') or []) or '—'} |")
    lines.append(f"| ORCID | {selected.get('orcid') or '—'} |")
    lines.append(
        f"| 机构 | {'; '.join(selected.get('institutions') or []) or '—'} |"
    )
    lines.append("")
    for note in identity.get("notes") or []:
        lines.append(f"- {note}")
    lines.append("")

    gate = (config.get("bootstrap") or {}).get("identity_gate") or {}
    profile = gate.get("topic_profile") or {}
    lines.append("## 2b. author id 身份质量门\n")
    if profile:
        lines.append(
            f"- 领域 topic 剖面（{profile.get('method')}）："
            f"{', '.join(profile.get('topics') or []) or '—'}"
        )
        lines.append(
            f"- 剖面来源：{profile.get('identity_strong_works', 0)} 篇"
            f"「目标姓名 + 目标机构」作品（其中 {profile.get('topic_works', 0)} 篇有 topics）；"
            f"source ids {', '.join(profile.get('source_ids') or []) or '—'}"
        )
    lines.append("")
    lines.append(
        "| author id | status | institutions | top topics | accepted works | 主要理由 |"
    )
    lines.append("|---|---|---|---|---:|---|")
    for item in gate.get("author_id_audit") or []:
        insts = "; ".join(item.get("institutions") or []) or "—"
        topics = ", ".join(
            str(topic.get("topic") or "")
            for topic in (item.get("top_topics") or [])[:4]
        ) or "—"
        reasons = "；".join(item.get("reasons") or [])
        lines.append(
            f"| `{item.get('id')}` | {item.get('status')} | {insts[:120]} | "
            f"{topics} | {item.get('accepted_works_total', 0)} | {reasons[:240]} |"
        )
    lines.append("")
    lines.append("### work-level gate 汇总\n")
    work_gate = gate.get("work_gate") or {}
    lines.append("| 项 | 数量 |")
    lines.append("|---|---:|")
    for key in (
        "works_total",
        "accepted",
        "rejected",
        "rejected_author_missing",
        "rejected_affiliation_mismatch",
        "rejected_topic_outlier",
        "rejected_untrusted_source",
        "accepted_work_affiliation",
        "accepted_source_topic",
        "accepted_no_affiliation_field",
    ):
        if key in work_gate:
            lines.append(f"| {key} | {work_gate[key]} |")
    lines.append("")
    if (config.get("bootstrap") or {}).get("works_insufficient"):
        lines.append(
            "> **works_insufficient**："
            + str(
                (config.get("bootstrap") or {}).get(
                    "works_insufficient_reason") or ""
            )
        )
        lines.append("")

    lines.append(f"## 3. 自动代表作（{SELECTION_RULE}：被引优先 + 软多样性）\n")
    lines.append("| 作品 | 年份 | 被引 | type | selection_score | 选择理由 |")
    lines.append("|---|---:|---:|---|---:|---|")
    for work in config["seed_works"]:
        lines.append(
            f"| `{work['work_key']}` {work['title'][:80]} | {work['year']} | "
            f"{work.get('citation_count')} | {work.get('type') or work.get('kind')} | "
            f"{work.get('selection_score')} | {work['selection_reason']} |"
        )
    lines.append("")
    audit = (config.get("bootstrap") or {}).get("selection_audit") or {}
    not_selected = audit.get("not_selected_in_pool") or []
    if not_selected:
        lines.append("候选池中未入选的论文（前 10 条）：\n")
        lines.append("| 全局排名 | 标题 | 被引 | type | 原因 |")
        lines.append("|---:|---|---:|---|---|")
        for item in not_selected[:10]:
            lines.append(
                f"| {item.get('global_rank')} | {str(item.get('title') or '')[:80]} | "
                f"{item.get('cited_by_count')} | {item.get('type')} | {item.get('reason')} |"
            )
        lines.append("")
    if excluded:
        lines.append("排除/去重记录（前 20 条）：\n")
        lines.append("| 标题 | 年份 | 被引 | 理由 |")
        lines.append("|---|---:|---:|---|")
        for item in list(excluded)[:20]:
            lines.append(
                f"| {str(item.get('title') or '')[:80]} | {item.get('year') or '—'} | "
                f"{item.get('cited_by_count') or 0} | "
                f"{str(item.get('reason') or '')[:220]} |"
            )
        lines.append("")

    lines.append("## 4. 自动别名\n")
    for work in config["seed_works"]:
        lines.append(f"### {work['work_key']}\n")
        lines.append(f"- 标题：{work['title']}")
        lines.append(f"- DOI：{work['doi'] or '—'}；arXiv：{work['arxiv'] or '—'}")
        lines.append(f"- 贡献（自动摘要）：{work['contribution']}")
        lines.append("")
        lines.append("| 别名 | 来源 | 置信度 | low_confidence |")
        lines.append("|---|---|---|---|")
        for meta in work.get("alias_meta") or []:
            lines.append(
                f"| `{meta['alias']}` | {meta['alias_source']} | "
                f"{meta['alias_confidence']} | {'是' if meta.get('low_confidence') else '否'} |"
            )
        lines.append("")
        lines.append(
            f"- field keywords：{', '.join(work.get('field_keywords') or []) or '—'}"
        )
        lines.append("")

    lines.append("## 5. 自动 field keywords\n")
    lines.append(", ".join(config.get("field_keywords") or []) or "—")
    lines.append("")

    lines.append("## 6. 已知限制\n")
    lines.append(
        "- 通用词黑名单：VGG、CNN、LLM、BERT、GPT、AI、NLP、TTS、ASR、SQL 等"
        "不会单独成为别名；社区昵称可能因此漏掉。"
    )
    lines.append(
        "- 自动缩写/标题短语只作候选；低置信条目已标 `low_confidence`，"
        "不要求人工确认，但正式结论需人工抽检。"
    )
    lines.append(
        "- 代表作是「被引 + 类型多样性」规则结果，不等于组内认可的代表作；"
        "与手填 config 不同时按实际运行结果报告。"
    )
    lines.append("- roster 本次未做，报告中的高声誉命中为 0；这不等于「没有高声誉引用」。")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# pipeline
# ---------------------------------------------------------------------------
def run_pipeline(config_path: Path, out_dir: Path, *, offline: bool) -> int:
    import run_phase4

    argv = [
        "--config", str(config_path),
        "--out-dir", str(out_dir),
        "--no-llm",
        "--marker-first",
    ]
    if offline:
        argv.append("--offline")
    return int(run_phase4.main(argv))


def _roster_summary(out_dir: Path) -> Dict[str, Any]:
    """读取 out_dir/roster/roster_candidates.json 的高声望候选结果。

    没有该文件时保持 not_run；有则把候选数、T1/T2/T3 分布、命中证据行数
    与 T1/T2 名单带进报告。roster 只做身份/头衔核查，不改变证据判定。
    """
    path = out_dir / "roster" / "roster_candidates.json"
    if not path.exists():
        return {
            "path": "",
            "status": "not_run",
            "hits": 0,
            "note": "本次未做 roster 自动候选；报告中的 0 命中不等于没有高声誉引用。",
        }
    doc = _json_read(path) or {}
    tiers = doc.get("tier_counts") or {}
    evidence_status: Dict[str, Dict[str, Any]] = {}
    for filename in ("evidence_finding.json", "evidence_estimation.json"):
        evidence_path = out_dir / filename
        if not evidence_path.exists():
            continue
        for row in (_json_read(evidence_path) or {}).get("evidence_rows") or []:
            evidence_status[str(row.get("evidence_id"))] = {
                "polarity": row.get("polarity"),
                "text_status": row.get("text_status"),
            }
    top: List[Dict[str, Any]] = []
    for cand in doc.get("candidates") or []:
        tier = str(cand.get("tier") or "")
        if tier not in ("T1", "T2", "T3"):
            continue
        top.append(
            {
                "tier": tier,
                "name": cand.get("name"),
                "honor_type": cand.get("honor_type"),
                "source_url": cand.get("source_url"),
                "year": cand.get("year"),
                "evidence_ids": [
                    m.get("evidence_id")
                    for m in (cand.get("matched_citing_papers") or [])
                    if m.get("evidence_id")
                ],
                "evidence_status": {
                    str(m.get("evidence_id")): evidence_status.get(
                        str(m.get("evidence_id")), {}
                    )
                    for m in (cand.get("matched_citing_papers") or [])
                    if m.get("evidence_id")
                },
            }
        )
    return {
        "path": str(path),
        "status": "done",
        "candidates": int(doc.get("candidate_count") or 0),
        "tiers": {key: int(tiers.get(key) or 0) for key in ("T1", "T2", "T3")},
        "hits": int(doc.get("evidence_rows_with_roster_hit") or 0),
        "top": top,
        "note": "roster 只做身份/头衔核查，不改变证据行的 polarity。",
    }


def _summarize_run(
    *,
    input_doc: Dict[str, Any],
    input_meta: Dict[str, Any],
    identity: Dict[str, Any],
    works_report: Dict[str, Any],
    config: Dict[str, Any],
    out_dir: Path,
    pipeline_exit: int,
) -> Dict[str, Any]:
    evidence_finding = _json_read(out_dir / "evidence_finding.json")
    evidence_estimation = _json_read(out_dir / "evidence_estimation.json")
    manifest = _json_read(out_dir / "run_manifest.json")
    frames_doc = _json_read(out_dir / "frames.json")
    frames = frames_doc.get("frames") or []
    empty_frames = [
        {
            "work_key": frame.get("work_key"),
            "frame_empty": bool(frame.get("frame_empty")),
            "frame_empty_reason": frame.get("frame_empty_reason") or "",
            "route": frame.get("route") or "",
        }
        for frame in frames
        if frame.get("frame_empty")
    ]
    finding_rows = evidence_finding.get("evidence_rows") or []
    estimation_rows = evidence_estimation.get("evidence_rows") or []
    totals = (manifest.get("summary") or {}).get("totals") or {}
    counts = manifest.get("counts") or {}
    evidence_total = len(finding_rows) + len(estimation_rows)
    report_text = (out_dir / "report.md").read_text(encoding="utf-8")
    report_matches = (
        f"**{evidence_total}**" in report_text
        and f"**{totals.get('positive', 0)}**" in report_text
    )
    summary = {
        "schema_version": SPEC_VERSION,
        "phase": "phaseA_input_only",
        "generated_at": _now(),
        "scholar": config["scholar"],
        "input": input_meta,
        "identity": {
            "route": identity.get("route"),
            "status": identity.get("status"),
            "selected": identity.get("selected"),
            "needs_manual_choice": identity.get("needs_manual_choice", False),
            "notes": identity.get("notes") or [],
            "accepted_ids": identity.get("accepted_ids") or [],
            "suspect_ids": identity.get("suspect_ids") or [],
            "rejected_ids": identity.get("rejected_ids") or [],
            "author_id_audit": identity.get("author_id_audit") or [],
            "topic_profile": identity.get("topic_profile") or {},
            "identity_gate_version": IDENTITY_GATE_VERSION,
        },
        "works_report": works_report,
        "identity_gate": (config.get("bootstrap") or {}).get("identity_gate") or {},
        "works_insufficient": bool(
            (config.get("bootstrap") or {}).get("works_insufficient")
        ),
        "manual_config_items": input_meta.get("manual_config_items", 0),
        "auto_generated": {
            "works": [w["work_key"] for w in config["seed_works"]],
            "aliases": {w["work_key"]: w["aliases"] for w in config["seed_works"]},
            "field_keywords": config.get("field_keywords") or [],
            "selection_rule": SELECTION_RULE,
            "selection_audit": (config.get("bootstrap") or {}).get("selection_audit") or {},
        },
        "roster": _roster_summary(out_dir),
        "pipeline": {
            "exit_code": pipeline_exit,
            "evidence_total": evidence_total,
            "finding_evidence": len(finding_rows),
            "estimation_evidence": len(estimation_rows),
            "located": int(totals.get("located") or 0),
            "context_only": int(totals.get("context_only") or 0),
            "positive": int(totals.get("positive") or 0),
            "unknown": int(totals.get("unknown") or 0),
            "selected": int(totals.get("selected") or 0),
            "needs_review": int(counts.get("needs_review") or 0),
            "by_work": (manifest.get("summary") or {}).get("by_work") or {},
            "report_numbers_match": report_matches,
            "llm_mode": "rule_only(--no-llm)",
            "marker_first": True,
            "frame_empty": bool(empty_frames),
            "frames_empty": empty_frames,
            "frame_empty_work_keys": [item["work_key"] for item in empty_frames],
        },
        "works": [
            {
                "work_key": w["work_key"],
                "title": w["title"],
                "year": w["year"],
                "kind": w["kind"],
                "kind_zh": w["kind_zh"],
                "type": w.get("type") or w["kind"],
                "citation_count": w.get("citation_count"),
                "global_rank": w.get("global_rank"),
                "selection_rule": w["selection_rule"],
                "selection_score": w.get("selection_score"),
                "selection_reason": w["selection_reason"],
                "aliases": w["aliases"],
                "alias_meta": w["alias_meta"],
                "field_keywords": w["field_keywords"],
                "venue": w.get("venue") or "",
            }
            for w in config["seed_works"]
        ],
    }
    return summary


# ---------------------------------------------------------------------------
# S2 author 路线（BCI/EEG）
# ---------------------------------------------------------------------------
def _phasec_excluded(papers: Sequence[Dict[str, Any]], scope: Dict[str, Any]) -> List[Dict[str, Any]]:
    year_from = int(scope["year_from"])
    year_to = int(scope["year_to"])
    excluded: List[Dict[str, Any]] = []
    for paper in papers:
        title = str(paper.get("title") or "").strip()
        if not title:
            continue
        year = int(paper.get("year") or 0)
        from phasec import is_bci_paper

        if year and (year < year_from or year > year_to):
            reason = f"年份 {year} 不在 {year_from}–{year_to}"
        elif not is_bci_paper(paper):
            reason = "领域过滤：标题/摘要不含 BCI/EEG 关键词"
        else:
            continue
        excluded.append(
            {
                "title": title,
                "year": year,
                "cited_by_count": int(paper.get("citationCount") or 0),
                "reason": reason,
            }
        )
    return excluded


def _generate_phasec(
    *,
    store: CacheStore,
    scholar: Dict[str, Any],
    scope: Dict[str, Any],
    input_doc: Dict[str, Any],
    input_meta: Dict[str, Any],
    out_dir: Path,
    cache_dir: str,
    demo_cache: str,
    offline: bool,
) -> Tuple[int, Optional[Dict[str, Any]]]:
    from phasec import (
        candidate_pool,
        enrich_for_papers,
        representative_works,
        resolve_phasec_identity,
        works_report_for_identity,
    )

    identity = resolve_phasec_identity(store, scholar, offline=offline)
    _json_write(out_dir / "identity.json", identity)
    gate_doc = {
        "version": "phasec_s2_identity_v1",
        "topic_profile": identity.get("topic_profile") or {},
        "author_id_audit": identity.get("author_id_audit") or [],
        "accepted_ids": identity.get("accepted_ids") or [],
        "suspect_ids": identity.get("suspect_ids") or [],
        "rejected_ids": identity.get("rejected_ids") or [],
    }
    _json_write(out_dir / "identity_gate.json", gate_doc)
    _json_write(out_dir / "author_id_audit.json", gate_doc)
    if identity.get("status") != "resolved":
        _json_write(out_dir / "candidates.json", identity)
        print(
            json.dumps(
                {
                    "status": identity.get("status"),
                    "route": identity.get("route"),
                    "author_id_audit": identity.get("author_id_audit") or [],
                    "notes": identity.get("notes") or [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2, identity

    papers = list(identity.get("papers") or [])
    candidates = candidate_pool(
        papers,
        year_from=int(scope["year_from"]),
        year_to=int(scope["year_to"]),
    )
    selected = representative_works(
        papers,
        max_works=int(scope["max_works"]),
        year_from=int(scope["year_from"]),
        year_to=int(scope["year_to"]),
    )
    excluded = _phasec_excluded(papers, scope)
    works_report = works_report_for_identity(identity, papers)
    works_report["works_after_gate"] = len(candidates)
    works_report["identity_gate"] = {
        "accepted_ids": identity.get("accepted_ids"),
        "rejected_ids": identity.get("rejected_ids"),
        "topic_profile": identity.get("topic_profile"),
    }
    works_insufficient = len(selected) < int(scope["max_works"])
    config = build_auto_config(
        input_doc=input_doc,
        input_meta=input_meta,
        identity=identity,
        works_report=works_report,
        selected=selected,
        candidates=candidates,
        excluded=excluded,
        enrich_info={"requested": len(papers), "enriched": len(papers)},
        out_dir=out_dir,
        cache_dir=cache_dir,
        demo_cache=demo_cache if Path(demo_cache).exists() else "",
        identity_gate=gate_doc,
        work_gate_summary={
            "works_total": len(papers),
            "accepted": len(candidates),
            "rejected": len(papers) - len(candidates),
            "note": "S2 author 路线用 BCI/EEG 领域过滤代替 OpenAlex work affiliation gate",
        },
        works_insufficient=works_insufficient,
    )
    config["phase"] = "phaseC_input_only"
    config["schema_version"] = "2.5"
    config["bootstrap"]["phasec"] = {
        "route": "s2_author_id",
        "author_id_audit": identity.get("author_id_audit") or [],
        "topic_profile": identity.get("topic_profile") or {},
        "source": "semantic_scholar+orcid+crossref",
        "fulltext_policy": "OA/author-homepage only; IEEE/ACM/CNKI paywalled are not fetched",
    }
    config_path = out_dir / "config_auto.json"
    _json_write(config_path, config)
    review = render_review(
        input_doc=input_doc,
        input_meta=input_meta,
        identity=identity,
        works_report=works_report,
        config=config,
        excluded=excluded,
    )
    (out_dir / "auto_config_review.md").write_text(review, encoding="utf-8")

    from pipeline_config import load_pipeline_config

    try:
        loaded = load_pipeline_config(config_path)
    except Exception as exc:  # noqa: BLE001
        print(f"错误：自动 config 未通过 pipeline_config 校验：{exc}", file=sys.stderr)
        return 3, {"status": "invalid_config", "error": str(exc)}
    if len(loaded["seed_works"]) != len(selected):
        print("错误：config 校验后代表作数量不一致", file=sys.stderr)
        return 3, {"status": "invalid_config", "error": "seed_works count mismatch"}
    return 0, config


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def generate(
    *,
    input_path: Path,
    out_dir: Path,
    cache_dir: str = "cache",
    demo_cache: str = "../scholar_cite_agent_v2/cache",
    offline: bool = False,
) -> Tuple[int, Optional[Dict[str, Any]]]:
    """生成 config + review；返回 (exit_code, summary_or_identity)。"""
    input_doc, input_meta = load_input(input_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    cache_path = Path(cache_dir)
    if not cache_path.is_absolute():
        cache_path = ROOT / cache_path
    demo_path = Path(demo_cache)
    if not demo_path.is_absolute():
        demo_path = ROOT / demo_path

    from sources.unpaywall import resolve_configured_email

    unpaywall_email, _email_source = resolve_configured_email()
    store = CacheStore(
        v3_dir=cache_path,
        demo_dir=demo_path if demo_path.exists() else None,
        allow_network=not offline,
        mailto="citation-demo@example.com",
        unpaywall_email=unpaywall_email,
        max_fulltext_downloads=int((input_doc.get("scope") or {}).get("budget", {}).get("max_fulltext_downloads") or 60),
        s2_min_interval_sec=float((input_doc.get("scope") or {}).get("s2_min_interval_sec") or 3.0),
    )
    scholar = input_doc["scholar"]
    scope = input_doc["scope"]

    if scholar.get("s2_author_id"):
        return _generate_phasec(
            store=store,
            scholar=scholar,
            scope=scope,
            input_doc=input_doc,
            input_meta=input_meta,
            out_dir=out_dir,
            cache_dir=cache_dir,
            demo_cache=demo_cache,
            offline=offline,
        )

    identity = resolve_identity(store, scholar, offline=offline)
    _json_write(out_dir / "identity.json", identity)
    if identity.get("status") != "resolved":
        _json_write(out_dir / "candidates.json", identity)
        print(
            json.dumps(
                {
                    "status": identity.get("status"),
                    "route": identity.get("route"),
                    "candidates": identity.get("candidates") or [],
                    "notes": identity.get("notes") or [],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2, identity

    works, works_report, works_by_author = collect_works(
        store, identity, scholar, offline=offline
    )
    if not works:
        _json_write(out_dir / "candidates.json", works_report)
        print(
            json.dumps(
                {"status": "works_empty", "works_report": works_report},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2, works_report

    # 摘要/topics：先用 bootstrap 的 30 篇请求（便于命中已有缓存），再扩到 80 篇。
    top = works[: min(len(works), 30)]
    enrich = bc._fetch_abstracts_and_topics(store, top, offline=offline)
    extra_works = works[30:80]
    if extra_works:
        enrich.update(
            bc._fetch_abstracts_and_topics(store, extra_works, offline=offline)
        )
    enrich_info = {
        "requested": len(top) + len(extra_works),
        "enriched": len(enrich),
    }

    # --- 身份门：author id 身份质量门 -------------------------------------
    gate = build_identity_gate(
        scholar=scholar,
        identity=identity,
        works_by_author=works_by_author,
        enrich=enrich,
    )
    fallback_info: Optional[Dict[str, Any]] = None
    if not gate["accepted_ids"]:
        # 任务 D：所有输入 id 都被 rejected -> name + institution 兜底搜索。
        fallback_info = fallback_identity_search(store, scholar, offline=offline)
        _json_write(out_dir / "identity_gate.json", {**gate, "fallback": fallback_info})
        _json_write(
            out_dir / "author_id_audit.json",
            {
                "version": IDENTITY_GATE_VERSION,
                "scholar": scholar,
                "topic_profile": gate["topic_profile"],
                "author_id_audit": gate["author_id_audit"],
                "fallback": fallback_info,
            },
        )
        if fallback_info.get("status") != "resolved":
            _json_write(out_dir / "candidates.json", fallback_info)
            print(
                json.dumps(
                    {
                        "status": fallback_info.get("status"),
                        "route": fallback_info.get("route"),
                        "candidates": fallback_info.get("candidates") or [],
                        "notes": fallback_info.get("notes") or [],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 2, fallback_info
        # 用唯一兜底 id 重新收集作品，再做一次门（forced accepted）。
        fallback_id = str((fallback_info.get("selected") or {}).get("ids", [""])[0])
        identity["selected"] = fallback_info["selected"]
        identity["route"] = "name+institution_search_fallback"
        identity["notes"].append("所有输入 author id 均被拒绝；已用唯一兜底候选重新收集作品。")
        identity["candidates"] = list(fallback_info.get("candidates") or [])
        works, works_report, works_by_author = collect_works(
            store,
            identity,
            scholar,
            offline=offline,
            author_ids=[fallback_id],
        )
        top = works[: min(len(works), 30)]
        enrich = bc._fetch_abstracts_and_topics(store, top, offline=offline)
        if works[30:80]:
            enrich.update(
                bc._fetch_abstracts_and_topics(store, works[30:80], offline=offline)
            )
        enrich_info = {"requested": min(len(works), 80), "enriched": len(enrich)}
        gate = build_identity_gate(
            scholar=scholar,
            identity=identity,
            works_by_author=works_by_author,
            enrich=enrich,
            forced_accepted_ids=[fallback_id],
        )

    identity["author_id_audit"] = gate["author_id_audit"]
    identity["accepted_ids"] = gate["accepted_ids"]
    identity["suspect_ids"] = gate["suspect_ids"]
    identity["rejected_ids"] = gate["rejected_ids"]
    identity["topic_profile"] = gate["topic_profile"]
    if gate["accepted_ids"]:
        identity["selected"] = selected_from_audit(
            gate["author_id_audit"], gate["accepted_ids"], scholar
        )
        identity["status"] = "resolved"
        identity["needs_manual_choice"] = False
        identity["route"] = "author_id_identity_gate"
        identity["notes"].append(
            "身份质量门：accepted "
            f"{len(gate['accepted_ids'])} / suspect {len(gate['suspect_ids'])} / "
            f"rejected {len(gate['rejected_ids'])}；只把 accepted id 写入 config。"
        )
    identity["works_by_author_counts"] = {
        author_id: len(items) for author_id, items in works_by_author.items()
    }
    _json_write(out_dir / "identity.json", identity)
    _json_write(out_dir / "identity_gate.json", {**gate, "fallback": fallback_info})
    _json_write(
        out_dir / "author_id_audit.json",
        {
            "version": IDENTITY_GATE_VERSION,
            "scholar": scholar,
            "topic_profile": gate["topic_profile"],
            "author_id_audit": gate["author_id_audit"],
            "fallback": fallback_info,
        },
    )

    # --- work-level gate --------------------------------------------------
    gated_works, work_gate_audit, work_gate_counts = gate_works(
        works=works,
        scholar=scholar,
        enrich=enrich,
        gate=gate,
    )
    _json_write(
        out_dir / "work_gate_audit.json",
        {
            "version": IDENTITY_GATE_VERSION,
            "topic_profile": gate["topic_profile"],
            "summary": work_gate_counts,
            "works": work_gate_audit,
        },
    )
    works_report["identity_gate"] = {
        "accepted_ids": gate["accepted_ids"],
        "suspect_ids": gate["suspect_ids"],
        "rejected_ids": gate["rejected_ids"],
        "topic_profile": gate["topic_profile"],
    }
    works_report["work_gate"] = work_gate_counts
    works_report["works_after_gate"] = len(gated_works)
    if not gated_works:
        _json_write(
            out_dir / "candidates.json",
            {"status": "works_insufficient", "work_gate": work_gate_audit},
        )
        print(
            json.dumps(
                {
                    "status": "works_insufficient",
                    "reason": "identity_gate_rejected_all_works",
                    "work_gate": work_gate_counts,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2, {"status": "works_insufficient", "work_gate": work_gate_counts}

    candidates, excluded = candidate_records(
        gated_works,
        enrich,
        year_from=int(scope["year_from"]),
        year_to=int(scope["year_to"]),
    )
    # 身份门拒绝的作品也写进排除记录，不静默丢弃。
    gate_rejected = [
        {
            "title": item["title"],
            "year": item["year"],
            "cited_by_count": item["cited_by_count"],
            "reason": f"identity gate: {item['code']} — {item['work_rejected_reason']}",
        }
        for item in work_gate_audit
        if item["status"] == STATUS_REJECTED and item["cited_by_count"] > 0
    ]
    excluded = gate_rejected + list(excluded)
    if not candidates:
        _json_write(out_dir / "candidates.json", {"excluded": excluded})
        print(
            json.dumps(
                {"status": "works_insufficient", "excluded": excluded[:20]},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 2, {"status": "works_insufficient", "excluded": excluded}

    selected = select_soft_diverse_works(candidates, int(scope["max_works"]))
    works_insufficient = len(selected) < int(scope["max_works"])
    config = build_auto_config(
        input_doc=input_doc,
        input_meta=input_meta,
        identity=identity,
        works_report=works_report,
        selected=selected,
        candidates=candidates,
        excluded=excluded,
        enrich_info=enrich_info,
        out_dir=out_dir,
        cache_dir=cache_dir,
        demo_cache=demo_cache if demo_path.exists() else "",
        identity_gate=gate,
        work_gate_summary=work_gate_counts,
        works_insufficient=works_insufficient,
    )

    config_path = out_dir / "config_auto.json"
    _json_write(config_path, config)
    review = render_review(
        input_doc=input_doc,
        input_meta=input_meta,
        identity=identity,
        works_report=works_report,
        config=config,
        excluded=excluded,
    )
    (out_dir / "auto_config_review.md").write_text(review, encoding="utf-8")

    # 生成后立刻用 pipeline_config 校验。
    from pipeline_config import load_pipeline_config

    try:
        loaded = load_pipeline_config(config_path)
    except Exception as exc:  # noqa: BLE001
        print(f"错误：自动 config 未通过 pipeline_config 校验：{exc}", file=sys.stderr)
        return 3, {"status": "invalid_config", "error": str(exc)}
    if len(loaded["seed_works"]) != len(selected):
        print("错误：config 校验后代表作数量不一致", file=sys.stderr)
        return 3, {"status": "invalid_config", "error": "seed_works count mismatch"}
    return 0, config


# ---------------------------------------------------------------------------
# 报告合同产物：fulltext_sources.json + 标准 report.md / report.html
# ---------------------------------------------------------------------------
PAYWALLED_DOI_PREFIXES = ("10.1109/", "10.1145/", "10.3969/")
FULLTEXT_STATUSES = (
    "located",
    "context_only",
    "not_cited",
    "reference_only",
    "paywalled",
    "crossref_only",
    "other",
)
FULLTEXT_SOURCES = ("BCMI", "arXiv", "IOP", "OA", "Crossref", "publisher_paywall", "none")


def _canonical_fulltext_source(source: Any) -> str:
    """把内部/展示源名映射为 v2.8.1 合同枚举。"""
    text = str(source or "").strip()
    mapping = {
        "arXiv": "arXiv",
        "arxiv": "arXiv",
        "OA": "OA",
        "oa": "OA",
        "IOP": "IOP",
        "iop": "IOP",
        "BCMI": "BCMI",
        "bcmi": "BCMI",
        "Crossref": "Crossref",
        "Crossref-only": "Crossref",
        "crossref-only": "Crossref",
        "paywalled": "publisher_paywall",
        "EuropePMC": "OA",
        "S2": "none",
        "none": "none",
        "": "none",
    }
    return mapping.get(text, "none")


def _canonical_fulltext_status(text_status: Any, source: Any) -> str:
    """把 evidence 文本状态 + 全文源映射为互斥的失败状态。

    ``needs_review`` 可能是付费墙、只有 Crossref 元数据或其它原因；
    这里用全文源把它落到 ``paywalled`` / ``crossref_only`` / ``other``。
    """
    status = str(text_status or "")
    canonical_source = _canonical_fulltext_source(source)
    if status == "fulltext_located":
        return "located"
    if status in ("context_only", "not_cited", "reference_only"):
        return status
    if status == "needs_review":
        if canonical_source == "publisher_paywall":
            return "paywalled"
        if canonical_source == "Crossref":
            return "crossref_only"
        return "other"
    return "other"


def _fulltext_format(url: Any, raw_format: Any = "") -> str:
    value = str(raw_format or "").strip().lower()
    if value in ("pdf", "html"):
        return value
    text = str(url or "").lower()
    if not text:
        return ""
    if ".pdf" in text or "/pdf/" in text or text.endswith("/pdf"):
        return "pdf"
    if "arxiv.org/abs/" in text or "/html/" in text or "ar5iv" in text:
        return "html"
    return ""


def _row_fulltext_source(row: Dict[str, Any]) -> str:
    from sources.fulltext import classify_fulltext_source

    deep = row.get("deep_read") or {}
    url = str(
        row.get("fulltext_url")
        or deep.get("fulltext_url")
        or (row.get("version_reads") or [{}])[0].get("url")
        or ""
    )
    source = row.get("fulltext_source") or classify_fulltext_source(url)
    if source and source != "none":
        return str(source)
    doi = str((row.get("external_ids") or {}).get("doi") or "")
    arxiv = str((row.get("external_ids") or {}).get("arxiv") or "")
    if arxiv:
        return "arXiv"
    if any(doi.lower().startswith(prefix) for prefix in PAYWALLED_DOI_PREFIXES):
        return "paywalled"
    return "Crossref-only" if doi else "none"


def _write_fulltext_sources(out_dir: Path, config: Dict[str, Any]) -> Dict[str, Any]:
    """为每篇施引论文记录实际使用的全文源，并附 3 篇代表作的源可用性。"""
    from collections import Counter
    from sources.fulltext import classify_fulltext_source

    rows: List[Dict[str, Any]] = []
    seen_ids = set()
    for name in ("evidence_finding.json", "evidence_estimation.json"):
        path = out_dir / name
        if not path.exists():
            continue
        doc = _json_read(path)
        for row in doc.get("evidence_rows") or []:
            ref = row.get("citing_ref") or {}
            source = _row_fulltext_source(row)
            deep = row.get("deep_read") or {}
            evidence_id = row.get("evidence_id") or ""
            seen_ids.add(evidence_id)
            url = (
                row.get("fulltext_url")
                or deep.get("fulltext_url")
                or ((row.get("version_reads") or [{}])[0].get("url") or "")
            )
            text_status = row.get("text_status") or ""
            canonical_status = _canonical_fulltext_status(text_status, source)
            rows.append(
                {
                    "evidence_id": evidence_id,
                    "paper_group_id": ref.get("paper_group_id") or "",
                    "selected": True,
                    "work_key": row.get("work_key") or "",
                    "title": ref.get("title") or "",
                    "year": ref.get("year"),
                    "doi": (row.get("external_ids") or {}).get("doi") or "",
                    "source_set": row.get("source_set") or "",
                    "status": canonical_status,
                    "source": _canonical_fulltext_source(source),
                    "format": _fulltext_format(url, deep.get("fulltext_format")),
                    "url": url,
                    "fulltext_error": "",
                    # ---- v2.5 兼容字段（旧测试与 phaseC 报告仍读取） ----
                    "text_status": text_status,
                    "fulltext_source": source,
                    "fulltext_url": url,
                    "fulltext_format": deep.get("fulltext_format") or "",
                    "located": text_status == "fulltext_located",
                    "positive": row.get("polarity") == "positive",
                }
            )

    # 没有 evidence_row 的选中行（needs_review）也要列出，否则会漏报覆盖。
    screen_by_pgid: Dict[str, Dict[str, Any]] = {}
    screen_path = out_dir / "screen_rows.json"
    if screen_path.exists():
        for item in _json_read(screen_path).get("rows") or []:
            screen_by_pgid[str(item.get("paper_group_id") or "")] = item
    starts: Dict[str, Dict[str, Any]] = {}
    done: Dict[str, Dict[str, Any]] = {}
    log_path = out_dir / "run_log.jsonl"
    if log_path.exists():
        for line in log_path.read_text(encoding="utf-8").splitlines():
            try:
                event = json.loads(line)
            except Exception:  # noqa: BLE001
                continue
            eid = str(event.get("evidence_id") or "")
            if event.get("event") == "deep_read_start" and eid:
                starts[eid] = event
            elif event.get("event") == "deep_read_done" and eid:
                done[eid] = event
    for eid, start in starts.items():
        if eid in seen_ids:
            continue
        screen = screen_by_pgid.get(str(start.get("pgid") or "")) or {}
        doi = str(screen.get("doi") or "")
        source = "none"
        if any(doi.lower().startswith(prefix) for prefix in PAYWALLED_DOI_PREFIXES):
            source = "paywalled"
        elif doi:
            source = "Crossref-only"
        text_status = done.get(eid, {}).get("status") or "needs_review"
        rows.append(
            {
                "evidence_id": eid,
                "paper_group_id": start.get("pgid") or "",
                "selected": True,
                "work_key": start.get("work") or "",
                "title": screen.get("title") or "",
                "year": screen.get("year"),
                "doi": doi,
                "source_set": start.get("set") or "",
                "status": _canonical_fulltext_status(text_status, source),
                "source": _canonical_fulltext_source(source),
                "format": "",
                "url": "",
                "fulltext_error": str(done.get(eid, {}).get("blocked_at") or ""),
                # ---- v2.5 兼容字段 ----
                "text_status": text_status,
                "fulltext_source": source,
                "fulltext_url": "",
                "fulltext_format": "",
                "located": False,
                "positive": False,
            }
        )

    # evidence 行也补齐失败原因；run_log 是唯一出处，不在渲染器里猜。
    for row in rows:
        if not row.get("fulltext_error"):
            event = done.get(str(row.get("evidence_id") or "")) or {}
            if event.get("blocked_at"):
                row["fulltext_error"] = str(event["blocked_at"])
    distribution = Counter(row["fulltext_source"] for row in rows)
    source_distribution = Counter(row["source"] for row in rows)
    status_distribution = Counter(row["status"] for row in rows)

    probe_path = ROOT / "out" / "source_probe" / "zhengweilong_papers.json"
    probe_by_doi: Dict[str, Dict[str, Any]] = {}
    if probe_path.exists():
        probe = _json_read(probe_path)
        for paper in probe.get("papers") or []:
            probe_by_doi[str(paper.get("doi") or "").lower()] = paper

    works_sources: List[Dict[str, Any]] = []
    for work in config.get("seed_works") or []:
        doi = str(work.get("doi") or "").lower()
        probe = probe_by_doi.get(doi) or {}
        usable = []
        for item in probe.get("fulltext") or []:
            if item.get("verified_status") not in (200, "200"):
                continue
            source = classify_fulltext_source(item.get("url") or "")
            usable.append(
                {
                    "url": item.get("url") or "",
                    "source": source,
                    "format": item.get("format") or "pdf",
                    "access": item.get("access") or "open",
                }
            )
        if not usable:
            arxiv = str(work.get("arxiv") or "")
            publisher = (probe.get("publisher_landing") or {}).get("host") or ""
            doi_lower = doi.lower()
            if arxiv:
                usable.append(
                    {
                        "url": f"https://arxiv.org/abs/{arxiv}",
                        "source": "arXiv",
                        "format": "pdf",
                        "access": "open",
                    }
                )
            else:
                source = (
                    "paywalled"
                    if publisher in ("IEEE Xplore", "ACM DL")
                    or any(doi_lower.startswith(prefix) for prefix in PAYWALLED_DOI_PREFIXES)
                    else "Crossref-only"
                )
                usable.append(
                    {
                        "url": (probe.get("publisher_landing") or {}).get("url") or "",
                        "source": source,
                        "format": "none",
                        "access": "browser_or_subscription_only",
                    }
                )
        works_sources.append(
            {
                "work_key": work.get("work_key"),
                "title": work.get("title"),
                "doi": work.get("doi"),
                "venue": work.get("venue"),
                "citation_count": work.get("citation_count"),
                "type": work.get("type") or work.get("kind"),
                "sources": usable,
                "best_source": usable[0]["source"] if usable else "none",
            }
        )

    doc = {
        "schema_version": "2.8.1",
        "generated_at": _now(),
        "policy": (
            "只用合法 OA / 作者主页 / 出版社免费 PDF；IEEE Xplore、ACM DL、"
            "CNKI、万方、维普的付费/登录全文一律不抓，只记 paywalled / Crossref-only。"
        ),
        "works": works_sources,
        "citing_papers": rows,
        "citing_paper_source_distribution": dict(distribution),
        "citing_paper_canonical_source_distribution": dict(source_distribution),
        "citing_paper_status_distribution": dict(status_distribution),
        "summary": {
            "selected": len(rows),
            "citing_papers": len(rows),
            "located": status_distribution.get("located", 0),
            "positive": sum(1 for row in rows if row["positive"]),
            "paywalled": source_distribution.get("publisher_paywall", 0),
            "crossref_only": source_distribution.get("Crossref", 0),
            "context_only": status_distribution.get("context_only", 0),
            "not_cited": status_distribution.get("not_cited", 0),
            "reference_only": status_distribution.get("reference_only", 0),
            "paywalled_status": status_distribution.get("paywalled", 0),
            "crossref_only_status": status_distribution.get("crossref_only", 0),
            "other_status": status_distribution.get("other", 0),
            "sources": sorted(distribution),
            "canonical_sources": sorted(source_distribution),
            "statuses": sorted(status_distribution),
        },
    }
    _json_write(out_dir / "fulltext_sources.json", doc)
    return doc


def _log_event_counts(out_dir: Path) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    path = out_dir / "run_log.jsonl"
    if not path.exists():
        return counts
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line).get("event") or ""
        except Exception:  # noqa: BLE001
            continue
        counts[event] = counts.get(event, 0) + 1
    return counts


def _render_only(out_dir: Path) -> int:
    """只重渲染报告：不改 evidence / frames / screen_rows。

    第一次调用时把旧 ``report.md`` 备份为 ``report_legacy.md``，并保留
    ``report_pipeline.md``；之后重复调用不会覆盖历史备份。
    """
    if not out_dir.exists():
        print(f"错误：输出目录不存在：{out_dir}", file=sys.stderr)
        return 2
    config_path = out_dir / "config_auto.json"
    if not config_path.exists():
        print(f"错误：缺少 config_auto.json：{out_dir}", file=sys.stderr)
        return 2
    config = _json_read(config_path)
    if not (out_dir / "evidence_finding.json").exists():
        print(f"错误：缺少 evidence_finding.json：{out_dir}", file=sys.stderr)
        return 2

    report_path = out_dir / "report.md"
    if report_path.exists():
        text = report_path.read_text(encoding="utf-8")
        legacy_path = out_dir / "report_legacy.md"
        if not legacy_path.exists():
            legacy_path.write_text(text, encoding="utf-8")
        pipeline_path = out_dir / "report_pipeline.md"
        if not pipeline_path.exists():
            pipeline_path.write_text(text, encoding="utf-8")

    _write_fulltext_sources(out_dir, config)
    paths = write_reports(out_dir)
    manifest_path = out_dir / "run_manifest.json"
    manifest = _json_read(manifest_path) if manifest_path.exists() else {}
    print(
        json.dumps(
            {
                "status": "ok",
                "scholar": ((config.get("scholar") or {}).get("name")),
                "run_id": manifest.get("run_id"),
                "report_md": paths["report_md"],
                "report_html": paths["report_html"],
                "legacy": str(out_dir / "report_legacy.md"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="input-only：只给 scholar+scope，自动配置并跑 pipeline"
    )
    parser.add_argument("--input", help="input JSON（scholar + scope）")
    parser.add_argument("--out-dir", required=True)
    parser.add_argument("--offline", action="store_true", help="只用缓存，不联网")
    parser.add_argument("--config-only", action="store_true", help="只生成 config，不跑 pipeline")
    parser.add_argument(
        "--identity-budget",
        type=int,
        default=24,
        help="共同作者核验额外允许的公开网页请求数，0 仅使用本地资料",
    )
    parser.add_argument(
        "--render-only",
        action="store_true",
        help="不跑 pipeline，只用 out-dir 已有 JSON 重渲染 report.md/report.html",
    )
    parser.add_argument("--cache-dir", default="cache")
    parser.add_argument("--demo-cache", default="../scholar_cite_agent_v2/cache")
    parser.add_argument(
        "--cache-ttl-days",
        type=float,
        default=None,
        help="缓存最长有效期（天）；0=永不过期；也可用环境变量 CITATION_CACHE_TTL_DAYS",
    )
    parser.add_argument(
        "--refresh-cache",
        action="store_true",
        help="跳过已有缓存强制重新抓取；也可用环境变量 CITATION_REFRESH_CACHE=1",
    )
    args = parser.parse_args(argv)
    if args.cache_ttl_days is not None:
        os.environ["CITATION_CACHE_TTL_DAYS"] = str(args.cache_ttl_days)
    if args.refresh_cache:
        os.environ["CITATION_REFRESH_CACHE"] = "1"

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir

    if args.render_only:
        return _render_only(out_dir)

    if not args.input:
        parser.error("--input 必填；只有 --render-only 可以省略")

    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = ROOT / input_path

    code, result = generate(
        input_path=input_path,
        out_dir=out_dir,
        cache_dir=args.cache_dir,
        demo_cache=args.demo_cache,
        offline=args.offline,
    )
    if code != 0 or args.config_only:
        return code

    config = result or {}
    pipeline_exit = run_pipeline(
        out_dir / "config_auto.json", out_dir, offline=args.offline
    )
    input_doc, input_meta = load_input(input_path)
    identity = _json_read(out_dir / "identity.json")
    summary = _summarize_run(
        input_doc=input_doc,
        input_meta=input_meta,
        identity=identity,
        works_report=config.get("bootstrap", {}).get("works") or {},
        config=config,
        out_dir=out_dir,
        pipeline_exit=pipeline_exit,
    )
    _json_write(out_dir / "phaseA_summary.json", summary)
    is_phasec = bool((config.get("scholar") or {}).get("s2_author_id"))
    if is_phasec:
        _json_write(out_dir / "phaseC_summary.json", summary)

    # 保留 pipeline 原始报告；标准报告由统一渲染器重写。
    report_path = out_dir / "report.md"
    if report_path.exists():
        (out_dir / "report_pipeline.md").write_text(
            report_path.read_text(encoding="utf-8"), encoding="utf-8"
        )
    _write_fulltext_sources(out_dir, config)
    if pipeline_exit == 0:
        from prestige.recheck import Sources, verify, DEFAULT_CACHE
        verify(
            out_dir,
            Sources(DEFAULT_CACHE, args.offline, args.identity_budget),
            use_roster=False,
        )
    write_reports(out_dir)
    print(
        json.dumps(
            {
                "status": "ok" if pipeline_exit == 0 else "pipeline_failed",
                "scholar": summary["scholar"]["name"],
                "config": str(out_dir / "config_auto.json"),
                "works": summary["auto_generated"]["works"],
                "manual_config_items": summary["manual_config_items"],
                "pipeline": summary["pipeline"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return pipeline_exit


if __name__ == "__main__":
    raise SystemExit(main())
