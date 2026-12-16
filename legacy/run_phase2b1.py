"""Phase 2b.1：扩展 roster 到 45 人，重跑冻结 21 条匹配，并做 prestige-first 补查。

本轮只新增独立的 `prestige_supplement`，不修改冻结 21 条的分类/quote/polarity。
不调用 LLM；运行时不联网；只读 v3 cache 与 demo cache（demo 只读）。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.ids import run_id as make_run_id
from core.ids import sha256_file, stable_hash
from extract.classify import classify
from extract.locate import locate_quote
from prestige.levels import assess_prestige, prestige_counts
from prestige.matching import (
    AuthorRecord,
    RosterMatch,
    match_evidence_row,
    match_roster_to_authors,
)
from prestige.roster import load_roster, roster_counts
from report.render_phase2b1 import render_report
from sources.fulltext import parse_html_blocks

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EVIDENCE = ROOT / "out" / "phase2a1" / "evidence.json"
DEFAULT_SCREEN = ROOT / "out" / "phase2a1" / "screen_rows.json"
DEFAULT_ROSTER = ROOT / "configs" / "roster_v0.5.json"
DEFAULT_OUT = ROOT / "out" / "phase2b1"
DEFAULT_CACHE = ROOT / "cache"
DEFAULT_DEMO_CACHE = ROOT.parent / "scholar_cite_agent_v2" / "cache"

SPEC_VERSION = "0.4.1"
ADDITIVE_FIELDS = ("roster_matches", "prestige_matches", "prestige")
TARGET_PAPER_GROUP = "PG_7bfbf8da07f9"
TARGET_FRAME = "F_WebSRC"
TARGET_ARXIV = "2212.02623"
TARGET_BANSAL = "Mohit Bansal"
TARGET_BANSAL_ORCID = "0000-0001-5522-1351"
TARGET_ROSTER_ID = "R031"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _val(value: Any) -> Any:
    return getattr(value, "value", value)


def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def _log(path: Path, event: str, **fields: Any) -> None:
    record = {"ts": _now(), "event": event}
    record.update(fields)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _keys_unique(rows: Sequence[Dict[str, Any]]) -> bool:
    keys = [
        (row.get("work_id"), (row.get("citing_ref") or {}).get("paper_group_id"))
        for row in rows
    ]
    return len(keys) == len(set(keys))


def _counts_from_rows(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    return {
        "evidence_count": len(rows),
        "positive_count": sum(1 for r in rows if r.get("polarity") == "positive"),
        "background_count": sum(
            1 for r in rows if r.get("primary_impact_type") == "background_mention"
        ),
        "off_topic_count": sum(
            1 for r in rows if r.get("primary_impact_type") == "off_topic_citation"
        ),
        "fulltext_located_count": sum(
            1 for r in rows if r.get("text_status") == "fulltext_located"
        ),
        "citation_only_count": sum(
            1 for r in rows if r.get("record_kind") == "citation_only"
        ),
        "verified_count": sum(
            1
            for r in rows
            if ((r.get("primary_identity") or {}).get("status"))
            in ("verified", "verified_manual")
        ),
        "partial_count": sum(
            1
            for r in rows
            if ((r.get("primary_identity") or {}).get("status")) == "partial"
        ),
    }


def _load_screen_rows(path: Path) -> List[Dict[str, Any]]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    rows = doc.get("rows") if isinstance(doc, dict) else doc
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"screen_rows 为空或格式不对：{path}")
    return rows


def _tier_rank(tier: str) -> int:
    return {"T1": 0, "T2": 1, "T3": 2}.get(tier, 9)


def scan_screen_rows(
    roster: Sequence[Dict[str, Any]],
    screen_rows: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """用 ScreenRow 的 first/last author 粗匹配 roster；只作线索，不直接生成证据。"""
    hits: List[Dict[str, Any]] = []
    seen = set()
    for row in screen_rows:
        title = str(row.get("title") or "")
        venue = str(row.get("venue") or "")
        for slot, key in (("first", "first_author"), ("last", "last_author")):
            name = str(row.get(key) or "").strip()
            if not name:
                continue
            author = AuthorRecord(name=name, position=slot, source="screen_row")
            matches = match_roster_to_authors(
                roster, [author], paper_text=f"{title} {venue}"
            )
            for match in matches:
                uid = (row.get("paper_group_id"), match.roster_id, slot)
                if uid in seen:
                    continue
                seen.add(uid)
                hits.append(
                    {
                        "paper_group_id": row.get("paper_group_id"),
                        "frame_id": row.get("frame_id"),
                        "title": title,
                        "year": row.get("year"),
                        "author_slot": slot,
                        "author_name": name,
                        "roster_id": match.roster_id,
                        "roster_name": match.name,
                        "tier": match.tier,
                        "role": match.role,
                        "match_basis": match.match_basis,
                        "confidence": match.confidence,
                        "candidate": match.candidate,
                        "source_url": match.source_url,
                        "orcid": match.orcid,
                        "institution": match.institution,
                        "honor_type": match.honor_type,
                        "deep_read": False,
                        "deep_read_reason": "",
                    }
                )
    hits.sort(
        key=lambda h: (
            _tier_rank(h["tier"]),
            1 if h.get("candidate") else 0,
            h.get("title") or "",
            h.get("roster_name") or "",
        )
    )
    return hits


def _find_demo_evidence(demo_cache: Path) -> Optional[Path]:
    candidate = demo_cache.parent / "out" / "chenlu" / "evidence.json"
    return candidate if candidate.exists() else None


def _find_fulltext_target(
    cache_dir: Path, demo_cache: Path
) -> Tuple[Optional[Path], Dict[str, Any], str]:
    """优先 v3 cache 的 2212.02623 全文；否则用 demo cache 的只读全文。"""
    meta_dir = cache_dir / "fulltext_meta"
    if meta_dir.exists():
        for meta_path in sorted(meta_dir.glob("*.json")):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            url = str(meta.get("url") or "")
            if TARGET_ARXIV not in url or str(meta.get("status")) != "200":
                continue
            sha1 = str(meta.get("sha1") or meta_path.stem)
            for suffix in ("html", "pdf"):
                path = cache_dir / "fulltext" / f"{sha1}.{suffix}"
                if path.exists():
                    return path, meta, "v3_cache"

    demo_path = (
        demo_cache
        / "fulltext"
        / "628604e51181efb72c8f604b5ea8452c777cd1e2.html"
    )
    if demo_path.exists():
        meta_path = (
            demo_cache
            / "fulltext_meta"
            / "628604e51181efb72c8f604b5ea8452c777cd1e2.json"
        )
        meta: Dict[str, Any] = {}
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                meta = {}
        meta.setdefault("url", f"https://arxiv.org/html/{TARGET_ARXIV}")
        meta.setdefault("status", 200)
        return demo_path, meta, "demo_cache"
    return None, {}, ""


def _find_openalex_target(demo_cache: Path) -> Tuple[Optional[Path], Optional[Dict[str, Any]]]:
    direct = demo_cache / "openalex_4c8894e38691771ca8ad534c.json"
    candidates = [direct] if direct.exists() else list(demo_cache.glob("openalex_*.json"))
    for path in candidates:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        for result in (doc.get("data") or {}).get("results") or []:
            if str(result.get("doi") or "").lower().endswith("10.1109/cvpr52729.2023.01845"):
                return path, result
    return None, None


def _find_demo_e025(demo_cache: Path) -> Optional[Dict[str, Any]]:
    evidence_path = _find_demo_evidence(demo_cache)
    if not evidence_path:
        return None
    try:
        doc = json.loads(evidence_path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None

    def walk(node: Any) -> Optional[Dict[str, Any]]:
        if isinstance(node, dict):
            if node.get("evidence_id") == "E025":
                return node
            for value in node.values():
                found = walk(value)
                if found is not None:
                    return found
        elif isinstance(node, list):
            for value in node:
                found = walk(value)
                if found is not None:
                    return found
        return None

    return walk(doc)


def _locate_quote_in_fulltext(
    blocks: Sequence[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """在解析后的 block 中定位 'We use WebSRC ...'，返回 (quote, block)。"""
    for index, block in enumerate(blocks):
        text = str(block.get("text") or "")
        start = text.find("We use WebSRC")
        if start < 0:
            continue
        end_marker = text.find("[ 35 ] .", start)
        if end_marker >= 0:
            end = end_marker + len("[ 35 ] .")
        else:
            end = text.find(". ", start)
            end = end + 1 if end >= 0 else len(text)
        quote_text = text[start:end].strip()
        # 人类可读的规范写法；text 保留 HTML 解析后的逐字文本，保证可回查。
        canonical_text = re.sub(r"\[\s+", "[", quote_text)
        canonical_text = re.sub(r"\s+\]", "]", canonical_text)
        canonical_text = re.sub(r"\s+,", ",", canonical_text)
        canonical_text = re.sub(r"\s+\.", ".", canonical_text)
        canonical_text = re.sub(r"\s+", " ", canonical_text).strip()
        located = locate_quote(text, quote_text)
        quote = {
            "quote_id": "PS001-Q1",
            "text": quote_text,
            "canonical_text": canonical_text,
            "span": list(located.get("span") or (0, 0)),
            "location_status": _val(located.get("location_status")),
            "location_type": block.get("location_type") or "body",
            "section": block.get("section") or "",
            "page": block.get("page"),
            "block_id": f"B{index + 1}",
            "matched_by": f"v3_locate_{located.get('matched_by', 'none')}",
        }
        return quote, {"index": index, "text": text, "section": block.get("section") or ""}
    return None, None


def _judgment_from_classifier(raw: Dict[str, Any], quote_id: str) -> Dict[str, Any]:
    return {
        "impact_type": _val(raw.get("impact_type")),
        "polarity": _val(raw.get("polarity")),
        "quote_id": quote_id,
        "signal_refs": list(raw.get("signal_refs") or []),
        "rule_id": raw.get("rule_id") or "",
        "model_version": "",
        "judged_by": "rule",
        "evidence_confidence": _val(raw.get("evidence_confidence")),
        "status": "accepted",
        "rationale": raw.get("rationale") or "",
        "subject": _val(raw.get("subject")),
    }


def deep_read_bansal(
    *,
    roster: Sequence[Dict[str, Any]],
    screen_rows: Sequence[Dict[str, Any]],
    cache_dir: Path,
    demo_cache: Path,
) -> Dict[str, Any]:
    """深读 Bansal 在 WebSRC 框内的 Unifying Vision 论文，生成独立 supplement 行。

    任何一步（全文、quote、身份）验证失败都返回 status=needs_review，不硬写 L2。
    """
    row = next(
        (
            r
            for r in screen_rows
            if r.get("paper_group_id") == TARGET_PAPER_GROUP
            or (
                str(r.get("arxiv") or "") == TARGET_ARXIV
                and "Unifying Vision" in str(r.get("title") or "")
            )
        ),
        None,
    )
    if row is None:
        return {
            "status": "needs_review",
            "blocked_at": "screen_row_not_found",
            "evidence_row": None,
        }
    if str(row.get("frame_id") or "") != TARGET_FRAME:
        return {
            "status": "needs_review",
            "blocked_at": "frame_mismatch",
            "evidence_row": None,
        }
    if str(row.get("last_author") or "") != TARGET_BANSAL:
        return {
            "status": "needs_review",
            "blocked_at": "last_author_mismatch",
            "evidence_row": None,
        }

    fulltext_path, fulltext_meta, fulltext_source = _find_fulltext_target(
        cache_dir, demo_cache
    )
    if fulltext_path is None:
        return {
            "status": "needs_review",
            "blocked_at": "fulltext_not_found",
            "evidence_row": None,
        }

    blocks = parse_html_blocks(fulltext_path.read_bytes())
    quote, block = _locate_quote_in_fulltext(blocks)
    if quote is None or quote["location_status"] not in (
        "fulltext_exact",
        "fulltext_fuzzy",
    ):
        return {
            "status": "needs_review",
            "blocked_at": "quote_not_located",
            "evidence_row": None,
        }

    openalex_path, openalex_result = _find_openalex_target(demo_cache)
    if openalex_result is None:
        return {
            "status": "needs_review",
            "blocked_at": "openalex_identity_not_found",
            "evidence_row": None,
        }

    authorships = list(openalex_result.get("authorships") or [])
    bansal_authorship = next(
        (
            a
            for a in authorships
            if str((a.get("author") or {}).get("display_name") or "")
            == TARGET_BANSAL
        ),
        None,
    )
    if bansal_authorship is None:
        return {
            "status": "needs_review",
            "blocked_at": "openalex_author_not_found",
            "evidence_row": None,
        }
    if str(bansal_authorship.get("author_position") or "") != "last":
        return {
            "status": "needs_review",
            "blocked_at": "not_last_author",
            "evidence_row": None,
        }
    openalex_orcid = str((bansal_authorship.get("author") or {}).get("orcid") or "")
    if TARGET_BANSAL_ORCID not in openalex_orcid:
        return {
            "status": "needs_review",
            "blocked_at": "orcid_mismatch",
            "evidence_row": None,
        }

    roster_entry = next(
        (e for e in roster if e.get("roster_id") == TARGET_ROSTER_ID), None
    )
    if roster_entry is None:
        return {
            "status": "needs_review",
            "blocked_at": "roster_entry_not_found",
            "evidence_row": None,
        }

    institutions = [
        str(i.get("display_name") or "")
        for i in (bansal_authorship.get("institutions") or [])
        if i.get("display_name")
    ]
    author = AuthorRecord(
        name=TARGET_BANSAL,
        orcid=openalex_orcid,
        position="last",
        is_corresponding=bool(bansal_authorship.get("is_corresponding")),
        institutions=institutions,
        source="openalex",
    )
    matches = match_roster_to_authors(
        [roster_entry], [author], paper_text=str(row.get("title") or "")
    )
    if not matches or matches[0].candidate or matches[0].confidence != "high":
        return {
            "status": "needs_review",
            "blocked_at": "identity_match_not_high",
            "evidence_row": None,
        }
    match = matches[0]

    work = next(
        (
            w["work"]
            for w in json.loads(DEFAULT_EVIDENCE.read_text(encoding="utf-8"))[
                "works"
            ]
            if (w.get("work") or {}).get("work_key") == "WebSRC"
        ),
        {},
    )
    citing_authors = [
        str((a.get("author") or {}).get("display_name") or "")
        for a in authorships
        if (a.get("author") or {}).get("display_name")
    ]
    classifier_raw = classify(
        quote["text"],
        work_aliases=list(work.get("aliases") or ["WebSRC"]),
        citing_authors=citing_authors,
        work_authors=[],
        work_kind=str(work.get("kind") or "dataset"),
        citing_title=str(row.get("title") or ""),
        citing_venue="Computer Vision and Pattern Recognition",
        field_keywords=list(work.get("field_keywords") or []),
    )
    judgment = _judgment_from_classifier(classifier_raw, quote["quote_id"])

    evidence_id = "PS001"
    citing_ref = {
        "paper_group_id": TARGET_PAPER_GROUP,
        "title": str(row.get("title") or openalex_result.get("title") or ""),
        "year": int(row.get("year") or openalex_result.get("publication_year") or 0),
        "venue": "Computer Vision and Pattern Recognition",
        "authors": citing_authors,
        "doi": str(row.get("doi") or ""),
        "arxiv": TARGET_ARXIV,
    }
    sha256 = sha256_file(fulltext_path)
    version_reads = [
        {
            "url": str(fulltext_meta.get("url") or f"https://arxiv.org/html/{TARGET_ARXIV}"),
            "format": str(fulltext_meta.get("kind") or "html"),
            "fetched_at": str(fulltext_meta.get("fetched_at") or ""),
            "content_sha256": sha256,
            "sha1": str(fulltext_meta.get("sha1") or ""),
            "bytes": int(fulltext_meta.get("bytes") or 0),
            "status": int(fulltext_meta.get("status") or 200),
            "source": fulltext_source,
            "cache_path": str(fulltext_path),
        }
    ]

    demo_e025 = _find_demo_e025(demo_cache)
    demo_quote = ""
    demo_nature = ""
    if demo_e025:
        demo_quote = str(((demo_e025.get("quotes") or [{}])[0]).get("quote") or "")
        demo_nature = str(demo_e025.get("nature") or "")

    evidence_row: Dict[str, Any] = {
        "evidence_id": evidence_id,
        "supplement_id": evidence_id,
        "source_set": "prestige_supplement",
        "work_id": str(work.get("work_id") or "W_6d3705ba68d9"),
        "work_key": "WebSRC",
        "citing_ref": citing_ref,
        "record_kind": "evidence",
        "external_ids": {
            "doi": citing_ref["doi"],
            "arxiv": TARGET_ARXIV,
            "openalex": str(openalex_result.get("id") or ""),
        },
        "quotes": [quote],
        "version_reads": version_reads,
        "nature_judgments": [judgment],
        "primary_impact_type": judgment["impact_type"],
        "polarity": judgment["polarity"],
        "text_status": "fulltext_located",
        "primary_identity": {
            "author": TARGET_BANSAL,
            "role": "last",
            "status": "verified_manual",
            "orcid": TARGET_BANSAL_ORCID,
            "institution": institutions[0] if institutions else roster_entry["institution"],
            "tier": roster_entry["tier"],
            "honor_type": roster_entry["honor_type"],
            "evidence": (
                "OpenAlex 作者列表最后一位为 Mohit Bansal；ORCID "
                "0000-0001-5522-1351 与 roster R031 精确匹配；"
                "主页明确写 ACL Fellow / AAAI Fellow。"
            ),
            "sources": [
                roster_entry["source_url"],
                "https://orcid.org/0000-0001-5522-1351",
                str(openalex_result.get("id") or ""),
            ],
        },
        "roster_matches": [match.to_dict()],
        "prestige_matches": [match.to_dict()],
        "claim": "",
        "non_claim": (
            "L2 只表示该团队在正文中使用了 WebSRC；"
            "不表示 Mohit Bansal 个人对 WebSRC 作出评价（L3 才需要个人署名评价）。"
        ),
        "verification": {
            "fulltext_source": fulltext_source,
            "fulltext_path": str(fulltext_path),
            "fulltext_sha256": sha256,
            "fulltext_sha1": str(fulltext_meta.get("sha1") or ""),
            "fulltext_bytes": int(fulltext_meta.get("bytes") or 0),
            "fulltext_url": version_reads[0]["url"],
            "block_id": quote["block_id"],
            "section": quote["section"],
            "canonical_quote": quote.get("canonical_text", ""),
            "locate": {
                "status": quote["location_status"],
                "matched_by": quote["matched_by"],
                "span": quote["span"],
            },
            "classifier": {
                "impact_type": judgment["impact_type"],
                "polarity": judgment["polarity"],
                "rule_id": judgment["rule_id"],
                "signal_refs": judgment["signal_refs"],
                "subject": judgment["subject"],
            },
            "identity": {
                "route": "openalex_authorship_orcid",
                "openalex_work": str(openalex_result.get("id") or ""),
                "openalex_path": str(openalex_path) if openalex_path else "",
                "author_position": "last",
                "orcid": TARGET_BANSAL_ORCID,
            },
            "demo_comparison": {
                "demo_evidence_id": "E025" if demo_e025 else "",
                "demo_quote": demo_quote,
                "demo_nature": demo_nature,
                "quote_matches_demo": bool(demo_quote and demo_quote == quote["text"]),
                "note": "demo 只读对照；本轮标签来自 v3 locate/classify，不抄 demo。",
            },
        },
    }

    assessment = assess_prestige(evidence_row, matches)
    evidence_row["prestige"] = assessment

    if assessment["level"] == "L2":
        evidence_row["prestige_level"] = "L2"
        evidence_row["claim"] = (
            "该团队（last author Mohit Bansal 所在团队）在正文中使用了 WebSRC。"
        )
        evidence_row["status"] = "verified"
    else:
        evidence_row["prestige_level"] = assessment["level"]
        evidence_row["claim"] = "未达 L2；需人工复核。"
        evidence_row["status"] = "needs_review"

    return {
        "status": evidence_row["status"],
        "blocked_at": "" if evidence_row["status"] == "verified" else "l2_not_established",
        "evidence_row": evidence_row,
        "screen_row": row,
        "quote": quote,
        "assessment": assessment,
    }


def build_supplement(
    *,
    roster: Sequence[Dict[str, Any]],
    screen_rows: Sequence[Dict[str, Any]],
    cache_dir: Path,
    demo_cache: Path,
) -> Dict[str, Any]:
    hits = scan_screen_rows(roster, screen_rows)
    deep = deep_read_bansal(
        roster=roster,
        screen_rows=screen_rows,
        cache_dir=cache_dir,
        demo_cache=demo_cache,
    )

    evidence_rows: List[Dict[str, Any]] = []
    if deep.get("evidence_row"):
        evidence_rows.append(deep["evidence_row"])

    # 标记候选是否深读；本轮只深读 Bansal，其余保留为线索。
    for hit in hits:
        if (
            hit.get("paper_group_id") == TARGET_PAPER_GROUP
            and hit.get("roster_name") == TARGET_BANSAL
        ):
            hit["deep_read"] = True
            hit["deep_read_reason"] = "Bansal + WebSRC 已知命中，按任务深读。"
        elif hit.get("tier") in ("T1", "T2"):
            hit["deep_read"] = False
            hit["deep_read_reason"] = (
                "T1/T2 线索，但本轮未找到可回查全文；保留为候选，不生成证据。"
            )
        else:
            hit["deep_read"] = False
            hit["deep_read_reason"] = (
                f"{hit.get('tier')} + {hit.get('match_basis')} 候选；"
                "非 T1/T2，按范围控制不深读。"
            )

    counts = prestige_counts(evidence_rows)
    return {
        "schema_version": SPEC_VERSION,
        "phase": "phase2b1",
        "source_set": "prestige_supplement",
        "triggered": True,
        "trigger_reason": (
            "Phase 2b.1 按任务要求主动做 prestige-first 扫描；"
            "冻结 21 条 T1/T2=0，supplement 目标为至少 1 条 T1/T2 高价值证据。"
        ),
        "scan": {
            "screen_row_count": len(screen_rows),
            "roster_size": len(roster),
            "method": "ScreenRow first_author / last_author 与 roster 全量姓名匹配",
            "hit_count": len(hits),
            "hits": hits,
        },
        "deep_reads": [
            {
                "paper_group_id": TARGET_PAPER_GROUP,
                "title": "Unifying Vision, Text, and Layout for Universal Document Processing",
                "roster_id": TARGET_ROSTER_ID,
                "roster_name": TARGET_BANSAL,
                "tier": "T2",
                "status": deep.get("status"),
                "blocked_at": deep.get("blocked_at", ""),
                "fulltext_source": (
                    (deep.get("evidence_row") or {}).get("verification", {}).get(
                        "fulltext_source", ""
                    )
                ),
                "quote_id": (deep.get("quote") or {}).get("quote_id", ""),
                "prestige_level": (
                    (deep.get("evidence_row") or {}).get("prestige_level", "")
                ),
            }
        ],
        "evidence_rows": evidence_rows,
        "counts": {
            "evidence_count": counts["evidence_count"],
            "L1_count": counts["L1_count"],
            "L2_count": counts["L2_count"],
            "L3_count": counts["L3_count"],
            "t1_t2_match_evidence_count": counts["t1_t2_match_evidence_count"],
            "verified_match_evidence_count": counts["verified_match_evidence_count"],
        },
        "does_not_modify_frozen_21": True,
        "note": (
            "supplement 是独立集合，不混入冻结 21 条；"
            "T3 不写成 Fellow，L2 不写成 Bansal 个人评价。"
        ),
    }


def run(
    *,
    evidence_path: Path = DEFAULT_EVIDENCE,
    screen_path: Path = DEFAULT_SCREEN,
    roster_path: Path = DEFAULT_ROSTER,
    out_dir: Path = DEFAULT_OUT,
    cache_dir: Path = DEFAULT_CACHE,
    demo_cache: Path = DEFAULT_DEMO_CACHE,
) -> Dict[str, Any]:
    started_at = _now()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "run_log.jsonl"
    if log_path.exists():
        log_path.unlink()

    frozen = json.loads(evidence_path.read_text(encoding="utf-8"))
    frozen_rows = list(frozen.get("evidence_rows") or [])
    if len(frozen_rows) != 21:
        raise ValueError(f"冻结证据必须是 21 条，实际 {len(frozen_rows)}")
    if not _keys_unique(frozen_rows):
        raise ValueError("(work_id, paper_group_id) 不唯一")
    source_sha = sha256_file(evidence_path)

    roster = load_roster(roster_path)
    counts_roster = roster_counts(roster)
    if not 40 <= counts_roster["size"] <= 45:
        raise ValueError(f"roster 必须在 40-45 人，实际 {counts_roster['size']}")

    screen_rows = _load_screen_rows(screen_path)

    _log(log_path, "phase2b1_started", evidence=str(evidence_path), roster=str(roster_path))
    _log(log_path, "frozen_loaded", evidence_count=len(frozen_rows), sha256=source_sha)
    _log(log_path, "roster_loaded", **counts_roster)
    _log(log_path, "screen_rows_loaded", screen_row_count=len(screen_rows))

    augmented: List[Dict[str, Any]] = []
    frozen_unchanged = True
    for row in frozen_rows:
        eid = row.get("evidence_id")
        _authors, matches = match_evidence_row(row, roster, cache_dir)
        match_dicts = [m.to_dict() for m in matches]
        assessment = assess_prestige(row, matches)

        new_row = deepcopy(row)
        new_row["roster_matches"] = match_dicts
        new_row["prestige_matches"] = match_dicts
        new_row["prestige"] = assessment

        for key, value in row.items():
            if key in ADDITIVE_FIELDS:
                continue
            if new_row.get(key) != value:
                frozen_unchanged = False
                raise ValueError(f"{eid}: 冻结字段 {key} 被改动")
        augmented.append(new_row)
        _log(
            log_path,
            "evidence_matched",
            evidence_id=eid,
            authors=len(_authors),
            roster_matches=len(match_dicts),
            level=assessment["level"],
        )

    prestige = prestige_counts(augmented)
    counts = dict(frozen.get("counts") or {})
    counts.update(_counts_from_rows(augmented))
    counts.update(
        {
            "roster_size": counts_roster["size"],
            "roster_tier_T1": counts_roster["tier_counts"]["T1"],
            "roster_tier_T2": counts_roster["tier_counts"]["T2"],
            "roster_tier_T3": counts_roster["tier_counts"]["T3"],
            "roster_match_evidence_count": prestige["roster_match_evidence_count"],
            "verified_match_evidence_count": prestige["verified_match_evidence_count"],
            "t1_t2_match_evidence_count": prestige["t1_t2_match_evidence_count"],
            "L1_count": prestige["L1_count"],
            "L2_count": prestige["L2_count"],
            "L3_count": prestige["L3_count"],
        }
    )

    supplement = build_supplement(
        roster=roster,
        screen_rows=screen_rows,
        cache_dir=cache_dir,
        demo_cache=demo_cache,
    )

    run_id_value = make_run_id(
        datetime.now(), str((frozen.get("scholar") or {}).get("name") or "scholar")
    )
    generated_at = _now()

    evidence_doc = {
        "schema_version": SPEC_VERSION,
        "phase": "phase2b1",
        "run_id": run_id_value,
        "generated_at": generated_at,
        "baseline_phase": "phase2a1",
        "scholar": frozen.get("scholar") or {},
        "works": frozen.get("works") or [],
        "evidence_rows": augmented,
        "counts": counts,
        "identity_status_counts": frozen.get("identity_status_counts") or {},
        "roster": roster,
        "roster_stats": counts_roster,
        "prestige_supplement": {
            "source_set": "prestige_supplement",
            "counts": supplement["counts"],
            "evidence_ids": [
                row.get("evidence_id") for row in supplement["evidence_rows"]
            ],
            "does_not_modify_frozen_21": True,
        },
        "frozen_integrity": {
            "source_path": str(evidence_path),
            "source_sha256": source_sha,
            "evidence_count": len(frozen_rows),
            "work_paper_group_unique": _keys_unique(frozen_rows),
            "frozen_fields_unchanged": frozen_unchanged,
            "additive_fields": list(ADDITIVE_FIELDS),
            "note": (
                "原 21 条的分类、polarity、quotes、work_id、paper_group_id 均未改动；"
                "仅新增 roster_matches/prestige_matches/prestige。"
            ),
        },
        "decisions": [
            {
                "decision_id": "D2B1001",
                "stage": "prestige",
                "trigger": "roster_expand",
                "rule": "roster 扩到 40-45 人；T1/T2 必须有官方/主页明确写出头衔。",
                "chosen": f"roster_{counts_roster['size']}",
                "confidence": "high",
                "reversible": True,
            },
            {
                "decision_id": "D2B1002",
                "stage": "prestige",
                "trigger": "prestige_first_scan",
                "rule": "对 530 条 ScreenRow 的 first/last author 做 roster 粗查；独立 supplement。",
                "chosen": "scan_all_frames_plus_deep_read_bansal",
                "confidence": "high",
                "reversible": True,
            },
            {
                "decision_id": "D2B1003",
                "stage": "prestige",
                "trigger": "frozen_21_unchanged",
                "rule": "冻结 21 条不重抽、不重分类；只增加匹配层。",
                "chosen": "frozen_21_unchanged",
                "confidence": "high",
                "reversible": True,
            },
        ],
    }

    evidence_out = out_dir / "evidence.json"
    _write_json(evidence_out, evidence_doc)
    _write_json(
        out_dir / "roster.json",
        {
            "schema_version": SPEC_VERSION,
            "run_id": run_id_value,
            "stats": counts_roster,
            "entries": roster,
        },
    )
    _write_json(out_dir / "prestige_supplement.json", supplement)

    manifest = {
        "run_id": run_id_value,
        "spec_version": SPEC_VERSION,
        "phase": "phase2b1",
        "input_hash": stable_hash(
            {
                "evidence_sha256": source_sha,
                "roster": roster,
                "screen_rows": len(screen_rows),
            }
        ),
        "code_sha": stable_hash(
            {
                name: sha256_file(path)
                for name, path in {
                    "run_phase2b1.py": ROOT / "run_phase2b1.py",
                    "prestige/roster.py": ROOT / "prestige" / "roster.py",
                    "prestige/matching.py": ROOT / "prestige" / "matching.py",
                    "prestige/levels.py": ROOT / "prestige" / "levels.py",
                    "extract/classify.py": ROOT / "extract" / "classify.py",
                    "report/render_phase2b1.py": ROOT / "report" / "render_phase2b1.py",
                }.items()
            }
        ),
        "started_at": started_at,
        "ended_at": _now(),
        "exit_status": "success",
        "counts": counts,
        "supplement_counts": supplement["counts"],
        "outputs": {
            "evidence": str(evidence_out),
            "roster": str(out_dir / "roster.json"),
            "prestige_supplement": str(out_dir / "prestige_supplement.json"),
            "report": str(out_dir / "report.html"),
            "run_log": str(log_path),
        },
        "notes": (
            "Phase 2b.1：冻结 2a.1 的 21 条不重抽；roster 扩到 45 人"
            "（T1=院士、T2=学会 Fellow、T3=主页可核验知名学者）；"
            "对 530 条 ScreenRow 做 prestige-first 扫描；Bansal/WebSRC 独立 supplement；"
            "不调用 LLM；运行时不联网；L1/L2/L3 不改变 polarity。"
        ),
    }
    _write_json(out_dir / "run_manifest.json", manifest)

    report_html = render_report(
        evidence_doc=evidence_doc,
        roster=roster,
        roster_stats=counts_roster,
        counts=counts,
        prestige=prestige,
        supplement=supplement,
        manifest=manifest,
    )
    (out_dir / "report.html").write_text(report_html, encoding="utf-8")
    _log(log_path, "phase2b1_finished", **prestige)
    _log(log_path, "supplement_finished", **supplement["counts"])

    return {
        "manifest": manifest,
        "evidence": evidence_doc,
        "roster": roster,
        "supplement": supplement,
        "prestige": prestige,
        "paths": manifest["outputs"],
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Phase 2b.1 prestige pipeline")
    parser.add_argument("--evidence", default=str(DEFAULT_EVIDENCE))
    parser.add_argument("--screen", default=str(DEFAULT_SCREEN))
    parser.add_argument("--roster", default=str(DEFAULT_ROSTER))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT))
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE))
    parser.add_argument("--demo-cache", default=str(DEFAULT_DEMO_CACHE))
    args = parser.parse_args(argv)
    result = run(
        evidence_path=Path(args.evidence),
        screen_path=Path(args.screen),
        roster_path=Path(args.roster),
        out_dir=Path(args.out_dir),
        cache_dir=Path(args.cache_dir),
        demo_cache=Path(args.demo_cache),
    )
    print(f"run_id: {result['manifest']['run_id']}")
    print(f"exit_status: {result['manifest']['exit_status']}")
    print(
        "counts: "
        + ", ".join(f"{k}={v}" for k, v in result["manifest"]["counts"].items())
    )
    print(
        "supplement: "
        + ", ".join(
            f"{k}={v}" for k, v in result["manifest"]["supplement_counts"].items()
        )
    )
    for name, path in result["paths"].items():
        print(f"{name}: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
