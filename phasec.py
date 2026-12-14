"""Phase C：跨领域 input-only（BCI/EEG，郑伟龙）。

目标：
- 用 S2 author ``3108302`` 拉论文；OpenAlex 429 时仍可前进；
- 身份门接受 3108302、拒绝同名不同人 ``50010663``；
- 代表作按被引 + 软多样性，且必须落在 BCI/EEG 领域；
- 全文只走合法 OA / 作者主页，IEEE/ACM/CNKI 付费墙不绕过。

本模块不修改任何冻结证据；只读 S2/ORCID/Crossref 并写 cache。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import bootstrap_config as bc
from sources import crossref as crossref_mod
from sources.cache import CacheStore, OfflineCacheMiss
from sources.s2 import normalize_doi

SPEC_VERSION = "2.5"
SELECTION_RULE = "auto_top_cited_soft_diverse"

S2_AUTHOR_FIELDS = (
    "authorId,name,affiliations,homepage,paperCount,citationCount,hIndex,externalIds"
)
S2_PAPER_FIELDS = (
    "paperId,title,year,venue,citationCount,externalIds,openAccessPdf,abstract,"
    "publicationTypes,fieldsOfStudy"
)

# BCI/EEG 领域词：标题/摘要命中至少 1 个才进入代表作候选。
BCI_TERMS = (
    "eeg",
    "electroencephal",
    "brain-computer",
    "brain computer",
    "brain-machine",
    "bci",
    "emotion recognition",
    "affective computing",
    "affective",
    "vigilance",
    "eog",
    "erp",
    "neural signal",
    "physiological signal",
    "seed dataset",
    "seed-v",
    "seed-iv",
    "deap",
    "dreamer",
    "mental workload",
    "fatigue detection",
)
# 只用于「同名不同人」的领域排除：植物化学/生物医学工程。
OFF_DOMAIN_TERMS = (
    "kaempferol",
    "flavone",
    "phytochem",
    "plant",
    "citrus",
    "lactic acid",
    "chitin",
    "carotenoid",
    "antioxidant",
    "molecules",
    "bioengineering",
)
DOMAIN_KEYWORD_LABELS = (
    "EEG",
    "brain-computer interface",
    "emotion recognition",
    "affective computing",
    "vigilance",
    "SEED",
    "DEAP",
)

STATUS_ACCEPTED = "accepted"
STATUS_SUSPECT = "suspect"
STATUS_REJECTED = "rejected"
SELECTION_POOL_FACTOR = 3
SOFT_REPLACE_RATIO = 0.75
DATASET_LIKE = {"dataset", "benchmark"}
METHOD_LIKE = {"method", "model"}
TYPE_BONUS_RATE = {"method": 0.05, "model": 0.05, "dataset": 0.02, "benchmark": 0.02}
CATEGORY_ZH = {
    "dataset": "数据集",
    "benchmark": "评测基准",
    "method": "方法",
    "model": "模型/系统",
    "survey": "综述",
}


def _norm_title(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).strip()


def _abstract(paper: Dict[str, Any]) -> str:
    return str(paper.get("abstract") or "").strip()


def _paper_text(paper: Dict[str, Any]) -> str:
    return f"{paper.get('title') or ''} {_abstract(paper)}".lower()


def _term_present(term: str, lowered: str) -> bool:
    """词边界匹配，避免 ``erp`` 命中 ``supernatant`` 这类子串。"""
    pattern = r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])"
    return re.search(pattern, lowered) is not None


def domain_hits(text: str) -> List[str]:
    lowered = (text or "").lower()
    return [term for term in BCI_TERMS if _term_present(term, lowered)]


def off_domain_hits(text: str) -> List[str]:
    lowered = (text or "").lower()
    return [term for term in OFF_DOMAIN_TERMS if _term_present(term, lowered)]


def is_bci_paper(paper: Dict[str, Any]) -> bool:
    return bool(domain_hits(_paper_text(paper)))


def classify_kind(title: str, abstract: str = "") -> Tuple[str, str]:
    text = (title or "").lower()
    head = (abstract or "")[:400].lower()
    if re.search(r"\b(survey|review)\b", text):
        return "survey", CATEGORY_ZH["survey"]
    if re.search(r"\b(benchmark|benchmarks|leaderboard)\b", text) or re.search(
        r"\bbenchmark\b", head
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


# ---------------------------------------------------------------------------
# S2 拉取
# ---------------------------------------------------------------------------
def fetch_author_profile(
    store: CacheStore, author_id: str, *, offline: bool = False
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    value = str(author_id or "").strip()
    if not value:
        return None, {"error": "no_author_id"}
    try:
        data, meta, ref, _hit = store.get_json(
            "s2",
            f"/author/{value}",
            {"fields": S2_AUTHOR_FIELDS},
            allow_404=True,
        )
    except OfflineCacheMiss as exc:
        return None, {"error": str(exc), "route": "offline_miss"}
    except Exception as exc:  # noqa: BLE001
        return None, {"error": f"{type(exc).__name__}: {exc}"}
    return data, {
        "status": meta.get("status"),
        "cache_ref": ref,
        "route": "cache" if _hit else "network",
    }


def fetch_author_papers(
    store: CacheStore,
    author_id: str,
    *,
    page_size: int = 100,
    max_papers: int = 500,
    offline: bool = False,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    value = str(author_id or "").strip()
    papers: List[Dict[str, Any]] = []
    info: Dict[str, Any] = {"author_id": value, "pages": 0, "statuses": []}
    if not value:
        info["error"] = "no_author_id"
        return papers, info
    offset = 0
    while offset < max_papers:
        try:
            data, meta, ref, hit = store.get_json(
                "s2",
                f"/author/{value}/papers",
                {
                    "fields": S2_PAPER_FIELDS,
                    "limit": min(page_size, max_papers - offset),
                    "offset": offset,
                },
                allow_404=True,
            )
        except OfflineCacheMiss as exc:
            info["error"] = str(exc)
            break
        except Exception as exc:  # noqa: BLE001
            info["error"] = f"{type(exc).__name__}: {exc}"
            break
        info["statuses"].append(meta.get("status"))
        info["pages"] += 1
        items = list((data or {}).get("data") or [])
        if not items:
            break
        papers.extend(items)
        info["last_cache_ref"] = ref
        info["cache_hit"] = hit
        if len(items) < page_size:
            break
        offset += page_size
    info["count"] = len(papers)
    return papers, info


# ---------------------------------------------------------------------------
# 身份门
# ---------------------------------------------------------------------------
def _employment_names(orcid_record: Optional[Dict[str, Any]]) -> List[str]:
    names: List[str] = []
    groups = (
        ((orcid_record or {}).get("activities-summary") or {})
        .get("employments", {})
        .get("affiliation-group", [])
        or []
    )
    for group in groups:
        for summary in (group or {}).get("summaries") or []:
            item = (summary or {}).get("employment-summary") or {}
            name = str(((item.get("organization") or {}).get("name") or "")).strip()
            if name and name not in names:
                names.append(name)
    return names


def orcid_record_name(orcid_record: Optional[Dict[str, Any]]) -> str:
    name = ((orcid_record or {}).get("person") or {}).get("name") or {}
    given = str((name.get("given-names") or {}).get("value") or "")
    family = str((name.get("family-name") or {}).get("value") or "")
    return f"{given} {family}".strip()


def orcid_overlap(
    papers: Sequence[Dict[str, Any]], crossref_dois: Iterable[str]
) -> Dict[str, Any]:
    wanted = {normalize_doi(str(doi)) for doi in crossref_dois if doi}
    paper_dois = {
        normalize_doi(str((paper.get("externalIds") or {}).get("DOI") or ""))
        for paper in papers
    }
    paper_dois.discard("")
    overlap = sorted(paper_dois & wanted)
    return {
        "paper_dois": len(paper_dois),
        "crossref_dois": len(wanted),
        "overlap": len(overlap),
        "overlap_dois": overlap[:10],
        "matched": bool(overlap),
    }


def gate_s2_author(
    *,
    profile: Dict[str, Any],
    papers: Sequence[Dict[str, Any]],
    scholar: Dict[str, Any],
    expected_author_id: str = "",
    crossref_dois: Iterable[str] = (),
    orcid_record: Optional[Dict[str, Any]] = None,
    orcid_name: str = "",
) -> Dict[str, Any]:
    """纯规则身份门；返回与 Phase A 兼容的 audit item。

    接受条件（满足其一）：
    - ORCID 证据：S2 论文 DOI 与 Crossref ORCID 作品有重合；
    - 姓名 + 机构：姓名匹配且 S2 论文主题落在 BCI/EEG。
    拒绝条件优先级：author id 与配置不符 > 领域明显不符 > 姓名不符。
    """
    author_id = str(profile.get("authorId") or "").strip()
    display = str(profile.get("name") or "").strip()
    name_match = bool(
        display
        and (
            bc._name_matches(str(scholar.get("name_en") or ""), display)
            or bc._name_matches(str(scholar.get("name") or ""), display)
        )
    )
    expected = str(expected_author_id or "").strip()
    id_match = (not expected) or (author_id == expected)

    text = " ".join(_paper_text(paper) for paper in papers[:40])
    hits = domain_hits(text)
    off_hits = off_domain_hits(text)
    overlap = orcid_overlap(papers, crossref_dois)
    input_orcid = str(scholar.get("orcid") or "").strip()
    record_name = orcid_name or orcid_record_name(orcid_record)
    orcid_name_match = bool(
        id_match
        and name_match
        and record_name
        and display
        and (
            bc._name_matches(record_name, display)
            or bc._name_matches(display, record_name)
        )
    )
    # ORCID record 属于「输入 ORCID」，只能给与配置 id 一致的候选使用；
    # 否则会把正确作者的 SJTU 雇佣记录错误地贴到同名不同人身上。
    institutions = (
        _employment_names(orcid_record) if (id_match and name_match) else []
    )
    institution_match = any(
        bc._institution_overlap(str(scholar.get("institution") or ""), name)
        for name in institutions
    ) if institutions else False
    # BCMI 是 SJTU 内部实验室；主页/机构串里出现 BCMI 也算机构佐证。
    homepage_text = " ".join(
        [
            str(profile.get("homepage") or ""),
            str(scholar.get("homepage") or ""),
            " ".join(str(item) for item in (profile.get("affiliations") or [])),
        ]
    ).lower()
    if id_match and "bcmi" in homepage_text and "sjtu" in homepage_text:
        institution_match = True

    reasons: List[str] = []
    reasons.append(f"display_name={display!r}，输入姓名匹配={name_match}")
    if expected:
        reasons.append(f"S2 author id={author_id!r}，配置期望={expected!r}，一致={id_match}")
    if input_orcid:
        reasons.append(
            f"输入 ORCID={input_orcid}；Crossref ORCID 作品 {overlap['crossref_dois']} 篇，"
            f"与 S2 论文 DOI 重合 {overlap['overlap']} 篇；"
            + (
                f"ORCID 姓名={record_name or '—'}"
                if id_match
                else "输入 ORCID 记录不用于该候选（author id 不符）"
            )
        )
    else:
        reasons.append("输入无 ORCID，跳过 ORCID 重合校验")
    reasons.append(f"BCI/EEG 领域命中：{', '.join(hits[:8]) or '无'}")
    if off_hits:
        reasons.append(f"非本领域词命中：{', '.join(off_hits[:6])}")
    reasons.append(
        "ORCID 机构：" + ("; ".join(institutions) if institutions else "—")
        + f"；机构匹配={institution_match}"
    )

    orcid_match = bool(
        input_orcid
        and overlap["matched"]
        and (orcid_name_match or name_match)
        and (institution_match or True)
    )

    if not name_match:
        status = STATUS_REJECTED
        reasons.append("判定 rejected：姓名不匹配")
    elif not id_match:
        status = STATUS_REJECTED
        reasons.append("判定 rejected：author id 与配置期望不符（同名不同人）")
    elif off_hits and len(hits) < 2:
        status = STATUS_REJECTED
        reasons.append("判定 rejected：论文主题属植物化学/生物医学工程，不是 BCI/EEG")
    elif orcid_match:
        status = STATUS_ACCEPTED
        reasons.append("判定 accepted：S2 论文 DOI 与输入 ORCID 的 Crossref 作品重合")
    elif name_match and len(hits) >= 2 and (institution_match or not input_orcid):
        status = STATUS_ACCEPTED
        reasons.append("判定 accepted：姓名 + SJTU/BCMI 机构 + BCI/EEG 主题二次确认")
    elif name_match and len(hits) >= 2:
        status = STATUS_ACCEPTED
        reasons.append("判定 accepted：姓名 + BCI/EEG 主题确认（机构字段缺失）")
    else:
        status = STATUS_SUSPECT
        reasons.append("判定 suspect：姓名匹配，但 ORCID/机构/领域证据不足")

    topic_counts = Counter(hits)
    return {
        "id": author_id,
        "status": status,
        "reasons": reasons,
        "display_name": display,
        "orcid": input_orcid if orcid_match else "",
        "orcid_match": orcid_match if input_orcid else None,
        "orcid_overlap": overlap,
        "orcid_name": record_name,
        "orcid_name_match": orcid_name_match,
        "institutions": institutions,
        "institution_match": institution_match,
        "works_count": profile.get("paperCount"),
        "cited_by_count": profile.get("citationCount"),
        "h_index": profile.get("hIndex"),
        "name_match": name_match,
        "author_id_match": id_match,
        "domain_hits": hits[:12],
        "off_domain_hits": off_hits[:8],
        "top_topics": [
            {"topic": topic, "count": count}
            for topic, count in topic_counts.most_common(8)
        ],
        "accepted_works_total": sum(1 for paper in papers if is_bci_paper(paper)),
    }


# ---------------------------------------------------------------------------
# 代表作
# ---------------------------------------------------------------------------
def _candidate_from_paper(
    paper: Dict[str, Any], *, source_author_id: str, rank: int = 0
) -> Dict[str, Any]:
    title = str(paper.get("title") or "").strip()
    abstract = _abstract(paper)
    kind, kind_zh = classify_kind(title, abstract)
    venue = str(paper.get("venue") or "").strip()
    doi = normalize_doi(str((paper.get("externalIds") or {}).get("DOI") or ""))
    arxiv = str((paper.get("externalIds") or {}).get("ArXiv") or "").strip()
    open_access = paper.get("openAccessPdf") or {}
    return {
        "work": {
            "id": f"s2:{paper.get('paperId') or ''}",
            "display_name": title,
            "publication_year": paper.get("year"),
            "cited_by_count": int(paper.get("citationCount") or 0),
            "doi": f"https://doi.org/{doi}" if doi else "",
            "ids": {"arxiv": arxiv},
            "type": "article",
            "_source": "s2",
            "_source_author_id": source_author_id,
        },
        "paper_id": str(paper.get("paperId") or ""),
        "title": title,
        "year": int(paper.get("year") or 0),
        "cited_by_count": int(paper.get("citationCount") or 0),
        "doi": doi,
        "arxiv": arxiv,
        "openalex_id": f"s2:{paper.get('paperId') or ''}",
        "abstract": abstract,
        "topics": domain_hits(_paper_text(paper)),
        "venue": venue,
        "venue_raw": venue,
        "kind": kind,
        "kind_zh": kind_zh,
        "source_author_id": source_author_id,
        "source": "s2",
        "open_access_pdf": str(open_access.get("url") or ""),
        "open_access_status": str(open_access.get("status") or ""),
        "global_rank": rank,
    }


def candidate_pool(
    papers: Sequence[Dict[str, Any]],
    *,
    year_from: int = 2010,
    year_to: int = 2026,
) -> List[Dict[str, Any]]:
    """BCI/EEG 领域过滤 + 标题去重 + 被引降序。"""
    seen: Dict[str, Dict[str, Any]] = {}
    for paper in papers:
        title = str(paper.get("title") or "").strip()
        if not title:
            continue
        year = int(paper.get("year") or 0)
        if year and (year < year_from or year > year_to):
            continue
        if not is_bci_paper(paper):
            continue
        key = _norm_title(title)
        if not key:
            continue
        existing = seen.get(key)
        if existing is None or int(paper.get("citationCount") or 0) > int(
            existing.get("citationCount") or 0
        ):
            seen[key] = paper
    ranked = sorted(
        seen.values(),
        key=lambda paper: (
            -int(paper.get("citationCount") or 0),
            -int(paper.get("year") or 0),
            str(paper.get("title") or ""),
        ),
    )
    return [
        _candidate_from_paper(paper, source_author_id="", rank=index)
        for index, paper in enumerate(ranked, start=1)
    ]


def representative_works(
    papers: Sequence[Dict[str, Any]],
    *,
    max_works: int = 3,
    year_from: int = 2010,
    year_to: int = 2026,
) -> List[Dict[str, Any]]:
    """被引降序 + 软多样性；只保留 BCI/EEG 论文。"""
    candidates = candidate_pool(papers, year_from=year_from, year_to=year_to)
    if not candidates:
        return []

    pool = candidates[: max_works * SELECTION_POOL_FACTOR]
    chosen = [dict(item) for item in pool[:max_works]]
    for item in chosen:
        item["selection_rule"] = SELECTION_RULE
        item["selection_score"] = round(
            item["cited_by_count"] * (1 + TYPE_BONUS_RATE.get(item["kind"], 0.0)), 2
        )
        item["selection_reason"] = (
            f"被引优先（{SELECTION_RULE}）：BCI/EEG 领域过滤后按 citationCount 降序，"
            f"取前 {min(max_works, len(pool))} 篇；全局第 {item['global_rank']}，"
            f"type={item['kind']}（{item['kind_zh']}），"
            f"cited_by_count={item['cited_by_count']}，year={item['year']}"
        )
        item["diversity_round"] = "top_cited"
    chosen_titles = {item["title"] for item in chosen}

    # dataset + benchmark 合计最多 1 篇；有同量级 method/model 才替换。
    dataset_indices = [
        index for index, item in enumerate(chosen) if item["kind"] in DATASET_LIKE
    ]
    for index in reversed(dataset_indices[1:]):
        victim = chosen[index]
        repl = next(
            (
                item
                for item in pool
                if item["title"] not in chosen_titles
                and item["kind"] not in DATASET_LIKE
                and item["cited_by_count"] >= SOFT_REPLACE_RATIO * victim["cited_by_count"]
            ),
            None,
        )
        if repl is not None:
            chosen_titles.discard(victim["title"])
            repl = dict(repl)
            repl["selection_rule"] = SELECTION_RULE
            repl["selection_score"] = round(
                repl["cited_by_count"] * (1 + TYPE_BONUS_RATE.get(repl["kind"], 0.0)), 2
            )
            repl["selection_reason"] = (
                f"软多样性替换（{SELECTION_RULE}）：dataset/benchmark 超过 1 篇，"
                f"用被引 >= {SOFT_REPLACE_RATIO:.2f}× 的 {repl['kind']} 替换"
            )
            repl["diversity_round"] = "soft_replace"
            chosen[index] = repl
            chosen_titles.add(repl["title"])

    if not any(item["kind"] in METHOD_LIKE for item in chosen):
        victim = min(chosen, key=lambda item: item["cited_by_count"])
        repl = next(
            (
                item
                for item in pool
                if item["title"] not in chosen_titles
                and item["kind"] in METHOD_LIKE
                and item["cited_by_count"] >= SOFT_REPLACE_RATIO * victim["cited_by_count"]
            ),
            None,
        )
        if repl is not None:
            repl = dict(repl)
            repl["selection_rule"] = SELECTION_RULE
            repl["selection_score"] = round(
                repl["cited_by_count"] * (1 + TYPE_BONUS_RATE.get(repl["kind"], 0.0)), 2
            )
            repl["selection_reason"] = (
                f"软多样性替换（{SELECTION_RULE}）：缺少 method/model，"
                f"用同量级 method/model 替换被引最低的一篇"
            )
            repl["diversity_round"] = "soft_replace"
            chosen[chosen.index(victim)] = repl
    chosen.sort(
        key=lambda item: (item["cited_by_count"], item.get("selection_score") or 0.0),
        reverse=True,
    )
    return chosen[:max_works]


# ---------------------------------------------------------------------------
# 身份 + 作品收集入口
# ---------------------------------------------------------------------------
def resolve_phasec_identity(
    store: CacheStore,
    scholar: Dict[str, Any],
    *,
    offline: bool = False,
) -> Dict[str, Any]:
    """S2 author id 优先；ORCID/Crossref 做二次确认；不静默接受同名 id。"""
    expected = str(scholar.get("s2_author_id") or "").strip()
    ids = [expected] if expected else []
    for item in scholar.get("author_ids") or []:
        value = str(item).strip()
        if value and value not in ids:
            ids.append(value)
    rejected_input = {
        str(item).strip()
        for item in (scholar.get("rejected_author_ids") or [])
        if str(item).strip()
    }
    fetch_ids = list(ids) + [item for item in rejected_input if item not in ids]

    input_orcid = str(scholar.get("orcid") or "").strip()
    orcid_record = None
    crossref_items: List[Dict[str, Any]] = []
    orcid_info: Dict[str, Any] = {}
    if input_orcid:
        try:
            orcid_record, orcid_meta, _ref, _hit = store.get_json(
                "orcid", f"/{input_orcid}/record", allow_404=True
            )
            orcid_info["status"] = orcid_meta.get("status")
            orcid_info["has_record"] = bool(orcid_record)
        except Exception as exc:  # noqa: BLE001
            orcid_info["error"] = f"{type(exc).__name__}: {exc}"
        try:
            crossref_items, crossref_meta, _ref = crossref_mod.works_by_orcid(
                store, input_orcid
            )
            orcid_info["crossref_status"] = crossref_meta.get("status")
            orcid_info["crossref_works"] = len(crossref_items)
        except Exception as exc:  # noqa: BLE001
            orcid_info["crossref_error"] = f"{type(exc).__name__}: {exc}"

    crossref_dois = crossref_mod.orcid_dois(crossref_items)
    audit: List[Dict[str, Any]] = []
    papers_by_author: Dict[str, List[Dict[str, Any]]] = {}
    profile_info: Dict[str, Dict[str, Any]] = {}
    for author_id in fetch_ids:
        profile, info = fetch_author_profile(store, author_id, offline=offline)
        profile_info[author_id] = info
        if not profile:
            audit.append(
                {
                    "id": author_id,
                    "status": STATUS_SUSPECT,
                    "reasons": [f"S2 author profile 读取失败：{info}"],
                    "display_name": "",
                }
            )
            continue
        papers, papers_info = fetch_author_papers(store, author_id, offline=offline)
        profile_info[author_id]["papers"] = papers_info
        audit_item = gate_s2_author(
            profile=profile,
            papers=papers,
            scholar=scholar,
            expected_author_id=expected,
            crossref_dois=crossref_dois,
            orcid_record=orcid_record,
            orcid_name=orcid_record_name(orcid_record),
        )
        if author_id in rejected_input:
            audit_item["status"] = STATUS_REJECTED
            audit_item["reasons"].append(
                "判定 rejected：配置显式列入 rejected_author_ids（同名不同人黑名单）"
            )
        else:
            papers_by_author[author_id] = papers
        audit.append(audit_item)

    accepted = [item for item in audit if item["status"] == STATUS_ACCEPTED]
    rejected = [item for item in audit if item["status"] == STATUS_REJECTED]
    suspect = [item for item in audit if item["status"] == STATUS_SUSPECT]
    selected_ids = [item["id"] for item in accepted]
    selected_papers: List[Dict[str, Any]] = []
    for author_id in selected_ids:
        selected_papers.extend(papers_by_author.get(author_id) or [])
    top = accepted[0] if accepted else {}
    identity = {
        "input": dict(scholar),
        "route": "s2_author_id" if expected else "s2_author_search",
        "status": "resolved" if accepted else ("ambiguous" if suspect else "unresolved"),
        "selected": {
            "ids": selected_ids,
            "names": sorted({item.get("display_name") or "" for item in accepted} - {""}),
            "orcid": top.get("orcid") or input_orcid,
            "institutions": top.get("institutions") or [scholar.get("institution") or ""],
            "works_count": sum(int(item.get("works_count") or 0) for item in accepted),
            "cited_by_count": sum(int(item.get("cited_by_count") or 0) for item in accepted),
        },
        "candidates": audit,
        "author_id_audit": audit,
        "accepted_ids": selected_ids,
        "suspect_ids": [item["id"] for item in suspect],
        "rejected_ids": [item["id"] for item in rejected],
        "topic_profile": {
            "version": "phasec_s2_v1",
            "method": "s2_paper_domain_terms",
            "topics": [
                label
                for label in DOMAIN_KEYWORD_LABELS
                if any(
                    label.lower().split()[0] in _paper_text(paper)
                    or label.lower() in _paper_text(paper)
                    for paper in selected_papers[:80]
                )
            ],
            "papers_total": len(selected_papers),
            "profile_info": profile_info,
            "orcid": orcid_info,
        },
        "notes": [
            "Phase C：S2 author id 优先；ORCID/Crossref 做二次确认。",
            "同名不同人（50010663）按 author id 不符直接 rejected。",
        ],
        "needs_manual_choice": False,
        "papers": selected_papers,
    }
    if not accepted:
        identity["notes"].append("没有 accepted author id；停止，不静默使用同名 id。")
    return identity


def works_report_for_identity(
    identity: Dict[str, Any], papers: Sequence[Dict[str, Any]]
) -> Dict[str, Any]:
    return {
        "route": "s2_author_papers",
        "author_ids": list(identity.get("accepted_ids") or []),
        "works_collected": len(papers),
        "works_before_dedupe": len(papers),
        "source": "semantic_scholar",
        "note": "OpenAlex 429/不可用时，Phase C 用 S2 author papers；Crossref/ORCID 补身份。",
    }


def enrich_for_papers(papers: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """把 S2 abstract 转成与 OpenAlex enrich 同构的字典。"""
    out: Dict[str, Dict[str, Any]] = {}
    for paper in papers:
        key = f"s2:{paper.get('paperId') or ''}"
        out[key] = {
            "id": key,
            "abstract": _abstract(paper),
            "topics": [{"display_name": item} for item in domain_hits(_paper_text(paper))],
        }
    return out
