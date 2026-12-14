"""Marker-first 定位接入主流程（Phase 6.1）。

与 ``extract.marker_locate`` 的分工：

- ``marker_locate`` 是实验用的单次定位器，遇到 ``not_located`` 会无差别回退
  alias；
- 本模块实现 Phase 6.1 确认过的**回退策略**，并补上 HTML 锚点、参考文献索引
  缓存和多标记合并：

    参考文献解析成功 + 目标条目存在 + 标记找到
        -> marker_exact / marker_fuzzy，``location_method=marker``
    参考文献解析失败
        -> alias fallback，``low_confidence``
    参考文献解析成功但目标条目不存在
        -> ``not_cited``，**不回退**（VGG 场景）
    目标条目存在但标记找不到
        -> alias fallback，``marker_search_failed``
    标记与 alias quote 冲突
        -> 以 marker 为准，``marker_vs_alias_conflict``

本模块只决定“定位/归因”，不修改分类 rubric、不写 ``out/`` 冻结文件。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from extract.locate import extract_quotes, normalize
from extract.marker_locate import (
    ReferenceEntry,
    _isolate_bracket_group,
    _parse_numeric_group,
    _quote_span,
    _trim_reference_prefix,
    find_marker_mentions,
    match_target_reference,
    parse_references,
)

try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "cache" / "refs"
FULLTEXT_STATUSES = {"fulltext_exact", "fulltext_fuzzy"}
# 解析器语义变化时递增；旧缓存自动失效，避免复用错误的 numeric/year。
PARSER_VERSION = "1.0.0"

STATUS_EXACT = "marker_exact"
STATUS_FUZZY = "marker_fuzzy"
STATUS_ALIAS = "alias_fallback"
STATUS_NOT_CITED = "not_cited"
STATUS_NOT_LOCATED = "not_located"


# ---------------------------------------------------------------------------
# 参考文献索引缓存
# ---------------------------------------------------------------------------


def _sha256(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _entry_to_dict(entry: ReferenceEntry) -> Dict[str, Any]:
    return {
        "ref_id": entry.ref_id,
        "label": entry.label,
        "raw_text": entry.raw_text,
        "doi": entry.doi,
        "year": entry.year,
        "year_suffix": entry.year_suffix,
        "first_author": entry.first_author,
        "marker_kind": entry.marker_kind,
        "numeric": entry.numeric,
        "source_index": entry.source_index,
    }


def _entry_from_dict(value: Dict[str, Any]) -> ReferenceEntry:
    return ReferenceEntry(
        ref_id=str(value.get("ref_id") or ""),
        label=str(value.get("label") or ""),
        raw_text=str(value.get("raw_text") or ""),
        doi=str(value.get("doi") or ""),
        year=int(value["year"]) if value.get("year") is not None else None,
        year_suffix=str(value.get("year_suffix") or ""),
        first_author=str(value.get("first_author") or ""),
        marker_kind=str(value.get("marker_kind") or "none"),
        numeric=int(value["numeric"]) if value.get("numeric") is not None else None,
        source_index=int(value.get("source_index") or 0),
    )


def infer_format(raw: Any, fmt: str = "") -> str:
    fmt = (fmt or "").strip().lower()
    if fmt in ("html", "pdf"):
        return fmt
    if isinstance(raw, str):
        head = raw.lstrip()[:200].lower()
        return "html" if head.startswith("<") else "pdf"
    if isinstance(raw, (bytes, bytearray)):
        return "pdf" if bytes(raw[:4]) == b"%PDF" else "html"
    return fmt


class ReferenceIndexCache:
    """每篇施引论文只解析一次参考文献，缓存到 ``cache/refs/<pgid>.json``。

    缓存记录包含 pgid / format / parser / ref_count / target_ref_id；
    同一 pgid 被不同目标代表作复用时，``targets`` 里按 work_key 分别记录。
    """

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root else DEFAULT_CACHE_DIR

    def path_for(self, pgid: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(pgid or ""))
        if not safe:
            safe = "unknown"
        return self.root / f"{safe}.json"

    def load_or_parse(
        self,
        *,
        pgid: str,
        raw: Any,
        fmt: str = "",
        source_url: str = "",
        log: Optional[Any] = None,
    ) -> Tuple[List[ReferenceEntry], Dict[str, Any]]:
        fmt = infer_format(raw, fmt)
        parser = (
            "marker_locate.parse_html_references"
            if fmt == "html"
            else "marker_locate.parse_pdf_references"
        )
        info: Dict[str, Any] = {
            "pgid": str(pgid or ""),
            "format": fmt,
            "parser": parser,
            "ref_count": 0,
            "target_ref_id": None,
            "cache_hit": False,
            "cache_path": "",
            "cache_written": False,
            "source_sha256": _sha256(raw),
        }
        if raw is None:
            return [], info

        path = self.path_for(pgid)
        info["cache_path"] = str(path)
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                doc = None
            if (
                isinstance(doc, dict)
                and doc.get("parser_version") == PARSER_VERSION
                and doc.get("source_sha256") == info["source_sha256"]
                and doc.get("format") == fmt
                and isinstance(doc.get("references"), list)
            ):
                refs = [_entry_from_dict(item) for item in doc["references"]]
                info.update(
                    {
                        "ref_count": len(refs),
                        "target_ref_id": doc.get("target_ref_id"),
                        "cache_hit": True,
                        "parser": str(doc.get("parser") or parser),
                    }
                )
                if log:
                    log(
                        "refs_cache_hit",
                        pgid=str(pgid or ""),
                        ref_count=len(refs),
                        format=fmt,
                        path=str(path),
                    )
                return refs, info

        refs = parse_references(raw, fmt)
        doc = {
            "schema_version": "0.9",
            "parser_version": PARSER_VERSION,
            "pgid": str(pgid or ""),
            "format": fmt,
            "parser": parser,
            "ref_count": len(refs),
            "source_url": source_url,
            "source_sha256": info["source_sha256"],
            "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "references": [_entry_to_dict(entry) for entry in refs],
            "target_ref_id": None,
            "target_work_key": "",
            "targets": {},
        }
        self._write(path, doc)
        info.update({"ref_count": len(refs), "cache_written": True, "cache_doc": doc})
        if log:
            log(
                "refs_parsed",
                pgid=str(pgid or ""),
                ref_count=len(refs),
                format=fmt,
                path=str(path),
            )
        return refs, info

    def record_target(
        self,
        *,
        pgid: str,
        work_key: str,
        target_ref_id: Optional[str],
        match_basis: str,
        ref_count: int,
        fmt: str,
        parser: str,
        source_sha256: str = "",
    ) -> None:
        path = self.path_for(pgid)
        if path.exists():
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                doc = {}
        else:
            doc = {}
        doc.setdefault("schema_version", "0.9")
        doc["pgid"] = str(pgid or "")
        doc["format"] = fmt
        doc["parser"] = parser
        doc["ref_count"] = int(ref_count)
        doc["target_ref_id"] = target_ref_id
        doc["target_work_key"] = str(work_key or "")
        if source_sha256:
            doc["source_sha256"] = source_sha256
        targets = dict(doc.get("targets") or {})
        targets[str(work_key or "")] = {
            "target_ref_id": target_ref_id,
            "match_basis": match_basis,
            "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        }
        doc["targets"] = targets
        self._write(path, doc)

    @staticmethod
    def _write(path: Path, doc: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )


# ---------------------------------------------------------------------------
# HTML 锚点
# ---------------------------------------------------------------------------


_REFERENCE_SECTION_HEAD_RE = re.compile(
    r"^(references|bibliography|bibliographical\s+references|"
    r"literature\s+cited|works\s+cited|参考文献)\b",
    re.I,
)
# PDF 参考文献列表常常没有正确的 section 标签，section 被解析成条目首行：
#   "23. Katsigiannis, S. & Ramzan, N. DREAMER: ..."
#   "9. Anthropic. The Claude 3 Model Family ... (2024)."
# 这类编号 + 作者/年 的 section 一律当作参考文献块，不进入正文定位。
_REFERENCE_ENTRY_AUTHOR_RE = re.compile(
    r"^\s*\d{1,3}\.\s+[A-Z][A-Za-z'’\-]+\s*,\s*[A-Z]\.",
)
_REFERENCE_ENTRY_SECTION_RE = re.compile(
    r"^\s*\d{1,3}\.\s+[A-Z][A-Za-z'’\-]+"
    r".*(?:\((?:19|20)\d{2}\)|,\s*(?:19|20)\d{2}\b|doi\b|https?://|"
    r"\b(?:IEEE|ACM|Proceedings|Journal|Trans\.|vol\.|pp?\.)\b)",
    re.I,
)


def _is_reference_section(section: str) -> bool:
    section = str(section or "").strip()
    if _REFERENCE_SECTION_HEAD_RE.match(section):
        return True
    if _REFERENCE_ENTRY_AUTHOR_RE.match(section):
        return True
    return bool(_REFERENCE_ENTRY_SECTION_RE.match(section))


def _is_reference_block(block: Dict[str, Any]) -> bool:
    if _is_reference_section(str(block.get("section") or "")):
        return True
    return str(block.get("location_type") or "") == "reference"


def _find_block_for_text(
    blocks: Sequence[Dict[str, Any]], text: str
) -> Optional[Tuple[int, Dict[str, Any]]]:
    needle = normalize(text)
    if not needle:
        return None
    for index, block in enumerate(blocks):
        candidate = normalize(block.get("text", ""))
        if candidate == needle or needle in candidate:
            return index, block
    return None


def find_html_anchor_mentions(
    raw: Any,
    entry: ReferenceEntry,
    blocks: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """用 ``<a href="#bib.bibN">`` 直接建正文 → 参考文献边。

    LaTeXML 的锚点文本常是 ``28``（方括号在父节点），所以命中后还要把
    外层 ``[28, 17]`` 一起取出来；比纯文本数字标记更稳。
    """
    if BeautifulSoup is None or raw is None:
        return []
    try:
        soup = BeautifulSoup(
            raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else raw,
            "html.parser",
        )
    except Exception:  # noqa: BLE001
        return []
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    ref_id = str(entry.ref_id or "")
    if not ref_id:
        return []
    mentions: List[Dict[str, Any]] = []
    seen: set = set()
    for anchor in soup.find_all("a", href=True):
        href = str(anchor.get("href") or "")
        if not href.startswith("#") or href[1:] != ref_id:
            continue
        parent = anchor.find_parent(["p", "li", "td", "blockquote", "caption"])
        if parent is None:
            continue
        classes = " ".join(parent.get("class") or []).lower()
        if "ltx_bibitem" in classes or str(parent.get("id") or "").startswith("bib."):
            continue
        found = _find_block_for_text(blocks, parent.get_text(" ", strip=True))
        if found is None:
            continue
        index, block = found
        if _is_reference_block(block):
            continue
        text = normalize(block.get("text", ""))
        anchor_text = normalize(anchor.get_text(" ", strip=True))
        numeric = entry.numeric
        # 锚点文本常是裸数字（LaTeXML 把方括号放在父节点）；ref_id 也常是
        # bib.bib18。两者都能补出文献编号，避免 label 只给作者-年份时漏掉。
        anchor_number = re.fullmatch(r"\[?\s*(\d{1,4})\s*\]?", anchor_text or "")
        if numeric is None and anchor_number:
            candidate = int(anchor_number.group(1))
            if not (1900 <= candidate <= 2099):
                numeric = candidate
        if numeric is None:
            ref_number = re.fullmatch(r"bib\.bib(\d{1,4})", ref_id)
            if ref_number:
                numeric = int(ref_number.group(1))
        start = -1
        if numeric is not None:
            for match in re.finditer(r"\[[^\[\]]{0,160}\]", text):
                if numeric in _parse_numeric_group(match.group(0)):
                    start = match.start()
                    anchor_text = match.group(0)
                    break
        if start < 0 and anchor_text:
            start = text.find(anchor_text)
        if start < 0:
            continue
        end = start + len(anchor_text)
        marker = (
            _isolate_bracket_group(text, start, end)
            if numeric is not None
            else anchor_text
        )
        qstart, qend = _quote_span(text, start, end)
        qstart = _trim_reference_prefix(text, qstart, start)
        key = (index, qstart, qend)
        if key in seen:
            continue
        seen.add(key)
        mentions.append(
            {
                "marker": marker or anchor_text,
                "marker_kind": "html_anchor",
                "target_ref_id": entry.ref_id,
                "quote": text[qstart:qend].strip(),
                "span": [qstart, qend],
                "section": block.get("section") or "（未识别章节）",
                "page": block.get("page"),
                "block_id": str(block.get("block_id") or f"B{index + 1}"),
                "location_type": block.get("location_type") or "body",
                "anchor": True,
            }
        )
    return mentions


def _merge_mentions(
    anchor_mentions: Sequence[Dict[str, Any]],
    text_mentions: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen_keys: set = set()
    seen_quotes: set = set()
    for mention in list(anchor_mentions) + list(text_mentions):
        key = (
            str(mention.get("block_id") or ""),
            tuple(mention.get("span") or ()),
            str(mention.get("marker") or ""),
        )
        quote_key = normalize(mention.get("quote", "")).lower()[:200]
        if key in seen_keys or (quote_key and quote_key in seen_quotes):
            continue
        seen_keys.add(key)
        if quote_key:
            seen_quotes.add(quote_key)
        out.append(mention)
    out.sort(
        key=lambda m: (
            0 if m.get("anchor") else 1,
            0 if str(m.get("location_type")) == "body" else 1,
            m.get("page") or 0,
            (m.get("span") or [0, 0])[0],
        )
    )
    return out


# ---------------------------------------------------------------------------
# alias 回退
# ---------------------------------------------------------------------------


def _alias_quotes(
    blocks: Sequence[Dict[str, Any]],
    aliases: Sequence[str],
    *,
    evidence_id: str,
    max_quotes: int = 3,
) -> List[Dict[str, Any]]:
    aliases = [a for a in aliases if a]
    if not aliases:
        return []
    # v2.7：alias fallback 只接受正文 block；参考文献列表标题不是引用语境。
    body_blocks = [block for block in blocks if not _is_reference_block(block)]
    try:
        quotes = extract_quotes(
            body_blocks,
            [],
            aliases,
            quote_id_prefix=f"{evidence_id}-A",
            max_quotes=max_quotes,
        )
    except Exception:  # noqa: BLE001
        return []
    out: List[Dict[str, Any]] = []
    for quote in quotes:
        value = quote.to_dict()
        text = str(value.get("text") or "")
        if value.get("location_status") not in FULLTEXT_STATUSES:
            continue
        if not any(alias.lower() in text.lower() for alias in aliases):
            continue
        value["quote_id"] = f"{evidence_id}-Q{len(out) + 1}"
        value["is_primary"] = len(out) == 0
        value["location_method"] = "alias"
        out.append(value)
    return out


_CUE_RE = re.compile(
    r"\b(use|uses|used|using|adopt|employ|extend|improve|build|evaluat|"
    r"test|experiment|compare|baseline|dataset|benchmark|fine-tun|train)\w*\b",
    re.I,
)
_TABLE_LIKE_RE = re.compile(r"(?:\b\d+(?:\.\d+)?\s*%|\b\d+\s+\d+\s+\d+)")


# ---------------------------------------------------------------------------
# 目标锚点、作者-年份校验、主 quote 选择（Phase 6.2）
# ---------------------------------------------------------------------------

# cue 词表按 SPEC v1.0：只在与目标锚点相邻时加权。
_ANCHOR_CUE_RE = re.compile(
    r"\b(?:"
    r"use|uses|used|using|"
    r"evaluate|evaluates|evaluated|evaluation|"
    r"test|tests|tested|testing|"
    r"experiment|experiments|experimental|"
    r"ablation|ablations|ablate|ablated|"
    r"adopt|adopts|adopted|adopting|"
    r"employ|employs|employed|employing|"
    r"leverag\w*|integrat\w*|incorporat\w*|"
    r"choose|chooses|chose|chosen|"
    r"select|selects|selected|selecting|"
    r"extend|extends|extended|extending|"
    r"improve|improves|improved|improving|"
    r"fine-tune|finetune|fine-tuned|finetuning|fine-tuning"
    r")\b",
    re.I,
)
_TITLE_TOKEN_RE = re.compile(r"[a-z0-9]+")
_YEAR_TOKEN_RE = re.compile(r"\b((?:19|20)\d{2})([a-z]?)\b", re.I)
# 容忍 ``X et al., 2021`` / ``X et al. (2021)`` / ``X (2021)`` / ``X et al. [2024]``。
_AUTHOR_YEAR_MARKER_RE = re.compile(
    r"([A-Z][A-Za-z'’\-]+)\s+(?:et\s+al\.?\s*)?[,;]?\s*[\(\[]?\s*"
    r"((?:19|20)\d{2})([a-z]?)\s*[\)\]]?",
    re.I,
)
_TITLE_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in",
    "into", "is", "of", "on", "or", "the", "their", "this", "to", "with",
    "via", "using", "based", "toward", "towards", "we", "our",
}


def _fold_hyphens(text: str) -> str:
    return re.sub(r"[‐-―−]", "-", text or "")


def _target_surname(work: Dict[str, Any]) -> str:
    """目标首作者姓；作者列表缺席时返回空串（不做猜测）。"""
    authors = [a for a in (work.get("authors") or []) if a]
    if not authors:
        return ""
    parts = str(authors[0]).replace(",", " ").split()
    return parts[-1].strip(".,") if parts else ""


def _target_year(work: Dict[str, Any]) -> Optional[int]:
    try:
        year = int(work.get("year") or 0)
    except (TypeError, ValueError):
        return None
    return year or None


def _year_close(candidate: int, target: int, tolerance: int = 1) -> bool:
    return abs(int(candidate) - int(target)) <= tolerance


def validate_author_year_marker(
    marker: str, work: Dict[str, Any]
) -> Tuple[bool, str]:
    """校验作者-年份 marker 是否指向目标论文。

    规则（SPEC v1.0）：

    - 首作者姓必须与 work metadata 的首作者一致；
    - 年份必须在 ``target_year ±1``（arXiv / published 差一年）；
    - ``2024a/2024b`` 后缀不参与判定：年份数字相同即可，年份不同则拒绝；
    - 纯数字 marker 不在这里校验，仍以 ``target_ref_id`` 为准。
    """
    marker = str(marker or "").strip()
    if not marker:
        return False, "empty_marker"
    if re.fullmatch(r"\[?\s*\d{1,4}\s*\]?", marker):
        return True, "numeric"
    match = _AUTHOR_YEAR_MARKER_RE.search(marker)
    if not match:
        return False, "not_author_year"
    marker_surname = match.group(1)
    marker_year = int(match.group(2))
    target_surname = _target_surname(work)
    target_year = _target_year(work)
    if not target_surname:
        return False, "missing_target_author"
    if not target_year:
        return False, "missing_target_year"
    if marker_surname.casefold() != target_surname.casefold():
        return False, f"surname_mismatch:{marker_surname}!={target_surname}"
    if not _year_close(marker_year, target_year):
        return False, f"year_out_of_range:{marker_year}!={target_year}"
    return True, "ok"


def quote_contains_valid_author_year(text: str, work: Dict[str, Any]) -> bool:
    """quote 里是否出现“目标首作者姓 + 目标年份 ±1”的作者-年份形式。"""
    surname = _target_surname(work)
    target_year = _target_year(work)
    if not surname or not target_year:
        return False
    pattern = re.compile(
        rf"\b{re.escape(surname)}\b[^;]{{0,40}}?"
        rf"\b((?:19|20)\d{{2}})([a-z]?)\b",
        re.I,
    )
    for match in pattern.finditer(text or ""):
        if _year_close(int(match.group(1)), target_year):
            return True
    return False


def _quote_alias_hit(text: str, aliases: Sequence[str]) -> str:
    haystack = _fold_hyphens(text).casefold()
    for alias in aliases:
        needle = _fold_hyphens(str(alias or "").strip()).casefold()
        if len(needle) >= 2 and needle in haystack:
            return str(alias)
    return ""


def _title_tokens(title: str) -> List[str]:
    tokens = _TITLE_TOKEN_RE.findall((title or "").lower())
    return [t for t in tokens if len(t) >= 3 and t not in _TITLE_STOPWORDS]


def title_phrase_overlap(text: str, title: str) -> int:
    """标题实词与 quote 的重合个数（大小写不敏感）。"""
    title_tokens = set(_title_tokens(title))
    if not title_tokens:
        return 0
    quote_tokens = set(_TITLE_TOKEN_RE.findall((text or "").lower()))
    return len(title_tokens & quote_tokens)


def target_anchor(text: str, work: Dict[str, Any]) -> Dict[str, Any]:
    """返回 quote 是否含目标锚点：目标别名 / 标题短语 / 校验通过的作者-年份。"""
    work = work or {}
    aliases = [a for a in (work.get("aliases") or []) if a]
    alias = _quote_alias_hit(text, aliases)
    if alias:
        return {"has_anchor": True, "kind": "alias", "detail": alias}
    overlap = title_phrase_overlap(text, str(work.get("title") or ""))
    if overlap >= 3:
        return {"has_anchor": True, "kind": "title", "detail": overlap}
    if quote_contains_valid_author_year(text, work):
        surname = _target_surname(work)
        year = _target_year(work)
        return {
            "has_anchor": True,
            "kind": "author_year",
            "detail": f"{surname} {year}",
        }
    return {"has_anchor": False, "kind": None, "detail": None}


def quote_has_target_anchor(text: str, work: Dict[str, Any]) -> bool:
    return bool(target_anchor(text, work).get("has_anchor"))


_ABBREV_BEFORE_DOT_RE = re.compile(
    r"\b(?:et al|e\.g|i\.e|Fig|Figs|Eq|Eqs|Sec|Tab|vs|No|Dr|Mr|Ms|Prof|approx)\.$",
    re.I,
)


def _sentence_spans(text: str) -> List[Tuple[int, int]]:
    """保守切句；``et al.`` / ``e.g.`` / ``Fig.`` 等不切。"""
    if not text:
        return []
    spans: List[Tuple[int, int]] = []
    start = 0
    for match in re.finditer(r"[.!?](?=\s+[A-Z0-9(\[\"“])", text):
        prefix = text[max(0, match.start() - 12) : match.start() + 1]
        if _ABBREV_BEFORE_DOT_RE.search(prefix):
            continue
        end = match.end()
        if end > start:
            spans.append((start, end))
        start = end
        while start < len(text) and text[start].isspace():
            start += 1
    if start < len(text):
        spans.append((start, len(text)))
    return [(a, b) for a, b in spans if b > a]


def trim_quote_to_anchor(
    text: str, work: Dict[str, Any], marker: str = ""
) -> str:
    """把主 quote 收到“含目标锚点或目标 marker 的句子”。

    去掉前面无关的定义/损失句，但不丢 marker 所在句。只在裁剪后仍
    ≥40 字符时生效，避免把有效 quote 切成碎片。
    """
    text = normalize(text)
    spans = _sentence_spans(text)
    if len(spans) <= 1:
        return text
    anchor_spans = [
        (a, b)
        for a, b in spans
        if target_anchor(text[a:b], work).get("has_anchor")
        or (marker and quote_has_marker(marker, text[a:b]))
    ]
    if not anchor_spans:
        return text
    start, end = anchor_spans[0][0], anchor_spans[-1][1]
    # 句首若是小写/左括号，说明是前一句的续行，向前收一句。
    if start < len(text) and (text[start].islower() or text[start] in "(["):
        previous = [span for span in spans if span[1] <= start]
        if previous:
            start = previous[-1][0]
    trimmed = text[start:end].strip()
    if len(trimmed) < 40:
        return text
    return trimmed


def apply_weak_context_guard(
    judgment: Dict[str, Any], weak_context: bool
) -> Dict[str, Any]:
    """weak_context 的判定器护栏：不得判 positive（SPEC v1.0）。"""
    if not weak_context:
        return judgment
    judgment["weak_context"] = True
    if judgment.get("polarity") == "positive":
        judgment["polarity"] = "unclear"
        judgment["positive_suppressed"] = True
    return judgment


def _section_weight(section: str) -> float:
    """Method / Experiment / Results / Downstream > Introduction / Related / Appendix。"""
    value = (section or "").strip().lower()
    if not value:
        return 0.0
    if re.match(r"^(?:appendix|supplementary|a\.\d)", value) or "appendix" in value:
        return -2.0
    if any(
        key in value
        for key in ("introduction", "background", "related work", "related works")
    ):
        return 0.0
    if any(
        key in value
        for key in (
            "method", "approach", "architecture", "model", "training",
            "implementation", "encoder", "pre-train", "pretrain", "fine-tun",
        )
    ):
        return 3.0
    if any(
        key in value
        for key in (
            "experiment", "evaluation", "result", "benchmark", "dataset",
            "downstream", "ablation", "analysis", "setup",
        )
    ):
        return 3.0
    return 0.0


def _looks_tabular(text: str) -> bool:
    numbers = re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text or "")
    words = re.findall(r"[A-Za-z]{3,}", text or "")
    if len(numbers) < 8:
        return False
    return len(numbers) >= max(6, int(len(words) * 0.6))


def _quote_eligible(quote: Dict[str, Any]) -> Tuple[bool, str]:
    """主 quote 候选的硬排除：长度、标题/纯数字/表格 block。"""
    text = normalize(quote.get("text", ""))
    if len(text) < 40:
        return False, "too_short"
    if len(text) > 800:
        return False, "too_long"
    location_type = str(quote.get("location_type") or "").lower()
    section = str(quote.get("section") or "")
    if location_type in {"title", "heading", "reference"}:
        return False, f"location_type:{location_type}"
    if _is_reference_section(section):
        return False, "reference_section"
    if re.fullmatch(r"[\d\s.,%+\-–—/|±()]+", text):
        return False, "numeric_only"
    if _looks_tabular(text):
        return False, "table_like"
    if location_type == "table" and len(text) < 120:
        return False, "table_block"
    return True, ""


def _anchor_positions(text: str, work: Dict[str, Any], anchor: Dict[str, Any]) -> List[int]:
    positions: List[int] = []
    if anchor.get("kind") == "alias":
        alias = str(anchor.get("detail") or "")
        for match in re.finditer(re.escape(alias), text, re.I):
            positions.append(match.start())
    elif anchor.get("kind") == "author_year":
        surname = _target_surname(work)
        if surname:
            for match in re.finditer(rf"\b{re.escape(surname)}\b", text, re.I):
                positions.append(match.start())
    elif anchor.get("kind") == "title":
        title_tokens = set(_title_tokens(str(work.get("title") or "")))
        for match in re.finditer(r"[A-Za-z0-9]+", text):
            if match.group(0).lower() in title_tokens:
                positions.append(match.start())
    return positions


def _near_anchor_cue_score(
    text: str, work: Dict[str, Any], anchor: Dict[str, Any], window: int = 90
) -> float:
    positions = _anchor_positions(text, work, anchor)
    if not positions:
        return 0.0
    hits: set = set()
    for match in _ANCHOR_CUE_RE.finditer(text):
        if any(abs(match.start() - pos) <= window for pos in positions):
            hits.add(match.group(0).lower())
    return min(4.5, 1.5 * len(hits))


def _quote_marker_anchor(quote: Dict[str, Any]) -> Dict[str, Any]:
    """marker-first 的 quote 自带 ``matched_by=marker:<...>``。

    这类 quote 即使没有别名/标题/作者年份，也是目标 anchor（v2.7）。
    """
    matched_by = str(quote.get("matched_by") or "")
    if not matched_by.startswith("marker:"):
        return {"has_anchor": False, "kind": None, "detail": None}
    marker = matched_by.split("marker:", 1)[1].strip()
    if marker and quote_has_marker(marker, normalize(quote.get("text", ""))):
        return {"has_anchor": True, "kind": "marker", "detail": marker}
    return {"has_anchor": False, "kind": None, "detail": None}


def _anchor_for_quote(quote: Dict[str, Any], work: Dict[str, Any]) -> Dict[str, Any]:
    anchor = target_anchor(normalize(quote.get("text", "")), work)
    if anchor.get("has_anchor"):
        return anchor
    return _quote_marker_anchor(quote)


def _quote_score(
    quote: Dict[str, Any], work: Dict[str, Any], anchor: Dict[str, Any]
) -> float:
    text = normalize(quote.get("text", ""))
    score = 0.0
    kind = anchor.get("kind")
    if kind == "marker":
        score += 3.5
    elif kind == "alias":
        score += 3.0
    elif kind == "author_year":
        score += 2.5
    elif kind == "title":
        score += 2.0
    # v2.7：含目标别名的句子优先当主 quote，避免弱语境（但章节权重高）的句子
    # 把 “We use F5-TTS (Chen et al., 2025)” 挤掉。
    aliases = [a for a in (work.get("aliases") or []) if a]
    if any(alias.lower() in text.lower() for alias in aliases):
        score += 3.0
    score += _section_weight(str(quote.get("section") or ""))
    score += _near_anchor_cue_score(text, work, anchor)
    if str(quote.get("location_type") or "").lower() == "table":
        score -= 6.0
    if _TABLE_LIKE_RE.search(text):
        score -= 1.5
    return score


def _apply_anchor_trim(quote: Dict[str, Any], work: Dict[str, Any]) -> None:
    original = normalize(quote.get("text", ""))
    matched_by = str(quote.get("matched_by") or "")
    marker = matched_by.split("marker:", 1)[1] if matched_by.startswith("marker:") else ""
    trimmed = trim_quote_to_anchor(original, work, marker)
    if trimmed and trimmed != original:
        quote["full_text"] = original
        quote["text"] = trimmed
        quote["text_trimmed"] = True


def _quote_sort_key(quote: Dict[str, Any]) -> Tuple[Any, ...]:
    span = quote.get("span") or (0, 0)
    return (
        -float(quote.get("primary_score") or 0.0),
        0 if str(quote.get("location_type") or "body") == "body" else 1,
        quote.get("page") or 0,
        span[0] if span else 0,
    )


def select_primary_quote(
    quotes: Sequence[Dict[str, Any]],
    work: Dict[str, Any],
    alias_quotes: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """按 SPEC v1.0 选择主 quote。

    返回 ``{quote, ranked, weak_context, anchor_kind, used_alias_quote, excluded}``：

    - ``ranked``：通过硬排除的候选，按分数降序；
    - 只有含目标锚点的候选才能当 primary；
    - marker quote 全都没有锚点时，回退到含锚点的 alias quote；
    - 仍没有则 ``weak_context=True``，调用方必须标 ``needs_review`` 且不得判 positive。
    """
    work = work or {}
    ranked: List[Dict[str, Any]] = []
    excluded: List[Dict[str, Any]] = []
    for quote in quotes or []:
        eligible, reason = _quote_eligible(quote)
        item = dict(quote)
        if not eligible:
            item["primary_eligible"] = False
            item["primary_excluded_reason"] = reason
            item["target_anchor"] = {"has_anchor": False, "kind": None, "detail": None}
            item["primary_score"] = None
            excluded.append(item)
            continue
        text = normalize(item.get("text", ""))
        anchor = _anchor_for_quote(item, work)
        if anchor.get("has_anchor"):
            # 先裁剪再评分，避免“前一句的 cue”把分抬高、却不在最终 quote 里。
            _apply_anchor_trim(item, work)
            text = normalize(item.get("text", ""))
            anchor = _anchor_for_quote(item, work)
        item["primary_eligible"] = True
        item["target_anchor"] = anchor
        item["primary_score"] = round(_quote_score(item, work, anchor), 3)
        ranked.append(item)
    ranked.sort(key=_quote_sort_key)

    anchored = [q for q in ranked if q.get("target_anchor", {}).get("has_anchor")]
    if anchored:
        return {
            "quote": anchored[0],
            "ranked": ranked,
            "weak_context": False,
            "anchor_kind": anchored[0]["target_anchor"].get("kind"),
            "used_alias_quote": False,
            "excluded": excluded,
        }

    alias_ranked: List[Dict[str, Any]] = []
    for quote in alias_quotes or []:
        eligible, _reason = _quote_eligible(quote)
        if not eligible:
            continue
        text = normalize(quote.get("text", ""))
        anchor = _anchor_for_quote(quote, work)
        if not anchor.get("has_anchor"):
            continue
        item = dict(quote)
        _apply_anchor_trim(item, work)
        anchor = _anchor_for_quote(item, work)
        item["target_anchor"] = anchor
        item["primary_score"] = round(_quote_score(item, work, anchor), 3)
        item["primary_eligible"] = True
        alias_ranked.append(item)
    alias_ranked.sort(key=_quote_sort_key)
    if alias_ranked:
        return {
            "quote": alias_ranked[0],
            "ranked": ranked,
            "weak_context": False,
            "anchor_kind": alias_ranked[0]["target_anchor"].get("kind"),
            "used_alias_quote": True,
            "excluded": excluded,
        }

    return {
        "quote": ranked[0] if ranked else None,
        "ranked": ranked,
        "weak_context": True,
        "anchor_kind": None,
        "used_alias_quote": False,
        "excluded": excluded,
    }


def quote_has_marker(marker: str, text: str) -> bool:
    """判断 quote 是否含目标标记；容忍逗号/括号/空白差异。

    ``Cao et al. 2021`` 与 ``Cao et al., 2021`` / ``Cao et al. (2021)``
    视为同一标记；``[7]`` 只匹配方括号数字。
    """
    marker = str(marker or "").strip()
    text = str(text or "")
    if not marker or not text:
        return False
    numeric = re.fullmatch(r"\[?\s*(\d{1,4})\s*\]?", marker)
    if numeric:
        return bool(re.search(rf"\[\s*{int(numeric.group(1))}\s*\]", text))
    year = re.search(r"\b((?:19|20)\d{2}[a-z]?)\b", marker)
    surname = re.match(r"([A-Z][A-Za-z'’\-]+)", marker)
    if year and surname:
        return bool(
            re.search(
                rf"\b{re.escape(surname.group(1))}\b[^;]{{0,30}}?\(?{re.escape(year.group(1))}\)?",
                text,
                re.I,
            )
        )
    return marker.lower() in text.lower()


def _cue_score(text: str, aliases: Sequence[str]) -> int:
    """同一目标被多次引用时，优先“采用/评测/基线”句子，而不是定义句或表格。"""
    score = 2 * len(_CUE_RE.findall(text or ""))
    if any(alias.lower() in (text or "").lower() for alias in aliases if alias):
        score += 1
    if _TABLE_LIKE_RE.search(text or ""):
        score -= 2
    return score


def _marker_quotes(
    mentions: Sequence[Dict[str, Any]],
    *,
    evidence_id: str,
    status: str,
    aliases: Sequence[str] = (),
    work: Optional[Dict[str, Any]] = None,
    alias_quotes: Optional[Sequence[Dict[str, Any]]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for mention in mentions:
        text = normalize(mention.get("quote", ""))
        key = text.lower()[:200]
        if not text or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "quote_id": f"{evidence_id}-Q{len(out) + 1}",
                "text": text,
                "span": list(mention.get("span") or (0, len(text))),
                "location_status": status,
                "location_type": mention.get("location_type") or "body",
                "section": mention.get("section") or "（未识别章节）",
                "page": mention.get("page"),
                "block_id": mention.get("block_id") or "",
                "matched_by": f"marker:{mention.get('marker') or ''}",
                "is_primary": False,
                "location_method": "marker",
                "anchor": bool(mention.get("anchor")),
            }
        )

    work = work or {"aliases": list(aliases)}
    selection = select_primary_quote(_dedupe_quote_dicts(out), work, alias_quotes)
    ordered: List[Dict[str, Any]] = []
    if selection["used_alias_quote"] and selection["quote"]:
        alias_quote = dict(selection["quote"])
        alias_quote["matched_by"] = alias_quote.get("matched_by") or "alias"
        alias_quote["location_method"] = "alias"
        alias_quote["primary_source"] = "alias"
        ordered.append(alias_quote)
    for quote in selection["ranked"]:
        quote["primary_source"] = "marker"
        ordered.append(quote)
    for quote in selection["excluded"]:
        quote["primary_source"] = "marker"
        ordered.append(quote)
    # 别名回退 quote 若与 marker quote 重复，去重。
    deduped: List[Dict[str, Any]] = []
    seen_text: set = set()
    for quote in ordered:
        key = normalize(quote.get("text", "")).lower()[:200]
        if key and key in seen_text:
            continue
        seen_text.add(key)
        deduped.append(quote)
    selected_text = normalize((selection.get("quote") or {}).get("text", "")).lower()[:200]
    for index, quote in enumerate(deduped, start=1):
        quote["quote_id"] = f"{evidence_id}-Q{index}"
        quote["is_primary"] = bool(selected_text) and (
            normalize(quote.get("text", "")).lower()[:200] == selected_text
        )
    # 只允许一个 primary；若选中项因去重丢失，退回首项。
    if deduped and not any(q.get("is_primary") for q in deduped):
        deduped[0]["is_primary"] = True
    meta = {
        "weak_context": bool(selection["weak_context"]),
        "anchor_kind": selection.get("anchor_kind"),
        "used_alias_quote": bool(selection.get("used_alias_quote")),
        "primary_source": "alias" if selection.get("used_alias_quote") else "marker",
    }
    return deduped, meta


def _dedupe_quote_dicts(quotes: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    seen: set = set()
    for quote in quotes:
        key = normalize(quote.get("text", "")).lower()[:200]
        if key and key in seen:
            continue
        if key:
            seen.add(key)
        out.append(quote)
    return out


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def empty_result() -> Dict[str, Any]:
    return {
        "location_method": "none",
        "location_status": STATUS_NOT_LOCATED,
        "target_ref_id": None,
        "marker": None,
        "marker_kind": None,
        "reference_raw": None,
        "match_basis": None,
        "references_parsed": 0,
        "parser": "",
        "format": "",
        "cache_hit": False,
        "cache_path": "",
        "anchor_used": False,
        "quotes": [],
        "mentions": [],
        "alias_quotes": [],
        "not_cited": False,
        "marker_search_failed": False,
        "marker_vs_alias_conflict": False,
        "fallback_used": False,
        "fallback_reason": "",
        "failed_stage": "",
        "low_confidence": False,
        "evidence_confidence": "high",
        "weak_context": False,
        "alias_quote_used": False,
        "primary_source": "",
        "marker_rejected": False,
        "marker_rejected_value": None,
        "marker_correction_reason": "",
        "marker_unverified": False,
        "marker_invalid": False,
        "reference_concatenated": False,
        "reference_only": False,
        "anchor_source": "",
    }


def _finish(
    result: Dict[str, Any],
    *,
    cache: Optional[ReferenceIndexCache],
    pgid: str,
    work_key: str,
    cache_info: Optional[Dict[str, Any]],
) -> None:
    if cache is not None and cache_info is not None:
        cache.record_target(
            pgid=pgid,
            work_key=work_key,
            target_ref_id=result.get("target_ref_id"),
            match_basis=str(result.get("match_basis") or result.get("fallback_reason") or ""),
            ref_count=int(result.get("references_parsed") or 0),
            fmt=str(result.get("format") or ""),
            parser=str(result.get("parser") or ""),
            source_sha256=str(cache_info.get("source_sha256") or ""),
        )


def resolve_target_marker(
    entry: ReferenceEntry, target: Dict[str, Any]
) -> Tuple[Optional[str], str, Dict[str, Any]]:
    """解析目标的正文 marker，并对作者-年份做校验。

    数字 marker 仍以 ``target_ref_id`` 为准。作者-年份 marker 若首作者姓或
    年份不匹配，丢弃该 marker，改用 work metadata 的首作者 + 年份重新生成
    （只在条目已由 DOI/标题证明是目标时这样做），并记录 ``marker_rejected``。
    """
    info: Dict[str, Any] = {
        "marker_rejected": False,
        "marker_rejected_value": None,
        "marker_correction_reason": "",
        "marker_unverified": False,
    }
    numeric = entry.numeric
    derived_numeric = False
    if numeric is None:
        ref_number = re.fullmatch(r"bib\.bib(\d{1,4})", str(entry.ref_id or ""))
        if ref_number:
            numeric = int(ref_number.group(1))
            derived_numeric = True
    if numeric is not None:
        return f"[{numeric}]", "numeric", info

    label = str(entry.label or "").strip()
    valid, reason = validate_author_year_marker(label, target)
    if valid:
        return label, "author_year", info
    if reason in ("missing_target_author", "missing_target_year"):
        # 元数据缺失不是“不匹配”：保留条目 marker，但标为未校验。
        info["marker_unverified"] = True
        return label, (entry.marker_kind or "author_year"), info

    surname = _target_surname(target)
    target_year = _target_year(target)
    if surname and target_year:
        info.update(
            {
                "marker_rejected": bool(label),
                "marker_rejected_value": label or None,
                "marker_correction_reason": reason,
            }
        )
        return f"{surname} et al. {target_year}", "author_year", info

    info.update(
        {
            "marker_rejected": bool(label),
            "marker_rejected_value": label or None,
            "marker_correction_reason": reason,
        }
    )
    return (label or None), (entry.marker_kind or "none"), info


def _mention_marker_valid(mention: Dict[str, Any], target: Dict[str, Any]) -> bool:
    kind = str(mention.get("marker_kind") or "")
    if kind in ("numeric", "html_anchor"):
        return True
    marker = str(mention.get("marker") or "")
    valid, reason = validate_author_year_marker(marker, target)
    if valid:
        return True
    # 目标元数据缺作者/年份时无法校验；条目已由 DOI/标题证明是目标，保留 mention。
    return reason in ("missing_target_author", "missing_target_year")


def locate_evidence_marker_first(
    *,
    blocks: Sequence[Dict[str, Any]],
    raw: Any,
    fmt: str,
    target: Dict[str, Any],
    aliases: Optional[Sequence[str]] = None,
    pgid: str = "",
    evidence_id: str = "",
    source_url: str = "",
    cache: Optional[ReferenceIndexCache] = None,
    log: Optional[Any] = None,
    max_mentions: int = 5,
) -> Dict[str, Any]:
    """按 Phase 6.1 策略定位一条证据；返回可直接落 EvidenceRow 的字段。"""
    aliases = [a for a in (aliases or target.get("aliases") or []) if a]
    fmt = infer_format(raw, fmt)
    result = empty_result()
    result["format"] = fmt
    work_key = str(target.get("work_key") or "")

    if raw is None:
        result["failed_stage"] = "reference_parse"
        result["fallback_reason"] = "reference_parse_failed"
        result["low_confidence"] = True
        result["evidence_confidence"] = "low"
        result["fallback_used"] = True
        result["location_method"] = "alias"
        result["alias_quotes"] = _alias_quotes(
            blocks, aliases, evidence_id=evidence_id or "M"
        )
        result["quotes"] = result["alias_quotes"]
        result["location_status"] = (
            STATUS_ALIAS if result["alias_quotes"] else STATUS_NOT_LOCATED
        )
        if result["alias_quotes"]:
            result["anchor_source"] = "alias"
        return result

    cache_info: Optional[Dict[str, Any]] = None
    if cache is not None:
        refs, cache_info = cache.load_or_parse(
            pgid=pgid or evidence_id,
            raw=raw,
            fmt=fmt,
            source_url=source_url,
            log=log,
        )
        result["parser"] = str(cache_info.get("parser") or "")
        result["cache_hit"] = bool(cache_info.get("cache_hit"))
        result["cache_path"] = str(cache_info.get("cache_path") or "")
    else:
        refs = parse_references(raw, fmt)
        result["parser"] = (
            "marker_locate.parse_html_references"
            if fmt == "html"
            else "marker_locate.parse_pdf_references"
        )
    result["references_parsed"] = len(refs)

    if not refs:
        result["failed_stage"] = "reference_parse"
        result["fallback_reason"] = "reference_parse_failed"
        result["low_confidence"] = True
        result["evidence_confidence"] = "low"
        result["fallback_used"] = True
        result["location_method"] = "alias"
        result["alias_quotes"] = _alias_quotes(
            blocks, aliases, evidence_id=evidence_id or "M"
        )
        result["quotes"] = result["alias_quotes"]
        result["location_status"] = (
            STATUS_ALIAS if result["alias_quotes"] else STATUS_NOT_LOCATED
        )
        _finish(result, cache=cache, pgid=pgid, work_key=work_key, cache_info=cache_info)
        if log:
            log(
                "marker_reference_parse_failed",
                pgid=pgid,
                evidence_id=evidence_id,
                alias_quotes=len(result["alias_quotes"]),
            )
        return result

    entry, basis = match_target_reference(
        refs, target, ref_count=len(refs), validate_v27=True
    )
    if entry is None:
        # v2.7：编号越界 / 参考文献拼接 -> 拒绝定位，但不写成 not_cited。
        if basis in ("marker_invalid", "reference_concatenated"):
            result.update(
                {
                    "location_method": "none",
                    "location_status": STATUS_NOT_LOCATED,
                    "not_cited": False,
                    "failed_stage": "target_ref_match",
                    "fallback_reason": basis,
                    "evidence_confidence": "low",
                    "marker_invalid": basis == "marker_invalid",
                    "reference_concatenated": basis == "reference_concatenated",
                }
            )
            _finish(
                result, cache=cache, pgid=pgid, work_key=work_key, cache_info=cache_info
            )
            if log:
                log(
                    "marker_reference_rejected",
                    pgid=pgid,
                    evidence_id=evidence_id,
                    reason=basis,
                    references_parsed=len(refs),
                )
            return result
        # 参考文献已解析且目标不在其中：判 not_cited，绝不回退 alias。
        result.update(
            {
                "location_method": "marker",
                "location_status": STATUS_NOT_CITED,
                "not_cited": True,
                "failed_stage": "target_ref_match",
                "fallback_reason": basis or "target_ref_not_found",
                "evidence_confidence": "high",
            }
        )
        _finish(result, cache=cache, pgid=pgid, work_key=work_key, cache_info=cache_info)
        if log:
            log(
                "marker_not_cited",
                pgid=pgid,
                evidence_id=evidence_id,
                references_parsed=len(refs),
                reason=result["fallback_reason"],
            )
        return result

    # LaTeXML 的 li id 常是 ``bib.bib18``，即使 label 只给作者-年份，
    # 也能从 id 补出正文使用的数字编号 [18]。
    derived_numeric = False
    if entry.numeric is None:
        ref_number = re.fullmatch(r"bib\.bib(\d{1,4})", str(entry.ref_id or ""))
        if ref_number:
            entry.numeric = int(ref_number.group(1))
            derived_numeric = True

    marker, marker_kind, marker_info = resolve_target_marker(entry, target)
    if derived_numeric:
        marker_kind = "numeric"
    result.update(
        {
            "target_ref_id": entry.ref_id,
            "reference_raw": entry.raw_text,
            "match_basis": basis,
            "marker": marker,
            "marker_kind": marker_kind,
            **marker_info,
        }
    )

    anchor_mentions = (
        find_html_anchor_mentions(raw, entry, blocks) if fmt == "html" else []
    )
    text_mentions = find_marker_mentions(
        blocks, entry, target, validate_v27=True
    )
    # 作者-年份 mention 必须自身校验通过；不匹配的 marker 不当作目标引用。
    text_mentions = [
        mention
        for mention in text_mentions
        if _mention_marker_valid(mention, target)
    ]
    mentions = _merge_mentions(anchor_mentions, text_mentions)
    result["anchor_used"] = bool(anchor_mentions)
    result["mentions"] = mentions[:max_mentions]

    if mentions:
        strong = basis == "doi" or (
            basis.startswith("title:") and float(basis.split(":")[1]) >= 0.93
        )
        status = STATUS_EXACT if strong else STATUS_FUZZY
        result["location_status"] = status
        result["location_method"] = "marker"
        result["anchor_source"] = "marker"
        # 仍跑一次 alias，用于发现“名字出现但句子不同”的冲突。
        alias_quotes = _alias_quotes(blocks, aliases, evidence_id=evidence_id or "M")
        result["alias_quotes"] = alias_quotes
        result["quotes"], quote_meta = _marker_quotes(
            result["mentions"],
            evidence_id=evidence_id or "M",
            status=status,
            aliases=aliases,
            work=target,
            alias_quotes=alias_quotes,
        )
        result["weak_context"] = bool(quote_meta.get("weak_context"))
        result["alias_quote_used"] = bool(quote_meta.get("used_alias_quote"))
        result["primary_source"] = str(quote_meta.get("primary_source") or "")
        if result["alias_quote_used"]:
            result["anchor_source"] = "alias"
        elif result["weak_context"]:
            result["anchor_source"] = ""
        if result["weak_context"]:
            result["evidence_confidence"] = "low"
        if alias_quotes and result["quotes"]:
            primary_text = normalize(result["quotes"][0].get("text", "")).lower()
            marker_text = str(result.get("marker") or "")
            consistent = bool(marker_text) and any(
                quote_has_marker(marker_text, normalize(q.get("text", "")))
                for q in alias_quotes
            )
            same_quote = any(
                normalize(q.get("text", "")).lower() == primary_text
                for q in alias_quotes
            )
            if not consistent and not same_quote:
                result["marker_vs_alias_conflict"] = True
    else:
        result.update(
            {
                "location_status": STATUS_NOT_LOCATED,
                "location_method": "alias",
                "failed_stage": "marker_search",
                "fallback_reason": "marker_not_found",
                "marker_search_failed": True,
                "fallback_used": True,
                "low_confidence": True,
                "evidence_confidence": "low",
            }
        )
        result["alias_quotes"] = _alias_quotes(
            blocks, aliases, evidence_id=evidence_id or "M"
        )
        result["quotes"] = result["alias_quotes"]
        if result["quotes"]:
            result["location_status"] = STATUS_ALIAS
            result["anchor_source"] = "alias"
        elif any(
            _quote_alias_hit(str(block.get("text") or ""), aliases)
            for block in blocks
            if _is_reference_block(block)
        ):
            # v2.7：别名只命中了参考文献列表 -> reference_only，不算 fulltext_located。
            result["reference_only"] = True
            result["fallback_reason"] = "reference_only"
            result["location_status"] = STATUS_NOT_LOCATED

    _finish(result, cache=cache, pgid=pgid, work_key=work_key, cache_info=cache_info)
    if log:
        log(
            "marker_located",
            pgid=pgid,
            evidence_id=evidence_id,
            status=result["location_status"],
            target_ref_id=result.get("target_ref_id"),
            basis=result.get("match_basis"),
            mentions=len(result.get("mentions") or []),
            anchor=bool(result.get("anchor_used")),
            cache_hit=bool(result.get("cache_hit")),
            conflict=bool(result.get("marker_vs_alias_conflict")),
            fallback=bool(result.get("fallback_used")),
        )
    return result


def evidence_fields(result: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """把定位结果展开成 EvidenceRow 的固定字段。"""
    if not result:
        return {
            "location_method": "none",
            "target_ref_id": None,
            "marker": None,
            "reference_raw": None,
            "not_cited": False,
            "marker_search_failed": False,
            "marker_vs_alias_conflict": False,
            "references_parsed": 0,
            "reference_cache": None,
            "fallback_reason": "",
            "low_confidence": False,
            "fulltext_format": "",
            "weak_context": False,
            "needs_review": False,
            "primary_source": "",
            "marker_rejected": False,
            "marker_rejected_value": None,
            "marker_unverified": False,
            "marker_invalid": False,
            "reference_concatenated": False,
            "reference_only": False,
            "anchor_source": "",
        }
    return {
        "location_method": result.get("location_method") or "none",
        "target_ref_id": result.get("target_ref_id"),
        "marker": result.get("marker"),
        "reference_raw": result.get("reference_raw"),
        "not_cited": bool(result.get("not_cited")),
        "marker_search_failed": bool(result.get("marker_search_failed")),
        "marker_vs_alias_conflict": bool(result.get("marker_vs_alias_conflict")),
        "references_parsed": int(result.get("references_parsed") or 0),
        "reference_cache": {
            "cache_hit": bool(result.get("cache_hit")),
            "path": result.get("cache_path") or "",
            "parser": result.get("parser") or "",
            "format": result.get("format") or "",
        },
        "fallback_reason": result.get("fallback_reason") or "",
        "low_confidence": bool(result.get("low_confidence")),
        "fulltext_format": result.get("format") or "",
        "weak_context": bool(result.get("weak_context")),
        "needs_review": bool(result.get("weak_context")),
        "primary_source": result.get("primary_source") or "",
        "marker_rejected": bool(result.get("marker_rejected")),
        "marker_rejected_value": result.get("marker_rejected_value"),
        "marker_unverified": bool(result.get("marker_unverified")),
        "marker_invalid": bool(result.get("marker_invalid")),
        "reference_concatenated": bool(result.get("reference_concatenated")),
        "reference_only": bool(result.get("reference_only")),
        "anchor_source": str(result.get("anchor_source") or ""),
    }
