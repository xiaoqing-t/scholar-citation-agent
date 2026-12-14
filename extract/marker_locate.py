"""Marker-first 引用定位：参考文献条目 → 目标条目 → 正文标记 → quote。

与 alias-first 的区别：不依赖目标别名出现在正文。先解析施引论文的参考
文献列表，用 DOI / 标题 / 作者-年份把目标论文匹配到某一条（如 [21] 或
Cao et al. (2021)），再在正文里找该标记。

设计约束
--------
- 只读：不写 cache、不改 out/ 下任何冻结文件。
- 离线：调用方传入已从 cache 解析好的 blocks 与原始字节；本模块不联网。
- 失败可回退：返回 ``fallback_reason``，由调用方决定是否调用 alias 定位。

已知边界
--------
- 纯上标数字（正文里没有方括号、只有小号数字）不做识别：在 HTML/PDF
  的纯文本里无法可靠地与年份、编号区分。带方括号的数字、区间、列表，
  以及作者-年份标记都支持。
- PDF 参考文献按「行左边界 + 悬挂缩进」切条目；双栏 PDF 依赖
  PyMuPDF 的阅读顺序，已在 ACL/LREC 双栏样本上验证。
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from extract.locate import normalize


try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None

try:
    import pymupdf
except Exception:  # pragma: no cover
    pymupdf = None


# ---------------------------------------------------------------------------
# 数据结构
# ---------------------------------------------------------------------------


@dataclass
class ReferenceEntry:
    ref_id: str = ""
    label: str = ""
    raw_text: str = ""
    doi: str = ""
    year: Optional[int] = None
    year_suffix: str = ""
    first_author: str = ""
    marker_kind: str = "none"  # numeric / author_year / none
    numeric: Optional[int] = None
    source_index: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ref_id": self.ref_id,
            "label": self.label,
            "raw_text": self.raw_text,
            "doi": self.doi,
            "year": self.year,
            "first_author": self.first_author,
            "marker_kind": self.marker_kind,
            "numeric": self.numeric,
        }


_STATUS_EXACT = "marker_exact"
_STATUS_FUZZY = "marker_fuzzy"
_STATUS_NONE = "not_located"


# ---------------------------------------------------------------------------
# 通用清洗
# ---------------------------------------------------------------------------

_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.I)
_YEAR_RE = re.compile(r"\b(19|20)\d{2}[a-z]?\b")
_NUM_LABEL_RE = re.compile(r"^\[?\s*(\d{1,4})\s*\]?\.?$")
_BRACKET_LEAD_RE = re.compile(r"^\s*\[(\d{1,4})\]\s*")
_REFERENCE_HEADING_RE = re.compile(
    r"^(?:\d+\.?\s*)?(?:references|bibliography|bibliographical\s+references|"
    r"literature\s+cited|works\s+cited|参考文献)$",
    re.I,
)
_REFERENCE_SECTION_RE = re.compile(
    r"^(?:references|bibliography|bibliographical\s+references|"
    r"literature\s+cited|works\s+cited|参考文献)\b",
    re.I,
)


def _clean(text: str) -> str:
    text = (text or "").replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _norm_doi(value: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value)
    value = value.rstrip(".,;)]}>")
    return value


def extract_doi(text: str) -> str:
    match = _DOI_RE.search(text or "")
    return _norm_doi(match.group(0)) if match else ""


def extract_year(text: str) -> Optional[int]:
    match = re.search(r"\b((?:19|20)\d{2})[a-z]?\b", text or "")
    return int(match.group(1)) if match else None


def extract_year_suffix(text: str) -> str:
    match = re.search(r"\b(?:19|20)\d{2}([a-z])\b", text or "")
    return match.group(1) if match else ""


def _first_surname(text: str) -> str:
    """从条目开头猜第一作者姓。

    兼容两类：``Cao R, Chen L ...``（姓在前）与
    ``Ruisheng Cao, Lu Chen ...`` / ``Tom B. Brown, ...``（姓在后）。
    """
    text = _clean(text)
    text = re.sub(r"^\[?\d+\]?\.?\s*", "", text)
    # 只在年份之前的作者区里做判断，避免标题里的 "and"/"et al" 干扰。
    year_match = re.search(r"\((?:19|20)\d{2}[a-z]?\)", text[:400])
    if year_match is None:
        year_match = re.search(r"\b(?:19|20)\d{2}[a-z]?[.,]", text[:400])
    first = text[: year_match.start()] if year_match else text[:200]
    first = first.split(". ")[0]
    segment = first.split(",")[0].strip()
    if not segment:
        return ""
    if re.search(r"\bet\s+al\b", segment, re.I):
        return segment.split()[0].strip(".,")
    and_match = re.search(r"\s+and\s+", segment)
    if and_match:
        return segment[: and_match.start()].split()[-1].strip(".,")
    tokens = segment.split()
    if not tokens:
        return ""
    last = tokens[-1].rstrip(".")
    if re.fullmatch(r"[A-Z]{1,3}", last):
        return tokens[0].strip(".,")
    return last.strip(".,")


def _is_year_number(value: int) -> bool:
    return 1900 <= value <= 2099


def _parse_label(label: str) -> Tuple[str, Optional[int]]:
    """返回 (marker_kind, numeric)。

    ``Sun et al. [2024]`` 里的方括号是年份，不是引用编号；不能把 2024
    当 numeric，否则正文会去找不存在的 ``[2024]``。
    """
    label = _clean(label)
    if not label:
        return "none", None
    match = re.search(r"\[\s*(\d{1,4})\s*\]", label)
    if match:
        number = int(match.group(1))
        if not _is_year_number(number):
            return "numeric", number
    match = re.fullmatch(r"(\d{1,4})\.?", label)
    if match:
        number = int(match.group(1))
        if not _is_year_number(number):
            return "numeric", number
    if re.search(r"\b(?:19|20)\d{2}[a-z]?\b", label):
        return "author_year", None
    return "none", None


# ---------------------------------------------------------------------------
# HTML 参考文献
# ---------------------------------------------------------------------------


def _html_soup(raw: Any):
    if BeautifulSoup is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "ignore")
    return BeautifulSoup(raw, "html.parser")


def parse_html_references(raw: Any) -> List[ReferenceEntry]:
    """从 HTML 的参考文献列表解析条目。

    优先 arXiv/LaTeXML 的 ``li.ltx_bibitem``；否则找 References 标题后的
    ``ol/ul`` 或 class/id 含 reference/bibliography 的容器。
    """
    soup = _html_soup(raw)
    if soup is None:
        return []
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()

    items = list(soup.select("li.ltx_bibitem"))
    if not items:
        containers = []
        for node in soup.find_all(["ol", "ul", "section", "div"]):
            ident = " ".join(
                [str(node.get("id") or ""), " ".join(node.get("class") or [])]
            ).lower()
            if "reference" in ident or "bibliograph" in ident:
                containers.append(node)
        seen = set()
        for container in containers:
            for li in container.find_all("li"):
                if id(li) in seen:
                    continue
                seen.add(id(li))
                items.append(li)
    if not items:
        # 最后兜底：References 标题之后的 li。
        heading = None
        for node in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"]):
            if _REFERENCE_HEADING_RE.match(_clean(node.get_text(" ", strip=True))):
                heading = node
        if heading is not None:
            for sibling in heading.find_all_next(["li", "p"]):
                if sibling.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                    break
                items.append(sibling)

    entries: List[ReferenceEntry] = []
    for index, item in enumerate(items):
        text = _clean(item.get_text(" ", strip=True))
        if len(text) < 20:
            continue
        label = ""
        label_node = item.select_one(".ltx_role_refnum, .ltx_tag_bibitem")
        if label_node is not None:
            label = _clean(label_node.get_text(" ", strip=True))
        kind, numeric = _parse_label(label)
        if kind == "none":
            # 有些列表把 [12] 直接写在条目开头。
            match = _BRACKET_LEAD_RE.match(text)
            if match:
                numeric = int(match.group(1))
                kind = "numeric"
                label = f"[{numeric}]"
        doi = ""
        for anchor in item.find_all("a", href=True):
            if "doi.org/" in anchor["href"].lower():
                doi = extract_doi(anchor["href"])
                if doi:
                    break
        if not doi:
            doi = extract_doi(text)
        ref_id = str(item.get("id") or (numeric if numeric is not None else index + 1))
        entries.append(
            ReferenceEntry(
                ref_id=ref_id,
                label=label,
                raw_text=text,
                doi=doi,
                year=extract_year(label) or extract_year(text),
                year_suffix=extract_year_suffix(label) or extract_year_suffix(text),
                first_author=_first_surname(text),
                marker_kind=kind,
                numeric=numeric,
                source_index=index,
            )
        )
    return entries


# ---------------------------------------------------------------------------
# PDF 参考文献
# ---------------------------------------------------------------------------


def _pdf_lines(raw: bytes) -> List[Dict[str, Any]]:
    if pymupdf is None:
        return []
    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception:
        return []
    lines: List[Dict[str, Any]] = []
    for pno, page in enumerate(doc):
        try:
            data = page.get_text("dict")
        except Exception:
            continue
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                text = _clean("".join(s.get("text", "") for s in line.get("spans", [])))
                if not text:
                    continue
                bbox = line.get("bbox") or (0, 0, 0, 0)
                sizes = [s.get("size", 0) for s in line.get("spans", [])]
                lines.append(
                    {
                        "page": pno + 1,
                        "x0": float(bbox[0]),
                        "y0": float(bbox[1]),
                        "x1": float(bbox[2]),
                        "text": text,
                        "size": max(sizes) if sizes else 0.0,
                    }
                )
    return lines


def _join_ref_lines(parts: Iterable[str]) -> str:
    out = ""
    for part in parts:
        part = (part or "").strip()
        if not part:
            continue
        if not out:
            out = part
        elif out.endswith("-") and part[:1].islower():
            out = out[:-1] + part
        else:
            out = out + " " + part
    return _clean(out)


def _is_standalone_number(text: str) -> bool:
    return bool(re.fullmatch(r"\[?\s*\d{1,4}\s*\]?\.?", (text or "").strip()))


def parse_pdf_references(raw: bytes) -> List[ReferenceEntry]:
    """PDF 参考文献：找 References 标题，按行左边界切条目。

    悬挂缩进使条目首行比续行更靠左；双栏 PDF 的两栏各有自己的左边界。
    通常条目首行左侧没有更靠左、且相距 1.5–14pt 的行。
    """
    lines = _pdf_lines(raw)
    if not lines:
        return []

    start_idx = None
    for idx, line in enumerate(lines):
        if _REFERENCE_HEADING_RE.match(line["text"]):
            start_idx = idx + 1
    if start_idx is None:
        return []
    body = lines[start_idx:]
    if not body:
        return []

    by_page: Dict[int, List[Dict[str, Any]]] = {}
    for line in body:
        by_page.setdefault(line["page"], []).append(line)

    flags: List[bool] = []
    for line in body:
        peers = by_page[line["page"]]
        # 悬挂缩进通常 10–20pt（Springer 17pt、ACL 10pt、PLOS 20pt）。
        is_start = not any(
            line["x0"] - 30.0 <= other["x0"] <= line["x0"] - 2.0
            for other in peers
            if other is not line
        )
        if _is_standalone_number(line["text"]):
            is_start = True
        flags.append(is_start)

    entries: List[ReferenceEntry] = []
    parts: List[str] = []
    numeric: Optional[int] = None
    index = 0
    # index 在 flush 内递增；先绑定，避免入口首条 flush 时未定义。

    def flush() -> None:
        nonlocal parts, numeric, index
        text = _join_ref_lines(parts)
        if len(text) < 20:
            parts = []
            numeric = None
            return
        label = f"[{numeric}]" if numeric is not None else ""
        if numeric is not None:
            kind = "numeric"
        else:
            # PDF 作者-年份条目通常没有独立标签；用首个年份判断。
            kind = "author_year" if _YEAR_RE.search(text) else "none"
            if kind == "author_year":
                surname = _first_surname(text)
                year = extract_year(text)
                if surname and year:
                    label = f"{surname} et al. {year}"
        entries.append(
            ReferenceEntry(
                ref_id=str(numeric) if numeric is not None else str(index + 1),
                label=label,
                raw_text=text,
                doi=extract_doi(text),
                year=extract_year(text),
                year_suffix=extract_year_suffix(label) or extract_year_suffix(text),
                first_author=_first_surname(text),
                marker_kind=kind,
                numeric=numeric,
                source_index=index,
            )
        )
        index += 1
        parts = []
        numeric = None

    prev_was_number = False
    for line, is_start in zip(body, flags):
        text = line["text"]
        if _is_standalone_number(text):
            flush()
            numeric = int(re.sub(r"\D", "", text) or 0) or None
            prev_was_number = True
            continue
        if prev_was_number and numeric is not None and not is_start:
            # 编号行后面的正文行，属于同一条。
            parts.append(text)
            prev_was_number = False
            continue
        if is_start:
            flush()
            if not numeric:
                match = _BRACKET_LEAD_RE.match(text)
                if match:
                    numeric = int(match.group(1))
                    text = text[match.end() :]
            parts.append(text)
        else:
            parts.append(text)
        prev_was_number = False
    flush()
    return entries


def parse_references(raw: Any, fmt: str) -> List[ReferenceEntry]:
    if fmt == "html":
        return parse_html_references(raw)
    if fmt == "pdf":
        return parse_pdf_references(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
    return []


# ---------------------------------------------------------------------------
# 目标条目匹配
# ---------------------------------------------------------------------------


def _norm_title(text: str) -> str:
    text = (text or "").lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9一-鿿]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _partial_ratio(needle: str, haystack: str) -> float:
    needle = _norm_title(needle)
    haystack = _norm_title(haystack)
    if not needle or not haystack:
        return 0.0
    if needle in haystack:
        return 1.0
    if len(needle) >= len(haystack):
        return difflib.SequenceMatcher(None, needle, haystack).ratio()
    matcher = difflib.SequenceMatcher(None, needle, haystack, autojunk=False)
    match = matcher.find_longest_match(0, len(needle), 0, len(haystack))
    if match.size == 0:
        return 0.0
    center = max(0, match.b - match.a)
    width = len(needle)
    best = 0.0
    for delta in range(-max(8, width // 4), max(8, width // 4) + 1, 2):
        start = max(0, min(center + delta, len(haystack) - width))
        if start < 0:
            continue
        window = haystack[start : start + width]
        ratio = difflib.SequenceMatcher(None, needle, window).ratio()
        if ratio > best:
            best = ratio
    return best


def _title_match_score(title: str, text: str) -> float:
    """标题相似度：字符级 partial ratio + 词集合覆盖率。

    词覆盖率用来吸收 PDF 断词/OCR 噪声（如 ``textto- SQL`` 对
    ``Text-to-SQL``）。要求标题里最长的实词也出现，避免通用词堆出来的假高分。
    """
    ratio = _partial_ratio(title, text)
    needle_tokens = [
        t for t in _norm_title(title).split() if len(t) >= 3 or t.isdigit()
    ]
    if len(needle_tokens) < 5:
        return ratio
    hay = set(_norm_title(text).split())
    present = [t for t in needle_tokens if t in hay]
    coverage = len(present) / len(needle_tokens)
    longest = max(needle_tokens, key=len)
    if coverage >= 0.85 and (longest in hay or len(needle_tokens) <= 8):
        return max(ratio, 0.86 + 0.14 * coverage)
    return ratio


def is_concatenated_reference(raw_text: str) -> bool:
    """一条 ref 里拼了多条文献：多个 DOI，或多个“作者 + (年份)”块。

    只认足够强的信号，避免把 arXiv 条目尾部重复的 ``(2014)`` 当拼接。
    """
    text = _clean(raw_text)
    dois = set(re.findall(r"10\.\d{4,9}/[^\s\"'<>]+", text))
    if len(dois) >= 2:
        return True
    years: set = set()
    for match in re.finditer(r"\((?:19|20)\d{2}[a-z]?\)", text):
        prefix = text[max(0, match.start() - 160) : match.start()]
        names = set(re.findall(r"\b[A-Z][a-z]{1,20}\b", prefix))
        if len(names) >= 2:
            years.add(match.group(0))
    return len(years) >= 2


def marker_number_invalid(entry: ReferenceEntry, ref_count: int) -> bool:
    """编号明显越界（如 [870] 但参考文献只有 48 条）-> 不可作为目标 ref。

    允许列表编号整体偏移（有些 PDF 从 [48] 开始、或解析少了几条），
    因此只有在 ``numeric > ref_count + 10`` 时才判越界。
    """
    if entry.numeric is None:
        return False
    total = max(int(ref_count or 0), 1)
    return entry.numeric <= 0 or entry.numeric > total + 10


def match_target_reference(
    refs: Sequence[ReferenceEntry],
    target: Dict[str, Any],
    *,
    ref_count: Optional[int] = None,
    validate_v27: bool = False,
) -> Tuple[Optional[ReferenceEntry], str]:
    """DOI 精确 > 标题模糊（≥0.85）> 作者+年份。

    ``validate_v27=True`` 时启用 v2.7 守卫：编号越界（numeric > ref_count）
    或一条 ref 拼接了多条文献的条目直接拒绝，不定位。
    历史实验（Phase 6.x）保持旧语义。
    """
    if not refs:
        return None, "no_references"
    total = len(refs) if ref_count is None else int(ref_count)
    invalid_numeric = 0
    concatenated = 0
    candidates: List[ReferenceEntry] = []
    for ref in refs:
        if validate_v27 and marker_number_invalid(ref, total):
            invalid_numeric += 1
            continue
        if validate_v27 and is_concatenated_reference(ref.raw_text):
            concatenated += 1
            continue
        candidates.append(ref)
    if not candidates:
        if concatenated:
            return None, "reference_concatenated"
        if invalid_numeric:
            return None, "marker_invalid"
        return None, "target_ref_not_found"

    target_doi = _norm_doi(str(target.get("doi") or ""))
    target_title = str(target.get("title") or "")
    target_year = int(target.get("year") or 0) or None
    authors = [a for a in (target.get("authors") or []) if a]
    surname = ""
    if authors:
        parts = str(authors[0]).replace(",", " ").split()
        surname = parts[-1] if parts else ""

    if target_doi:
        for ref in candidates:
            if ref.doi and _norm_doi(ref.doi) == target_doi:
                return ref, "doi"

    best_ref, best_score = None, 0.0
    if target_title:
        for ref in candidates:
            score = _title_match_score(target_title, ref.raw_text)
            if score > best_score:
                best_ref, best_score = ref, score
    if best_ref is not None and best_score >= 0.85:
        return best_ref, f"title:{best_score:.3f}"

    if surname and target_year and not validate_v27:
        # 历史语义：作者-年份 ±1，第一个命中即返回。
        for ref in candidates:
            if ref.year is None or abs(int(ref.year) - target_year) > 1:
                continue
            if not re.search(rf"\b{re.escape(surname)}\b", ref.raw_text, re.I):
                continue
            return ref, "author_year"
        for ref in candidates:
            if ref.year is None or abs(int(ref.year) - target_year) > 1:
                continue
            if not re.search(rf"\b{re.escape(surname)}\b", ref.label, re.I):
                continue
            return ref, "author_year"

    if surname and target_year:
        # v2.7：作者-年份必须唯一匹配，且标题要有实词重合，避免把
        # “He et al. 2026 (AMC23)” 当成 “He et al. 2025 (DeepMath-103K)”。
        target_tokens = {
            token
            for token in re.findall(r"[a-z0-9]+", target_title.lower())
            if len(token) >= 4
        }

        def _author_year_candidates(tolerance: int) -> List[ReferenceEntry]:
            found: List[ReferenceEntry] = []
            for ref in candidates:
                if ref.year is None or abs(int(ref.year) - target_year) > tolerance:
                    continue
                haystack = f"{ref.raw_text} {ref.label}"
                if not re.search(rf"\b{re.escape(surname)}\b", haystack, re.I):
                    continue
                if target_tokens:
                    ref_tokens = set(re.findall(r"[a-z0-9]+", ref.raw_text.lower()))
                    if not (target_tokens & ref_tokens):
                        continue
                found.append(ref)
            # 同一作者-年份只能有一个候选；多个 -> 歧义，拒绝。
            unique: Dict[str, ReferenceEntry] = {}
            for ref in found:
                unique[ref.ref_id or str(ref.numeric)] = ref
            return list(unique.values())

        for tolerance in (0, 1):
            matches = _author_year_candidates(tolerance)
            if len(matches) == 1:
                return matches[0], "author_year"
            if len(matches) > 1:
                return None, "author_year_ambiguous"
    if concatenated:
        return None, "reference_concatenated"
    if invalid_numeric:
        return None, "marker_invalid"
    return None, "target_ref_not_found"


# ---------------------------------------------------------------------------
# 标记
# ---------------------------------------------------------------------------


def _author_year_patterns(
    entry: ReferenceEntry, target: Dict[str, Any], *, strict_years: bool = False
) -> List[Tuple[str, re.Pattern[str]]]:
    """宽松的作者-年份正则，容忍 HTML 里多出来的逗号/空格。"""
    surnames: List[str] = []
    if entry.first_author:
        surnames.append(entry.first_author)
    authors = [a for a in (target.get("authors") or []) if a]
    if authors:
        parts = str(authors[0]).replace(",", " ").split()
        if parts:
            surnames.append(parts[-1])
    label = entry.label or ""
    match = re.match(r"([A-Z][A-Za-z'’\-]+)", label)
    if match:
        surnames.append(match.group(1))
    target_year = int(target.get("year") or 0) or None
    years: List[int] = []
    # v2.7：条目年份与目标年份不一致时，只认目标年份。
    # 避免 “AMC23 (He et al., 2026)” 被当成 2025 年目标条目的 marker。
    year_sources: Tuple[Optional[int], ...] = (entry.year, target_year)
    if (
        strict_years
        and entry.year
        and target_year
        and entry.year != target_year
    ):
        year_sources = (target_year,)
    for year in year_sources:
        if year and year not in years:
            years.append(year)
    if not years:
        return []
    out: List[Tuple[str, re.Pattern[str]]] = []
    seen = set()
    for year in years:
        # 条目元数据可能因 PDF 合并而错位（作者/年份取到相邻条目），
        # 但 DOI/标题已经证明这条包含目标；因此同时尝试目标年份。
        suffix = (entry.year_suffix or "") if year == entry.year else ""
        year_token = f"{year}{suffix}" if suffix else rf"{year}[a-z]?"
        year_display = f"{year}{suffix}" if suffix else str(year)
        for surname in surnames:
            surname = surname.strip(".,")
            if len(surname) < 2:
                continue
            patterns = [
                (
                    f"{surname} et al., {year_display}",
                    rf"\b{re.escape(surname)}\s+et\s+al\.?\s*[,;]{{0,2}}\s*\(?{year_token}\)?",
                ),
                (
                    f"{surname} et al. ({year_display})",
                    rf"\b{re.escape(surname)}\s+et\s+al\.?\s*[,;]{{0,2}}\s*\({year_token}\)",
                ),
                (
                    f"{surname} ({year_display})",
                    rf"\b{re.escape(surname)}\s*[,;]?\s*\({year_token}\)",
                ),
            ]
            for display, pattern in patterns:
                key = pattern.lower()
                if key in seen:
                    continue
                seen.add(key)
                out.append((display, re.compile(pattern, re.I)))
    return out


def _author_year_variants(entry: ReferenceEntry, target: Dict[str, Any]) -> List[str]:
    surnames: List[str] = []
    if entry.first_author:
        surnames.append(entry.first_author)
    authors = [a for a in (target.get("authors") or []) if a]
    if authors:
        parts = str(authors[0]).replace(",", " ").split()
        if parts:
            surnames.append(parts[-1])
    label = entry.label or ""
    match = re.match(r"([A-Z][A-Za-z'’\-]+)", label)
    if match:
        surnames.append(match.group(1))

    target_year = int(target.get("year") or 0) or None
    years: List[int] = []
    # v2.7：条目年份与目标年份不一致时，只认目标年份。
    # 避免 “AMC23 (He et al., 2026)” 被当成 2025 年目标条目的 marker。
    year_sources = (
        (entry.year, target_year)
        if not (entry.year and target_year and entry.year != target_year)
        else (target_year,)
    )
    for year in year_sources:
        if year and year not in years:
            years.append(year)
    variants: List[str] = []
    seen = set()
    for surname in surnames:
        surname = surname.strip(".,")
        if not surname or len(surname) < 2:
            continue
        for year in years:
            for pattern in (
                f"{surname} et al., {year}",
                f"{surname} et al. {year}",
                f"{surname} et al. ({year})",
                f"{surname} et al. ({year}a)",
                f"{surname} ({year})",
                f"{surname}, {year}",
            ):
                key = pattern.lower()
                if key not in seen:
                    seen.add(key)
                    variants.append(pattern)
    return variants


def _isolate_bracket_group(text: str, start: int, end: int) -> str:
    left = text.rfind("[", max(0, start - 2), start + 1)
    right = text.find("]", end, min(len(text), end + 2))
    if left >= 0 and right >= 0:
        return text[left : right + 1]
    return text[start:end]


def _parse_numeric_group(group: str) -> List[int]:
    body = group.strip("[] ")
    out: List[int] = []
    for token in re.split(r"[,;]", body):
        token = token.strip()
        if not token:
            continue
        range_match = re.match(r"^(\d{1,4})\s*[-–—]\s*(\d{1,4})$", token)
        if range_match:
            a, b = int(range_match.group(1)), int(range_match.group(2))
            if 0 < b - a <= 30:
                out.extend(range(a, b + 1))
            else:
                out.extend([a, b])
            continue
        for number in re.findall(r"\d{1,4}", token):
            out.append(int(number))
    return out


def _sentence_boundaries(text: str) -> List[Tuple[int, int]]:
    """返回 [(start, end)]；保守切句，跳过常见缩写。"""
    if not text:
        return []
    bounds: List[Tuple[int, int]] = []
    start = 0
    for match in re.finditer(r"[.!?](?=\s+[A-Z0-9(\[\"“])", text):
        end = match.end()
        prefix = text[max(0, match.start() - 12) : match.start() + 1]
        if re.search(
            r"\b(?:et al|e\.g|i\.e|Fig|Figs|Eq|Eqs|Sec|Tab|vs|No|Dr|Mr|Ms|Prof|approx)\.$",
            prefix,
            re.I,
        ):
            continue
        if end - start < 2:
            continue
        bounds.append((start, end))
        start = match.end()
        start = len(text) - len(text[start:].lstrip())  # 跳过空白
    if start < len(text):
        bounds.append((start, len(text)))
    return [(a, b) for a, b in bounds if b > a]


def _quote_span(text: str, start: int, end: int, *, max_len: int = 900) -> Tuple[int, int]:
    bounds = _sentence_boundaries(text)
    if not bounds:
        return 0, min(len(text), max_len)
    hit = None
    for idx, (a, b) in enumerate(bounds):
        if a <= start < b:
            hit = idx
            break
    if hit is None:
        # 标记可能跨句边界；退化为包含 start 的最近句。
        hit = min(
            range(len(bounds)),
            key=lambda i: abs(bounds[i][0] - start),
        )
    lo = max(0, hit - 1)
    hi = min(len(bounds) - 1, hit + 1)
    qstart, qend = bounds[lo][0], bounds[hi][1]
    if qend - qstart > max_len:
        qstart = max(bounds[hit][0], start - max_len // 2)
        qend = min(bounds[hit][1], qstart + max_len)
    return qstart, qend


def _trim_reference_prefix(text: str, qstart: int, start: int) -> int:
    """PDF 参考文献切条失败时，引用句前会带上一条文献的尾巴。

    例如 ``86-104, November 2024 [87] conversational settings ...``。
    如果命中点之前的前缀明显是页码/期刊信息，就把 quote 起点收到命中句句首。
    """
    prefix = text[qstart:start]
    if len(prefix) < 40:
        return qstart
    looks_like_reference = bool(
        re.match(r"^\s*\d+\s*[-–—]\s*\d+", prefix)
        or re.search(
            r"\b(?:doi|https?://|Proceedings|Springer|IEEE|vol\.|pages?|pp?\.)\b",
            prefix,
            re.I,
        )
    )
    if not looks_like_reference:
        return qstart
    for bound_start, bound_end in _sentence_boundaries(text):
        if bound_start <= start < bound_end:
            return bound_start
    return qstart


def _is_reference_block(block: Dict[str, Any]) -> bool:
    section = str(block.get("section") or "").strip()
    if _REFERENCE_SECTION_RE.match(section):
        return True
    return str(block.get("location_type") or "") == "reference"


def _mention(
    block: Dict[str, Any],
    *,
    block_id: str,
    marker: str,
    start: int,
    end: int,
    target_ref_id: str,
    marker_kind: str,
) -> Dict[str, Any]:
    text = normalize(block.get("text", ""))
    qstart, qend = _quote_span(text, start, end)
    qstart = _trim_reference_prefix(text, qstart, start)
    return {
        "marker": marker,
        "marker_kind": marker_kind,
        "target_ref_id": target_ref_id,
        "quote": text[qstart:qend].strip(),
        "span": [qstart, qend],
        "section": block.get("section") or "（未识别章节）",
        "page": block.get("page"),
        "block_id": block_id,
        "location_type": block.get("location_type") or "body",
    }


def find_marker_mentions(
    blocks: Sequence[Dict[str, Any]],
    entry: ReferenceEntry,
    target: Dict[str, Any],
    *,
    validate_v27: bool = False,
) -> List[Dict[str, Any]]:
    """在正文 block 中找目标标记；返回所有提及（去重）。"""
    numeric = entry.numeric
    if numeric is None and entry.marker_kind == "numeric" and entry.label:
        _, numeric = _parse_label(entry.label)

    # v2.7：数字编号 + 正文使用方括号引用时，只认 [N]；
    # 否则 “AMC23 (He et al., 2026)” 会被误当成目标 [19] 的引用。
    # 纯作者-年份文档（正文没有方括号引用）仍允许作者-年份 marker。
    numeric_style = False
    if validate_v27 and numeric is not None:
        body_text_parts: List[str] = []
        for block in blocks:
            if _is_reference_block(block):
                continue
            body_text_parts.append(str(block.get("text") or ""))
            if sum(len(part) for part in body_text_parts) > 400_000:
                break
        numeric_style = bool(
            re.search(r"\[\s*\d{1,4}\s*[\],]", " ".join(body_text_parts))
        )
    ay_patterns = (
        []
        if numeric is not None and numeric_style
        else _author_year_patterns(entry, target, strict_years=validate_v27)
    )

    mentions: List[Dict[str, Any]] = []
    seen = set()
    for index, block in enumerate(blocks):
        if _is_reference_block(block):
            continue
        text = normalize(block.get("text", ""))
        if not text:
            continue
        block_id = str(block.get("block_id") or f"B{index + 1}")

        hits: List[Tuple[int, int, str, str]] = []
        if numeric is not None:
            for match in re.finditer(r"\[\s*[0-9][0-9\s,;\-–—]*\]", text):
                group = match.group(0)
                if numeric in _parse_numeric_group(group):
                    hits.append((match.start(), match.end(), group, "numeric"))
        for _display, pattern in ay_patterns:
            for match in pattern.finditer(text):
                hits.append((match.start(), match.end(), match.group(0), "author_year"))

        for start, end, marker, kind in hits:
            if numeric is not None and kind == "numeric":
                marker = _isolate_bracket_group(text, start, end)
            key = (block_id, start, end, marker)
            if key in seen:
                continue
            seen.add(key)
            mentions.append(
                _mention(
                    block,
                    block_id=block_id,
                    marker=marker,
                    start=start,
                    end=end,
                    target_ref_id=entry.ref_id,
                    marker_kind=kind,
                )
            )
    # 正文优先、表格/图注其次。
    mentions.sort(
        key=lambda m: (
            0 if m["location_type"] == "body" else 1,
            m["page"] or 0,
            m["span"][0],
        )
    )
    return mentions


# ---------------------------------------------------------------------------
# alias 回退
# ---------------------------------------------------------------------------


def alias_fallback(
    blocks: Sequence[Dict[str, Any]],
    aliases: Sequence[str],
    *,
    quote_id_prefix: str = "M",
    max_quotes: int = 3,
) -> List[Dict[str, Any]]:
    """调用现有 alias-first 抽取器。"""
    if not aliases:
        return []
    from extract.locate import extract_quotes

    try:
        quotes = extract_quotes(
            list(blocks),
            [],
            [a for a in aliases if a],
            quote_id_prefix=quote_id_prefix,
            max_quotes=max_quotes,
        )
    except Exception:  # noqa: BLE001
        return []
    return [q.to_dict() for q in quotes]


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------


def marker_locate(
    blocks: Sequence[Dict[str, Any]],
    raw: Any,
    fmt: str,
    target: Dict[str, Any],
    *,
    aliases: Optional[Sequence[str]] = None,
    quote_id_prefix: str = "M",
    enable_fallback: bool = True,
    max_mentions: int = 5,
) -> Dict[str, Any]:
    """marker-first 定位一条证据。

    ``target``: ``{title, year, doi, authors, aliases, work_key}``。
    ``blocks``: 与 alias-first 相同的正文 block 列表。
    ``raw``: 施引论文原始 HTML/PDF 字节，用于解析参考文献。
    """
    aliases = [a for a in (aliases or target.get("aliases") or []) if a]
    refs = parse_references(raw, fmt)
    result: Dict[str, Any] = {
        "format": fmt,
        "location_status": _STATUS_NONE,
        "target_ref_id": None,
        "marker": None,
        "reference_raw": None,
        "match_basis": None,
        "marker_kind": None,
        "mentions": [],
        "primary_quote": None,
        "references_parsed": len(refs),
        "failed_stage": "",
        "fallback_used": False,
        "fallback_reason": "",
        "fallback_quotes": [],
        "aliases": aliases,
    }

    if not refs:
        result["failed_stage"] = "reference_parse"
        result["fallback_reason"] = "reference_parse_failed"
    else:
        entry, basis = match_target_reference(refs, target)
        if entry is None:
            result["failed_stage"] = "target_ref_match"
            result["fallback_reason"] = basis
        else:
            result["target_ref_id"] = entry.ref_id
            result["reference_raw"] = entry.raw_text
            result["match_basis"] = basis
            result["marker"] = entry.label or (
                f"[{entry.numeric}]" if entry.numeric is not None else None
            )
            result["marker_kind"] = entry.marker_kind
            mentions = find_marker_mentions(blocks, entry, target)[:max_mentions]
            result["mentions"] = mentions
            if mentions:
                result["primary_quote"] = mentions[0]["quote"]
                strong = basis == "doi" or (
                    basis.startswith("title:")
                    and float(basis.split(":")[1]) >= 0.93
                )
                result["location_status"] = _STATUS_EXACT if strong else _STATUS_FUZZY
            else:
                result["failed_stage"] = "marker_search"
                result["fallback_reason"] = "marker_not_found"

    if enable_fallback and result["location_status"] == _STATUS_NONE:
        result["fallback_used"] = True
        result["fallback_quotes"] = alias_fallback(
            blocks, aliases, quote_id_prefix=quote_id_prefix
        )
    return result
