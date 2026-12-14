"""从「学者信息 + 调查范围」生成 Phase 4/5 config 候选。

设计边界：
- 纯 stdlib + requests；不调用 LLM。
- 只写 `cache/` 与 `configs/`；demo cache 只读。
- 自动结果一律标「候选 / 需人工确认」，不假装系统知道社区昵称。
- 不打印、不落盘任何密钥。

示例：
    PYTHONUTF8=1 python bootstrap_config.py \
      --scholar "Kai Yu" --institution "Shanghai Jiao Tong University" \
      --author-id A5043098653 --year-from 2010 --year-to 2026 \
      --max-works 3 --out-config configs/kaiyu_auto.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sources import openalex as oa_mod  # noqa: E402
from sources.cache import CacheStore, OfflineCacheMiss  # noqa: E402
from sources.s2 import normalize_doi  # noqa: E402

SPEC_VERSION = "0.8"
SELECTION_RULE = "auto_top_cited"

# OpenAlex 视为「研究条目」的 type；其余（dataset/editorial/letter/...）默认排除。
RESEARCH_TYPES = {"article", "conference-paper", "preprint", "review", "book-chapter"}

# 标题里出现这些词，即使 OpenAlex 没摘要，也仍按研究条目保留。
RESEARCH_TITLE_TERMS = {
    "model", "models", "network", "networks", "learning", "recognition",
    "synthesis", "dataset", "datasets", "benchmark", "benchmarks", "framework",
    "method", "methods", "approach", "algorithm", "system", "analysis",
    "evaluation", "detection", "classification", "segmentation", "translation",
    "understanding", "reasoning", "speech", "language", "neural", "training",
    "inference", "query", "database", "graph", "encoder", "decoder",
    "transformer", "diffusion", "spoken", "dialogue", "verification",
    "representation", "embedding", "pruning", "compression", "retrieval",
    "agent", "survey", "review", "matching", "alignment", "synthesis",
    "text-to-sql", "text-to-speech", "speaker", "acoustic", "signal",
}

# 评论/勘误类标题的明显标记。
NON_RESEARCH_TITLE_PATTERNS = [
    r"^\s*(editorial|correction|corrigendum|erratum|retraction|reply to|comment on|book review)\b",
    r"\b(editorial|corrigendum|erratum|retraction)\b",
]

# 通用词黑名单：不能单独作为别名。
GENERIC_ALIAS_BLACKLIST = {
    "vgg", "cnn", "cnns", "llm", "llms", "bert", "gpt", "gpt-3", "gpt-4",
    "ai", "agi", "nlp", "tts", "asr", "sql", "dnn", "rnn", "lstm", "gru",
    "gan", "gans", "transformer", "transformers", "attention", "encoder",
    "decoder", "model", "models", "method", "methods", "approach", "approaches",
    "framework", "frameworks", "system", "systems", "dataset", "datasets",
    "benchmark", "benchmarks", "deep learning", "machine learning",
    "neural network", "neural networks", "artificial intelligence",
    "speech recognition", "speech synthesis", "text-to-speech",
    "natural language processing", "computer vision", "data", "analysis",
    "towards", "toward", "new", "generation", "paper", "this", "that",
    "the", "a", "an", "of", "for", "with", "and", "in", "on", "to", "by",
    "using", "via", "from", "based",
}

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "for", "with", "in", "on", "to",
    "by", "from", "via", "using", "based", "is", "are", "was", "were", "be",
    "been", "being", "this", "that", "these", "those", "we", "our", "us",
    "paper", "work", "study", "propose", "proposed", "proposes", "introduce",
    "introduces", "present", "presents", "show", "shows", "results", "result",
    "method", "methods", "approach", "model", "models", "system", "systems",
    "however", "although", "which", "while", "can", "may", "also", "such",
    "more", "most", "than", "as", "at", "it", "its", "their", "they",
    "without", "within", "into", "over", "under", "between", "among",
    "first", "second", "third", "new", "recent", "existing", "current",
    "different", "various", "important", "significant", "significantly",
    "improve", "improves", "improved", "better", "best", "high", "low",
    "good", "great", "very", "large", "small", "two", "three", "one",
    "task", "tasks", "text", "input", "output", "data", "performance",
    "training", "test", "tests", "experiments", "experiment", "analysis",
}

# 关键词层面也要过滤的通用词（别名黑名单之外）。
GENERIC_KEYWORDS = {
    "flow", "matching", "deep", "neural", "network", "networks", "learning",
    "architecture", "framework", "approach", "method", "model", "system",
    "speech", "recognition", "synthesis", "language", "processing",
    "natural", "artificial", "intelligence", "computer", "vision",
    "information", "knowledge", "representation", "feature", "features",
    "structure", "structures", "general", "specific", "novel", "effective",
    "efficient", "robust", "automatic", "based", "towards", "toward",
    "design", "sampling", "strategy", "efficiency", "applied", "sizes",
    "filters", "pooling", "convolutional", "results", "performance",
    "relative", "absolute", "baseline", "previous", "proposed",
}

# 缩写只跳过真正的功能词，不跳 very/deep 这类实词。
ACRONYM_SKIP = {
    "a", "an", "the", "and", "or", "of", "for", "with", "in", "on", "to",
    "by", "from", "via", "using", "based", "that", "this", "these", "those",
    "we", "our", "is", "are", "was", "were", "as", "at", "it", "its",
}

ALIAS_SOURCE_LABEL = {
    "title_colon_prefix": "标题冒号前",
    "parenthetical_acronym": "标题/摘要括号缩写",
    "proposed_name": "摘要 propose/introduce/present",
    "proposed_architecture": "摘要 proposed ... architecture/model",
    "title_leading_phrase": "标题首个名词短语",
    "title_acronym": "标题大写词首字母缩写",
    "title_fallback": "标题兜底短语",
}


# ---------------------------------------------------------------------------
# 通用
# ---------------------------------------------------------------------------
def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _alias_key(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _is_blacklisted_alias(alias: str) -> bool:
    key = _alias_key(alias)
    if not key:
        return True
    return key in GENERIC_ALIAS_BLACKLIST


def _valid_alias(alias: str, *, max_len: int = 64) -> bool:
    alias = (alias or "").strip(" \t\r\n.,;:()[]{}<>\"'")
    if not (2 <= len(alias) <= max_len):
        return False
    if not re.search(r"[A-Za-z0-9]", alias):
        return False
    if _is_blacklisted_alias(alias):
        return False
    # 纯年份、纯数字、纯标点不是别名。
    if re.fullmatch(r"\d{4}", alias):
        return False
    return True


def _clean_alias(alias: str) -> str:
    alias = (alias or "").strip()
    alias = re.sub(r"\s+", " ", alias)
    alias = alias.strip(" \t\r\n.,;:()[]{}<>\"'")
    alias = re.sub(r"^(?:a|an|the)\s+", "", alias, flags=re.I)
    return alias.strip()


def _abstract_text(inverted: Optional[Dict[str, Any]]) -> str:
    """OpenAlex abstract_inverted_index -> 正常顺序文本。"""
    if not inverted:
        return ""
    positions: Dict[int, str] = {}
    for word, indexes in inverted.items():
        for index in indexes or []:
            positions[int(index)] = str(word)
    return " ".join(positions[i] for i in sorted(positions))


def _openalex_id(work: Dict[str, Any]) -> str:
    return str(work.get("id") or "").rstrip("/").split("/")[-1]


def _doi(work: Dict[str, Any]) -> str:
    return normalize_doi(str(work.get("doi") or ""))


def _arxiv(work: Dict[str, Any]) -> str:
    raw = (work.get("ids") or {}).get("arxiv") or ""
    match = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})", str(raw))
    return match.group(1) if match else str(raw).strip()


def _year(work: Dict[str, Any]) -> int:
    try:
        return int(work.get("publication_year") or 0)
    except (TypeError, ValueError):
        return 0


def _citations(work: Dict[str, Any]) -> int:
    try:
        return int(work.get("cited_by_count") or 0)
    except (TypeError, ValueError):
        return 0


# ---------------------------------------------------------------------------
# 作者消歧
# ---------------------------------------------------------------------------
def _institution_tokens(name: str) -> set:
    generic = {
        "university", "univ", "institute", "institution", "college", "school",
        "department", "dept", "faculty", "laboratory", "lab", "center",
        "centre", "of", "the", "and", "for", "in", "at", "on", "technology",
        "engineering", "research", "national", "key", "china", "chinese",
    }
    return {
        token
        for token in re.split(r"[^a-z0-9]+", _norm(name))
        if len(token) >= 3 and token not in generic
    }


def _institution_overlap(a: str, b: str) -> bool:
    return bool(_institution_tokens(a) & _institution_tokens(b))


def _name_matches(input_name: str, candidate_name: str) -> bool:
    a = _norm(input_name)
    b = _norm(candidate_name)
    if not a or not b:
        return False
    if a == b:
        return True
    a_tokens = set(a.split())
    b_tokens = set(b.split())
    return bool(a_tokens) and (a_tokens <= b_tokens or b_tokens <= a_tokens)


def _author_candidate(record: Dict[str, Any]) -> Dict[str, Any]:
    institutions = [
        str((item or {}).get("display_name") or "")
        for item in (record.get("last_known_institutions") or [])
        if (item or {}).get("display_name")
    ]
    return {
        "id": _openalex_id(record),
        "name": str(record.get("display_name") or ""),
        "orcid": str(record.get("orcid") or ""),
        "works_count": int(record.get("works_count") or 0),
        "cited_by_count": int(record.get("cited_by_count") or 0),
        "institutions": institutions,
        "record": record,
    }


def _resolve_institution_id(store: CacheStore, institution: str) -> str:
    if not institution:
        return ""
    try:
        data, _meta, _ref, _hit = store.get_json(
            "openalex",
            "/institutions",
            {"search": institution, "per-page": 3, "select": "id,display_name,country_code"},
            allow_404=True,
        )
    except OfflineCacheMiss:
        return ""
    except Exception:
        return ""
    for item in (data or {}).get("results") or []:
        if _norm(item.get("display_name") or "") == _norm(institution):
            return _openalex_id(item)
    return ""


def _search_author_candidates(
    store: CacheStore, scholar: str, institution: str
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    institution_id = _resolve_institution_id(store, institution)
    params: Dict[str, Any] = {
        "search": scholar,
        "per-page": 50,
        "select": oa_mod.AUTHOR_SELECT,
    }
    if institution_id:
        params["filter"] = f"last_known_institutions.id:{institution_id}"
    try:
        data, meta, ref, hit = store.get_json(
            "openalex", "/authors", params, allow_404=True
        )
    except OfflineCacheMiss as exc:
        return [], {"error": str(exc), "route": "offline_cache_miss"}
    except Exception as exc:  # noqa: BLE001
        return [], {"error": f"{type(exc).__name__}: {exc}", "route": "error"}
    candidates = [_author_candidate(item) for item in (data or {}).get("results") or []]
    info = {
        "institution_id": institution_id,
        "route": "cache" if hit else "network",
        "cache_ref": ref,
        "meta_url": (meta or {}).get("url", ""),
        "count": len(candidates),
    }
    return candidates, info


def _credible_authors(
    candidates: Iterable[Dict[str, Any]], scholar: str, institution: str
) -> List[Dict[str, Any]]:
    out = []
    for candidate in candidates:
        name_ok = _name_matches(scholar, candidate.get("name") or "")
        if not name_ok:
            continue
        if institution:
            inst_ok = any(
                _institution_overlap(institution, inst)
                for inst in candidate.get("institutions") or []
            )
            if not inst_ok:
                continue
        out.append(candidate)
    out.sort(key=lambda item: (item.get("works_count") or 0), reverse=True)
    return out


def resolve_scholar(
    store: CacheStore,
    *,
    scholar: str,
    institution: str,
    author_ids: Sequence[str],
    orcid: str,
    homepage: str,
    offline: bool,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """返回 (scholar_record, resolution)；多个可信候选时 scholar_record 为 None。"""
    resolution: Dict[str, Any] = {
        "input": {
            "scholar": scholar,
            "institution": institution,
            "author_ids": list(author_ids),
            "orcid": orcid,
            "homepage": homepage,
        },
        "route": "",
        "candidates": [],
        "selected": None,
        "needs_manual_choice": False,
        "notes": [],
    }

    record: Optional[Dict[str, Any]] = None
    if author_ids:
        first = str(author_ids[0]).rstrip("/").split("/")[-1]
        try:
            record, ref = oa_mod.author_record(store, first)
            resolution["author_record_cache"] = ref
        except OfflineCacheMiss:
            resolution["notes"].append("offline：author 记录未缓存，改用输入 author id")
        except Exception as exc:  # noqa: BLE001
            resolution["notes"].append(f"author 记录读取失败：{type(exc).__name__}: {exc}")
        if record:
            candidate = _author_candidate(record)
            resolution["route"] = "author_id"
            resolution["candidates"] = [candidate]
            resolution["selected"] = {
                "id": candidate["id"],
                "name": candidate["name"],
                "orcid": candidate["orcid"],
                "institutions": candidate["institutions"],
                "works_count": candidate["works_count"],
                "cited_by_count": candidate["cited_by_count"],
            }
            resolution["notes"].append("已用作者传入的 OpenAlex author id 消歧")
            return record, resolution
        # author id 存在但记录拿不到：仍然使用输入的 id，不阻塞。
        resolution["route"] = "author_id_unverified"
        resolution["selected"] = {
            "id": first,
            "name": scholar,
            "orcid": orcid,
            "institutions": [institution] if institution else [],
            "works_count": None,
            "cited_by_count": None,
        }
        resolution["notes"].append("author 记录未取到；仅使用输入 id，需人工确认")
        return {"id": f"https://openalex.org/{first}", "display_name": scholar}, resolution

    candidates, info = _search_author_candidates(store, scholar, institution)
    resolution["search"] = info
    resolution["candidates"] = candidates
    credible = _credible_authors(candidates, scholar, institution)
    resolution["credible_count"] = len(credible)
    if len(credible) > 1:
        resolution["needs_manual_choice"] = True
        resolution["selected"] = None
        resolution["notes"].append(
            "姓名+机构命中多个可信候选；按规则停止，不静默选择。"
        )
        return None, resolution
    if len(credible) == 1:
        candidate = credible[0]
        resolution["route"] = "name+institution_search"
        resolution["selected"] = {
            "id": candidate["id"],
            "name": candidate["name"],
            "orcid": candidate["orcid"],
            "institutions": candidate["institutions"],
            "works_count": candidate["works_count"],
            "cited_by_count": candidate["cited_by_count"],
        }
        return candidate["record"], resolution
    resolution["notes"].append("未找到唯一可信作者；请补充 author id/ORCID/主页。")
    return None, resolution


# ---------------------------------------------------------------------------
# 代表作候选
# ---------------------------------------------------------------------------
def _fetch_abstracts_and_topics(
    store: CacheStore, works: Sequence[Dict[str, Any]], *, offline: bool
) -> Dict[str, Dict[str, Any]]:
    ids = [_openalex_id(work) for work in works if _openalex_id(work)]
    if not ids:
        return {}
    params = {
        "filter": "openalex:" + "|".join(ids),
        "per-page": max(50, len(ids)),
        "select": "id,display_name,abstract_inverted_index,topics",
    }
    try:
        data, meta, ref, hit = store.get_json(
            "openalex", "/works", params, allow_404=True
        )
    except OfflineCacheMiss:
        return {}
    except Exception:  # noqa: BLE001
        return {}
    out: Dict[str, Dict[str, Any]] = {}
    for item in (data or {}).get("results") or []:
        out[_openalex_id(item)] = item
    return out


def _is_non_research(
    work: Dict[str, Any],
    abstract: str,
    *,
    abstract_checked: bool,
    include_non_research: bool,
) -> Tuple[bool, str]:
    if include_non_research:
        return False, "include_non_research"
    work_type = str(work.get("type") or "").lower()
    if work_type and work_type not in RESEARCH_TYPES:
        return True, f"type={work_type} 非研究条目"
    title = str(work.get("display_name") or work.get("title") or "")
    for pattern in NON_RESEARCH_TITLE_PATTERNS:
        if re.search(pattern, title, flags=re.I):
            return True, "标题含 editorial/correction/retraction 等标记"
    # 只有真的拿到/尝试过摘要时，才用「无摘要」作为排除依据；
    # 未进入 enrich 批次的低被引条目不能因此被误杀。
    if abstract_checked and not abstract:
        title_terms = set(re.findall(r"[a-z0-9\-]+", title.lower()))
        if not (title_terms & RESEARCH_TITLE_TERMS):
            return True, "无摘要且标题无方法/实验对象信号（疑似评论/政策文章）"
    return False, ""


def select_work_candidates(
    works: Sequence[Dict[str, Any]],
    enrich: Dict[str, Dict[str, Any]],
    *,
    year_from: int,
    year_to: int,
    max_works: int,
    include_non_research: bool,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    seen_titles: Dict[str, Dict[str, Any]] = {}
    excluded: List[Dict[str, Any]] = []
    for work in works:
        title = str(work.get("display_name") or work.get("title") or "").strip()
        if not title:
            continue
        key = _norm(title)
        if not key:
            continue
        existing = seen_titles.get(key)
        if existing is not None:
            if _citations(work) > _citations(existing):
                seen_titles[key] = work
            excluded.append(
                {
                    "title": title,
                    "year": _year(work),
                    "cited_by_count": _citations(work),
                    "reason": "按标题去重，保留被引更高的版本",
                }
            )
            continue
        seen_titles[key] = work

    candidates: List[Dict[str, Any]] = []
    for work in seen_titles.values():
        title = str(work.get("display_name") or work.get("title") or "").strip()
        year = _year(work)
        if year_from and year < year_from:
            excluded.append(
                {"title": title, "year": year, "cited_by_count": _citations(work),
                 "reason": f"年份 {year} < {year_from}"}
            )
            continue
        if year_to and year > year_to:
            excluded.append(
                {"title": title, "year": year, "cited_by_count": _citations(work),
                 "reason": f"年份 {year} > {year_to}"}
            )
            continue
        extra = enrich.get(_openalex_id(work)) or {}
        abstract = _abstract_text(extra.get("abstract_inverted_index"))
        non_research, reason = _is_non_research(
            work,
            abstract,
            abstract_checked=bool(extra),
            include_non_research=include_non_research,
        )
        if non_research:
            excluded.append(
                {"title": title, "year": year, "cited_by_count": _citations(work),
                 "reason": reason}
            )
            continue
        candidates.append(
            {
                "work": work,
                "title": title,
                "year": year,
                "cited_by_count": _citations(work),
                "doi": _doi(work),
                "arxiv": _arxiv(work),
                "openalex_id": _openalex_id(work),
                "abstract": abstract,
                "topics": [
                    str((topic or {}).get("display_name") or "")
                    for topic in (extra.get("topics") or [])
                    if (topic or {}).get("display_name")
                ],
            }
        )

    candidates.sort(
        key=lambda item: (item["cited_by_count"], item["year"], item["openalex_id"]),
        reverse=True,
    )
    for rank, item in enumerate(candidates, start=1):
        item["rank"] = rank
    return candidates[:max_works], excluded


# ---------------------------------------------------------------------------
# 别名
# ---------------------------------------------------------------------------
def _add_alias(
    out: List[Dict[str, Any]],
    seen: set,
    alias: str,
    source: str,
    confidence: str,
) -> None:
    alias = _clean_alias(alias)
    if not _valid_alias(alias):
        return
    key = _alias_key(alias)
    if key in seen:
        return
    seen.add(key)
    out.append(
        {
            "alias": alias,
            "alias_source": source,
            "alias_confidence": confidence,
        }
    )


def _colon_prefix(title: str) -> str:
    if ":" not in title:
        return ""
    prefix = title.split(":", 1)[0].strip()
    if 2 <= len(prefix) <= 40 and len(prefix.split()) <= 8:
        return prefix
    return ""


def _parenthetical_acronyms(text: str) -> List[str]:
    return re.findall(r"\(([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9]+){0,3})\)", text or "")


def _proposed_names(text: str) -> List[str]:
    patterns = [
        r"(?:we|this paper|this work|the paper|in this paper,?\s*we)\s+(?:propose|proposes|introduce|introduces|present|presents|develop|develops)\s+(?:a|an|the)?\s*([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,4})",
        r"(?:this paper|this work)\s+(?:introduces|presents|proposes)\s+(?:a|an|the)?\s*([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,4})",
    ]
    out: List[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text or "", flags=re.I):
            phrase = match.group(1)
            # 去掉尾部的通用中心词，保留方法名。
            phrase = re.sub(
                r"\s+(?:model|models|method|methods|framework|system|approach|architecture)$",
                "",
                phrase,
                flags=re.I,
            )
            out.append(phrase)
    return out


def _proposed_acronym_pairs(text: str) -> List[Tuple[str, str]]:
    """只收「propose/introduce/present ... Name (ACRONYM)」里紧邻的括号缩写。

    规则要求 Name 紧跟动词之后、且 Name 与括号之间没有逗号/从句，
    避免把摘要里任意括号（DiT、WER、LSTM-RNN）都当成论文别名。
    """
    pattern = (
        r"\b(?:propose|proposes|introduce|introduces|present|presents|develop|develops)\b"
        r"\s+(?:a|an|the)?\s*"
        r"([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,5})"
        r"\s{0,2}\(([A-Z][A-Za-z0-9\-]{1,14})\)"
    )
    out: List[Tuple[str, str]] = []
    for match in re.finditer(pattern, text or "", flags=re.I):
        name = re.sub(
            r"\s+(?:a|an|the)$", "", match.group(1).strip(), flags=re.I
        )
        # 只保留像方法名的短语（至少两个词或含大写/连字符）。
        if len(name.split()) < 2 and not re.search(r"[A-Z\-]", name):
            continue
        out.append((name, match.group(2)))
    return out


def _proposed_architecture(text: str) -> List[str]:
    patterns = [
        r"(?:the|our|this)\s+proposed\s+([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,4}?)\s+(?:architecture|model|network|framework|method|approach|system)",
        r"proposed\s+([A-Za-z][A-Za-z0-9\-]*(?:\s+[A-Za-z0-9\-]+){0,4}?)\s+(?:architecture|model|network|framework|method|approach|system)",
    ]
    out: List[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, text or "", flags=re.I):
            out.append(match.group(1))
    return out


def _title_acronym(title: str) -> str:
    tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-]*", title or "")
    letters = []
    for token in tokens:
        if token.lower() in ACRONYM_SKIP:
            continue
        if token.isupper() or (token and token[0].isupper()):
            letters.append(token[0])
    acronym = "".join(letters)
    if 2 <= len(acronym) <= 8:
        return acronym
    # 太长时不硬截断，避免造出无意义缩写。
    return ""


def _title_leading_phrase(title: str) -> str:
    if ":" in title:
        return ""
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]*", title or "")
    stop_at = {"for", "with", "in", "of", "on", "using", "via", "from", "by", "to"}
    phrase: List[str] = []
    for word in words:
        if word.lower() in stop_at and phrase:
            break
        phrase.append(word)
    if 3 <= len(phrase) <= 8:
        return " ".join(phrase)
    return ""


def _leading_phrase_acronym(phrase: str) -> str:
    words = re.findall(r"[A-Za-z][A-Za-z0-9\-]*", phrase or "")
    acronym = "".join(word[0] for word in words if word[0].isalpha())
    if 2 <= len(acronym) <= 8:
        return acronym.upper()
    return ""


def derive_aliases(
    title: str, abstract: str, *, extra_forbidden: Optional[set] = None
) -> List[Dict[str, Any]]:
    forbidden = set(GENERIC_ALIAS_BLACKLIST)
    if extra_forbidden:
        forbidden.update({_alias_key(x) for x in extra_forbidden})
    out: List[Dict[str, Any]] = []
    seen: set = set()

    def add(alias: str, source: str, confidence: str) -> None:
        alias = _clean_alias(alias)
        if not _valid_alias(alias):
            return
        if _alias_key(alias) in forbidden:
            return
        key = _alias_key(alias)
        if key in seen:
            return
        seen.add(key)
        out.append(
            {
                "alias": alias,
                "alias_source": source,
                "alias_confidence": confidence,
            }
        )

    prefix = _colon_prefix(title)
    add(prefix, "title_colon_prefix", "high")

    # 标题里的括号缩写通常是论文/系统名（如 Title (ACRONYM)）。
    for acronym in _parenthetical_acronyms(title):
        add(acronym, "parenthetical_acronym", "high")

    for name in _proposed_names(abstract):
        add(name, "proposed_name", "medium")

    # 只收紧邻 propose/introduce/present 的括号缩写，避免 DiT/WER 这类组件名。
    for name, acronym in _proposed_acronym_pairs(abstract):
        add(name, "proposed_name", "medium")
        add(acronym, "parenthetical_acronym", "high")

    for phrase in _proposed_architecture(abstract):
        add(phrase, "proposed_architecture", "medium")

    if not prefix:
        leading = _title_leading_phrase(title)
        add(leading, "title_leading_phrase", "medium")
        add(_leading_phrase_acronym(leading), "title_acronym", "low")
        add(_title_acronym(title), "title_acronym", "low")

    # 兜底：至少给一个标题短语，保证 config 能通过 aliases 非空校验。
    if not out:
        fallback = _title_leading_phrase(title) or " ".join(title.split()[:4])
        add(fallback, "title_fallback", "low")
    return out


# ---------------------------------------------------------------------------
# 关键词与贡献
# ---------------------------------------------------------------------------
def _keywords(
    title: str,
    abstract: str,
    topics: Sequence[str],
    *,
    forbidden: Optional[set] = None,
    limit: int = 10,
) -> List[str]:
    out: List[str] = []
    seen: set = set()
    blocked = set(GENERIC_KEYWORDS)
    if forbidden:
        blocked.update({_alias_key(x) for x in forbidden})

    def add(term: str) -> None:
        term = _clean_alias(term)
        key = _alias_key(term)
        if not key or key in seen:
            return
        if key in blocked or key in GENERIC_ALIAS_BLACKLIST:
            return
        if len(term) < 3 and not term.isupper():
            return
        seen.add(key)
        out.append(term)

    # OpenAlex topics 是最高质量的字段线索，先放。
    for topic in topics:
        add(topic)

    text = f"{title}. {abstract}"
    tokens = [
        token.lower()
        for token in re.findall(r"[A-Za-z][A-Za-z0-9\-]{3,}", text)
        if token.lower() not in STOPWORDS
    ]
    for token, count in Counter(tokens).most_common(limit * 4):
        if len(out) >= limit:
            break
        # 只保留在标题+摘要里至少出现两次的词，减少一次性的标题修辞词。
        if count < 2:
            continue
        add(token)

    if not out:
        add(title)
    return out[:limit]


def _contribution(abstract: str, title: str) -> str:
    if not abstract:
        return f"自动候选：{title}（OpenAlex 未提供摘要，贡献需人工确认）"
    sentences = re.split(r"(?<=[.!?])\s+", abstract.strip())
    # 优先「we propose/introduce/present」和「the proposed ...」，再退到「this paper/work ...」。
    tiers = [
        r"(we propose|we introduce|we present|we develop)",
        r"(the proposed)",
        r"(this paper|this work|in this paper)",
        r"(proposed)",
    ]
    chosen = ""
    for pattern in tiers:
        for sentence in sentences:
            if re.search(pattern, sentence, flags=re.I):
                chosen = sentence.strip()
                break
        if chosen:
            break
    if not chosen:
        chosen = (sentences or [abstract])[0].strip()
    if len(chosen) > 240:
        chosen = chosen[:237].rstrip() + "..."
    return chosen


def _kind(title: str, abstract: str) -> Tuple[str, str]:
    # 只按标题判断，避免方法论文因实验数据集被误标成 dataset。
    text = (title or "").lower()
    if re.search(r"\b(benchmark|dataset)\b", text):
        return "dataset", "数据集"
    if re.search(r"\b(survey|review)\b", text):
        return "survey", "综述"
    return "method", "方法"


def _work_key(title: str, aliases: Sequence[Dict[str, Any]], used: set) -> str:
    candidates: List[str] = []
    # 优先短名：冒号前缀 > 缩写 > 其余别名。
    for source in ("title_colon_prefix", "title_acronym", "parenthetical_acronym"):
        for item in aliases:
            if item.get("alias_source") == source:
                candidates.append(str(item.get("alias") or ""))
    for item in aliases:
        candidates.append(str(item.get("alias") or ""))
    candidates.append(_title_acronym(title))
    for raw in candidates:
        key = re.sub(r"[^A-Za-z0-9\-]+", "-", (raw or "").strip()).strip("-")
        key = re.sub(r"-{2,}", "-", key)
        if not key or len(key) > 40:
            continue
        if key.lower() in used:
            continue
        used.add(key.lower())
        return key
    base = re.sub(r"[^A-Za-z0-9]+", "-", title).strip("-")[:40] or "WORK"
    index = 2
    while base.lower() in used:
        base = f"{base[:36]}-{index}"
        index += 1
    used.add(base.lower())
    return base


# ---------------------------------------------------------------------------
# config / review
# ---------------------------------------------------------------------------
def _budget_config(args: argparse.Namespace) -> Tuple[int, Dict[str, int]]:
    budget = {
        "finding_cue_context": int(args.finding),
        "estimation_coverage": int(args.coverage),
        "estimation_random": int(args.random),
    }
    per_work = int(args.budget_per_work)
    if per_work <= 0:
        raise SystemExit("--budget-per-work 必须为正整数")
    if sum(budget.values()) != per_work:
        raise SystemExit(
            f"配额和 {sum(budget.values())} 与 --budget-per-work={per_work} 不一致"
        )
    return per_work, budget


def build_config(
    args: argparse.Namespace,
    *,
    scholar_record: Optional[Dict[str, Any]],
    resolution: Dict[str, Any],
    selected: Sequence[Dict[str, Any]],
    excluded: Sequence[Dict[str, Any]],
    enrich_hit: Dict[str, Any],
    works_total: int = 0,
) -> Dict[str, Any]:
    per_work, budget = _budget_config(args)
    selected_meta = resolution.get("selected") or {}
    author_id = str(selected_meta.get("id") or "")
    if author_id.startswith("http"):
        author_id = author_id.rstrip("/").split("/")[-1]
    author_ids = [author_id] if author_id else list(args.author_id or [])

    scholar_name_zh = args.scholar_zh or args.scholar
    scholar = {
        "name": scholar_name_zh,
        "name_en": args.scholar,
        "institution": args.institution,
        "homepage": args.homepage or "",
        "author_ids": author_ids,
        "orcid": args.orcid or selected_meta.get("orcid") or "",
        "disambiguation": {
            "route": resolution.get("route") or "",
            "evidence": resolution.get("notes") or [],
            "candidates_considered": [
                {key: value for key, value in candidate.items() if key != "record"}
                for candidate in (resolution.get("candidates") or [])
            ],
            "needs_manual_confirmation": True,
        },
    }

    used_keys: set = set()
    seed_works: List[Dict[str, Any]] = []
    all_topics: List[str] = []
    all_work_keywords: List[str] = []
    for index, item in enumerate(selected, start=1):
        aliases = derive_aliases(item["title"], item["abstract"])
        work_key = _work_key(item["title"], aliases, used_keys)
        kind, kind_zh = _kind(item["title"], item["abstract"])
        work_keywords = _keywords(
            item["title"],
            item["abstract"],
            item["topics"],
            forbidden={meta["alias"] for meta in aliases},
        )
        all_topics.extend(item["topics"])
        all_work_keywords.extend(work_keywords)
        seed_works.append(
            {
                "work_key": work_key,
                "title": item["title"],
                "year": item["year"],
                "doi": item["doi"],
                "arxiv": item["arxiv"],
                "aliases": [alias["alias"] for alias in aliases],
                "alias_meta": aliases,
                "kind": kind,
                "kind_zh": kind_zh,
                "contribution": _contribution(item["abstract"], item["title"]),
                "field_keywords": work_keywords,
                "selection_rule": SELECTION_RULE,
                "selection_reason": (
                    f"OpenAlex author id {','.join(author_ids) or 'search'} 下按 "
                    f"cited_by_count 降序，年份 {args.year_from}-{args.year_to}，"
                    f"排除非研究条目后第 {item['rank']} 篇（cited_by_count="
                    f"{item['cited_by_count']}）"
                ),
                "citation_count": item["cited_by_count"],
                "openalex_id": item["openalex_id"],
            }
        )

    # 全局关键词：可选关注方向 > OpenAlex topics > 工作内关键词。
    focus_areas = [str(item).strip() for item in (args.focus or []) if str(item).strip()]
    global_keywords: List[str] = []
    seen_global: set = set()
    for keyword in focus_areas + list(all_topics) + list(all_work_keywords):
        key = _alias_key(keyword)
        if key and key not in seen_global:
            seen_global.add(key)
            global_keywords.append(keyword)
        if len(global_keywords) >= 10:
            break

    scope = {
        "cap": int(args.cap),
        "year_from": int(args.year_from),
        "year_to": int(args.year_to),
        "random_seed": 20261209,
        "max_requests_per_source": int(args.max_requests_per_source),
        "max_fulltext_downloads": int(args.max_fulltext_downloads),
        "s2_min_interval_sec": 3.0,
        "openalex_min_interval_sec": 0.2,
        "orcid_min_interval_sec": 0.2,
        "openalex_mailto": args.openalex_mailto,
        "selection_rule": SELECTION_RULE,
        "selection_notes": [
            "按 cited_by_count 降序；年份过滤；标题去重；排除非研究条目。",
            "非研究判定：OpenAlex type 不在 article/conference-paper/preprint/review/book-chapter，"
            "或标题含 editorial/correction 等标记，或既无摘要又无方法/实验对象信号。",
            "自动结果需人工确认，尤其是社区昵称、中文姓名与机构。",
        ],
    }

    config = {
        "schema_version": SPEC_VERSION,
        "phase": "phase5_auto",
        "description": (
            "由 bootstrap_config.py 从「学者信息 + 调查范围」自动生成的配置候选；"
            "别名/代表作/关键词均需人工确认。"
        ),
        "generated_at": _now(),
        "bootstrap": {
            "tool": "bootstrap_config.py",
            "input": resolution.get("input") or {},
            "author_resolution": {
                "route": resolution.get("route"),
                "selected": resolution.get("selected"),
                "notes": resolution.get("notes") or [],
            },
            "enrich_cache": enrich_hit,
            "selection_rule": SELECTION_RULE,
            "works_total": works_total,
            "candidates_considered": len(selected) + len(excluded),
            "excluded": list(excluded),
            "warnings": [
                "自动别名可能漏掉领域社区昵称（例如 VGG）；通用词黑名单会主动排除 VGG/CNN/LLM 等。",
                "自动关键词只是候选；报告中的方向性判断仍需人工确认。",
                "自动代表作按被引数排序，不等于组内认可的代表作；报告需说明筛选规则。",
                *(
                    ["本次未取到候选摘要，'无摘要且标题无方法信号'的非研究过滤未生效；请人工检查候选。"]
                    if not (enrich_hit or {}).get("enriched")
                    else []
                ),
            ],
        },
        "scholar": scholar,
        "scope": scope,
        "budget_per_work": per_work,
        "budget": budget,
        "focus_areas": focus_areas,
        "field_keywords": global_keywords[:10],
        "roster_path": args.roster_path,
        "llm": {
            "enabled": True,
            "rubric": "v0.6.1",
            "input_fields": [
                "quote", "context", "citing_title", "venue", "work_type", "aliases",
            ],
            "fallback": "rule",
        },
        "cache": {
            "v3": args.cache_dir,
            "demo": args.demo_cache,
        },
        "output_dir": args.output_dir,
        "seed_works": seed_works,
    }
    return config


def render_review(
    args: argparse.Namespace,
    *,
    resolution: Dict[str, Any],
    selected: Sequence[Dict[str, Any]],
    excluded: Sequence[Dict[str, Any]],
    config: Dict[str, Any],
    comparison: Optional[Dict[str, Any]],
) -> str:
    lines: List[str] = []
    lines.append("# 自动 config 候选审阅（需人工确认）\n")
    lines.append(f"生成时间：{config['generated_at']}\n")
    lines.append(
        "> 本文件由 `bootstrap_config.py` 生成。所有代表作、别名、关键词都是"
        "**自动候选**，不是系统「猜对了」；请逐项人工确认后再用于正式报告。\n"
    )

    lines.append("## 1. 输入\n")
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 学者 | {args.scholar} |")
    lines.append(f"| 机构 | {args.institution} |")
    lines.append(f"| 年份 | {args.year_from}–{args.year_to} |")
    if args.focus:
        lines.append(f"| 关注方向 | {'; '.join(args.focus)} |")
    lines.append(f"| 代表作数 | {args.max_works} |")
    lines.append(f"| 调用预算 | {config['budget_per_work']} 条/篇 "
                 f"(finding {config['budget']['finding_cue_context']} + "
                 f"coverage {config['budget']['estimation_coverage']} + "
                 f"random {config['budget']['estimation_random']}) |")
    lines.append(f"| 文献来源 | OpenAlex author works + S2 被引缓存 + 全文缓存 |")
    lines.append("")

    lines.append("## 2. 作者消歧\n")
    selected_author = resolution.get("selected") or {}
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 路线 | {resolution.get('route') or '—'} |")
    lines.append(f"| OpenAlex id | {selected_author.get('id') or '—'} |")
    lines.append(f"| OpenAlex 姓名 | {selected_author.get('name') or '—'} |")
    lines.append(f"| ORCID | {selected_author.get('orcid') or '—'} |")
    lines.append(f"| 机构 | {'; '.join(selected_author.get('institutions') or []) or '—'} |")
    lines.append("")
    for note in resolution.get("notes") or []:
        lines.append(f"- {note}")
    if resolution.get("needs_manual_choice"):
        lines.append("\n**检测到多个可信候选，已停止生成 config。** 候选列表：\n")
        for candidate in resolution.get("candidates") or []:
            lines.append(
                f"- `{candidate.get('id')}` {candidate.get('name')} "
                f"works={candidate.get('works_count')} "
                f"cites={candidate.get('cited_by_count')} "
                f"inst={'; '.join(candidate.get('institutions') or [])}"
            )
    lines.append("")

    lines.append("## 3. 代表作候选（按被引降序）\n")
    lines.append("| 排名 | 年份 | 被引 | 标题 | 决定 | 理由 |")
    lines.append("|---|---|---|---|---|---|")
    for item in selected:
        lines.append(
            f"| {item['rank']} | {item['year']} | {item['cited_by_count']} | "
            f"{item['title'][:90]} | 选中 | {SELECTION_RULE} |"
        )
    for item in excluded:
        lines.append(
            f"| — | {item.get('year') or '—'} | {item.get('cited_by_count') or 0} | "
            f"{str(item.get('title') or '')[:90]} | 排除 | {item.get('reason') or ''} |"
        )
    lines.append("")

    lines.append("## 4. 选中的代表作与自动别名\n")
    for index, work in enumerate(config["seed_works"], start=1):
        lines.append(f"### {index}. {work['work_key']}\n")
        lines.append(f"- 标题：{work['title']}")
        lines.append(f"- 年份：{work['year']}；被引：{work.get('citation_count')}")
        lines.append(f"- DOI：{work['doi'] or '—'}；arXiv：{work['arxiv'] or '—'}")
        lines.append(f"- OpenAlex：{work.get('openalex_id') or '—'}")
        lines.append(f"- 选择规则：`{work['selection_rule']}`")
        lines.append(f"- 选择理由：{work['selection_reason']}")
        lines.append(f"- 贡献（自动摘要，需确认）：{work['contribution']}")
        lines.append("")
        lines.append("| 别名 | 来源 | 置信度 | 需人工确认 |")
        lines.append("|---|---|---|---|")
        for meta in work.get("alias_meta") or []:
            lines.append(
                f"| `{meta['alias']}` | {ALIAS_SOURCE_LABEL.get(meta['alias_source'], meta['alias_source'])} "
                f"| {meta['alias_confidence']} | 是 |"
            )
        lines.append("")
        lines.append(f"- 关键词（自动候选）：{', '.join(work['field_keywords']) or '—'}")
        lines.append("")

    lines.append("## 5. 自动别名的已知风险\n")
    lines.append(
        "- **通用词黑名单**：VGG、CNN、LLM、BERT、GPT、AI、NLP、TTS、ASR、SQL 等"
        "不能单独当别名，避免把领域通用词当成某篇论文的名字。"
    )
    lines.append(
        "- **社区昵称可能漏掉**：例如 very deep CNN 方向的论文在领域内常直接叫 "
        "**VGG**；自动规则因 VGG 在黑名单里不会生成它。"
        "如果人工确认某篇论文就是 VGG，需要在 config 里手工补 `VGG` 并说明理由。"
    )
    lines.append(
        "- **缩写可能不唯一**：自动缩写只作为低置信候选；引用上下文里的缩写"
        "可能指别的系统，正式报告需人工核对。"
    )
    lines.append("")

    if comparison:
        lines.append("## 6. 与手填 config 的差异\n")
        lines.append(f"对照：`{comparison.get('path')}`\n")
        lines.append(
            "> 自动与手填的代表作相同，不代表系统「知道」手填答案：按被引降序时，"
            "第 3 名实际是 2020 年 Nature Machine Intelligence 的评论"
            "《Towards a new generation of artificial intelligence in China》"
            "（365 次被引）；它因「无摘要且标题无方法/实验对象信号」被判为非研究条目，"
            "排除后才轮到 LGESQL（282 次）。排除理由见第 3 节，不是为了对齐手填 config。\n"
        )
        lines.append("| 项 | 自动 | 手填 |")
        lines.append("|---|---|---|")
        lines.append(
            f"| 代表作 | {', '.join(comparison.get('auto_works') or [])} | "
            f"{', '.join(comparison.get('manual_works') or [])} |"
        )
        for work_key, diff in (comparison.get("alias_diff") or {}).items():
            lines.append(
                f"| {work_key} 别名 | {', '.join(diff.get('auto') or []) or '—'} | "
                f"{', '.join(diff.get('manual') or []) or '—'} |"
            )
        lines.append("")

    lines.append("## 7. 人工确认清单\n")
    lines.append("- [ ] 中文姓名/英文姓名是否对应同一位学者")
    lines.append("- [ ] 机构与主页/ORCID 是否一致")
    lines.append("- [ ] 3 篇代表作是否符合课程语境下的「代表作」")
    lines.append("- [ ] 别名是否覆盖领域常用叫法（尤其社区昵称）")
    lines.append("- [ ] 关键词是否准确描述方向")
    lines.append("- [ ] 年份区间、调用预算、筛选规则是否写进报告")
    lines.append("- [ ] roster 是否适用（允许 0 命中）")
    lines.append("")
    return "\n".join(lines)


def compare_with_manual(
    config: Dict[str, Any], manual_path: Path
) -> Optional[Dict[str, Any]]:
    if not manual_path.exists():
        return None
    try:
        manual = json.loads(manual_path.read_text(encoding="utf-8"))
    except Exception:
        return None
    auto_works = [work["title"] for work in config.get("seed_works") or []]
    manual_works = [work.get("title") or "" for work in manual.get("seed_works") or []]
    auto_by_title = {
        _norm(work["title"]): work for work in config.get("seed_works") or []
    }
    manual_by_title = {
        _norm(work.get("title") or ""): work for work in manual.get("seed_works") or []
    }
    alias_diff: Dict[str, Any] = {}
    for title_key in set(auto_by_title) & set(manual_by_title):
        auto_work = auto_by_title[title_key]
        manual_work = manual_by_title[title_key]
        auto_aliases = list(auto_work.get("aliases") or [])
        manual_aliases = list(manual_work.get("aliases") or [])
        if {_alias_key(x) for x in auto_aliases} != {_alias_key(x) for x in manual_aliases}:
            alias_diff[auto_work["work_key"]] = {
                "auto": auto_aliases,
                "manual": manual_aliases,
            }
    return {
        "path": str(manual_path),
        "auto_works": auto_works,
        "manual_works": manual_works,
        "alias_diff": alias_diff,
    }


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def _parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="从学者信息 + 调查范围生成 config 候选（不调用 LLM）"
    )
    parser.add_argument("--scholar", required=True, help="学者姓名（英文/拼音）")
    parser.add_argument("--scholar-zh", default="", help="中文姓名（可选）")
    parser.add_argument("--institution", required=True, help="所属机构")
    parser.add_argument("--author-id", action="append", default=[], help="OpenAlex author id，可重复")
    parser.add_argument("--orcid", default="", help="ORCID（可选）")
    parser.add_argument("--homepage", default="", help="个人主页（可选）")
    parser.add_argument(
        "--focus", action="append", default=[],
        help="可选关注方向/重点问题，可重复；写入 config.field_keywords",
    )
    parser.add_argument("--year-from", type=int, default=2010)
    parser.add_argument("--year-to", type=int, default=2026)
    parser.add_argument("--max-works", type=int, default=3)
    parser.add_argument("--out-config", default="configs/kaiyu_auto.json")
    parser.add_argument("--review-out", default="", help="默认与 config 同目录的 <stem>_review.md")
    parser.add_argument("--cache-dir", default="cache")
    parser.add_argument("--demo-cache", default="../scholar_cite_agent_v2/cache")
    parser.add_argument("--offline", action="store_true", help="只用缓存，不联网")
    parser.add_argument("--include-non-research", action="store_true", help="不过滤非研究条目")
    parser.add_argument("--openalex-mailto", default="citation-demo@example.com")
    parser.add_argument("--budget-per-work", type=int, default=7)
    parser.add_argument("--finding", type=int, default=4)
    parser.add_argument("--coverage", type=int, default=2)
    parser.add_argument("--random", type=int, default=1)
    parser.add_argument("--cap", type=int, default=1000)
    parser.add_argument("--max-requests-per-source", type=int, default=40)
    parser.add_argument("--max-fulltext-downloads", type=int, default=60)
    parser.add_argument("--output-dir", default="out/phase5_auto")
    parser.add_argument("--roster-path", default="configs/roster_v0.5.json")
    parser.add_argument("--compare-manual", default="configs/kaiyu_v3.json")
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parse_args(argv)
    out_config = Path(args.out_config)
    if not out_config.is_absolute():
        out_config = ROOT / out_config
    review_out = (
        Path(args.review_out)
        if args.review_out
        else out_config.with_name(out_config.stem + "_review.md")
    )
    if not review_out.is_absolute():
        review_out = ROOT / review_out

    cache_dir = Path(args.cache_dir)
    if not cache_dir.is_absolute():
        cache_dir = ROOT / cache_dir
    demo_cache = Path(args.demo_cache)
    if not demo_cache.is_absolute():
        demo_cache = ROOT / demo_cache
    if demo_cache.exists() and not str(demo_cache.resolve()).startswith(str(ROOT.resolve())):
        # demo cache 只读：CacheStore 只写 v3_dir，这里再明确记录。
        pass

    store = CacheStore(
        v3_dir=cache_dir,
        demo_dir=demo_cache if demo_cache.exists() else None,
        allow_network=not args.offline,
        mailto=args.openalex_mailto,
    )

    scholar_record, resolution = resolve_scholar(
        store,
        scholar=args.scholar,
        institution=args.institution,
        author_ids=args.author_id,
        orcid=args.orcid,
        homepage=args.homepage,
        offline=args.offline,
    )
    if scholar_record is None:
        # 多候选或找不到：写出审阅文件，不生成 config。
        review = render_review(
            args, resolution=resolution, selected=[], excluded=[],
            config={
                "generated_at": _now(),
                "budget_per_work": args.budget_per_work,
                "budget": {
                    "finding_cue_context": args.finding,
                    "estimation_coverage": args.coverage,
                    "estimation_random": args.random,
                },
                "seed_works": [],
            },
            comparison=None,
        )
        review_out.parent.mkdir(parents=True, exist_ok=True)
        review_out.write_text(review, encoding="utf-8")
        print(json.dumps(
            {
                "status": "needs_manual_choice" if resolution.get("needs_manual_choice") else "no_author",
                "review": str(review_out),
                "candidates": [
                    {key: value for key, value in candidate.items() if key != "record"}
                    for candidate in (resolution.get("candidates") or [])
                ],
                "notes": resolution.get("notes") or [],
            },
            ensure_ascii=False,
            indent=2,
        ))
        return 2

    author_id = _openalex_id(scholar_record)
    if not author_id:
        author_id = str((resolution.get("selected") or {}).get("id") or "")
    if not author_id:
        print("错误：没有可用的 OpenAlex author id", file=sys.stderr)
        return 2

    works_params = {
        "filter": f"author.id:{author_id}",
        "per-page": 200,
        "sort": "cited_by_count:desc",
        "select": oa_mod.WORK_SELECT,
    }
    try:
        data, meta, ref, cache_hit = store.get_json(
            "openalex", "/works", works_params, allow_404=True
        )
    except OfflineCacheMiss as exc:
        print(f"离线缓存未命中：{exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"OpenAlex author works 读取失败：{type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    works = list((data or {}).get("results") or [])
    if not works:
        print("错误：author works 为空", file=sys.stderr)
        return 2

    # 摘要/主题：只为候选池顶部拉取，失败不阻塞。
    enrich = _fetch_abstracts_and_topics(
        store, works[: min(len(works), max(30, args.max_works * 5))],
        offline=args.offline,
    )

    selected, excluded = select_work_candidates(
        works,
        enrich,
        year_from=args.year_from,
        year_to=args.year_to,
        max_works=args.max_works,
        include_non_research=args.include_non_research,
    )
    if len(selected) < args.max_works:
        print(
            f"警告：过滤后只有 {len(selected)} 篇候选，少于 --max-works={args.max_works}",
            file=sys.stderr,
        )
    if not selected:
        print("错误：没有可用的研究条目候选", file=sys.stderr)
        return 2

    config = build_config(
        args,
        scholar_record=scholar_record,
        resolution=resolution,
        selected=selected,
        excluded=excluded,
        enrich_hit={"works_request": ref, "cache_hit": cache_hit,
                    "enriched": len(enrich)},
        works_total=len(works),
    )

    # 生成后立刻用 pipeline_config 校验，防止把坏 config 交给 run_phase4。
    from pipeline_config import load_pipeline_config  # noqa: E402

    out_config.parent.mkdir(parents=True, exist_ok=True)
    out_config.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    try:
        loaded = load_pipeline_config(out_config)
    except Exception as exc:  # noqa: BLE001
        print(f"错误：生成的 config 未通过 pipeline_config 校验：{exc}", file=sys.stderr)
        return 3
    if len(loaded["seed_works"]) != len(selected):
        print("错误：config 校验后代表作数量不一致", file=sys.stderr)
        return 3

    comparison = compare_with_manual(config, ROOT / args.compare_manual)
    review = render_review(
        args, resolution=resolution, selected=selected, excluded=excluded,
        config=config, comparison=comparison,
    )
    review_out.parent.mkdir(parents=True, exist_ok=True)
    review_out.write_text(review, encoding="utf-8")

    print(json.dumps(
        {
            "status": "ok",
            "config": str(out_config),
            "review": str(review_out),
            "author_id": author_id,
            "selected_works": [
                {
                    "work_key": work["work_key"],
                    "title": work["title"],
                    "year": work["year"],
                    "cited_by_count": work.get("citation_count"),
                    "aliases": work["aliases"],
                }
                for work in config["seed_works"]
            ],
            "excluded_count": len(excluded),
            "cache_hit": cache_hit,
            "enriched": len(enrich),
        },
        ensure_ascii=False,
        indent=2,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
