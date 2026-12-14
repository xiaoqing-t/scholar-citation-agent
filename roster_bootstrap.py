#!/usr/bin/env python3
"""Phase B：roster 自动候选。

从 Phase A.2 的 frames 目录自动抽取施引作者，做身份解析、官方名单/主页
头衔核验，输出 roster_candidates.json + review.md。

设计约束（见 docs/SPEC_v2.4.md）：
- 不改 Phase A.2/冻结证据；只读 frames-dir。
- 不要求用户手填 roster；roster_v0.5.json 只作可选 seed。
- T1/T2 必须有 source_url + year；缺年份降级，不硬编头衔。
- 0 命中如实写「本次未检索到 / 名单未覆盖」，不写「没有高声望引用」。
- LLM 默认关闭；如开启只做候选抽取，必须回到 source_url 核验。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple
from urllib.parse import urljoin, urlparse

try:  # 允许纯离线单元测试在无 bs4 环境导入核心函数
    from bs4 import BeautifulSoup
except Exception:  # noqa: BLE001
    BeautifulSoup = None  # type: ignore[assignment]

try:
    import requests
except Exception:  # noqa: BLE001
    requests = None  # type: ignore[assignment]

from sources import openalex as openalex_works
from sources import orcid as orcid_mod
from sources.cache import CacheStore, OfflineCacheMiss


ROOT = Path(__file__).resolve().parent
SPEC_VERSION = "2.4.1"
ROSTER_SCHEMA_VERSION = "1.0"
DEFAULT_OFFICIAL_LIST = ROOT / "configs" / "official_lists.json"

# 中文院士名单（CAS/CAE）的 list_id；用于中文名桥接。
CHINESE_BRIDGE_LIST_IDS = {"cas_academicians", "cae_academicians"}
_CN_ACADEMY_NAMES = {"中国科学院", "中国工程院"}

# 中文机构名 -> 英文机构名：仅用于中文院士桥接的机构二次匹配。
# 只收录可核验的常见机构；找不到映射时不做机构匹配，绝不用头衔硬升。
_CN_INSTITUTION_ALIASES = {
    "中国科学院": ["Chinese Academy of Sciences", "CAS"],
    "中国工程院": ["Chinese Academy of Engineering", "CAE"],
    "清华大学": ["Tsinghua University"],
    "北京大学": ["Peking University"],
    "南京大学": ["Nanjing University"],
    "浙江大学": ["Zhejiang University"],
    "上海交通大学": ["Shanghai Jiao Tong University"],
    "复旦大学": ["Fudan University"],
    "中国科学技术大学": ["University of Science and Technology of China", "USTC"],
    "哈尔滨工业大学": ["Harbin Institute of Technology"],
    "西安交通大学": ["Xi'an Jiaotong University"],
    "北京航空航天大学": ["Beihang University"],
    "国防科技大学": ["National University of Defense Technology"],
    "华东师范大学": ["East China Normal University"],
    "江南大学": ["Jiangnan University"],
    "无锡轻工业学院": ["Wuxi Institute of Light Industry", "Jiangnan University"],
    "中国科学院计算技术研究所": [
        "Institute of Computing Technology, Chinese Academy of Sciences"
    ],
    "中国科学院信息工程研究所": [
        "Institute of Information Engineering, Chinese Academy of Sciences"
    ],
    "广州大学": ["Guangzhou University"],
}

TIER_ORDER = {"T1": 0, "T2": 1, "T3": 2, "candidate": 3}
HONOR_T1_PATTERNS = (
    "院士",
    "academician",
    "member of the chinese academy",
    "national academy of sciences",
    "national academy of engineering",
    "诺贝尔",
    "nobel",
    "图灵",
    "turing award",
)
HONOR_T2_PATTERNS = (
    "fellow of the acl",
    "acl fellow",
    "aaai fellow",
    "ieee fellow",
    "acm fellow",
    "fellow of the association",
    "acm fellow",
)
T3_HONOR_TYPES = (
    "知名学者（主页可核验）",
    "Professor（主页可核验）",
    "Researcher（主页可核验）",
)

# 姓名里出现这些词时，后面的部分通常是机构串，不是姓名。
INSTITUTION_MARKERS = {
    "university", "univ", "universite", "universitat", "universidad",
    "institute", "institut", "institution", "college", "school", "faculty",
    "department", "dept", "laboratory", "lab", "center", "centre",
    "academy", "hospital", "company", "corporation", "corp", "inc", "ltd",
    "technologies", "technology", "research", "national", "key",
    "opencsg", "meta", "microsoft", "google", "huawei", "alibaba",
    "tencent", "baidu", "bytedance", "amazon", "apple", "nvidia",
}
JUNK_NAMES = {
    "technology", "university", "institute", "research", "laboratory",
    "opencsg", "auden", "unknown", "anonymous", "et al", "the",
}

# 机构短语的常见起始词（城市/校名/国名）。只用于把 "Harbin Institute of
# Technology" 这类尾随机构串从姓名里截掉，不作为身份证据。
_INSTITUTION_START_TOKENS = {
    "harbin", "hong", "kong", "tsinghua", "peking", "shanghai", "beijing",
    "hangzhou", "nanjing", "wuhan", "guangzhou", "shenzhen", "zhejiang",
    "fudan", "jiaotong", "science", "technology", "chinese", "china",
    "massachusetts", "california", "berkeley", "stanford", "cornell",
    "columbia", "oxford", "cambridge", "tokyo", "kyoto", "seoul", "korea",
    "japan", "singapore", "germany", "france", "canada", "australia",
    "the", "of", "for", "and", "de", "van", "der",
}

_GENERIC_INST_TOKENS = {
    "university", "univ", "universite", "universitat", "universidad",
    "institute", "institut", "institution", "college", "school", "faculty",
    "department", "dept", "division", "laboratory", "lab", "center",
    "centre", "of", "the", "and", "for", "in", "at", "on", "technology",
    "engineering", "research", "national", "key", "china", "chinese",
    "academy", "sciences", "science",
}

_INSTITUTION_ALIASES = {
    "massachusetts institute of technology": ["mit", "mit csail"],
    "carnegie mellon university": ["cmu"],
    "university of california berkeley": ["uc berkeley", "berkeley"],
    "university of illinois urbana champaign": ["uiuc", "illinois"],
    "university of washington": ["uw"],
    "harbin institute of technology shenzhen": ["harbin institute of technology"],
    "shanghai jiao tong university": ["sjtu"],
    "tsinghua university": ["tsinghua"],
    "peking university": ["pku"],
    "zhejiang university": ["zju"],
}

_FIELD_SYNONYMS = {
    "nlp": (
        "natural language", "language processing", "computational linguistics",
        "text mining", "text", "semantic", "parsing", "translation",
        "dialogue", "information extraction", "question answering",
        "language model",
    ),
    "text-to-sql": (
        "text-to-sql", "text to sql", "sql", "database", "semantic parsing",
        "structured query", "question answering", "schema",
    ),
    "speech": (
        "speech", "audio", "acoustic", "asr", "spoken", "voice",
        "speech recognition", "speech synthesis",
    ),
    "ml": (
        "machine learning", "deep learning", "neural network", "artificial intelligence",
    ),
    "ai": (
        "artificial intelligence", "machine learning", "deep learning",
    ),
    "llm": (
        "language model", "large language model", "natural language",
    ),
}


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_name(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.lower().replace("‐", "-").replace("–", "-").replace("—", "-")
    text = re.sub(r"[^a-z0-9一-鿿]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_orcid(value: str) -> str:
    text = (value or "").strip()
    text = re.sub(r"^https?://(?:www\.)?orcid\.org/", "", text, flags=re.I)
    return text.strip().strip("/")


def pypinyin_available() -> bool:
    """中文名拼音桥是否可用；不可用时不伪造英文名。"""
    try:
        import pypinyin  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def clean_author_name(name: str) -> Optional[str]:
    """去掉尾随机构串、脚注和明显垃圾名；返回可展示姓名。"""
    text = unicodedata.normalize("NFKC", name or "")
    text = text.replace("∗", " ").replace("*", " ").replace("†", " ")
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" ,;:.-")
    if not text:
        return None

    tokens = text.split()
    # 机构串截断：保留至少 given + family。
    for idx, token in enumerate(tokens):
        bare = re.sub(r"[^A-Za-z]", "", token).lower()
        if idx >= 2 and (bare in INSTITUTION_MARKERS or token.lower() in INSTITUTION_MARKERS):
            # 机构短语可能从城市/国名开始（Harbin Institute、The Hong Kong University），
            # 向前回退到专有名词起点，但不吃掉 given + family。
            start = idx
            pos = idx - 1
            if pos >= 2 and tokens[pos].lower().strip(".,") in _INSTITUTION_START_TOKENS:
                while pos >= 2 and (
                    tokens[pos][:1].isupper()
                    or tokens[pos].lower() in _INSTITUTION_START_TOKENS
                ):
                    start = pos
                    pos -= 1
            text = " ".join(tokens[: max(2, start)]).strip(" ,;:.-")
            tokens = text.split()
            break
    # 去掉 Jr./Sr./III 之类后缀。
    while len(tokens) > 2 and tokens[-1].strip(".").lower() in {"jr", "sr", "ii", "iii", "iv"}:
        tokens = tokens[:-1]
    text = " ".join(tokens).strip(" ,;:.-")
    norm = normalize_name(text)
    if not norm or norm in JUNK_NAMES:
        return None
    if re.search(r"[一-鿿]", text):
        return text if 2 <= len(re.sub(r"\s+", "", text)) <= 8 else None
    if len(tokens) < 2:
        return None
    if len(tokens) > 6:
        return None
    if not re.search(r"[A-Za-z]", text):
        return None
    if re.fullmatch(r"[A-Za-z]\.?", text):
        return None
    return text


def name_variants(name: str) -> List[str]:
    variants: List[str] = []
    for item in [name, name.replace("-", " "), name.replace(" ", "-")]:
        item = re.sub(r"\s+", " ", item or "").strip()
        if item and item not in variants:
            variants.append(item)
    return variants


def _paper_id(paper: Dict[str, Any]) -> str:
    return str(
        paper.get("paper_group_id")
        or paper.get("doi")
        or paper.get("title")
        or "unknown"
    )


def _clean_matched_papers(items: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[str] = set()
    out: List[Dict[str, Any]] = []
    for item in items:
        key = "|".join(
            str(item.get(k) or "")
            for k in ("paper_group_id", "title", "evidence_id", "source", "role")
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    out.sort(key=lambda x: (str(x.get("source") or ""), str(x.get("title") or "")))
    return out


# ---------------------------------------------------------------------------
# 候选作者抽取
# ---------------------------------------------------------------------------
def _new_candidate(name: str) -> Dict[str, Any]:
    return {
        "name": name,
        "aliases": set(name_variants(name)),
        "matched_citing_papers": [],
        "roles": set(),
        "sources": set(),
        "raw_names": {name},
        "cue_scores": [],
    }


def _add_author(
    bucket: Dict[str, Dict[str, Any]],
    raw_name: str,
    *,
    paper: Dict[str, Any],
    role: str,
    source: str,
    cue_score: Optional[int] = None,
    evidence_id: str = "",
) -> None:
    name = clean_author_name(raw_name)
    if not name:
        return
    norm = normalize_name(name)
    item = bucket.setdefault(norm, _new_candidate(name))
    item["aliases"].update(name_variants(name))
    item["raw_names"].add(raw_name)
    item["roles"].add(role)
    item["sources"].add(source)
    if cue_score is not None:
        item["cue_scores"].append(int(cue_score))
    matched = {
        "paper_group_id": str(paper.get("paper_group_id") or ""),
        "title": str(paper.get("title") or ""),
        "year": paper.get("year"),
        "doi": str(paper.get("doi") or ""),
        "arxiv": str(paper.get("arxiv") or ""),
        "frame_id": str(paper.get("frame_id") or ""),
        "source": source,
        "role": role,
        "cue_score": cue_score,
        "evidence_id": evidence_id,
    }
    item["matched_citing_papers"].append(matched)


def extract_candidate_authors(
    frames_dir: Path, *, cue_min_score: int = 3
) -> Dict[str, Any]:
    """从 evidence_finding/estimation 与高 cue screen_rows 抽取作者并去重。"""
    frames_dir = Path(frames_dir)
    frames = load_json(frames_dir / "frames.json")
    scholar = dict(frames.get("scholar") or {})
    bucket: Dict[str, Dict[str, Any]] = {}
    stats = {
        "evidence_rows": 0,
        "screen_rows_considered": 0,
        "cue_min_score": cue_min_score,
        "raw_names": 0,
        "deduped_names": 0,
        "skipped_names": 0,
    }

    for filename, source in (
        ("evidence_finding.json", "evidence_finding"),
        ("evidence_estimation.json", "evidence_estimation"),
    ):
        path = frames_dir / filename
        if not path.exists():
            continue
        data = load_json(path)
        for row in data.get("evidence_rows") or []:
            stats["evidence_rows"] += 1
            citing = row.get("citing_ref") or {}
            paper = {
                "paper_group_id": citing.get("paper_group_id"),
                "title": citing.get("title"),
                "year": citing.get("year"),
                "doi": citing.get("doi"),
                "arxiv": citing.get("arxiv"),
                "frame_id": (row.get("selection_context") or {}).get("frame_id"),
            }
            authors = [str(a) for a in (citing.get("authors") or []) if str(a).strip()]
            stats["raw_names"] += len(authors)
            for idx, raw in enumerate(authors):
                roles: List[str] = []
                if idx == 0:
                    roles.append("first_author")
                if idx == len(authors) - 1:
                    roles.append("last_author")
                if not roles:
                    roles.append("author")
                for role in roles:
                    _add_author(
                        bucket,
                        raw,
                        paper=paper,
                        role=role,
                        source=source,
                        evidence_id=str(row.get("evidence_id") or ""),
                    )

    screen_path = frames_dir / "screen_rows.json"
    if screen_path.exists():
        screen = load_json(screen_path)
        for row in screen.get("rows") or []:
            score = int(row.get("cue_score") or 0)
            if score < cue_min_score:
                continue
            stats["screen_rows_considered"] += 1
            paper = {
                "paper_group_id": row.get("paper_group_id"),
                "title": row.get("title"),
                "year": row.get("year"),
                "doi": row.get("doi"),
                "arxiv": row.get("arxiv"),
                "frame_id": row.get("frame_id"),
            }
            for field, role in (
                ("first_author", "first_author"),
                ("last_author", "last_author"),
            ):
                raw = str(row.get(field) or "").strip()
                if raw:
                    stats["raw_names"] += 1
                    _add_author(
                        bucket,
                        raw,
                        paper=paper,
                        role=role,
                        source="screen_rows",
                        cue_score=score,
                    )
            for raw in row.get("corresponding_authors") or []:
                raw = str(raw or "").strip()
                if raw:
                    stats["raw_names"] += 1
                    _add_author(
                        bucket,
                        raw,
                        paper=paper,
                        role="corresponding",
                        source="screen_rows",
                        cue_score=score,
                    )

    candidates: List[Dict[str, Any]] = []
    for norm, item in bucket.items():
        papers = _clean_matched_papers(item["matched_citing_papers"])
        if not papers:
            continue
        candidates.append(
            {
                "name": sorted(item["raw_names"])[0] if item["raw_names"] else item["name"],
                "name_norm": norm,
                "aliases": sorted(item["aliases"]),
                "raw_names": sorted(item["raw_names"]),
                "roles": sorted(item["roles"]),
                "sources": sorted(item["sources"]),
                "cue_scores": sorted(set(item["cue_scores"]), reverse=True),
                "matched_citing_papers": papers,
            }
        )
    candidates.sort(key=lambda x: (len(x["matched_citing_papers"]), x["name"]), reverse=True)
    stats["deduped_names"] = len(candidates)
    stats["skipped_names"] = max(0, stats["raw_names"] - sum(
        len(c.get("raw_names") or []) for c in candidates
    ))
    return {"scholar": scholar, "candidates": candidates, "stats": stats}


# ---------------------------------------------------------------------------
# 官方名单
# ---------------------------------------------------------------------------
def _looks_like_person_name(text: str) -> bool:
    text = re.sub(r"\s+", " ", (text or "").strip())
    if not text or len(text) > 70:
        return False
    low = text.lower()
    if low.startswith((
        "for ", "the ", "we ", "this ", "these ", "he ", "she ", "his ", "her ",
        "acl ", "association ", "nominating ", "affiliations ", "aaai ",
    )):
        return False
    if "significant contribution" in low or "university" in low or "institute" in low:
        return False
    tokens = text.split()
    if not (2 <= len(tokens) <= 6):
        return False
    if not re.search(r"[A-Za-z一-鿿]", text):
        return False
    return True


def _strip_affiliation(name_text: str) -> Tuple[str, str]:
    """'Rada Mihalcea University of Michigan' -> (name, affiliation)。"""
    text = re.sub(r"\s+", " ", name_text or "").strip(" ,;")
    tokens = text.split()
    # 先按逗号切。
    if "," in text:
        left, right = text.split(",", 1)
        if _looks_like_person_name(left.strip()):
            return left.strip(), right.strip()
    for idx, token in enumerate(tokens):
        bare = re.sub(r"[^A-Za-z]", "", token).lower()
        if idx >= 2 and bare in INSTITUTION_MARKERS:
            return " ".join(tokens[:idx]).strip(" ,;"), " ".join(tokens[idx:]).strip(" ,;")
    return text, ""


def parse_acl_fellows(html: str, source_url: str) -> List[Dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "lxml")
    entries: List[Dict[str, Any]] = []
    for h2 in soup.find_all("h2"):
        heading = h2.get_text(" ", strip=True)
        match = re.search(r"((?:19|20)\d{2})", heading)
        if not match:
            continue
        year = int(match.group(1))
        node = h2.find_next_sibling()
        while node is not None and node.name != "h2":
            if node.name == "ul":
                outer = node.find_all("li", recursive=False)
                if outer:
                    first = outer[0]
                    nested = first.find("ul")
                    if nested is not None:
                        nested_text = nested.get_text(" ", strip=True)
                        name_text = first.get_text(" ", strip=True)
                        if nested_text and name_text.endswith(nested_text):
                            name_text = name_text[: -len(nested_text)].strip()
                        else:
                            name_text = name_text.replace(nested_text, " ").strip()
                        affiliation = ""
                        sub_items = nested.find_all("li", recursive=False)
                        if sub_items:
                            affinity = sub_items[0].get_text(" ", strip=True)
                            if not affinity.lower().startswith("for "):
                                affiliation = affinity
                    else:
                        name_text = first.get_text(" ", strip=True)
                        affiliation = ""
                    name, extra_aff = _strip_affiliation(name_text)
                    affiliation = affiliation or extra_aff
                    if _looks_like_person_name(name):
                        entries.append(
                            {
                                "name": name,
                                "affiliation": affiliation,
                                "year": year,
                                "source_url": source_url,
                                "raw_text": first.get_text(" ", strip=True),
                            }
                        )
            elif node.name == "p":
                text = node.get_text(" ", strip=True)
                if _looks_like_person_name(text):
                    name, affiliation = _strip_affiliation(text)
                    if _looks_like_person_name(name):
                        entries.append(
                            {
                                "name": name,
                                "affiliation": affiliation,
                                "year": year,
                                "source_url": source_url,
                                "raw_text": text,
                            }
                        )
            node = node.find_next_sibling()
    return _dedup_entries(entries)


def parse_aaai_fellows(html: str, source_url: str) -> List[Dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "lxml")
    entries: List[Dict[str, Any]] = []
    current_year: Optional[int] = None
    for el in soup.find_all(["h2", "h3", "p"]):
        text = el.get_text(" ", strip=True)
        if el.name in {"h2", "h3"}:
            match = re.search(r"((?:19|20)\d{2})", text)
            if match and "elected" in text.lower():
                current_year = int(match.group(1))
            continue
        classes = el.get("class") or []
        if el.name != "p" or "wp-block-paragraph" not in classes:
            continue
        low = text.lower()
        if not text or low.startswith((
            "the association", "in february", "fellows’", "fellows'",
            "(affiliations", "aaai celebrates",
        )):
            continue
        if " for significant " not in low and " for pioneering " not in low and " for " not in low:
            continue
        # AAAI 列表：`Name <em>Affiliation</em><br>For ...`。
        em = el.find("em")
        affiliation = em.get_text(" ", strip=True) if em is not None else ""
        if em is not None:
            name_part = em.find_previous(string=True) or ""
            name_part = str(name_part).replace("\xa0", " ").strip(" ,")
        else:
            name_part = re.split(r"\s+for\s+", text, maxsplit=1)[0]
            name_part = re.split(r",\s*", name_part, maxsplit=1)[0]
        tokens = name_part.split()
        # 无 <em> 时，先取前 2-3 个 token 作 best-effort 姓名；精确匹配同时允许
        # raw_text 前缀匹配，避免把机构并进姓名。
        if em is None:
            for take in (3, 2):
                if len(tokens) >= take:
                    candidate = " ".join(tokens[:take])
                    if _looks_like_person_name(candidate):
                        name_part = candidate
                        break
        if _looks_like_person_name(name_part):
            entries.append(
                {
                    "name": name_part.strip(),
                    "affiliation": affiliation,
                    "year": current_year,
                    "source_url": source_url,
                    "raw_text": text,
                }
            )
    return _dedup_entries(entries)


def parse_cas_list(html: str, source_url: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    pattern = re.compile(
        r'<a[^>]*href="([^"]*xxjs[^"]*)"[^>]*>\s*([一-鿿·]{2,10})\s*</a>'
    )
    for match in pattern.finditer(html):
        href, name = match.group(1), match.group(2).strip()
        if "学部" in name:
            continue
        entries.append(
            {
                "name": name,
                "affiliation": "中国科学院",
                "year": None,
                "source_url": urljoin(source_url, href),
                "raw_text": name,
            }
        )
    return _dedup_entries(entries)


def parse_cae_list(html: str, source_url: str) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []
    pattern = re.compile(
        r'<li class="name_list"><a[^>]*href="([^"]*)"[^>]*>([^<]{2,12})</a></li>'
    )
    for match in pattern.finditer(html):
        href, name = match.group(1), match.group(2).strip()
        name = re.sub(r"[（(]女[)）]", "", name).strip()
        entries.append(
            {
                "name": name,
                "affiliation": "中国工程院",
                "year": None,
                "source_url": urljoin(source_url, href),
                "raw_text": name,
            }
        )
    return _dedup_entries(entries)


def parse_generic_names(html: str, source_url: str) -> List[Dict[str, Any]]:
    """保守解析通用名单页；只接受像人名的 li/p 文本。"""
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(html, "lxml")
    entries: List[Dict[str, Any]] = []
    current_year: Optional[int] = None
    for el in soup.find_all(["h1", "h2", "h3", "h4", "li", "p"]):
        text = el.get_text(" ", strip=True)
        if el.name.startswith("h"):
            match = re.search(r"((?:19|20)\d{2})", text)
            if match:
                current_year = int(match.group(1))
            continue
        if not _looks_like_person_name(text):
            continue
        name, affiliation = _strip_affiliation(text)
        if not _looks_like_person_name(name):
            continue
        entries.append(
            {
                "name": name,
                "affiliation": affiliation,
                "year": current_year,
                "source_url": source_url,
                "raw_text": text,
            }
        )
    return _dedup_entries(entries)


PARSERS = {
    "acl_fellows": parse_acl_fellows,
    "aaai_fellows": parse_aaai_fellows,
    "cas_list": parse_cas_list,
    "cae_list": parse_cae_list,
    "generic_names": parse_generic_names,
}


def _dedup_entries(entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen: Set[Tuple[str, Any, str]] = set()
    out: List[Dict[str, Any]] = []
    for item in entries:
        key = (
            normalize_name(str(item.get("name") or "")),
            item.get("year"),
            str(item.get("source_url") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _fetch_text(
    url: str,
    *,
    cache_path: Path,
    offline: bool,
    refresh: bool = False,
    timeout: int = 40,
) -> Dict[str, Any]:
    """抓页面；先读本地快照。失败返回 status/error，不抛出。"""
    if cache_path.exists() and not refresh:
        text = cache_path.read_text(encoding="utf-8", errors="replace")
        return {"status": "cache", "text": text, "url": url, "bytes": len(text.encode("utf-8"))}
    if offline:
        return {"status": "offline_miss", "text": "", "url": url, "error": "offline cache miss"}
    if requests is None:
        return {"status": "no_requests", "text": "", "url": url, "error": "requests unavailable"}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120 Safari/537.36"
        )
    }
    try:
        resp = requests.get(url, timeout=timeout, headers=headers, allow_redirects=True)
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "error",
            "text": "",
            "url": url,
            "error": f"{type(exc).__name__}: {exc}",
        }
    text = resp.content.decode("utf-8", errors="replace")
    if resp.status_code == 200 and text:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(text, encoding="utf-8")
    return {
        "status": resp.status_code,
        "text": text if resp.status_code == 200 else "",
        "url": str(resp.url),
        "bytes": len(resp.content),
    }


def load_seed_roster(path: Optional[Path], *, source_url_key: str = "source_url") -> List[Dict[str, Any]]:
    if not path or not Path(path).exists():
        return []
    try:
        data = load_json(Path(path))
    except Exception:  # noqa: BLE001
        return []
    entries: List[Dict[str, Any]] = []
    for item in data.get("entries") or []:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        status = str(item.get("verification_status") or "")
        if status and not status.startswith("verified"):
            continue
        source_url = str(item.get(source_url_key) or item.get("source_url") or "")
        entries.append(
            {
                "name": name,
                "aliases": list(item.get("aliases") or []),
                "affiliation": str(item.get("institution") or ""),
                "year": item.get("year"),
                "source_url": source_url,
                "raw_text": name,
                "honor_type": str(item.get("honor_type") or ""),
                "tier": str(item.get("tier") or ""),
                "list_id": "seed_roster",
                "seed": True,
            }
        )
    return _dedup_entries(entries)


def load_official_lists(
    config_path: Path,
    *,
    cache_dir: Path,
    offline: bool = False,
    refresh: bool = False,
) -> Dict[str, Any]:
    config = load_json(config_path)
    entries: List[Dict[str, Any]] = []
    probes: List[Dict[str, Any]] = []
    for item in config.get("lists") or []:
        if not item.get("enabled", True):
            continue
        list_id = str(item.get("id") or "list")
        parser_name = str(item.get("parser") or "generic_names")
        parser = PARSERS.get(parser_name, parse_generic_names)
        url = str(item.get("url") or "")
        cache_path = cache_dir / "official" / f"{re.sub(r'[^A-Za-z0-9_.-]+', '_', list_id)}.html"
        fetched = _fetch_text(
            url, cache_path=cache_path, offline=offline, refresh=refresh
        )
        parsed: List[Dict[str, Any]] = []
        if fetched.get("status") in {200, "cache"} and fetched.get("text"):
            parsed = parser(fetched["text"], url)
            for entry in parsed:
                entry.update(
                    {
                        "list_id": list_id,
                        "list_name": item.get("name") or list_id,
                        "tier": item.get("tier") or "T2",
                        "honor_type": item.get("honor_type") or list_id,
                    }
                )
            entries.extend(parsed)
        note = ""
        status = fetched.get("status")
        if status == 403:
            note = "403，已跳过；不视为名单内无人"
        elif status == "offline_miss":
            note = "离线缓存未命中，已跳过"
        elif status in {200, "cache"} and not parsed:
            note = "页面可访问但静态 HTML 未解析出名单（可能为 JS 应用）"
        elif status == "error":
            note = str(fetched.get("error") or "网络错误")
        probes.append(
            {
                "id": list_id,
                "name": item.get("name") or list_id,
                "url": url,
                "status": status,
                "ok": bool(parsed),
                "bytes": fetched.get("bytes"),
                "entries": len(parsed),
                "parser": parser_name,
                "note": note,
            }
        )

    seed_path = config.get("seed_roster")
    seed_entries: List[Dict[str, Any]] = []
    if seed_path:
        p = Path(seed_path)
        if not p.is_absolute():
            p = ROOT / p
        seed_entries = load_seed_roster(p)
    if seed_entries:
        probes.append(
            {
                "id": "seed_roster",
                "name": "roster_v0.5 seed（补充，不作唯一来源）",
                "url": str(seed_path),
                "status": "local",
                "ok": True,
                "bytes": None,
                "entries": len(seed_entries),
                "parser": "seed_roster",
                "note": "仅补充；来源条目自带 source_url/year",
            }
        )
    return {
        "entries": entries + seed_entries,
        "probes": probes,
        "homepages": dict(config.get("homepages") or {}),
        "config": config,
    }


def match_official(name: str, aliases: Sequence[str], entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = [normalize_name(n) for n in [name, *aliases] if normalize_name(n)]
    hits: List[Dict[str, Any]] = []
    for entry in entries:
        ename = normalize_name(str(entry.get("name") or ""))
        raw = normalize_name(str(entry.get("raw_text") or ""))
        alias_names = [normalize_name(a) for a in entry.get("aliases") or [] if normalize_name(a)]
        matched = False
        for key in keys:
            if key and (key == ename or key in alias_names):
                matched = True
                break
            # AAAI 等无逗号名单：用 raw_text 前缀匹配，避免把机构并进姓名。
            if key and raw.startswith(key + " "):
                matched = True
                break
        if matched:
            hits.append(entry)
    # 同一人同一年同一头衔只留一条。
    dedup: Dict[Tuple[str, Any, str], Dict[str, Any]] = {}
    for hit in hits:
        key = (
            normalize_name(str(hit.get("name") or "")),
            hit.get("year"),
            str(hit.get("honor_type") or hit.get("list_id") or ""),
        )
        dedup.setdefault(key, hit)
    return list(dedup.values())


# ---------------------------------------------------------------------------
# OpenAlex / ORCID
# ---------------------------------------------------------------------------
AUTHOR_SELECT_BASIC = (
    "id,display_name,orcid,cited_by_count,works_count,"
    "last_known_institutions,topics"
)
# 中文名桥接需要 display_name_alternatives；预算/接口不可用时回退到 BASIC，
# 以复用既有 openalex_*.json 缓存（缓存 key 含 select，换 select 会 miss）。
AUTHOR_SELECT = AUTHOR_SELECT_BASIC + ",display_name_alternatives"


def _parse_oa_author(record: Dict[str, Any]) -> Dict[str, Any]:
    institutions = []
    for inst in record.get("last_known_institutions") or []:
        name = str(inst.get("display_name") or "").strip()
        if name:
            institutions.append(name)
    topics = []
    for topic in record.get("topics") or []:
        name = str(topic.get("display_name") or "").strip()
        if name:
            topics.append(name)
        for key in ("subfield", "field", "domain"):
            sub = topic.get(key) or {}
            sub_name = str(sub.get("display_name") or "").strip()
            if sub_name:
                topics.append(sub_name)
    alternatives = [
        str(item).strip()
        for item in (record.get("display_name_alternatives") or [])
        if str(item).strip()
    ]
    return {
        "id": str(record.get("id") or "").rstrip("/").split("/")[-1],
        "display_name": str(record.get("display_name") or "").strip(),
        "orcid": normalize_orcid(str(record.get("orcid") or "")),
        "institutions": list(dict.fromkeys(institutions)),
        "topics": list(dict.fromkeys(topics)),
        "works_count": int(record.get("works_count") or 0),
        "cited_by_count": int(record.get("cited_by_count") or 0),
        "alternatives": list(dict.fromkeys(alternatives)),
        # OpenAlex 当前 API 已不再返回 homepage_url；保留读取以防字段回归。
        "homepage_url": str(record.get("homepage_url") or "").strip(),
    }


def openalex_alternatives_available(store: CacheStore) -> bool:
    """探测 OpenAlex 是否可返回 display_name_alternatives。

    429/离线/空结果时返回 False，调用方回退到 AUTHOR_SELECT_BASIC，
    复用既有缓存，避免整批作者查询 miss。
    """
    try:
        data, meta, _ref, _hit = store.get_json(
            "openalex",
            "/authors",
            {
                "filter": "display_name.search:Zhang Wei",
                "per-page": 1,
                "select": AUTHOR_SELECT,
            },
            allow_404=True,
            max_retries=0,
        )
    except OfflineCacheMiss:
        return False
    except Exception:  # noqa: BLE001
        return False
    return bool((data or {}).get("results")) and meta.get("status") in {200, "cache"}


def probe_openalex_chinese_search(
    store: CacheStore, cn_index: Dict[str, List[Dict[str, Any]]]
) -> Dict[str, Any]:
    """用中文名探测 OpenAlex author search 是否可达（任务 B 的显式尝试记录）。"""
    if not cn_index:
        return {"attempted": False, "available": False, "reason": "no_chinese_entries"}
    sample = next(iter(cn_index))
    try:
        data, meta, _ref, _hit = store.get_json(
            "openalex",
            "/authors",
            {
                "filter": "display_name.search:" + sample,
                "per-page": 5,
                "select": AUTHOR_SELECT_BASIC,
            },
            allow_404=True,
            max_retries=0,
        )
    except OfflineCacheMiss:
        return {"attempted": True, "available": False, "reason": "offline_cache_miss"}
    except Exception as exc:  # noqa: BLE001
        return {
            "attempted": True,
            "available": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }
    results = list((data or {}).get("results") or [])
    status = meta.get("status")
    return {
        "attempted": True,
        "available": status in {200, "cache"} and bool(results),
        "status": status,
        "error": meta.get("error") or "",
        "sample": sample,
        "results": len(results),
    }


def _oa_author_query(
    store: CacheStore,
    names: Sequence[str],
    *,
    per_page: int = 200,
    select: str = AUTHOR_SELECT,
) -> List[Dict[str, Any]]:
    if not names:
        return []
    filter_value = "display_name.search:" + "|".join(names)
    params = {
        "filter": filter_value,
        "per-page": max(1, min(int(per_page), 200)),
        "select": select,
    }
    try:
        data, meta, ref, hit = store.get_json(
            "openalex", "/authors", params, allow_404=True
        )
    except OfflineCacheMiss:
        return []
    except Exception:  # noqa: BLE001
        return []
    results = list((data or {}).get("results") or [])
    return [_parse_oa_author(item) for item in results]


def query_openalex_authors(
    store: CacheStore,
    names: Sequence[str],
    *,
    chunk_size: int = 20,
    per_name_names: Sequence[str] = (),
    per_name_per_page: int = 50,
    use_alternatives: bool = True,
) -> Dict[str, Any]:
    """批量 + 定向查询；返回 name_norm -> records 与请求诊断。"""
    name_set = {normalize_name(n) for n in names if normalize_name(n)}
    records: Dict[str, List[Dict[str, Any]]] = {n: [] for n in name_set}
    stats = {
        "batch_queries": 0,
        "per_name_queries": 0,
        "returned": 0,
        "errors": [],
        "use_alternatives": use_alternatives,
    }
    select = AUTHOR_SELECT if use_alternatives else AUTHOR_SELECT_BASIC

    ordered = sorted(name_set)
    for start in range(0, len(ordered), max(1, chunk_size)):
        chunk = ordered[start : start + max(1, chunk_size)]
        stats["batch_queries"] += 1
        for rec in _oa_author_query(store, chunk, per_page=200, select=select):
            norm = normalize_name(rec["display_name"])
            if norm in records:
                if all(r["id"] != rec["id"] for r in records[norm]):
                    records[norm].append(rec)
                    stats["returned"] += 1

    # 官方名单命中的姓名，单独查，避免被同名高被引记录挤出 top 200。
    for name in list(dict.fromkeys(per_name_names)):
        norm = normalize_name(name)
        if not norm:
            continue
        stats["per_name_queries"] += 1
        for rec in _oa_author_query(
            store, [name], per_page=per_name_per_page, select=select
        ):
            if normalize_name(rec["display_name"]) == norm:
                if all(r["id"] != rec["id"] for r in records[norm]):
                    records[norm].append(rec)
                    stats["returned"] += 1
    return {"records": records, "stats": stats}


def orcid_current_institution(store: CacheStore, orcid_id: str) -> Dict[str, Any]:
    """用 ORCID employments 校正 OpenAlex 合并记录里的机构。"""
    oid = normalize_orcid(orcid_id)
    if not oid:
        return {"organization": "", "role": "", "start": "", "end": ""}
    try:
        data, _meta, _ref, _hit = store.get_json(
            "orcid", f"/{oid}/employments", {}, allow_404=True
        )
    except OfflineCacheMiss:
        return {"organization": "", "role": "", "start": "", "end": ""}
    except Exception:  # noqa: BLE001
        return {"organization": "", "role": "", "start": "", "end": ""}
    employments = orcid_mod.parse_employments(data)
    if not employments:
        return {"organization": "", "role": "", "start": "", "end": ""}

    def rank(item: Dict[str, str]) -> Tuple[int, int, int]:
        end = str(item.get("end") or "")
        ongoing = 1 if not end or end.isdigit() and int(end) >= datetime.now().year - 1 else 0
        start = int(item["start"]) if str(item.get("start") or "").isdigit() else 0
        return (ongoing, start, 1 if item.get("organization") else 0)

    best = sorted(employments, key=rank, reverse=True)[0]
    return best


def orcid_researcher_urls(store: CacheStore, orcid_id: str) -> List[str]:
    oid = normalize_orcid(orcid_id)
    if not oid:
        return []
    try:
        data, _meta, _ref, _hit = store.get_json(
            "orcid", f"/{oid}/researcher-urls", {}, allow_404=True
        )
    except OfflineCacheMiss:
        return []
    except Exception:  # noqa: BLE001
        return []
    out: List[str] = []
    for item in (data or {}).get("researcher-url") or []:
        url = ((item.get("url") or {}).get("value") or "").strip()
        if url and url not in out:
            out.append(url)
    return out


# ---------------------------------------------------------------------------
# 身份与头衔
# ---------------------------------------------------------------------------
def _inst_tokens(text: str) -> Set[str]:
    norm = normalize_name(text)
    tokens = {t for t in norm.split() if t and t not in _GENERIC_INST_TOKENS}
    # 中文机构名不拆 token。
    if re.search(r"[一-鿿]", text or ""):
        tokens.add(re.sub(r"\s+", "", text))
    return tokens


def institution_overlap(expected: str, candidates: Sequence[str]) -> bool:
    if not expected:
        return False
    exp = _inst_tokens(expected)
    if not exp:
        return False
    exp_norm = normalize_name(expected)
    aliases = _INSTITUTION_ALIASES.get(exp_norm, [])
    exp_all = set(exp)
    for alias in aliases:
        exp_all.update(_inst_tokens(alias))
    for cand in candidates:
        cand_norm = normalize_name(cand)
        if not cand_norm:
            continue
        if exp_norm and (exp_norm in cand_norm or cand_norm in exp_norm):
            return True
        for alias in aliases:
            if alias and alias in cand_norm:
                return True
        if exp_all & _inst_tokens(cand):
            return True
    return False


def expand_field_keywords(field_keywords: Sequence[str]) -> List[str]:
    out: List[str] = []
    for item in field_keywords:
        key = normalize_name(item)
        if not key:
            continue
        if key not in out:
            out.append(key)
        for syn in _FIELD_SYNONYMS.get(key, ()):
            if syn not in out:
                out.append(syn)
    return out


def topic_hits(record: Dict[str, Any], field_keywords: Sequence[str]) -> int:
    expanded = expand_field_keywords(field_keywords)
    if not expanded:
        return 0
    texts = [normalize_name(t) for t in record.get("topics") or []]
    hit = 0
    for keyword in expanded:
        for text in texts:
            if keyword and keyword in text:
                hit += 1
                break
    return hit


def _target_scholar_ids(scholar: Dict[str, Any]) -> Set[str]:
    ids: Set[str] = set()
    for key in ("author_ids", "author_ids_input"):
        for item in scholar.get(key) or []:
            ids.add(str(item).strip())
    return ids


def _is_target_name(candidate: Dict[str, Any], scholar: Dict[str, Any]) -> bool:
    names = {normalize_name(str(scholar.get("name") or "")),
             normalize_name(str(scholar.get("name_en") or ""))}
    return candidate.get("name_norm") in names


def resolve_identity(
    candidate: Dict[str, Any],
    records: Sequence[Dict[str, Any]],
    official_hits: Sequence[Dict[str, Any]],
    field_keywords: Sequence[str],
    scholar: Dict[str, Any],
) -> Dict[str, Any]:
    """姓名 + 机构 + topic 身份门；歧义时 candidate=False，不静默选。"""
    norm = candidate.get("name_norm") or normalize_name(candidate.get("name") or "")
    reasons: List[str] = []
    exact = [
        r for r in records
        if normalize_name(r.get("display_name") or "") == norm
    ]
    # ORCID 优先。
    candidate_orcid = normalize_orcid(str(candidate.get("orcid") or ""))
    if candidate_orcid:
        by_orcid = [r for r in exact if r.get("orcid") == candidate_orcid]
        if by_orcid:
            exact = by_orcid
            reasons.append(f"ORCID {candidate_orcid} 命中")
    if not exact:
        return {
            "candidate": False,
            "identity_status": "identity_not_found",
            "selected": None,
            "reasons": ["OpenAlex 未找到同名作者记录"],
            "topic_hits": 0,
        }

    target_ids = _target_scholar_ids(scholar)
    target_name = _is_target_name(candidate, scholar)
    if target_name:
        target_records = [r for r in exact if r["id"] in target_ids]
        if target_records:
            return {
                "candidate": False,
                "identity_status": "target_scholar_excluded",
                "selected": target_records[0],
                "reasons": ["候选姓名与被调查学者相同，且作者 id 属于目标学者；不计入 roster"],
                "topic_hits": 0,
            }

    selected: Optional[Dict[str, Any]] = None
    status = "unknown"
    if official_hits:
        official_affs = [str(h.get("affiliation") or "") for h in official_hits if h.get("affiliation")]
        if official_affs:
            matching = [
                r for r in exact
                if any(institution_overlap(aff, r.get("institutions") or []) for aff in official_affs)
            ]
            if len(matching) == 1:
                selected = matching[0]
                status = "official_affiliation_match"
                reasons.append("官方名单机构与 OpenAlex 记录一致，唯一命中")
            elif len(matching) > 1:
                reasons.append(
                    f"官方名单机构匹配到 {len(matching)} 个同名 OpenAlex 记录，无法唯一确定"
                )
                return {
                    "candidate": False,
                    "identity_status": "ambiguous_identity",
                    "selected": None,
                    "reasons": reasons,
                    "topic_hits": 0,
                }
            else:
                reasons.append("官方名单机构与所有同名 OpenAlex 记录均不一致")
                return {
                    "candidate": False,
                    "identity_status": "official_affiliation_mismatch",
                    "selected": None,
                    "reasons": reasons,
                    "topic_hits": 0,
                }
        else:
            if len(exact) == 1:
                selected = exact[0]
                status = "official_name_unique"
                reasons.append("官方名单命中，OpenAlex 同名记录唯一")
            else:
                reasons.append(
                    f"官方名单命中，但有 {len(exact)} 个同名 OpenAlex 记录，名单未给机构"
                )
                return {
                    "candidate": False,
                    "identity_status": "ambiguous_identity",
                    "selected": None,
                    "reasons": reasons,
                    "topic_hits": 0,
                }
    else:
        if len(exact) == 1:
            selected = exact[0]
            status = "openalex_unique_name"
            reasons.append("OpenAlex 同名记录唯一")
        else:
            scored = [(topic_hits(r, field_keywords), r) for r in exact]
            best = max((s for s, _ in scored), default=0)
            top = [r for s, r in scored if best > 0 and s == best]
            if best > 0 and len(top) == 1:
                selected = top[0]
                status = "topic_disambiguated"
                reasons.append(
                    f"{len(exact)} 个同名记录中仅 1 个的 topic 与领域关键词重合"
                )
            else:
                reasons.append(
                    f"{len(exact)} 个同名 OpenAlex 记录，机构未知且 topic 不能唯一定位"
                )
                return {
                    "candidate": False,
                    "identity_status": "ambiguous_identity",
                    "selected": None,
                    "reasons": reasons,
                    "topic_hits": best,
                }

    hits = topic_hits(selected, field_keywords) if selected else 0
    if selected and field_keywords and selected.get("topics") and hits == 0:
        if not (official_hits and status == "official_affiliation_match"):
            return {
                "candidate": False,
                "identity_status": "topic_outlier",
                "selected": selected,
                "reasons": reasons + ["同名记录的 topic 与领域关键词完全不重合"],
                "topic_hits": 0,
            }
    if selected and not selected.get("topics"):
        reasons.append("OpenAlex 记录无 topics，topic 门未触发")
    return {
        "candidate": True,
        "identity_status": status,
        "selected": selected,
        "reasons": reasons or ["身份门通过"],
        "topic_hits": hits,
    }


def _person_first_last(name: str) -> Tuple[str, str]:
    tokens = [t for t in re.split(r"[^a-z0-9]+", (name or "").lower()) if t]
    if not tokens:
        return "", ""
    return tokens[0], tokens[-1]


def _same_person_name(a: str, b: str) -> bool:
    """同一篇论文作者表内的人名匹配：全名相同，或 given + family 相同。"""
    na, nb = normalize_name(a), normalize_name(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    fa, la = _person_first_last(a)
    fb, lb = _person_first_last(b)
    return bool(fa and la and fa == fb and la == lb)


def citer_affiliation_match(
    expected_affiliations: Sequence[str],
    institutions: Sequence[str],
    raw_affiliations: Sequence[str],
    *,
    author_orcid: str = "",
    official_orcids: Sequence[str] = (),
) -> Dict[str, Any]:
    """施引论文作者机构 vs 官方名单机构：token 重合 >= 2 或 ORCID 精确。"""
    a_orcid = normalize_orcid(author_orcid)
    official_norm = {
        normalize_orcid(o) for o in official_orcids if normalize_orcid(o)
    }
    if a_orcid and a_orcid in official_norm:
        return {
            "matched": True,
            "basis": f"ORCID 精确匹配 {a_orcid}",
            "official_affiliation": "",
            "citer_affiliation": "",
        }
    cand_texts = [
        str(x)
        for x in list(institutions or []) + list(raw_affiliations or [])
        if str(x).strip()
    ]
    for expected in expected_affiliations:
        expected = str(expected or "").strip()
        if not expected:
            continue
        exp_tokens = _inst_tokens(expected)
        if not exp_tokens:
            continue
        for cand in cand_texts:
            overlap = exp_tokens & _inst_tokens(cand)
            if len(overlap) >= 2:
                return {
                    "matched": True,
                    "basis": "机构 token 重合 " + ", ".join(sorted(overlap)),
                    "official_affiliation": expected,
                    "citer_affiliation": cand,
                }
    return {
        "matched": False,
        "basis": "",
        "official_affiliation": "",
        "citer_affiliation": "",
    }


def _citing_work_authors(
    work: Dict[str, Any],
    candidate_name: str,
    aliases: Sequence[str],
) -> List[Dict[str, Any]]:
    """在 OpenAlex work 的作者列表里找出候选人对应的 authorship。"""
    targets = [candidate_name, *[a for a in aliases if a]]
    out: List[Dict[str, Any]] = []
    for item in work.get("authorships") or []:
        author = item.get("author") or {}
        name = str(author.get("display_name") or "").strip()
        if not name:
            continue
        if not any(_same_person_name(name, target) for target in targets):
            continue
        out.append(
            {
                "author_name": name,
                "author_id": str(author.get("id") or "").rstrip("/").split("/")[-1],
                "orcid": normalize_orcid(str(author.get("orcid") or "")),
                "institutions": [
                    str(inst.get("display_name") or "").strip()
                    for inst in item.get("institutions") or []
                    if str(inst.get("display_name") or "").strip()
                ],
                "raw_affiliations": [
                    str(x).strip()
                    for x in item.get("raw_affiliation_strings") or []
                    if str(x).strip()
                ],
            }
        )
    return out


def disambiguate_by_citers(
    candidate: Dict[str, Any],
    records: Sequence[Dict[str, Any]],
    official_hits: Sequence[Dict[str, Any]],
    store: CacheStore,
    *,
    log: Optional[Callable[..., None]] = None,
) -> Dict[str, Any]:
    """同名消歧（citer-affiliation first）。

    对每个「官方名单命中但 OpenAlex 多记录」的候选，回到施引论文的
    OpenAlex authorships 取该作者的 institution/ORCID，与官方名单机构对齐：
    token 重合 >= 2 或 ORCID 精确才升级；只凭姓名不升级。
    """
    expected_affs = [
        str(h.get("affiliation") or "")
        for h in official_hits
        if h.get("affiliation")
    ]
    official_orcids = [
        str(h.get("orcid") or "") for h in official_hits if h.get("orcid")
    ]
    if candidate.get("orcid"):
        official_orcids.append(str(candidate["orcid"]))
    records_by_id = {str(r.get("id") or ""): r for r in records}
    evidence: List[Dict[str, Any]] = []
    aligned: List[Dict[str, Any]] = []
    cache_refs: List[str] = []

    for paper in candidate.get("matched_citing_papers") or []:
        doi = str(paper.get("doi") or "")
        title = str(paper.get("title") or "")
        year = paper.get("year")
        try:
            work, _meta, refs = openalex_works.work_for_citing(
                store,
                doi=doi,
                title=title,
                year=year if isinstance(year, int) else None,
            )
        except Exception as exc:  # noqa: BLE001
            evidence.append(
                {
                    **paper,
                    "citer_lookup": "error",
                    "citer_error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        cache_refs.extend(refs)
        work_id = str(work.get("id") or "").rstrip("/").split("/")[-1] if work else ""
        if not work:
            evidence.append({**paper, "citer_lookup": "not_found"})
            continue
        matches = _citing_work_authors(
            work, candidate["name"], candidate.get("aliases") or []
        )
        if not matches:
            evidence.append(
                {
                    **paper,
                    "citer_lookup": "author_not_found",
                    "citer_work_id": work_id,
                }
            )
            continue
        if len(matches) > 1:
            evidence.append(
                {
                    **paper,
                    "citer_lookup": "ambiguous_author",
                    "citer_work_id": work_id,
                    "citer_candidates": matches,
                }
            )
            continue
        match = matches[0]
        aff = citer_affiliation_match(
            expected_affs,
            match["institutions"],
            match["raw_affiliations"],
            author_orcid=match["orcid"],
            official_orcids=official_orcids,
        )
        ev = {
            **paper,
            "citer_lookup": "found",
            "citer_work_id": work_id,
            "citer_author_id": match["author_id"],
            "citer_author_name": match["author_name"],
            "citer_orcid": match["orcid"],
            "citer_institutions": match["institutions"],
            "citer_raw_affiliations": match["raw_affiliations"],
            "citer_match_basis": aff["basis"],
            "citer_official_affiliation": aff["official_affiliation"],
            "citer_aligned": bool(aff["matched"]),
        }
        evidence.append(ev)
        if aff["matched"]:
            aligned.append(
                {
                    "evidence": ev,
                    "record": records_by_id.get(match["author_id"]),
                    "author_id": match["author_id"],
                }
            )

    if not aligned:
        found = [e for e in evidence if e.get("citer_lookup") == "found"]
        has_institution = any(
            (e.get("citer_institutions") or e.get("citer_raw_affiliations"))
            for e in found
        )
        if has_institution:
            reason = "施引论文作者机构与官方名单机构不一致，保留 ambiguous_identity"
        else:
            reason = "施引论文未取到该作者的 OpenAlex 机构信息，保留 ambiguous_identity"
        return {
            "attempted": True,
            "resolved": False,
            "selected": None,
            "evidence": evidence,
            "reason": reason,
            "cache_refs": cache_refs,
        }

    ids = {a["author_id"] for a in aligned}
    if len(ids) > 1:
        return {
            "attempted": True,
            "resolved": False,
            "selected": None,
            "evidence": evidence,
            "reason": f"施引论文对齐到 {len(ids)} 个不同 OpenAlex 作者 id，无法唯一确定",
            "cache_refs": cache_refs,
        }

    chosen = aligned[0]
    selected = chosen["record"]
    if selected is None:
        # citer 作者 id 未出现在同名记录里：用作品作者信息补一个最小记录，
        # 后续仍要过源码里的机构/topic 字段，不伪造头衔。
        selected = {
            "id": chosen["author_id"],
            "display_name": chosen["evidence"].get("citer_author_name")
            or candidate["name"],
            "orcid": chosen["evidence"].get("citer_orcid") or "",
            "institutions": chosen["evidence"].get("citer_institutions") or [],
            "topics": [],
            "works_count": 0,
            "cited_by_count": 0,
        }
    return {
        "attempted": True,
        "resolved": True,
        "selected": selected,
        "evidence": evidence,
        "reason": "施引论文作者机构与官方名单机构对齐",
        "match_basis": chosen["evidence"].get("citer_match_basis"),
        "official_affiliation": chosen["evidence"].get("citer_official_affiliation"),
        "citer_author_id": chosen["author_id"],
        "citer_institutions": chosen["evidence"].get("citer_institutions") or [],
        "cache_refs": cache_refs,
    }


# ---------------------------------------------------------------------------
# 中文院士桥接（CAS/CAE 中文名 <-> 英文施引作者）
# ---------------------------------------------------------------------------
def build_chinese_name_index(
    entries: Sequence[Dict[str, Any]],
) -> Dict[str, List[Dict[str, Any]]]:
    """中文姓名（normalize 后）-> CAS/CAE entry 列表。"""
    index: Dict[str, List[Dict[str, Any]]] = {}
    for entry in entries:
        if str(entry.get("list_id") or "") not in CHINESE_BRIDGE_LIST_IDS:
            continue
        name = str(entry.get("name") or "")
        if not re.search(r"[一-鿿]", name):
            continue
        key = normalize_name(name)
        if not key:
            continue
        index.setdefault(key, []).append(entry)
    return index


def _cn_institution_variants(chinese_inst: str) -> List[str]:
    text = re.sub(r"\s+", "", chinese_inst or "")
    out: List[str] = []
    for cn, english in _CN_INSTITUTION_ALIASES.items():
        if cn and cn in text:
            for item in english:
                if item not in out:
                    out.append(item)
    return out


def _chinese_institution_match(
    chinese_institutions: Sequence[str],
    record_institutions: Sequence[str],
    record_raw: Sequence[str],
) -> Dict[str, Any]:
    cand_texts = [
        str(x)
        for x in list(record_institutions or []) + list(record_raw or [])
        if str(x).strip()
    ]
    for cn in chinese_institutions:
        for en in _cn_institution_variants(cn):
            en_norm = normalize_name(en)
            en_tokens = _inst_tokens(en)
            for cand in cand_texts:
                cand_norm = normalize_name(cand)
                if not cand_norm:
                    continue
                if en_norm and (en_norm in cand_norm or cand_norm in en_norm):
                    return {
                        "matched": True,
                        "chinese_institution": cn,
                        "english_institution": en,
                        "basis": "机构字符串包含",
                    }
                overlap = en_tokens & _inst_tokens(cand)
                if len(overlap) >= 2:
                    return {
                        "matched": True,
                        "chinese_institution": cn,
                        "english_institution": en,
                        "basis": "机构 token 重合 " + ", ".join(sorted(overlap)),
                    }
    return {
        "matched": False,
        "chinese_institution": "",
        "english_institution": "",
        "basis": "",
    }


def _extract_election_year(text: str, honor_word: str = "") -> Optional[int]:
    """从院士详情页提取当选年份：'2017年当选中国工程院院士'。"""
    if not text:
        return None
    for match in re.finditer(
        r"(?<!\d)((?:19|20)\d{2})\s*年\s*(?:当选|增选)", text
    ):
        year = int(match.group(1))
        if 1950 <= year <= datetime.now().year + 1:
            return year
    if honor_word:
        for sentence in _sentence_context(text):
            if honor_word and honor_word in sentence:
                years = [
                    int(y)
                    for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", sentence)
                    if 1950 <= int(y) <= datetime.now().year + 1
                ]
                if years:
                    return years[0]
    return None


def _bridge_entry_year_institution(
    entry: Dict[str, Any],
    *,
    store: CacheStore,
    cache_dir: Path,
    offline: bool,
    refresh: bool = False,
) -> Dict[str, Any]:
    """为 CAS/CAE entry 取当选年份与具体机构（seed 优先，其次详情页）。"""
    year = entry.get("year")
    affiliation = str(entry.get("affiliation") or "").strip()
    detail_url = str(entry.get("source_url") or "")
    text = ""
    need_detail = bool(detail_url) and (
        not year or affiliation in _CN_ACADEMY_NAMES or not affiliation
    )
    if need_detail:
        safe = hashlib.sha1(detail_url.encode("utf-8")).hexdigest()[:24]
        fetched = _fetch_text(
            detail_url,
            cache_path=cache_dir / "chinese_bridge" / f"{safe}.html",
            offline=offline,
            refresh=refresh,
        )
        if fetched.get("status") in {200, "cache"} and fetched.get("text"):
            text = _page_text(fetched["text"])
    if not year and text:
        year = _extract_election_year(text, str(entry.get("honor_type") or ""))
    institution_cn = ""
    if affiliation and affiliation not in _CN_ACADEMY_NAMES:
        institution_cn = affiliation
    elif text:
        found = [
            cn
            for cn in _CN_INSTITUTION_ALIASES
            if cn not in _CN_ACADEMY_NAMES and cn in text
        ]
        if found:
            institution_cn = max(found, key=len)
    return {
        "year": year,
        "institution_cn": institution_cn,
        "detail_url": detail_url,
        "detail_fetched": bool(text),
    }


def chinese_bridge_candidate(
    candidate: Dict[str, Any],
    records: Sequence[Dict[str, Any]],
    cn_index: Dict[str, List[Dict[str, Any]]],
    store: CacheStore,
    *,
    cache_dir: Path,
    offline: bool,
    refresh: bool = False,
    alternatives_available: bool = True,
) -> Dict[str, Any]:
    """检查候选 OpenAlex 记录的中文别名是否命中 CAS/CAE，并用机构+年份核验。"""
    alt_hits: List[Dict[str, Any]] = []
    for record in records:
        for alt in record.get("alternatives") or []:
            if not re.search(r"[一-鿿]", alt or ""):
                continue
            key = normalize_name(alt)
            if key and key in cn_index:
                for entry in cn_index[key]:
                    alt_hits.append(
                        {
                            "record": record,
                            "chinese_name": alt,
                            "entry": entry,
                        }
                    )
    if not alt_hits:
        reason = (
            "本轮 OpenAlex display_name_alternatives 不可用"
            "（429/离线/未返回），中文名桥接未命中"
            if not alternatives_available
            else "候选的 OpenAlex 记录没有与 CAS/CAE 中文名匹配的别名"
        )
        return {
            "status": "not_hit",
            "hits": [],
            "alternatives_available": alternatives_available,
            "reason": reason,
        }

    details: List[Dict[str, Any]] = []
    verified: Optional[Dict[str, Any]] = None
    for hit in alt_hits:
        record = hit["record"]
        entry = hit["entry"]
        info = _bridge_entry_year_institution(
            entry,
            store=store,
            cache_dir=cache_dir,
            offline=offline,
            refresh=refresh,
        )
        inst_match = _chinese_institution_match(
            [info["institution_cn"]] if info["institution_cn"] else [],
            record.get("institutions") or [],
            [],
        )
        detail = {
            "openalex_id": record.get("id"),
            "openalex_name": record.get("display_name"),
            "chinese_name": hit["chinese_name"],
            "list_id": entry.get("list_id"),
            "honor_type": entry.get("honor_type"),
            "source_url": entry.get("source_url"),
            "institution_cn": info["institution_cn"],
            "openalex_institutions": record.get("institutions") or [],
            "institution_match": bool(inst_match["matched"]),
            "institution_basis": inst_match["basis"],
            "year": info["year"],
            "detail_fetched": info["detail_fetched"],
            "detail_url": info["detail_url"],
        }
        if inst_match["matched"] and info["year"]:
            detail["status"] = "verified"
            if verified is None:
                verified = {
                    "record": record,
                    "entry": entry,
                    "detail": detail,
                    "year": info["year"],
                    "institution_basis": inst_match["basis"],
                    "institution_cn": info["institution_cn"],
                }
        elif inst_match["matched"]:
            detail["status"] = "matched_missing_year"
        elif info["institution_cn"]:
            detail["status"] = "institution_mismatch"
        else:
            detail["status"] = "institution_unverified"
        details.append(detail)

    if verified is not None:
        entry = verified["entry"]
        synthetic_hit = {
            "name": str(entry.get("name") or candidate.get("name") or ""),
            "affiliation": str(entry.get("affiliation") or ""),
            "year": verified["year"],
            "source_url": str(entry.get("source_url") or ""),
            "list_id": str(entry.get("list_id") or ""),
            "list_name": str(entry.get("list_name") or ""),
            "tier": "T1",
            "honor_type": str(entry.get("honor_type") or ""),
            "raw_text": str(entry.get("name") or ""),
            "bridge": "chinese_name_openalex_alternatives",
            "bridge_institution": verified["institution_cn"],
            "bridge_match_basis": verified["institution_basis"],
        }
        return {
            "status": "verified",
            "hits": details,
            "selected": verified["record"],
            "synthetic_hit": synthetic_hit,
            "alternatives_available": alternatives_available,
            "reason": "OpenAlex 中文别名命中 CAS/CAE + 机构/年份核验通过",
        }
    # 命中中文别名但未通过机构/年份：不升级。
    if any(d.get("status") == "institution_mismatch" for d in details):
        status = "institution_mismatch"
        reason = "中文名桥接命中，但 OpenAlex 机构与院士机构不符"
    elif any(d.get("status") == "matched_missing_year" for d in details):
        status = "matched_missing_year"
        reason = "中文名桥接命中且机构相符，但缺少当选年份，按合同不升 T1"
    else:
        status = "institution_unverified"
        reason = "中文名桥接命中，但没有可核验的院士机构，不再升级"
    return {
        "status": status,
        "hits": details,
        "alternatives_available": alternatives_available,
        "reason": reason,
    }


def _homepage_from_config(
    homepages: Dict[str, str], name: str, orcid: str
) -> str:
    for key in (normalize_name(name), normalize_orcid(orcid), orcid):
        if key and homepages.get(key):
            return str(homepages[key])
    return ""


def _page_text(html: str) -> str:
    if BeautifulSoup is None:
        return re.sub(r"<[^>]+>", " ", html or "")
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True))


def _year_near(text: str, start: int, end: int) -> Optional[int]:
    window = text[max(0, start - 160) : min(len(text), end + 160)]
    years = [int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", window)]
    years = [y for y in years if 1950 <= y <= datetime.now().year + 1]
    return years[0] if years else None


def _sentence_context(text: str) -> List[str]:
    return [
        item.strip()
        for item in re.split(r"(?<=[.!?。！？])\s+|\n+", text or "")
        if item.strip()
    ]


def _honor_in_context(
    text: str, name: str, keyword: str, *, page_has_name: bool
) -> Tuple[bool, Optional[int], str]:
    """头衔必须出现在候选人本人语境里，避免把导师/合作者的 Fellow 算到本人头上。

    接受条件：
    - 同一句同时含候选人姓名和头衔关键词；且关键词不在别人的括号头衔里；
    - 或页面含候选人姓名，且同句是第一人称自我介绍（I am / my name is ...）。
    """
    name_norm = normalize_name(name)
    key = keyword.lower()
    for sentence in _sentence_context(text):
        low = sentence.lower()
        if key not in low:
            continue
        sent_norm = normalize_name(sentence)
        name_here = bool(name_norm and name_norm in sent_norm)
        first_person = bool(
            re.search(r"\b(i am|i have been|i was|my name is|i'm|i’m)\b", low)
        )
        if not (name_here or (page_has_name and first_person)):
            continue
        # 关键词若在括号里，且括号前 80 字符内没有候选人姓名，则多半是别人的头衔。
        idx = low.find(key)
        open_paren = low.rfind("(", max(0, idx - 120), idx)
        if open_paren >= 0:
            before = normalize_name(sentence[max(0, open_paren - 100) : open_paren])
            if name_norm and name_norm not in before:
                continue
        year = None
        years = [
            int(y)
            for y in re.findall(r"(?<!\d)((?:19|20)\d{2})(?!\d)", sentence)
            if 1950 <= int(y) <= datetime.now().year + 1
        ]
        if years:
            year = years[0]
        return True, year, sentence
    return False, None, ""


def homepage_evidence(
    candidate: Dict[str, Any],
    selected: Optional[Dict[str, Any]],
    *,
    homepages: Dict[str, str],
    store: CacheStore,
    cache_dir: Path,
    offline: bool,
    refresh: bool = False,
) -> Dict[str, Any]:
    name = str(candidate.get("name") or "")
    orcid = normalize_orcid(str((selected or {}).get("orcid") or candidate.get("orcid") or ""))
    url = _homepage_from_config(homepages, name, orcid)
    source = "config"
    if not url and selected and selected.get("homepage_url"):
        url = str(selected["homepage_url"])
        source = "openalex_homepage"
    if not url and orcid:
        urls = orcid_researcher_urls(store, orcid)
        if urls:
            url = urls[0]
            source = "orcid_researcher_urls"
    if not url:
        return {
            "status": "not_available",
            "url": "",
            "source": "",
            "tier": None,
            "honor_type": "",
            "year": None,
            "matched_keywords": [],
        }
    safe = hashlib.sha1(url.encode("utf-8")).hexdigest()[:24]
    cache_path = cache_dir / "homepage" / f"{safe}.html"
    fetched = _fetch_text(url, cache_path=cache_path, offline=offline, refresh=refresh)
    if fetched.get("status") not in {200, "cache"} or not fetched.get("text"):
        return {
            "status": f"fetch_{fetched.get('status')}",
            "url": url,
            "source": source,
            "tier": None,
            "honor_type": "",
            "year": None,
            "matched_keywords": [],
            "error": fetched.get("error"),
        }
    text = _page_text(fetched["text"])
    page_norm = normalize_name(text[:30000])
    name_norm = normalize_name(name)
    page_has_name = bool(name_norm and name_norm in page_norm)
    result: Dict[str, Any] = {
        "status": "fetched",
        "url": url,
        "source": source,
        "tier": None,
        "honor_type": "",
        "year": None,
        "matched_keywords": [],
        "text_sha256": sha256_text(text),
        "name_in_page": page_has_name,
        "institution_checked": False,
        "institution_conflict": False,
    }
    # 主页机构与 OpenAlex 选中记录交叉核验：同名不同机构时不能升 T3。
    selected_insts = (selected or {}).get("institutions") or []
    if selected_insts:
        page_has_inst_word = bool(
            re.search(
                r"\b(university|institute|college|academy|school|laboratory)\b",
                text.lower(),
            )
        )
        inst_ok = any(institution_overlap(inst, [text]) for inst in selected_insts)
        result["institution_checked"] = page_has_inst_word
        result["institution_conflict"] = bool(page_has_inst_word and not inst_ok)
        result["selected_institutions"] = list(selected_insts)

    def find(keyword: str) -> Tuple[bool, Optional[int], str]:
        return _honor_in_context(
            text, name, keyword, page_has_name=page_has_name
        )

    for keyword in HONOR_T1_PATTERNS:
        ok, year, sentence = find(keyword)
        if ok:
            result.update(
                {
                    "tier": "T1",
                    "honor_type": "主页显示：" + keyword,
                    "year": year,
                    "matched_keywords": [keyword],
                    "evidence_sentence": sentence,
                }
            )
            return result
    for keyword in HONOR_T2_PATTERNS:
        ok, year, sentence = find(keyword)
        if ok:
            result.update(
                {
                    "tier": "T2",
                    "honor_type": "主页显示：" + keyword,
                    "year": year,
                    "matched_keywords": [keyword],
                    "evidence_sentence": sentence,
                }
            )
            return result
    # T3：主页可核验的教授/研究者，不写 Fellow/院士。
    for keyword in ("professor", "chair professor", "distinguished professor", "principal researcher", "researcher"):
        ok, _year, sentence = find(keyword)
        if ok:
            result.update(
                {
                    "tier": "T3",
                    "honor_type": T3_HONOR_TYPES[0],
                    "year": None,
                    "matched_keywords": [keyword],
                    "evidence_sentence": sentence,
                }
            )
            return result
    return result


def _honor_tier(honor_type: str, default_tier: str) -> str:
    low = (honor_type or "").lower()
    if any(p in low for p in HONOR_T1_PATTERNS):
        return "T1"
    if any(p in low for p in HONOR_T2_PATTERNS):
        return "T2"
    return default_tier


def assign_tier(
    *,
    official_hits: Sequence[Dict[str, Any]],
    homepage: Dict[str, Any],
    candidate_ok: bool,
) -> Dict[str, Any]:
    """T1/T2 必须有 source_url + year；否则降级。T3 不写 Fellow/院士。"""
    if not candidate_ok:
        return {
            "tier": "candidate",
            "honor_type": "",
            "source_url": "",
            "year": None,
            "verification_status": "rejected",
            "tier_reason": "身份门未通过",
            "match_basis": "",
        }

    official = sorted(
        official_hits,
        key=lambda h: (TIER_ORDER.get(_honor_tier(str(h.get("honor_type") or ""), str(h.get("tier") or "T2")), 9)),
    )
    for hit in official:
        tier = _honor_tier(str(hit.get("honor_type") or ""), str(hit.get("tier") or "T2"))
        source_url = str(hit.get("source_url") or "")
        year = hit.get("year")
        if tier in {"T1", "T2"} and source_url and year:
            return {
                "tier": tier,
                "honor_type": str(hit.get("honor_type") or ""),
                "source_url": source_url,
                "year": int(year) if str(year).isdigit() else year,
                "verification_status": "verified_official_list",
                "tier_reason": f"官方名单 {hit.get('list_id') or ''} 命中，含 source_url + year",
                "match_basis": (
                    f"官方名单 {hit.get('list_id') or ''} {year}"
                    + (
                        " + 中文名桥接机构 " + str(hit.get("bridge_match_basis"))
                        if hit.get("bridge_match_basis")
                        else ""
                    )
                ),
            }
        if tier in {"T1", "T2"}:
            # 头衔存在但年份缺失：保留为待核验候选，不硬升 T1/T2。
            return {
                "tier": "candidate",
                "honor_type": str(hit.get("honor_type") or ""),
                "source_url": source_url,
                "year": year,
                "verification_status": "candidate_missing_year",
                "tier_reason": "官方名单命中但缺少年份，按合同不升 T1/T2",
                "match_basis": f"官方名单 {hit.get('list_id') or ''}（缺年份）",
            }

    hp_tier = homepage.get("tier")
    hp_url = str(homepage.get("url") or "")
    hp_year = homepage.get("year")
    if hp_tier in {"T1", "T2"} and hp_url and hp_year:
        honor = str(homepage.get("honor_type") or "")
        return {
            "tier": hp_tier,
            "honor_type": honor,
            "source_url": hp_url,
            "year": int(hp_year) if str(hp_year).isdigit() else hp_year,
            "verification_status": "verified_homepage",
            "tier_reason": "主页命中头衔关键词且含年份",
            "match_basis": "主页语境：" + honor,
        }
    if hp_tier in {"T1", "T2"}:
        return {
            "tier": "candidate",
            "honor_type": str(homepage.get("honor_type") or ""),
            "source_url": hp_url,
            "year": hp_year,
            "verification_status": "candidate_missing_year",
            "tier_reason": "主页命中头衔关键词但缺年份，按合同不升 T1/T2",
            "match_basis": "主页语境（缺年份）",
        }
    if hp_tier == "T3" and hp_url:
        honor = str(homepage.get("honor_type") or T3_HONOR_TYPES[0])
        # 硬保证：T3 不写 Fellow / 院士。
        if any(p in honor.lower() for p in HONOR_T1_PATTERNS + HONOR_T2_PATTERNS):
            honor = T3_HONOR_TYPES[0]
        return {
            "tier": "T3",
            "honor_type": honor,
            "source_url": hp_url,
            "year": None,
            "verification_status": "verified_homepage",
            "tier_reason": "主页可核验的教授/研究者；未写 Fellow/院士",
            "match_basis": "主页语境：" + honor,
        }

    return {
        "tier": "candidate",
        "honor_type": "",
        "source_url": "",
        "year": None,
        "verification_status": "candidate_unverified",
        "tier_reason": "未命中官方名单/主页头衔；保留为候选",
        "match_basis": "",
    }


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def _priority(candidate: Dict[str, Any]) -> Tuple[int, int, int]:
    return (
        len(candidate.get("matched_citing_papers") or []),
        max(candidate.get("cue_scores") or [0]),
        len(candidate.get("roles") or []),
    )


def build_roster(
    frames_dir: Path,
    *,
    field_keywords: Sequence[str],
    official_list_path: Path,
    out_dir: Path,
    cache_dir: Path,
    cue_min_score: int = 3,
    offline: bool = False,
    refresh_official: bool = False,
    homepage_limit: int = 60,
    max_fallback_queries: int = 10,
) -> Dict[str, Any]:
    extraction = extract_candidate_authors(frames_dir, cue_min_score=cue_min_score)
    scholar = extraction["scholar"]
    candidates = extraction["candidates"]

    official = load_official_lists(
        official_list_path, cache_dir=cache_dir, offline=offline, refresh=refresh_official
    )
    entries = official["entries"]
    cn_index = build_chinese_name_index(entries)

    # 先做本地名单匹配，找出需要逐名查询 OpenAlex 的姓名。
    official_matches: Dict[str, List[Dict[str, Any]]] = {}
    for candidate in candidates:
        hits = match_official(
            candidate["name"], candidate.get("aliases") or [], entries
        )
        if hits:
            official_matches[candidate["name_norm"]] = hits

    name_list = [c["name"] for c in candidates]
    per_name_names = [
        c["name"] for c in candidates if c["name_norm"] in official_matches
    ]
    store = CacheStore(
        v3_dir=cache_dir,
        demo_dir=None,
        allow_network=not offline,
        mailto="citation-demo@example.com",
        openalex_min_interval_sec=0.25,
    )
    alternatives_available = openalex_alternatives_available(store)
    cn_search_probe = (
        {"attempted": False, "available": True, "reason": "alternatives_available"}
        if alternatives_available
        else probe_openalex_chinese_search(store, cn_index)
    )
    oa = query_openalex_authors(
        store,
        name_list,
        chunk_size=20,
        per_name_names=per_name_names,
        per_name_per_page=60,
        use_alternatives=alternatives_available,
    )
    records_by_name = oa["records"]
    oa["stats"]["alternatives_available"] = alternatives_available

    # 批量未命中的高优先级姓名做少量定向补查，避免预算失控。
    missing_priority = [
        c["name"] for c in candidates
        if not records_by_name.get(c["name_norm"])
        and _priority(c)[0] >= 2
    ]
    missing_priority.sort(
        key=lambda n: _priority(next(c for c in candidates if c["name"] == n)),
        reverse=True,
    )
    extra_names = missing_priority[: max(0, max_fallback_queries)]
    extra_stats = {"per_name_queries": 0, "returned": 0}
    extra_select = AUTHOR_SELECT if alternatives_available else AUTHOR_SELECT_BASIC
    for name in extra_names:
        norm = normalize_name(name)
        extra_stats["per_name_queries"] += 1
        for rec in _oa_author_query(
            store, [name], per_page=30, select=extra_select
        ):
            if normalize_name(rec["display_name"]) == norm:
                bucket = records_by_name.setdefault(norm, [])
                if all(r["id"] != rec["id"] for r in bucket):
                    bucket.append(rec)
                    extra_stats["returned"] += 1
    oa["stats"]["fallback_per_name_queries"] = extra_stats["per_name_queries"]
    oa["stats"]["fallback_returned"] = extra_stats["returned"]

    output: List[Dict[str, Any]] = []
    for candidate in candidates:
        norm = candidate["name_norm"]
        records = records_by_name.get(norm) or []
        hits = official_matches.get(norm) or []
        identity = resolve_identity(
            candidate, records, hits, field_keywords, scholar
        )
        selected = identity.get("selected")
        candidate_ok = bool(identity.get("candidate"))
        if selected and selected.get("orcid"):
            candidate["orcid"] = selected["orcid"]

        # 任务 A：同名消歧（citer-affiliation first）。
        # 仅对「官方名单命中 + OpenAlex 多记录」候选，回到施引论文 authorships
        # 取该作者的机构/ORCID；token 重合 >=2 或 ORCID 精确才升级，只凭姓名不升级。
        citer_info: Optional[Dict[str, Any]] = None
        if not candidate_ok and hits and len(records) > 1:
            citer_info = disambiguate_by_citers(candidate, records, hits, store)
            by_key = {
                (ev.get("paper_group_id"), ev.get("doi"), ev.get("title")): ev
                for ev in citer_info.get("evidence") or []
            }
            for paper in candidate.get("matched_citing_papers") or []:
                ev = by_key.get(
                    (paper.get("paper_group_id"), paper.get("doi"), paper.get("title"))
                )
                if not ev:
                    continue
                for key in (
                    "citer_lookup",
                    "citer_work_id",
                    "citer_author_id",
                    "citer_author_name",
                    "citer_orcid",
                    "citer_institutions",
                    "citer_raw_affiliations",
                    "citer_match_basis",
                    "citer_official_affiliation",
                    "citer_aligned",
                    "citer_candidates",
                    "citer_error",
                ):
                    if key in ev:
                        paper[key] = ev[key]
            if citer_info.get("resolved"):
                selected = citer_info.get("selected")
                candidate_ok = True
                identity = {
                    "candidate": True,
                    "identity_status": "citer_affiliation_match",
                    "selected": selected,
                    "reasons": [
                        citer_info.get("reason") or "",
                        "match_basis: " + str(citer_info.get("match_basis") or ""),
                    ],
                    "topic_hits": identity.get("topic_hits", 0),
                }
                if selected and selected.get("orcid"):
                    candidate["orcid"] = selected["orcid"]
            else:
                identity.setdefault("reasons", []).append(
                    citer_info.get("reason") or ""
                )

        # 任务 B：中文院士桥接（OpenAlex display_name_alternatives + 机构/年份）。
        cn_info = chinese_bridge_candidate(
            candidate,
            records,
            cn_index,
            store,
            cache_dir=cache_dir,
            offline=offline,
            refresh=refresh_official,
            alternatives_available=alternatives_available,
        )
        if cn_info.get("status") == "verified":
            hits = list(hits) + [cn_info.get("synthetic_hit") or {}]
            if not candidate_ok:
                candidate_ok = True
                selected = cn_info.get("selected")
                identity = {
                    "candidate": True,
                    "identity_status": "chinese_bridge_match",
                    "selected": selected,
                    "reasons": [cn_info.get("reason") or ""],
                    "topic_hits": identity.get("topic_hits", 0),
                }
                if selected and selected.get("orcid"):
                    candidate["orcid"] = selected["orcid"]
        elif cn_info.get("status") != "not_hit":
            identity.setdefault("reasons", []).append(cn_info.get("reason") or "")

        homepage = {
            "status": "skipped",
            "url": "",
            "source": "",
            "tier": None,
            "honor_type": "",
            "year": None,
            "matched_keywords": [],
        }
        tier_info = assign_tier(
            official_hits=hits, homepage=homepage, candidate_ok=candidate_ok
        )
        # 官方命中、反复出现、已有 ORCID 或 OpenAlex 提供主页的候选才抓主页。
        # 无 URL 时 homepage_evidence 直接返回 not_available，不会产生网络请求。
        needs_homepage = candidate_ok and (
            bool(hits)
            or len(candidate.get("matched_citing_papers") or []) >= 2
            or bool(candidate.get("orcid"))
            or bool((selected or {}).get("homepage_url"))
        )
        if needs_homepage and homepage_limit > 0:
            homepage_limit -= 1
            homepage = homepage_evidence(
                candidate,
                selected,
                homepages=official.get("homepages") or {},
                store=store,
                cache_dir=cache_dir,
                offline=offline,
                refresh=refresh_official,
            )
            if candidate_ok and homepage.get("institution_conflict"):
                candidate_ok = False
                identity["candidate"] = False
                identity["identity_status"] = "homepage_institution_mismatch"
                identity.setdefault("reasons", []).append(
                    "主页机构与 OpenAlex 选中记录冲突："
                    + "; ".join(homepage.get("selected_institutions") or [])
                )
            tier_info = assign_tier(
                official_hits=hits, homepage=homepage, candidate_ok=candidate_ok
            )

        # T3 对中间作者更保守：topic 消歧可能选到同名的另一位学者，
        # 只有 first/last/corresponding 或 OpenAlex 同名唯一才保留 T3。
        if tier_info["tier"] == "T3":
            lead_roles = {"first_author", "last_author", "corresponding"}
            if (
                identity.get("identity_status") == "topic_disambiguated"
                and not (set(candidate.get("roles") or []) & lead_roles)
            ):
                tier_info = {
                    "tier": "candidate",
                    "honor_type": "",
                    "source_url": "",
                    "year": None,
                    "verification_status": "candidate_unverified",
                    "tier_reason": "中间作者 + 同名 topic 消歧，未达 T3 唯一性要求",
                    "match_basis": "",
                }

        # 同名消歧成功的 T2：match_basis 记录施引论文机构证据。
        if (
            citer_info
            and citer_info.get("resolved")
            and tier_info.get("verification_status") == "verified_official_list"
        ):
            tier_info["match_basis"] = (
                "施引论文机构对齐："
                + str(citer_info.get("match_basis") or "")
                + "（官方名单 "
                + ", ".join(
                    str(h.get("list_id")) for h in hits if h.get("list_id")
                )
                + "）"
            )

        institution = ""
        institution_source = ""
        orcid_employment: Dict[str, Any] = {}
        if selected and selected.get("orcid"):
            orcid_employment = orcid_current_institution(store, selected["orcid"])
            if orcid_employment.get("organization"):
                institution = orcid_employment["organization"]
                institution_source = "orcid_employment"
        if not institution and selected and selected.get("institutions"):
            institution = selected["institutions"][0]
            institution_source = "openalex_last_known"
        if not institution and hits:
            institution = str(hits[0].get("affiliation") or "")
            institution_source = "official_list_affiliation"
        # 同名消歧成功时，展示施引论文对齐的官方名单机构（如 Berkeley），
        # 而不是 OpenAlex 合并记录里的其他挂靠机构。
        if (
            citer_info
            and citer_info.get("resolved")
            and citer_info.get("official_affiliation")
        ):
            institution = str(citer_info["official_affiliation"])
            institution_source = "citer_affiliation"

        confidence = {
            "T1": 0.95,
            "T2": 0.9,
            "T3": 0.6,
            "candidate": 0.35,
        }.get(tier_info["tier"], 0.2)
        if not candidate_ok:
            confidence = 0.0
        if tier_info["verification_status"] == "verified_homepage":
            confidence = min(confidence, 0.8)
        if tier_info["verification_status"] == "candidate_missing_year":
            confidence = min(confidence, 0.5)

        discovered = ["citing_authors"]
        if hits:
            discovered.append("official_list")
        if homepage.get("status") == "fetched":
            discovered.append("homepage")
        if selected:
            discovered.append("openalex")

        output.append(
            {
                "name": candidate["name"],
                "name_norm": candidate["name_norm"],
                "aliases": candidate.get("aliases") or [],
                "orcid": normalize_orcid(str(candidate.get("orcid") or (selected or {}).get("orcid") or "")),
                "institution": institution,
                "institution_source": institution_source,
                "orcid_employment": orcid_employment,
                "honor_type": tier_info["honor_type"],
                "tier": tier_info["tier"],
                "source_url": tier_info["source_url"],
                "year": tier_info["year"],
                "verification_status": tier_info["verification_status"],
                "discovered_via": discovered,
                "matched_citing_papers": candidate.get("matched_citing_papers") or [],
                "confidence": confidence,
                # 以下为审计字段，不替代上面的合同字段。
                "candidate": candidate_ok,
                "identity_status": identity.get("identity_status"),
                "identity_reasons": identity.get("reasons") or [],
                "openalex_id": (selected or {}).get("id") or "",
                "openalex_institutions": (selected or {}).get("institutions") or [],
                "openalex_topics": (selected or {}).get("topics") or [],
                "topic_hits": identity.get("topic_hits", 0),
                "official_matches": [
                    {
                        "list_id": h.get("list_id"),
                        "list_name": h.get("list_name"),
                        "honor_type": h.get("honor_type"),
                        "tier": h.get("tier"),
                        "year": h.get("year"),
                        "affiliation": h.get("affiliation"),
                        "source_url": h.get("source_url"),
                    }
                    for h in hits
                ],
                "homepage": homepage,
                "tier_reason": tier_info["tier_reason"],
                "match_basis": tier_info.get("match_basis") or "",
                "citer_disambiguation": citer_info,
                "chinese_bridge": cn_info,
                "roles": candidate.get("roles") or [],
                "sources": candidate.get("sources") or [],
                "cue_scores": candidate.get("cue_scores") or [],
            }
        )

    tier_rank = {"T1": 0, "T2": 1, "T3": 2, "candidate": 3}
    output.sort(
        key=lambda x: (
            0 if x["candidate"] else 1,
            tier_rank.get(x["tier"], 9),
            -float(x["confidence"]),
            -len(x["matched_citing_papers"]),
            x["name"],
        )
    )
    tier_counts = {
        tier: sum(1 for x in output if x["tier"] == tier)
        for tier in ("T1", "T2", "T3", "candidate")
    }
    evidence_rows = {
        "finding": len(load_json(frames_dir / "evidence_finding.json").get("evidence_rows") or [])
        if (frames_dir / "evidence_finding.json").exists() else 0,
        "estimation": len(load_json(frames_dir / "evidence_estimation.json").get("evidence_rows") or [])
        if (frames_dir / "evidence_estimation.json").exists() else 0,
    }
    evidence_rows_with_roster = 0
    for filename in ("evidence_finding.json", "evidence_estimation.json"):
        path = frames_dir / filename
        if not path.exists():
            continue
        for row in load_json(path).get("evidence_rows") or []:
            authors = {
                normalize_name(str(a))
                for a in (row.get("citing_ref") or {}).get("authors") or []
            }
            if any(
                x["candidate"] and x["tier"] in {"T1", "T2", "T3"}
                and x["name_norm"] in authors
                for x in output
            ):
                evidence_rows_with_roster += 1

    citer_attempted = [x for x in output if x.get("citer_disambiguation")]
    citer_success = [
        x
        for x in citer_attempted
        if (x.get("citer_disambiguation") or {}).get("resolved")
    ]
    cn_status_counts: Dict[str, int] = {}
    for item in output:
        status = str((item.get("chinese_bridge") or {}).get("status") or "")
        if not status or status == "not_hit":
            continue
        cn_status_counts[status] = cn_status_counts.get(status, 0) + 1
    chinese_bridge_summary = {
        "chinese_entries_indexed": len(cn_index),
        "candidates_with_chinese_alias_hit": sum(cn_status_counts.values()),
        "verified": cn_status_counts.get("verified", 0),
        "status_counts": cn_status_counts,
        "openalex_alternatives_available": alternatives_available,
        "openalex_chinese_search": cn_search_probe,
        "pypinyin_available": pypinyin_available(),
        "method": (
            "OpenAlex author display_name_alternatives 中的中文名与 CAS/CAE 名单对齐；"
            "再用机构 + 当选年份二次核验。pypinyin 不可用时不做拼音转写。"
        ),
        "note": "桥接未命中不等于院士不在引用列表；只表示本轮没有可核验的中文名/机构证据。",
    }
    citer_summary = {
        "attempted": len(citer_attempted),
        "resolved": len(citer_success),
        "resolved_names": [x.get("name") for x in citer_success],
        "unresolved": [
            {
                "name": x.get("name"),
                "reason": (x.get("citer_disambiguation") or {}).get("reason"),
            }
            for x in citer_attempted
            if not (x.get("citer_disambiguation") or {}).get("resolved")
        ],
    }

    result = {
        "schema_version": ROSTER_SCHEMA_VERSION,
        "spec_version": SPEC_VERSION,
        "generated_at": now_iso(),
        "scholar": {
            "name": scholar.get("name"),
            "name_en": scholar.get("name_en"),
            "institution": scholar.get("institution"),
            "homepage": scholar.get("homepage"),
            "orcid": scholar.get("orcid"),
            "author_ids": scholar.get("author_ids"),
        },
        "field_keywords": list(field_keywords),
        "source_frames_dir": str(frames_dir),
        "cue_min_score": cue_min_score,
        "candidate_count": len(output),
        "tier_counts": tier_counts,
        "evidence_rows": evidence_rows,
        "evidence_rows_with_roster_hit": evidence_rows_with_roster,
        "candidates": output,
        "official_list_probes": official["probes"],
        "openalex_query_stats": oa["stats"],
        "extraction_stats": extraction["stats"],
        "citer_disambiguation_summary": citer_summary,
        "chinese_bridge_summary": chinese_bridge_summary,
        "notes": [
            "candidate=True 表示身份门通过；tier=candidate 表示尚未达到 T1/T2/T3 的可核验标准。",
            "T1/T2 必须同时有 source_url 和 year；缺年份的官方名单命中只保留为 candidate。",
            "T3 的 honor_type 不写 Fellow/院士。",
            "0 命中只表示本次未检索到/名单未覆盖，不等于不存在高声望引用。",
        ],
    }
    write_json(out_dir / "roster_candidates.json", result)
    review = render_review(result)
    (out_dir / "review.md").write_text(review, encoding="utf-8")
    return result


def _short_url(url: str, limit: int = 80) -> str:
    url = url or ""
    return url if len(url) <= limit else url[: limit - 3] + "..."


def render_review(result: Dict[str, Any]) -> str:
    scholar = result.get("scholar") or {}
    counts = result.get("tier_counts") or {}
    candidates = result.get("candidates") or []
    lines: List[str] = []
    lines.append(f"# Phase B roster 自动候选：{scholar.get('name') or ''}")
    lines.append("")
    lines.append(
        f"> 生成时间：{result.get('generated_at')}；输入 frames：`{result.get('source_frames_dir')}`；"
        f"field keywords：{', '.join(result.get('field_keywords') or []) or '—'}。"
    )
    lines.append("")
    lines.append("## 1. 数量")
    lines.append("")
    lines.append("| 项 | 数量 |")
    lines.append("|---|---:|")
    lines.append(f"| 候选作者（去重后） | {result.get('candidate_count', 0)} |")
    lines.append(f"| T1 | {counts.get('T1', 0)} |")
    lines.append(f"| T2 | {counts.get('T2', 0)} |")
    lines.append(f"| T3 | {counts.get('T3', 0)} |")
    lines.append(f"| 未定级 candidate | {counts.get('candidate', 0)} |")
    lines.append(
        f"| 有 source_url | {sum(1 for c in candidates if c.get('source_url'))} |"
    )
    lines.append(
        f"| 命中证据行（T1/T2/T3） | {result.get('evidence_rows_with_roster_hit', 0)} "
        f"/ {sum((result.get('evidence_rows') or {}).values())} |"
    )
    lines.append("")

    def table_for(tier: str, title: str) -> None:
        rows = [c for c in candidates if c.get("tier") == tier]
        lines.append(f"## {title}")
        lines.append("")
        if not rows:
            lines.append("本次未检索到该层候选。")
            lines.append("")
            return
        lines.append("| 姓名 | 头衔 | 年份 | 机构 | 来源 | 判定依据 match_basis | 施引论文 |")
        lines.append("|---|---|---:|---|---|---|---:|")
        for c in rows:
            lines.append(
                f"| {c.get('name')} | {c.get('honor_type') or '—'} | "
                f"{c.get('year') if c.get('year') is not None else '—'} | "
                f"{c.get('institution') or '—'} | "
                f"{_short_url(c.get('source_url') or '') or '—'} | "
                f"{c.get('match_basis') or '—'} | "
                f"{len(c.get('matched_citing_papers') or [])} |"
            )
        lines.append("")

    table_for("T1", "2. T1（院士 / 诺奖 / 图灵）")
    table_for("T2", "3. T2（学会 Fellow）")
    table_for("T3", "4. T3（主页可核验，未写 Fellow/院士）")

    lines.append("## 5. 官方名单可达性")
    lines.append("")
    lines.append("| 名单 | URL | 状态 | 解析条目 | 说明 |")
    lines.append("|---|---|---|---:|---|")
    for probe in result.get("official_list_probes") or []:
        lines.append(
            f"| {probe.get('name')} | {_short_url(probe.get('url') or '')} | "
            f"{probe.get('status')} | {probe.get('entries')} | "
            f"{probe.get('note') or ('可解析' if probe.get('ok') else '—')} |"
        )
    lines.append("")

    lines.append("## 6. 0 命中 / 低覆盖说明")
    lines.append("")
    zero_tiers = [t for t in ("T1", "T2", "T3") if counts.get(t, 0) == 0]
    if zero_tiers:
        lines.append(
            f"- {', '.join(zero_tiers)} 本次未检索到：可能是官方名单未覆盖、姓名写法不匹配、"
            "或同名多机构导致身份门无法唯一确定。"
        )
    lines.append(
        "- 0 命中 **不等于**「不存在高声望引用」；它只表示本次检索的名单/主页范围内没有可核验命中。"
    )
    for probe in result.get("official_list_probes") or []:
        if probe.get("status") == 403:
            lines.append(
                f"- `{probe.get('id')}` 返回 403，已跳过；该名单的覆盖缺口不能解释为「名单内无人」。"
            )
        elif probe.get("status") == 200 and not probe.get("entries"):
            lines.append(
                f"- `{probe.get('id')}` 页面可访问但静态 HTML 未解析出名单（可能为 JS 应用），已记录为覆盖缺口。"
            )
    lines.append("")

    lines.append("## 7. 需人工核验项")
    lines.append("")
    rejected = [c for c in candidates if not c.get("candidate")]
    ambiguous = [c for c in rejected if c.get("identity_status") == "ambiguous_identity"]
    if ambiguous:
        lines.append(f"- 同名多机构/无法唯一定位：{len(ambiguous)} 人。")
        for c in ambiguous[:10]:
            lines.append(
                f"  - {c.get('name')}：{'; '.join(c.get('identity_reasons') or [])}"
            )
    missing_year = [
        c for c in candidates
        if c.get("verification_status") == "candidate_missing_year"
    ]
    if missing_year:
        lines.append(f"- 有头衔但缺年份（未升 T1/T2）：{len(missing_year)} 人。")
        for c in missing_year[:10]:
            lines.append(f"  - {c.get('name')}：{c.get('honor_type')} / {c.get('source_url')}")
    no_homepage = [
        c for c in candidates
        if c.get("candidate") and (c.get("homepage") or {}).get("status") == "not_available"
    ]
    if no_homepage:
        lines.append(
            f"- 已通过身份门但未找到主页 URL（ORCID researcher-urls/配置均无）：{len(no_homepage)} 人；"
            "这些无法做主页 T3 核验。"
        )
    if not (ambiguous or missing_year or no_homepage):
        lines.append("- 本轮无额外人工核验项。")
    lines.append("")

    lines.append("## 8. 溯源与口径")
    lines.append("")
    lines.append(
        "- 每个候选的 `matched_citing_papers` 记录了它出现在哪篇施引论文、角色（first/last/corresponding/author）和来源（evidence/screen_rows）。"
    )
    lines.append(
        "- 身份门复用 Phase A.2 的口径：姓名 + 机构/ORCID + topic；同名不同机构或领域判 `candidate=false`，不静默选择。"
    )
    lines.append("- LLM 默认关闭；本轮头衔均来自官方名单或主页文本。")
    lines.append("")

    lines.append("## 9. 同名消歧（citer-affiliation first）")
    lines.append("")
    citer_summary = result.get("citer_disambiguation_summary") or {}
    lines.append(
        f"- 触发：{citer_summary.get('attempted', 0)} 人；"
        f"靠施引论文机构/ORCID 成功升 T2：{citer_summary.get('resolved', 0)} 人。"
    )
    citer_items = [c for c in candidates if c.get("citer_disambiguation")]
    if not citer_items:
        lines.append("- 本轮没有「官方名单命中 + OpenAlex 多记录」的候选需要消歧。")
    for c in citer_items:
        ci = c.get("citer_disambiguation") or {}
        status = "resolved" if ci.get("resolved") else "unresolved"
        lines.append(f"- {c.get('name')}：{status} — {ci.get('reason') or '—'}")
        for ev in ci.get("evidence") or []:
            if ev.get("citer_lookup") == "found":
                insts = ", ".join(ev.get("citer_institutions") or []) or "（无机构）"
                lines.append(
                    f"  - 施引论文《{_short_url(str(ev.get('title') or ''), 48)}》："
                    f"机构 {insts}；{ev.get('citer_match_basis') or '机构未对齐'}"
                )
            elif ev.get("citer_lookup"):
                lines.append(
                    f"  - 施引论文《{_short_url(str(ev.get('title') or ''), 48)}》："
                    f"{ev.get('citer_lookup')}"
                )
    lines.append("")

    lines.append("## 10. 中文院士桥接（CAS/CAE）")
    lines.append("")
    cn_summary = result.get("chinese_bridge_summary") or {}
    lines.append(
        f"- 中文名单条目：{cn_summary.get('chinese_entries_indexed', 0)}；"
        f"OpenAlex alternatives 可用：{cn_summary.get('openalex_alternatives_available')}；"
        f"pypinyin 可用：{cn_summary.get('pypinyin_available')}。"
    )
    probe = cn_summary.get("openalex_chinese_search") or {}
    if probe.get("attempted"):
        lines.append(
            f"- OpenAlex 中文名 author search 探测：available={probe.get('available')}、"
            f"status={probe.get('status')}、"
            f"error={probe.get('error') or probe.get('reason') or '—'}。"
        )
    lines.append(
        f"- 候选 OpenAlex 记录中文别名命中：{cn_summary.get('candidates_with_chinese_alias_hit', 0)}；"
        f"机构+年份核验通过：{cn_summary.get('verified', 0)}。"
    )
    cn_items = [
        c
        for c in candidates
        if (c.get("chinese_bridge") or {}).get("status") not in (None, "", "not_hit")
    ]
    if not cn_items:
        if not cn_summary.get("openalex_alternatives_available"):
            lines.append(
                "- 本轮中文名桥接未命中：OpenAlex alternatives / 中文名检索不可用"
                "（见上），未做英文别名匹配。"
            )
        else:
            lines.append(
                "- 本轮中文名桥接未命中：没有候选的 OpenAlex 记录带 CAS/CAE 中文名别名。"
            )
    for c in cn_items:
        cb = c.get("chinese_bridge") or {}
        lines.append(f"- {c.get('name')}：{cb.get('status')} — {cb.get('reason') or '—'}")
        for hit in cb.get("hits") or []:
            lines.append(
                f"  - {hit.get('chinese_name')}（{hit.get('list_id')}）："
                f"OpenAlex 机构 {', '.join(hit.get('openalex_institutions') or []) or '—'}；"
                f"院士机构 {hit.get('institution_cn') or '未解析'}；"
                f"年份 {hit.get('year') if hit.get('year') is not None else '未解析'}；"
                f"{hit.get('institution_basis') or hit.get('status')}"
            )
    lines.append(
        f"- 桥接方法：{cn_summary.get('method') or '—'}"
    )
    lines.append("")
    return "\n".join(lines)


def write_transferability(phase_b_root: Path) -> Path:
    phase_b_root = Path(phase_b_root)
    rows: List[Dict[str, Any]] = []
    target_note: List[str] = []
    for slug in ("chenlu", "kaiyu", "wangrui"):
        path = phase_b_root / slug / "roster_candidates.json"
        if not path.exists():
            continue
        data = load_json(path)
        counts = data.get("tier_counts") or {}
        candidates = data.get("candidates") or []
        disambiguated = [
            c
            for c in candidates
            if (c.get("citer_disambiguation") or {}).get("resolved")
        ]
        zero_notes: List[str] = []
        for tier, label in (("T1", "T1"), ("T2", "T2"), ("T3", "T3")):
            if counts.get(tier, 0) == 0:
                zero_notes.append(f"{label} 本次未检索到")
        if not zero_notes:
            zero_notes.append("—")
        cn_summary = data.get("chinese_bridge_summary") or {}
        if cn_summary.get("candidates_with_chinese_alias_hit", 0):
            zero_notes.append(
                "中文名桥接命中 "
                f"{cn_summary.get('candidates_with_chinese_alias_hit')}、"
                f"核验通过 {cn_summary.get('verified', 0)}"
            )
        else:
            zero_notes.append("中文名桥接未命中")
        rows.append(
            {
                "scholar": (data.get("scholar") or {}).get("name") or slug,
                "candidates": data.get("candidate_count", 0),
                "T1": counts.get("T1", 0),
                "T2": counts.get("T2", 0),
                "T3": counts.get("T3", 0),
                "with_source_url": sum(1 for c in candidates if c.get("source_url")),
                "evidence_rows": data.get("evidence_rows_with_roster_hit", 0),
                "disambiguated": len(disambiguated),
                "disambiguated_names": [c.get("name") for c in disambiguated],
                "zero_note": "；".join(zero_notes),
            }
        )
        for target in ("Min Zhang", "Michael I. Jordan", "Jie Tang"):
            for c in candidates:
                if c.get("name") == target:
                    target_note.append(
                        f"{target}（{slug}）：tier={c.get('tier')}，"
                        f"identity={c.get('identity_status')}"
                    )
    lines = [
        "# Phase B 可迁移性：roster 自动候选",
        "",
        "> 3 位学者只给 Phase A.2 frames + 官方名单配置，不使用手填 roster。",
        "> 「命中证据行」= 含 T1/T2/T3 候选作者的 evidence_finding/estimation 行数。",
        "> 「同名消歧成功」= 官方名单命中但 OpenAlex 多记录、由施引论文机构/ORCID 唯一对齐的候选数。",
        "> 0 命中只表示本次未检索到/名单未覆盖，不等于「不存在高声望引用」。",
        "",
        "| 学者 | 候选作者 | T1 | T2 | T3 | 有 source_url | 命中证据行 | 同名消歧成功 | 0 命中说明 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        lines.append(
            f"| {row['scholar']} | {row['candidates']} | {row['T1']} | {row['T2']} | "
            f"{row['T3']} | {row['with_source_url']} | {row['evidence_rows']} | "
            f"{row['disambiguated']} | {row['zero_note']} |"
        )
    lines.extend(
        [
            "",
            "## 同名消歧明细",
            "",
        ]
    )
    any_dis = False
    for row in rows:
        if row["disambiguated_names"]:
            any_dis = True
            lines.append(
                f"- {row['scholar']}："
                + "、".join(row["disambiguated_names"])
            )
    if not any_dis:
        lines.append("- 本轮没有候选能靠施引论文机构/ORCID 唯一对齐。")
    lines.extend(["", "## 关键候选", ""])
    if target_note:
        for item in target_note:
            lines.append(f"- {item}")
    else:
        lines.append("- 三个重点姓名未出现在候选里。")
    lines.extend(
        [
            "",
            "## 结论",
            "",
            "- roster 候选已能从 frames 自动生成，3 位学者均跑通，无手填 roster。",
            "- 同名消歧只认施引论文机构/ORCID 证据；机构对不上仍判 `candidate=false`，不凭姓名升级。",
            "- 中文院士桥接用 OpenAlex `display_name_alternatives` + 机构/当选年份；"
            "pypinyin 不可用时不伪造英文名。",
            "- T1/T2 命中依赖官方名单覆盖；T3 依赖候选主页 URL，"
            "OpenAlex 当前 API 已不返回 `homepage_url`，主页仍以 ORCID researcher-urls 为主。",
            "- 0 命中不等于「不存在高声望引用」，只表示本轮名单/主页范围没有可核验命中。",
            "",
        ]
    )
    out = phase_b_root / "transferability.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_field_keywords(value: str) -> List[str]:
    return [item.strip() for item in re.split(r"[,，;；]", value or "") if item.strip()]


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Phase B：从 Phase A.2 frames 自动生成 roster 候选"
    )
    parser.add_argument("--frames-dir", help="Phase A.2 学者输出目录（含 frames.json 等）")
    parser.add_argument("--field-keywords", default="", help="逗号分隔领域关键词")
    parser.add_argument(
        "--official-list",
        default=str(DEFAULT_OFFICIAL_LIST),
        help="官方名单配置 JSON",
    )
    parser.add_argument("--out", help="输出目录")
    parser.add_argument("--cache-dir", default=str(ROOT / "cache"))
    parser.add_argument("--cue-min-score", type=int, default=3)
    parser.add_argument("--homepage-limit", type=int, default=60)
    parser.add_argument("--max-fallback-queries", type=int, default=10)
    parser.add_argument("--offline", action="store_true", help="只用本地缓存")
    parser.add_argument("--refresh-official", action="store_true", help="强制重抓官方名单")
    parser.add_argument(
        "--summarize",
        metavar="PHASE_B_ROOT",
        help="只汇总已有输出并写 transferability.md",
    )
    parser.add_argument(
        "--llm",
        action="store_true",
        help="开启 LLM 候选抽取（默认关闭；开启后仍须回 source_url 核验）",
    )
    args = parser.parse_args(argv)

    if args.summarize:
        path = write_transferability(Path(args.summarize))
        print(json.dumps({"transferability": str(path)}, ensure_ascii=False))
        return 0
    if not args.frames_dir or not args.out:
        parser.error("--frames-dir 与 --out 必填（或使用 --summarize）")
    if args.llm:
        print(
            "WARN: --llm 仅允许做候选抽取；本实现未接入 LLM 客户端，"
            "所有头衔仍以官方名单/主页 source_url 为准。",
            file=sys.stderr,
        )

    result = build_roster(
        Path(args.frames_dir),
        field_keywords=parse_field_keywords(args.field_keywords),
        official_list_path=Path(args.official_list),
        out_dir=Path(args.out),
        cache_dir=Path(args.cache_dir),
        cue_min_score=args.cue_min_score,
        offline=args.offline,
        refresh_official=args.refresh_official,
        homepage_limit=args.homepage_limit,
        max_fallback_queries=args.max_fallback_queries,
    )
    summary = {
        "scholar": result["scholar"].get("name"),
        "out": args.out,
        "candidate_count": result["candidate_count"],
        "tier_counts": result["tier_counts"],
        "with_source_url": sum(
            1 for c in result["candidates"] if c.get("source_url")
        ),
        "evidence_rows_with_roster_hit": result["evidence_rows_with_roster_hit"],
        "official_lists": [
            {
                "id": p.get("id"),
                "status": p.get("status"),
                "entries": p.get("entries"),
            }
            for p in result["official_list_probes"]
        ],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
