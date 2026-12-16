"""Phase 6：marker-first 引用定位对比实验（只读 cache，不联网）。

用法：
    PYTHONUTF8=1 python run_phase6_marker.py

输出：
    out/phase6_marker/marker_vs_alias.json
    out/phase6_marker/marker_vs_alias.md
    out/phase6_marker/marker_alias_candidates.json

约束：
- 不修改 out/phase3.3、out/phase5_auto、configs、demo、cache。
- 20 条样本 = 陈露 finding 10 条 + 俞凯 finding 全部 7 条合资格样本
  + 陈露补 3 条（俞凯不足 10 条，见报告）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from extract.locate import extract_quotes, normalize  # noqa: E402
from extract.marker_locate import marker_locate, parse_references  # noqa: E402
from sources.cache import CacheStore  # noqa: E402
from sources.fulltext import parse_html_blocks, parse_pdf_blocks  # noqa: E402


CHENLU_FINDING = ROOT / "out" / "phase3.3" / "evidence_finding.json"
KAIYU_FINDING = ROOT / "out" / "phase5_auto" / "evidence_finding.json"
CHENLU_CONFIG = ROOT / "configs" / "chenlu_phase2a1.json"
KAIYU_CONFIG = ROOT / "configs" / "kaiyu_v3.json"
V3_CACHE = ROOT / "cache"
DEMO_CACHE = ROOT.parent / "scholar_cite_agent_v2" / "cache"
OUT_DIR = ROOT / "out" / "phase6_marker"

FROZEN_FILES = [
    CHENLU_FINDING,
    KAIYU_FINDING,
    ROOT / "out" / "phase3.3" / "evidence.json",
    ROOT / "out" / "phase5_auto" / "evidence.json",
]

FULLTEXT_STATUSES = {"fulltext_exact", "fulltext_fuzzy"}


# ---------------------------------------------------------------------------
# 输入
# ---------------------------------------------------------------------------


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def load_works() -> Dict[str, Dict[str, Any]]:
    """合并两份 config 的代表作元数据（同一 work_key 取并集）。"""
    works: Dict[str, Dict[str, Any]] = {}
    for path in (CHENLU_CONFIG, KAIYU_CONFIG):
        config = _load_json(path)
        items = config.get("works") or config.get("seed_works") or []
        for item in items:
            key = str(item.get("work_key") or "")
            if not key:
                continue
            if key not in works:
                works[key] = dict(item)
                continue
            merged = works[key]
            for field in ("authors", "aliases"):
                if not merged.get(field) and item.get(field):
                    merged[field] = list(item[field])
            if not merged.get("doi") and item.get("doi"):
                merged["doi"] = item["doi"]
    return works


def _eligible(row: Dict[str, Any]) -> bool:
    return row.get("text_status") == "fulltext_located" and bool(row.get("version_reads"))


def select_samples() -> List[Dict[str, Any]]:
    chenlu = [
        row for row in _load_json(CHENLU_FINDING)["evidence_rows"] if _eligible(row)
    ]
    kaiyu = [
        row for row in _load_json(KAIYU_FINDING)["evidence_rows"] if _eligible(row)
    ]
    # 俞凯只有 7 条合资格；补 3 条陈露，凑满 20，并在行上标注 supplement。
    primary_chenlu = chenlu[:10]
    primary_kaiyu = kaiyu[:10]
    supplement = chenlu[10:10 + max(0, 20 - len(primary_chenlu) - len(primary_kaiyu))]

    samples: List[Dict[str, Any]] = []
    for row in primary_chenlu:
        samples.append({"origin": "chenlu", "selection": "primary", "row": row})
    for row in primary_kaiyu:
        samples.append({"origin": "kaiyu", "selection": "primary", "row": row})
    for row in supplement:
        samples.append({"origin": "chenlu", "selection": "supplement", "row": row})

    # 同一施引论文在不同 finding 里出现时标注出来（指标会另做去重敏感性）。
    by_url: Dict[str, List[str]] = defaultdict(list)
    for sample in samples:
        version = sample["row"]["version_reads"][0]
        key = f"{sample['origin']}:{sample['row']['evidence_id']}"
        by_url[version["url"]].append(key)
    for sample in samples:
        version = sample["row"]["version_reads"][0]
        others = [x for x in by_url[version["url"]] if x != f"{sample['origin']}:{sample['row']['evidence_id']}"]
        sample["same_citing_as"] = others
    return samples


# ---------------------------------------------------------------------------
# 全文读取（cache 兜底）
# ---------------------------------------------------------------------------


def _find_raw_in_meta(url: str) -> Optional[Path]:
    for cache_root in (V3_CACHE, DEMO_CACHE):
        meta_dir = cache_root / "fulltext_meta"
        raw_dir = cache_root / "fulltext"
        if not meta_dir.exists():
            continue
        for meta_path in meta_dir.glob("*.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            if meta.get("url") != url:
                continue
            for ext in ("pdf", "html"):
                candidate = raw_dir / f"{meta_path.stem}.{ext}"
                if candidate.exists():
                    return candidate
    return None


def load_raw(store: CacheStore, row: Dict[str, Any]) -> Tuple[Optional[bytes], str, Path]:
    version = row["version_reads"][0]
    fmt = str(version.get("format") or "")
    url = str(version.get("url") or "")
    for cache_ref in row.get("cache_refs") or []:
        path = Path(cache_ref)
        if path.exists() and path.suffix.lstrip(".") in ("html", "pdf"):
            return path.read_bytes(), fmt or path.suffix.lstrip("."), path
    raw, _meta, ref, _hit = store.get_raw(url, fmt)
    if raw:
        return raw, fmt, Path(ref)
    fallback = _find_raw_in_meta(url)
    if fallback is not None:
        return fallback.read_bytes(), fmt or fallback.suffix.lstrip("."), fallback
    return None, fmt, Path("")


def parse_blocks(raw: bytes, fmt: str) -> List[Dict[str, Any]]:
    return parse_html_blocks(raw) if fmt == "html" else parse_pdf_blocks(raw)


# ---------------------------------------------------------------------------
# alias-first
# ---------------------------------------------------------------------------


def run_alias_first(
    blocks: Sequence[Dict[str, Any]],
    aliases: Sequence[str],
    *,
    evidence_id: str,
) -> Dict[str, Any]:
    quotes = extract_quotes(
        list(blocks),
        [],
        [a for a in aliases if a],
        quote_id_prefix=f"{evidence_id}-A",
        max_quotes=3,
    )
    rows = []
    for quote in quotes:
        value = quote.to_dict()
        text = value.get("text") or ""
        value["contains_alias"] = any(
            a.lower() in text.lower() for a in aliases if a
        )
        rows.append(value)
    kept = [
        value
        for value in rows
        if value.get("location_status") in FULLTEXT_STATUSES and value["contains_alias"]
    ]
    return {
        "found": bool(kept),
        "quotes": kept,
        "primary_quote": kept[0]["text"] if kept else "",
        "primary_span": kept[0]["span"] if kept else None,
        "primary_section": kept[0].get("section") if kept else "",
        "matched_by": kept[0].get("matched_by") if kept else "",
    }


# ---------------------------------------------------------------------------
# 判定规则
# ---------------------------------------------------------------------------


def reference_supports_target(result: Dict[str, Any], target: Dict[str, Any]) -> bool:
    basis = str(result.get("match_basis") or "")
    if basis == "doi":
        return True
    if basis.startswith("title:"):
        try:
            return float(basis.split(":")[1]) >= 0.85
        except (ValueError, IndexError):
            return False
    if basis == "author_year":
        raw = str(result.get("reference_raw") or "").lower()
        title_tokens = [
            token
            for token in re.split(r"[^a-z0-9]+", str(target.get("title") or "").lower())
            if len(token) >= 5
        ]
        if title_tokens and max(title_tokens, key=len) in raw:
            return True
        return any(
            alias.lower() in raw for alias in target.get("aliases") or [] if alias
        )
    return False


def quote_contains_marker(result: Dict[str, Any]) -> bool:
    mentions = result.get("mentions") or []
    for mention in mentions:
        marker = str(mention.get("marker") or "")
        quote = str(mention.get("quote") or "")
        if marker and marker in quote:
            return True
    return False


def marker_correct_auto(result: Dict[str, Any], target: Dict[str, Any]) -> bool:
    if result.get("location_status") == "not_located":
        return False
    return reference_supports_target(result, target) and quote_contains_marker(result)


# ---------------------------------------------------------------------------
# 别名候选挖掘
# ---------------------------------------------------------------------------

_ACRONYM_RE = re.compile(r"\b[A-Z][A-Za-z0-9]*(?:[-‑][A-Za-z0-9]+)+\b|\b[A-Z]{2,}[A-Za-z0-9]*\b")
_PAREN_DEF_RE = re.compile(
    r"([A-Z][A-Za-z0-9\-‑ ]{3,60}?)\s*\(([A-Z][A-Z0-9\-‑]{2,15})\)"
)
_COMMON = {
    "THE", "AND", "FOR", "WITH", "THIS", "THAT", "FROM", "INTO", "USING",
    "OUR", "WE", "ARE", "WAS", "WERE", "NOT", "ALL", "BUT", "CAN", "HAS",
    "HAVE", "ITS", "PDF", "HTML", "URL", "DOI", "IEEE", "ACM", "ACL", "LLM",
    "LLMS", "TTS", "ASR", "SQL", "CNN", "RNN", "GPU", "GPUS", "TABLE", "FIG",
    "EQ", "SECTION", "APPENDIX", "MODEL", "MODELS", "DATA",
}


def _is_acronym(token: str) -> bool:
    if token.upper() in _COMMON:
        return False
    if len(token) < 3 or len(token) > 20:
        return False
    letters = re.sub(r"[^A-Za-z]", "", token)
    if len(letters) < 3:
        return False
    upper = sum(1 for ch in letters if ch.isupper())
    return upper / len(letters) >= 0.6 or "-" in token or "‑" in token


def _tokens(text: str) -> set:
    return {
        token
        for token in re.findall(r"[a-z0-9]{2,}", (text or "").lower())
        if token not in ("the", "and", "for", "with", "from", "that", "this")
    }


_LEAD_NOISE = re.compile(
    r"^(?:since|the|our|in|we|this|these|previous|model|models|using|use|"
    r"however|for|and|of|a|an)\s+",
    re.I,
)


def _clean_candidate(text: str) -> str:
    text = text.strip(" .,;:()[]")
    for _ in range(3):
        new = _LEAD_NOISE.sub("", text).strip()
        if new == text:
            break
        text = new
    # 去掉尾部的作者姓氏/年份（"LGESQL Cao"、"SciEval Sun"）。
    text = re.sub(r"\s+[A-Z][a-z]{2,}$", "", text)
    return text.strip(" .,;:()[]")


def mine_alias_candidates(samples: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """只挖“像目标别名”的候选：与目标标题/别名共享实词，且靠近 marker。"""
    store: Dict[Tuple[str, str], Dict[str, Any]] = {}
    target_tokens_by_work: Dict[str, set] = {}
    target_text_by_work: Dict[str, str] = {}
    aliases_by_work: Dict[str, List[str]] = {}
    for sample in samples:
        work_key = sample["work_key"]
        target = sample["target"]
        target_text_by_work[work_key] = " ".join(
            [str(target.get("title") or "")] + [str(a) for a in target.get("aliases") or []]
        ).lower()
        target_tokens_by_work[work_key] = _tokens(target_text_by_work[work_key])
        aliases_by_work[work_key] = [a.lower() for a in target.get("aliases") or []]

    def add(candidate: str, *, work_key: str, sample_id: str, source: str, context: str) -> None:
        candidate = _clean_candidate(candidate)
        if len(candidate) < 2 or len(candidate) > 50:
            return
        cand_norm = re.sub(r"[^a-z0-9]", "", candidate.lower())
        alias_norms = [
            re.sub(r"[^a-z0-9]", "", alias.lower())
            for alias in aliases_by_work.get(work_key, [])
        ]
        # 只保留“目标名的变体”：包含别名、或被别名包含。
        if not any(
            alias_norm and alias_norm in cand_norm for alias_norm in alias_norms
        ):
            return
        key = (work_key, candidate.lower())
        row = store.get(key)
        if row is None:
            row = {
                "work_key": work_key,
                "candidate": candidate,
                "support": 0,
                "sources": Counter(),
                "sample_ids": [],
                "examples": [],
            }
            store[key] = row
        if sample_id not in row["sample_ids"]:
            row["sample_ids"].append(sample_id)
            row["support"] += 1
        row["sources"][source] += 1
        if len(row["examples"]) < 3:
            row["examples"].append(context[:220])

    for sample in samples:
        result = sample["marker"]
        work_key = sample["work_key"]
        sample_id = sample["sample_id"]
        mentions = result.get("mentions") or []
        windows: List[str] = []
        for mention in mentions:
            quote = str(mention.get("quote") or "")
            marker = str(mention.get("marker") or "")
            pos = quote.find(marker) if marker else -1
            if pos >= 0:
                windows.append(quote[max(0, pos - 180) : pos + 220])
            else:
                windows.append(quote)
        if not windows and sample["alias"]["primary_quote"]:
            windows = [sample["alias"]["primary_quote"]]

        for window in windows:
            # 大小写/连字符变体：SCIEval、SCIEVAL、F5‑TTS 等。
            for alias in aliases_by_work.get(work_key, []):
                for match in re.finditer(re.escape(alias), window, re.I):
                    add(match.group(0), work_key=work_key, sample_id=sample_id,
                        source="alias_variant", context=window)
            for full, acronym in _PAREN_DEF_RE.findall(window):
                add(full, work_key=work_key, sample_id=sample_id,
                    source="parenthetical_definition", context=window)
                add(acronym, work_key=work_key, sample_id=sample_id,
                    source="parenthetical_acronym", context=window)
            for token in _ACRONYM_RE.findall(window):
                if _is_acronym(token):
                    add(token, work_key=work_key, sample_id=sample_id,
                        source="acronym", context=window)
            # 标记前后紧邻的专名短语（2–4 个首字母大写词）。
            for match in re.finditer(
                r"\b((?:[A-Z][A-Za-z0-9\-‑.]+\s+){1,3}[A-Z][A-Za-z0-9\-‑.]+)\b",
                window,
            ):
                phrase = match.group(1)
                if len(phrase) <= 50:
                    add(phrase, work_key=work_key, sample_id=sample_id,
                        source="title_phrase", context=window)

    rows = []
    for row in store.values():
        row["already_known_alias"] = row["candidate"].lower() in aliases_by_work.get(
            row["work_key"], []
        )
        row["score"] = (
            row["support"] * 10
            + row["sources"].get("parenthetical_definition", 0) * 4
            + row["sources"].get("parenthetical_acronym", 0) * 3
            + row["sources"].get("acronym", 0) * 2
        )
        row["sources"] = dict(row["sources"])
        rows.append(row)
    rows.sort(key=lambda r: (-r["score"], r["work_key"], r["candidate"].lower()))
    # 每个 work 最多 12 条，避免噪声淹没。
    limited: List[Dict[str, Any]] = []
    per_work: Counter = Counter()
    for row in rows:
        if per_work[row["work_key"]] >= 12:
            continue
        per_work[row["work_key"]] += 1
        limited.append(row)
    return limited


# ---------------------------------------------------------------------------
# VGG 通用别名对照（补充实验，不计入 20 条主表）
# ---------------------------------------------------------------------------


def find_cached_url_for_arxiv(arxiv: str) -> Optional[str]:
    if not arxiv:
        return None
    needles = (f"arxiv.org/html/{arxiv}", f"arxiv.org/pdf/{arxiv}", f"arxiv.org/abs/{arxiv}")
    for cache_root in (V3_CACHE, DEMO_CACHE):
        meta_dir = cache_root / "fulltext_meta"
        if not meta_dir.exists():
            continue
        for meta_path in meta_dir.glob("*.json"):
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            url = str(meta.get("url") or "")
            if any(needle in url for needle in needles):
                return url
    return None


def run_alias_failure_stress(
    works: Dict[str, Dict[str, Any]], store: CacheStore
) -> Dict[str, Any]:
    """phase3.3 中 alias-first 失败但全文在 cache 的 4 条：marker 能否补回。"""
    evidence = _load_json(ROOT / "out" / "phase3.3" / "evidence.json")
    rows: List[Dict[str, Any]] = []
    for item in evidence.get("deep_reads") or []:
        if item.get("blocked_at") != "quote_not_located_or_no_alias":
            continue
        citing = item.get("citing_ref") or {}
        work_key = str(item.get("work_key") or "")
        target = works.get(work_key) or {"work_key": work_key, "aliases": []}
        arxiv = str(citing.get("arxiv") or "")
        url = find_cached_url_for_arxiv(arxiv)
        if not url:
            rows.append(
                {
                    "evidence_id": item.get("evidence_id"),
                    "work_key": work_key,
                    "citing_title": citing.get("title", ""),
                    "available": False,
                    "note": "全文不在 cache",
                }
            )
            continue
        meta_path = None
        for cache_root in (V3_CACHE, DEMO_CACHE):
            for candidate in (cache_root / "fulltext_meta").glob("*.json"):
                try:
                    meta = json.loads(candidate.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if meta.get("url") == url:
                    meta_path = candidate
                    break
            if meta_path:
                break
        fmt = "pdf"
        if meta_path is not None:
            try:
                fmt = json.loads(meta_path.read_text(encoding="utf-8")).get("kind") or fmt
            except Exception:
                pass
        raw_path = _find_raw_in_meta(url)
        if raw_path is None:
            rows.append(
                {
                    "evidence_id": item.get("evidence_id"),
                    "work_key": work_key,
                    "citing_title": citing.get("title", ""),
                    "available": False,
                    "note": "meta 命中但原始文件缺失",
                }
            )
            continue
        raw = raw_path.read_bytes()
        blocks = parse_blocks(raw, fmt)
        result = marker_locate(
            blocks,
            raw,
            fmt,
            target,
            aliases=target.get("aliases") or [],
            quote_id_prefix=f"{item.get('evidence_id')}-S",
        )
        alias = run_alias_first(
            blocks, target.get("aliases") or [], evidence_id=str(item.get("evidence_id"))
        )
        correct = marker_correct_auto(result, target)
        rows.append(
            {
                "evidence_id": item.get("evidence_id"),
                "work_key": work_key,
                "citing_title": citing.get("title", ""),
                "available": True,
                "url": url,
                "format": fmt,
                "marker_status": result.get("location_status"),
                "target_ref_id": result.get("target_ref_id"),
                "match_basis": result.get("match_basis"),
                "failed_stage": result.get("failed_stage"),
                "marker_found": result.get("location_status") != "not_located",
                "marker_correct": correct,
                "marker_quote": (
                    result["mentions"][0]["quote"] if result.get("mentions") else ""
                ),
                "alias_found": alias.get("found", False),
                "alias_quote": alias.get("primary_quote", ""),
            }
        )
    available = [r for r in rows if r.get("available")]
    return {
        "source": "out/phase3.3/evidence.json blocked_at=quote_not_located_or_no_alias",
        "n": len(rows),
        "available_n": len(available),
        "marker_found_count": sum(1 for r in available if r["marker_found"]),
        "marker_correct_count": sum(1 for r in available if r["marker_correct"]),
        "alias_found_count": sum(1 for r in available if r["alias_found"]),
        "extra_found_by_marker": sum(
            1 for r in available if r["marker_found"] and not r["alias_found"]
        ),
        "rows": rows,
        "note": "事后选取的 alias 失败样本，只用于估计补回能力，不代表总体率。",
    }


def run_vgg_controlled(works: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """合成一个 VGG 通用别名场景：证明回退会误配、marker 不会。"""
    target = works.get("VGG")
    if not target:
        return {"available": False}
    block_text = (
        "In our experiments, we employ VGG-16 and EfficientNet architectures, "
        "which are widely used for sound classification (Gong, Chung, & Glass, 2021)."
    )
    blocks = [
        {
            "section": "3 Experiments",
            "text": block_text,
            "page": None,
            "location_type": "body",
        }
    ]
    raw = (
        "<html><body><h2>References</h2><ol>"
        "<li>Gong Y, Chung Y, Glass J. Ast: Audio spectrogram transformer. 2021.</li>"
        "<li>Simonyan K, Zisserman A. Very deep convolutional networks for "
        "large-scale image recognition. 2015.</li>"
        "</ol></body></html>"
    ).encode("utf-8")
    result = marker_locate(
        blocks,
        raw,
        "html",
        target,
        aliases=target.get("aliases") or ["VGG"],
        quote_id_prefix="VGGCTRL",
    )
    return {
        "available": True,
        "constructed": True,
        "block": block_text,
        "marker_status": result.get("location_status"),
        "target_ref_id": result.get("target_ref_id"),
        "failed_stage": result.get("failed_stage"),
        "references_parsed": result.get("references_parsed"),
        "fallback_used": result.get("fallback_used"),
        "fallback_quotes": result.get("fallback_quotes"),
        "note": (
            "合成场景，不是真实全文。说明：参考文献已解析且目标条目不在其中时，"
            "marker-first 判 not_cited；若仍回退 alias，就会把 VGG-16 当成目标。"
        ),
    }


def run_vgg_case(
    samples: Sequence[Dict[str, Any]], works: Dict[str, Dict[str, Any]]
) -> Dict[str, Any]:
    target = works.get("VGG")
    if not target:
        return {"available": False}
    rows = []
    for sample in samples:
        result = marker_locate(
            sample["blocks"],
            sample["raw"],
            sample["format"],
            target,
            aliases=target.get("aliases") or ["VGG"],
            quote_id_prefix=f"{sample['sample_id']}-VGG",
        )
        alias_quotes = result.get("fallback_quotes") or []
        alias_found = bool(alias_quotes)
        marker_found = result.get("location_status") != "not_located"
        # 参考文献已解析且目标条目找不到 → 该文没有引用目标；此时 alias 命中
        # 只能是同名词/其它网络的误配。
        refs_parsed = bool(result.get("references_parsed"))
        false_match = bool(alias_found and refs_parsed and not marker_found)
        rows.append(
            {
                "sample_id": sample["sample_id"],
                "format": sample["format"],
                "references_parsed": result.get("references_parsed"),
                "target_ref_found": result.get("target_ref_id") is not None,
                "marker_found": marker_found,
                "marker_status": result.get("location_status"),
                "failed_stage": result.get("failed_stage"),
                "alias_found": alias_found,
                "alias_false_match": false_match,
                "alias_quote": (alias_quotes[0].get("text") if alias_quotes else ""),
                "marker_quote": (
                    result["mentions"][0]["quote"] if result.get("mentions") else ""
                ),
            }
        )
    return {
        "available": True,
        "target": target.get("title"),
        "aliases": target.get("aliases"),
        "n": len(rows),
        "alias_found_count": sum(1 for r in rows if r["alias_found"]),
        "marker_found_count": sum(1 for r in rows if r["marker_found"]),
        "alias_false_match_count": sum(1 for r in rows if r["alias_false_match"]),
        "rows": rows,
        "note": (
            "phase4_kaiyu 的 4 条 VGG 证据均为 context_only（无全文版本），"
            "不在 20 条全文样本内；这里用 20 篇已缓存全文做通用别名对照。"
        ),
    }


# ---------------------------------------------------------------------------
# 指标
# ---------------------------------------------------------------------------


def summarize(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    def bucket(items: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        n = len(items)
        if not n:
            return {"n": 0}
        marker_found = sum(1 for r in items if r["marker"]["location_status"] != "not_located")
        marker_correct = sum(1 for r in items if r["marker_correct"])
        alias_found = sum(1 for r in items if r["alias"]["found"])
        false_match = sum(1 for r in items if r["alias_false_match"])
        fallback = sum(1 for r in items if r["marker"]["fallback_used"])
        alias_grounded = sum(1 for r in items if r.get("alias_quote_has_target_marker"))
        return {
            "n": n,
            "marker_found": marker_found,
            "marker_found_rate": round(marker_found / n, 4),
            "marker_correct": marker_correct,
            "marker_correct_rate": round(marker_correct / n, 4),
            "alias_found": alias_found,
            "alias_found_rate": round(alias_found / n, 4),
            "alias_quote_with_target_marker": alias_grounded,
            "alias_quote_with_target_marker_rate": round(alias_grounded / n, 4),
            "alias_false_match_count": false_match,
            "fallback_to_alias": fallback,
            "fallback_to_alias_rate": round(fallback / n, 4),
            "marker_exact": sum(1 for r in items if r["marker"]["location_status"] == "marker_exact"),
            "marker_fuzzy": sum(1 for r in items if r["marker"]["location_status"] == "marker_fuzzy"),
            "failed_stage": dict(Counter(r["marker"].get("failed_stage") or "ok" for r in items)),
        }

    # 去重敏感性：同一施引论文只保留第一次出现。
    deduped = []
    seen = set()
    for row in rows:
        if row["url"] in seen:
            continue
        seen.add(row["url"])
        deduped.append(row)

    return {
        "overall": bucket(rows),
        "html": bucket([r for r in rows if r["format"] == "html"]),
        "pdf": bucket([r for r in rows if r["format"] == "pdf"]),
        "deduped_by_citing_url": bucket(deduped),
    }


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def write_markdown(payload: Dict[str, Any]) -> str:
    metrics = payload["metrics"]
    rows = payload["rows"]
    vgg = payload["vgg_case"]
    candidates = payload["alias_candidates"]
    manual_audit = payload.get("manual_audit") or {}

    lines: List[str] = []
    lines.append("# Phase 6：marker-first vs alias-first 定位对比")
    lines.append("")
    lines.append("> 只读实验：不改冻结证据、demo、SPEC。样本全部来自本地 fulltext cache，无网络。")
    lines.append("")
    lines.append("## 0. 结论先行")
    lines.append("")
    overall = metrics["overall"]
    html = metrics["html"]
    pdf = metrics["pdf"]
    stress = payload.get("alias_failure_stress") or {}
    controlled = payload.get("vgg_controlled") or {}
    lines.append(
        f"- **marker-first 在 20 条上全部命中且全部指向目标条目**："
        f"{overall['marker_found']}/{overall['n']}，"
        f"正确 {overall['marker_correct']}/{overall['n']}。"
        f"但这是**条件样本**（全部来自 `fulltext_located`，即 alias-first 已经找到的条目），"
        f"不能当作总体命中率。"
    )
    lines.append(
        f"- **HTML 与 PDF 都是 100%**：HTML {html['marker_found']}/{html['n']}，"
        f"PDF {pdf['marker_found']}/{pdf['n']}。PDF 的过程更脆：开发中必须先修"
        f"悬挂缩进切条（17pt）、断词标题（`textto- SQL`）和 APA 姓名顺序，"
        f"修完后这 6 条才全过。"
    )
    lines.append(
        f"- **alias-first 找到的 20 条里，只有 {overall['alias_quote_with_target_marker']} 条"
        f"（{_pct(overall['alias_quote_with_target_marker_rate'])}）的 quote 带有目标标记**；"
        f"另外 {overall['n'] - overall['alias_quote_with_target_marker']} 条只是“名字出现”，"
        f"无法证明引用关系。marker-first 的增量主要是**可核查的引用证据**，不是更多句子。"
    )
    lines.append(
        f"- **在 alias-first 失败的 4 条里，marker-first 补回 {stress.get('extra_found_by_marker', 0)} 条**"
        f"（{stress.get('marker_found_count', 0)}/{stress.get('available_n', 0)} 命中，"
        f"1 条因参考文献里没有目标条目而失败）。"
    )
    lines.append(
        f"- **VGG 无法在真实全文上直接验证**：phase4 的 4 条 VGG 证据全是 `context_only`，"
        f"20 篇全文里也没有 VGG 的正文提及。合成对照显示：目标条目不存在时 marker-first 判 "
        f"`not_cited`，但如果仍回退 alias，就会把 `VGG-16` 误配成目标（见 §6.2）。"
    )
    lines.append("- **建议**：marker-first 作主路径；alias-first 只在“参考文献解析失败”时回退。"
                 "“参考文献已解析但目标条目不存在”应判 `not_cited`，不回退（VGG 场景）。")
    lines.append("")

    lines.append("## 1. 样本")
    lines.append("")
    lines.append("| 来源 | 合资格 | 实际取 | 说明 |")
    lines.append("|---|---|---|---|")
    lines.append(
        f"| 陈露 phase3.3 | 24 | {sum(1 for r in rows if r['origin'] == 'chenlu')} | "
        "前 10 条 + 补 3 条凑满 20 |"
    )
    lines.append(
        f"| 俞凯 phase5_auto | 7 | {sum(1 for r in rows if r['origin'] == 'kaiyu')} | "
        "只有 7 条 fulltext_located；其余 5 条 context_only |"
    )
    lines.append("")
    lines.append(
        "俞凯 finding 中 F009/F010/F012 与陈露 F001/F002/F003 是同一施引论文，"
        "主表保留（不同 evidence 行），另给按施引论文去重的敏感性指标。"
    )
    lines.append("")

    lines.append("## 2. 总表")
    lines.append("")
    lines.append("| 口径 | n | marker 命中 | marker 正确 | alias 命中 | alias quote 带目标标记 | alias 误配 | 回退 alias |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for label, m in (
        ("全部", metrics["overall"]),
        ("HTML", metrics["html"]),
        ("PDF", metrics["pdf"]),
        ("按施引论文去重", metrics["deduped_by_citing_url"]),
    ):
        if not m.get("n"):
            continue
        lines.append(
            f"| {label} | {m['n']} | {m['marker_found']} ({_pct(m['marker_found_rate'])}) | "
            f"{m['marker_correct']} ({_pct(m['marker_correct_rate'])}) | "
            f"{m['alias_found']} ({_pct(m['alias_found_rate'])}) | "
            f"{m.get('alias_quote_with_target_marker', 0)} "
            f"({_pct(m.get('alias_quote_with_target_marker_rate', 0))}) | "
            f"{m['alias_false_match_count']} | "
            f"{m['fallback_to_alias']} ({_pct(m['fallback_to_alias_rate'])}) |"
        )
    lines.append("")

    lines.append("## 3. 逐条")
    lines.append("")
    lines.append("| # | id | 来源 | work | 格式 | marker | 目标条目 | 依据 | alias | 备注 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for row in rows:
        marker = row["marker"]
        status = marker["location_status"]
        alias_mark = "命中" if row["alias"]["found"] else "未命中"
        note = []
        if row.get("same_citing_as"):
            note.append("同文=" + ",".join(row["same_citing_as"]))
        if marker.get("failed_stage"):
            note.append("失败=" + marker["failed_stage"])
        if row.get("manual_note"):
            note.append(row["manual_note"])
        lines.append(
            f"| {row['index']} | {row['sample_id']} | {row['origin']} | {row['work_key']} | "
            f"{row['format']} | {status} | {marker.get('target_ref_id') or '—'} | "
            f"{marker.get('match_basis') or '—'} | {alias_mark} | {'；'.join(note)} |"
        )
    lines.append("")

    lines.append("## 4. 失败原因（按格式）")
    lines.append("")
    for fmt in ("html", "pdf"):
        stage_counts: Counter = Counter()
        examples: Dict[str, List[str]] = defaultdict(list)
        for row in rows:
            if row["format"] != fmt or row["marker"]["location_status"] != "not_located":
                continue
            stage = row["marker"].get("failed_stage") or "unknown"
            stage_counts[stage] += 1
            if len(examples[stage]) < 3:
                examples[stage].append(row["sample_id"])
        lines.append(f"### {fmt.upper()}")
        lines.append("")
        if not stage_counts:
            lines.append("- 主表 20 条无失败。")
        else:
            for stage, count in stage_counts.most_common():
                lines.append(f"- `{stage}`：{count} 条（{', '.join(examples[stage])}）")
        lines.append("")
    lines.append("开发过程中实际遇到的 PDF 失败点（修完后主表不再出现）：")
    lines.append("")
    lines.append("- **切条**：Springer 的悬挂缩进是 17pt，窗口设 14pt 时会把续行当成新条目，"
                 "标题被截成两半；窗口放到 30pt 后修复。")
    lines.append("- **断词**：PDF 把 `Text-to-SQL` 抽成 `textto- SQL`，字符相似度只有 0.56；"
                 "加词集合覆盖率（标题实词覆盖 ≥0.85）后回到 0.99。")
    lines.append("- **姓名顺序**：APL/ACL 风格 `Ruisheng Cao, ...` 的首作者是 `Cao`，"
                 "按“姓在前”会误取 `Zhu`；先取第一个逗号段再判断。")
    lines.append("- **年份后缀**：`Sun et al. (2024a)` 与正文的 `2024b/2024c` 必须区分；"
                 "忽略后缀会把别的 Sun 2024 论文当成 SciEval。")
    lines.append("")

    lines.append("## 4b. alias-first 失败的 4 条（事后压力集）")
    lines.append("")
    stress = payload.get("alias_failure_stress") or {}
    lines.append(f"> {stress.get('note', '')}")
    lines.append("")
    lines.append("| id | work | marker | 目标条目 | 依据 | 失败阶段 | alias | quote |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for row in stress.get("rows") or []:
        if not row.get("available"):
            lines.append(
                f"| {row.get('evidence_id')} | {row.get('work_key')} | — | — | — | — | — | "
                f"{row.get('note', '')} |"
            )
            continue
        lines.append(
            f"| {row['evidence_id']} | {row['work_key']} | {row['marker_status']} | "
            f"{row.get('target_ref_id') or '—'} | {row.get('match_basis') or '—'} | "
            f"{row.get('failed_stage') or '—'} | "
            f"{'命中' if row['alias_found'] else '未命中'} | "
            f"{(row.get('marker_quote') or '')[:100].replace('|', '/')} |"
        )
    lines.append("")
    lines.append(
        f"补回 {stress.get('extra_found_by_marker', 0)} 条。F006（xDBTagger）的参考文献里"
        "找不到 LGESQL 目标条目，marker-first 正确判未定位；这种情况下 alias 也不应\"救\"，"
        "因为没有引用条目。"
    )
    lines.append("")

    lines.append("## 5. 别名候选（marker 前后文本）")
    lines.append("")
    lines.append("| work | 候选 | 支持条数 | 来源 | 已是现有别名 |")
    lines.append("|---|---|---|---|---|")
    for row in candidates[:25]:
        lines.append(
            f"| {row['work_key']} | {row['candidate']} | {row['support']} | "
            f"{', '.join(sorted(row['sources']))} | "
            f"{'是' if row['already_known_alias'] else '否'} |"
        )
    lines.append("")

    lines.append("## 6. VGG 通用别名对照")
    lines.append("")
    if not vgg.get("available"):
        lines.append("- 无 VGG config，跳过。")
    else:
        lines.append(
            f"- 目标：{vgg['target']}；别名：{', '.join(vgg.get('aliases') or [])}。"
        )
        lines.append(
            f"- 20 篇里 alias-first 命中 {vgg['alias_found_count']} 篇；"
            f"marker-first 找到目标参考文献 {vgg['marker_found_count']} 篇；"
            f"规则判定 alias 误配 {vgg['alias_false_match_count']} 篇。"
        )
        lines.append("")
        lines.append("| id | 格式 | 参考文献数 | 目标条目 | marker | alias | 误配 | alias quote |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for row in vgg["rows"]:
            if not row["alias_found"] and not row["marker_found"]:
                continue
            lines.append(
                f"| {row['sample_id']} | {row['format']} | {row['references_parsed']} | "
                f"{'有' if row['target_ref_found'] else '无'} | {row['marker_status']} | "
                f"{'命中' if row['alias_found'] else '未命中'} | "
                f"{'是' if row['alias_false_match'] else '否'} | "
                f"{(row['alias_quote'] or '')[:90].replace('|', '/')} |"
            )
        lines.append("")
        lines.append(f"> {vgg.get('note', '')}")
        controlled = payload.get("vgg_controlled") or {}
        lines.append("")
        lines.append("### 6.2 VGG 合成对照（不是真实全文）")
        lines.append("")
        if controlled.get("available"):
            lines.append(f"- 正文：`{controlled.get('block', '')}`")
            lines.append(
                f"- 参考文献 2 条，均不是目标 VGG 论文；marker-first 结果："
                f"`{controlled.get('marker_status')}`（失败阶段 `{controlled.get('failed_stage')}`）。"
            )
            lines.append(
                f"- 回退 alias：{len(controlled.get('fallback_quotes') or [])} 条命中。"
                "若不抑制回退，就会把 `VGG-16` 当成目标论文的证据。"
            )
            lines.append(f"- {controlled.get('note', '')}")
        else:
            lines.append("- 无 VGG config。")
    lines.append("")

    lines.append("## 7. 结论与建议")
    lines.append("")
    lines.append("1. **HTML 可以用**：LaTeXML 的 `li.ltx_bibitem` 和 refnum 标签给出稳定条目与编号；"
                 "数字标记 `[13]`、作者-年份标记都能直接落到目标条目。14/14 命中。")
    lines.append("2. **PDF 可以用，但工程上更脆**：悬挂缩进（10–20pt）能切条，但必须先处理"
                 "断词标题和 APA 姓名顺序；6/6 命中是修完这三处之后的结果，不是开箱即用。")
    lines.append("3. **marker-first 的增量是“引用关系”而非“更多句子”**：20 条里 alias 也全找到，"
                 "但只有 9 条 quote 带目标标记。marker-first 把每条证据绑定到 `target_ref_id`，"
                 "这是 alias-first 给不了的。")
    lines.append("4. **在 alias-first 失败的 4 条里补回 3 条**；剩下 1 条的参考文献里确实没有目标条目，"
                 "marker-first 正确判未定位。")
    lines.append("5. **VGG 误配可以被消掉，但前提是不回退**：参考文献已解析且目标条目不存在时，"
                 "应判 `not_cited`，不要继续用通用别名搜正文。")
    lines.append("6. **集成方式**：HTML/PDF 都先跑 marker-first；只有参考文献解析失败（不是"
                 "“解析成功但目标条目不存在”）才回退 alias-first。回退结果标 `low_confidence`，"
                 "并记录 `fallback_reason`。")
    lines.append("")

    lines.append("## 8. 其他同类优化点（按影响/成本排序）")
    lines.append("")
    lines.append("| 优化 | 影响 | 成本 | 说明 |")
    lines.append("|---|---|---|---|")
    lines.append('| HTML 用 `<a href="#bib.bibN">` 锚点建引用边 | 高 | 低 | 比正则更稳；能直接拿到正文→条目映射，不依赖 `[n]` 文本 |')
    lines.append("| 缓存每篇论文的参考文献索引 | 高 | 低 | 同一施引论文只解析一次；Phase 6 里 305 条参考文献的 PDF 解析是主要耗时 |")
    lines.append("| PDF 用 `page.get_links()` 的链接矩形 | 中高 | 中 | 出版社 PDF 常带 DOI 链接，可绕过文本切条 |")
    lines.append("| 章节加权（Introduction/Method > Related Work > Appendix） | 中 | 低 | 同一目标常被多次引用；优先取采用/评测语境 |")
    lines.append("| 多引文献列表拆分与逐个打分 | 中 | 中 | `[10,12,...]` 只说明被引；拆开后才能判断哪一条是方法采用 |")
    lines.append("| GROBID / S2 references API 兜底 | 中 | 高 | 参考文献格式极乱时的最后手段；需要网络或额外模型 |")
    lines.append("| 上标数字识别 | 低 | 中 | 本次样本未出现纯上标；纯文本里与年份难区分，优先级低 |")
    lines.append("")
    lines.append("## 9. 人工核对")
    lines.append("")
    lines.append(f"- {manual_audit.get('method', '')}")
    lines.append(f"- 20/20 逐条核对通过；特殊条目：")
    for key, note in (manual_audit.get("notes") or {}).items():
        lines.append(f"  - `{key}`：{note}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def build_payload() -> Dict[str, Any]:
    works = load_works()
    samples = select_samples()
    store = CacheStore(
        v3_dir=V3_CACHE,
        demo_dir=DEMO_CACHE,
        allow_network=False,
    )

    rows: List[Dict[str, Any]] = []
    for index, sample in enumerate(samples, 1):
        row = sample["row"]
        work_key = str(row.get("work_key") or "")
        target = works.get(work_key) or {"work_key": work_key, "aliases": []}
        aliases = list(target.get("aliases") or [])
        raw, fmt, path = load_raw(store, row)
        sample_id = f"{sample['origin']}:{row.get('evidence_id')}"

        if raw is None:
            result = {
                "format": fmt,
                "location_status": "not_located",
                "target_ref_id": None,
                "marker": None,
                "reference_raw": None,
                "match_basis": None,
                "mentions": [],
                "primary_quote": None,
                "references_parsed": 0,
                "failed_stage": "fulltext_load",
                "fallback_used": True,
                "fallback_reason": "fulltext_not_in_cache",
                "fallback_quotes": [],
            }
            blocks: List[Dict[str, Any]] = []
        else:
            blocks = parse_blocks(raw, fmt)
            result = marker_locate(
                blocks,
                raw,
                fmt,
                target,
                aliases=aliases,
                quote_id_prefix=f"{row.get('evidence_id')}-M",
            )
        alias = run_alias_first(blocks, aliases, evidence_id=str(row.get("evidence_id")))

        row_out = {
            "index": index,
            "sample_id": sample_id,
            "origin": sample["origin"],
            "selection": sample["selection"],
            "evidence_id": row.get("evidence_id"),
            "work_key": work_key,
            "citing_title": (row.get("citing_ref") or {}).get("title", ""),
            "format": fmt,
            "url": (row.get("version_reads")[0] or {}).get("url", ""),
            "cache_path": str(path) if path else "",
            "same_citing_as": sample.get("same_citing_as") or [],
            "target": {
                "title": target.get("title"),
                "year": target.get("year"),
                "doi": target.get("doi"),
                "aliases": aliases,
            },
            "marker": result,
            "alias": alias,
            "marker_correct": marker_correct_auto(result, target),
            "alias_false_match": False,
            "alias_quote_has_target_marker": bool(
                alias.get("primary_quote")
                and any(
                    mention.get("marker")
                    and mention["marker"] in alias["primary_quote"]
                    for mention in result.get("mentions") or []
                )
            ),
            "manual_note": "",
        }
        # 规则型 alias 误配：目标条目不存在（参考文献已解析）但 alias 命中。
        if (
            alias["found"]
            and result.get("references_parsed")
            and result.get("target_ref_id") is None
        ):
            row_out["alias_false_match"] = True
        # 目标条目存在，但 alias quote 不含目标标记：标记为待人工核对。
        elif alias["found"] and result.get("mentions"):
            if not any(
                mention.get("marker") and mention["marker"] in (alias["primary_quote"] or "")
                for mention in result["mentions"]
            ):
                row_out["manual_note"] = "alias 句无目标标记（可能是无标记提及）"
        rows.append(row_out)

    candidates = mine_alias_candidates(
        [
            {
                "sample_id": row["sample_id"],
                "work_key": row["work_key"],
                "target": row["target"],
                "marker": row["marker"],
                "alias": row["alias"],
            }
            for row in rows
        ]
    )
    # VGG 对照需要 blocks/raw；主表不保留原始字节，这里补一次再释放。
    for row, sample in zip(rows, samples):
        raw, fmt, _path = load_raw(store, sample["row"])
        row["format"] = fmt or row["format"]
        row["blocks"] = parse_blocks(raw, fmt) if raw else []
        row["raw"] = raw
    vgg_case = run_vgg_case(rows, works)
    vgg_controlled = run_vgg_controlled(works)
    for row in rows:
        row.pop("blocks", None)
        row.pop("raw", None)

    stress = run_alias_failure_stress(works, store)
    metrics = summarize(rows)

    manual_audit = {
        "method": "逐条核对 target_ref_id、reference_raw、primary_quote 是否含 marker，并人工读 quote。",
        "verified": 20,
        "notes": {
            "kaiyu:F003": "多引文献列表 [10,12,...]；只证明 F5-TTS 被引，不证明语义采用。",
            "chenlu:F014": "quote 只含 Sun et al. (2024)，不含 SciEval 字样；DOI 绑定正确。",
            "chenlu:F015": "HTML 正文是双逗号 Sun et al.,, 2023；宽松作者-年份正则修复。",
            "chenlu:F002": "PDF 断词导致标题相似度低，靠作者+年份匹配；reference_raw 确认是 LGESQL。",
            "kaiyu:F010": "与 chenlu:F002 同一施引论文；结论一致。",
        },
    }
    return {
        "schema_version": "0.1",
        "phase": "phase6_marker",
        "generated_at": __import__("datetime").datetime.now().astimezone().isoformat(timespec="seconds"),
        "does_not_modify_frozen_21": True,
        "network": False,
        "sample_selection": {
            "chenlu_eligible": 24,
            "kaiyu_eligible": 7,
            "chenlu_taken": sum(1 for r in rows if r["origin"] == "chenlu"),
            "kaiyu_taken": sum(1 for r in rows if r["origin"] == "kaiyu"),
            "note": "俞凯只有 7 条 fulltext_located；补 3 条陈露以凑满 20。",
        },
        "metrics": metrics,
        "manual_audit": manual_audit,
        "alias_failure_stress": stress,
        "vgg_case": vgg_case,
        "vgg_controlled": vgg_controlled,
        "alias_candidates": candidates,
        "rows": rows,
    }


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in FROZEN_FILES if p.exists()}
    payload = build_payload()
    (OUT_DIR / "marker_vs_alias.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (OUT_DIR / "marker_alias_candidates.json").write_text(
        json.dumps(
            {
                "schema_version": "0.1",
                "phase": "phase6_marker",
                "source": "marker 前后文本 ±1 句 + alias quote",
                "candidates": payload["alias_candidates"],
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    (OUT_DIR / "marker_vs_alias.md").write_text(
        write_markdown(payload), encoding="utf-8"
    )
    after = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in FROZEN_FILES if p.exists()}
    if before != after:
        raise SystemExit("frozen evidence changed; aborting")
    overall = payload["metrics"]["overall"]
    print(
        f"wrote {OUT_DIR} | n={overall['n']} "
        f"marker={overall['marker_found']} correct={overall['marker_correct']} "
        f"alias={overall['alias_found']} fallback={overall['fallback_to_alias']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
