"""确定性定位：在 fixture 全文中找到 quote，返回 section/page/location_status。

span 语义：归一化空白后的 block 文本中的 [start, end) 字符偏移。
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Dict, List

from core.schema import LocationStatus, LocationType, Quote


def normalize(text: str) -> str:
    """折叠所有空白为单空格，保证跨行/双空格也能精确匹配。"""
    return re.sub(r"\s+", " ", (text or "").strip())


def _fuzzy_span(norm_quote: str, norm_text: str, min_ratio: float):
    if not norm_quote or not norm_text:
        return None
    matcher = difflib.SequenceMatcher(None, norm_quote, norm_text, autojunk=False)
    match = matcher.find_longest_match(0, len(norm_quote), 0, len(norm_text))
    if match.size == 0:
        return None
    start = max(0, match.b - match.a)
    qlen = len(norm_quote)
    best_start, best_ratio = start, 0.0
    # 在最长公共片段附近微调窗口起点，取相似度最高的位置。
    for delta in range(-20, 21):
        candidate = start + delta
        if candidate < 0 or candidate + qlen > len(norm_text):
            continue
        window = norm_text[candidate:candidate + qlen]
        ratio = difflib.SequenceMatcher(None, norm_quote, window).ratio()
        if ratio > best_ratio:
            best_start, best_ratio = candidate, ratio
    if best_ratio >= min_ratio:
        return best_start, best_start + qlen, best_ratio
    return None


def locate_quote(text: str, quote_text: str, *, min_ratio: float = 0.9) -> Dict[str, Any]:
    """只做定位，不绑定 section/page；返回 span 与定位状态。"""
    norm_quote = normalize(quote_text)
    norm_text = normalize(text)
    if not norm_quote:
        return {"span": (0, 0), "location_status": LocationStatus.not_located}

    index = norm_text.find(norm_quote)
    if index >= 0:
        return {
            "span": (index, index + len(norm_quote)),
            "location_status": LocationStatus.fulltext_exact,
            "matched_by": "exact",
        }

    fuzzy = _fuzzy_span(norm_quote, norm_text, min_ratio)
    if fuzzy:
        start, end, ratio = fuzzy
        return {
            "span": (start, end),
            "location_status": LocationStatus.fulltext_fuzzy,
            "matched_by": f"fuzzy:{ratio:.3f}",
        }

    return {
        "span": (0, 0),
        "location_status": LocationStatus.not_located,
        "matched_by": "none",
    }


def locate_in_blocks(
    blocks: List[Dict[str, Any]],
    quote_text: str,
    *,
    quote_id_value: str = "",
    min_ratio: float = 0.9,
) -> Quote:
    """先全部 block 精确匹配；找不到再模糊匹配；仍找不到返回 not_located。"""
    # 第一轮：精确匹配。
    for block in blocks:
        result = locate_quote(block.get("text", ""), quote_text, min_ratio=min_ratio)
        if result["location_status"] == LocationStatus.fulltext_exact:
            return Quote(
                quote_id=quote_id_value,
                text=quote_text,
                span=result["span"],
                location_status=LocationStatus.fulltext_exact,
                location_type=LocationType(block.get("location_type", "body")),
                section=block.get("section", ""),
                page=block.get("page"),
                block_id=block.get("block_id", ""),
                matched_by=result.get("matched_by", "exact"),
            )

    # 第二轮：模糊匹配，取相似度最高的 block。
    best = None
    for block in blocks:
        result = locate_quote(block.get("text", ""), quote_text, min_ratio=min_ratio)
        if result["location_status"] == LocationStatus.fulltext_fuzzy:
            ratio = float(result.get("matched_by", "fuzzy:0").split(":")[1])
            if best is None or ratio > best[0]:
                best = (ratio, block, result)

    if best is not None:
        _, block, result = best
        return Quote(
            quote_id=quote_id_value,
            text=quote_text,
            span=result["span"],
            location_status=LocationStatus.fulltext_fuzzy,
            location_type=LocationType(block.get("location_type", "body")),
            section=block.get("section", ""),
            page=block.get("page"),
            block_id=block.get("block_id", ""),
            matched_by=result.get("matched_by", "fuzzy"),
        )

    return Quote(
        quote_id=quote_id_value,
        text=quote_text,
        span=(0, 0),
        location_status=LocationStatus.not_located,
        location_type=LocationType.other,
        section="",
        page=None,
        block_id="",
        matched_by="none",
    )


# ---------------------------------------------------------------------------
# Phase 1：从全文 block 中抽取可回查的 quote
# ---------------------------------------------------------------------------

_REFERENCE_SECTION = re.compile(r"^(references|bibliography|参考文献)\b", re.I)


def _is_reference_block(block: Dict[str, Any]) -> bool:
    section = (block.get("section") or "").strip()
    return bool(_REFERENCE_SECTION.match(section))


def _alias_pattern(alias: str) -> str:
    return r"(?<![A-Za-z0-9])" + re.escape(alias) + r"(?![A-Za-z0-9])"


def _context_needles(context: str, aliases: List[str]) -> List[str]:
    text = normalize(context).replace("…", " ")
    needles: List[str] = []
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(_alias_pattern(alias), text, re.I):
            before = text[: match.start()].split()[-7:]
            after = text[match.end() :].split()[:7]
            needles.append(" ".join(before + [match.group(0)] + after))
    for sentence in re.split(r"(?<=[.!?。！？])\s+", text):
        if any(re.search(_alias_pattern(a), sentence, re.I) for a in aliases if a):
            needles.append(sentence)
    if text:
        needles.append(text[:320])
    # 去重保序。
    seen = set()
    out = []
    for needle in needles:
        key = normalize(needle).lower()
        if key and key not in seen:
            seen.add(key)
            out.append(needle)
    return out


def _sentence_span(norm_block: str, start: int, end: int, max_len: int = 720) -> tuple:
    left = max(0, start - 480)
    boundaries = [
        norm_block.rfind(token, left, start)
        for token in (". ", "? ", "! ", "; ")
    ]
    boundary = max(boundaries) if boundaries else -1
    qstart = boundary + 2 if boundary >= 0 else left

    right_limit = min(len(norm_block), end + 480)
    ends = [
        norm_block.find(token, end + 20, right_limit)
        for token in (". ", "? ", "! ", "; ")
    ]
    ends = [x for x in ends if x >= 0]
    qend = min(ends) + 1 if ends else right_limit
    if qend - qstart > max_len:
        # 以命中点为中心截断，保证 quote 仍含目标别名。
        span_len = end - start
        center = start + span_len // 2
        qstart = max(qstart, center - max_len // 2)
        qend = min(qend, qstart + max_len)
    return qstart, qend


def _quote_from_block(
    block: Dict[str, Any],
    *,
    quote_id_value: str,
    span: tuple,
    matched_by: str,
    location_status: LocationStatus,
) -> Optional[Quote]:
    norm_block = normalize(block.get("text", ""))
    qstart, qend = _sentence_span(norm_block, span[0], span[1])
    text = norm_block[qstart:qend].strip()
    if len(text) < 18:
        return None
    return Quote(
        quote_id=quote_id_value,
        text=text,
        span=(qstart, qend),
        location_status=location_status,
        location_type=LocationType(block.get("location_type", "body")),
        section=block.get("section") or "（未识别章节）",
        page=block.get("page"),
        block_id=block.get("block_id", ""),
        matched_by=matched_by,
    )


def extract_quotes(
    blocks: List[Dict[str, Any]],
    contexts: List[str],
    aliases: List[str],
    *,
    quote_id_prefix: str,
    min_ratio: float = 0.9,
    max_quotes: int = 3,
) -> List[Quote]:
    """从全文 block 抽取 quote；优先 S2 context 的别名窗口，再回退全文别名。

    quote.text 取自 block 的归一化文本，因此是逐字可回查的；span 对应同一
    归一化 block 的 [start, end)。
    """
    indexed = []
    for i, block in enumerate(blocks):
        if _is_reference_block(block):
            continue
        b = dict(block)
        b.setdefault("block_id", f"B{i + 1}")
        indexed.append(b)

    found: List[Quote] = []
    seen = set()

    def add(quote: Optional[Quote]) -> bool:
        if quote is None:
            return False
        key = normalize(quote.text).lower()[:160]
        if not key or key in seen:
            return False
        seen.add(key)
        found.append(quote)
        return len(found) >= max_quotes

    for context in contexts:
        for needle in _context_needles(context, aliases):
            needle_norm = normalize(needle)
            if not needle_norm:
                continue
            for block in indexed:
                norm_block = normalize(block.get("text", ""))
                index = norm_block.find(needle_norm)
                if index >= 0:
                    q = _quote_from_block(
                        block,
                        quote_id_value=f"{quote_id_prefix}-Q{len(found) + 1}",
                        span=(index, index + len(needle_norm)),
                        matched_by="S2 context",
                        location_status=LocationStatus.fulltext_exact,
                    )
                    if add(q):
                        return found
                    break
                fuzzy = locate_quote(norm_block, needle_norm, min_ratio=min_ratio)
                if fuzzy["location_status"] == LocationStatus.fulltext_fuzzy:
                    q = _quote_from_block(
                        block,
                        quote_id_value=f"{quote_id_prefix}-Q{len(found) + 1}",
                        span=fuzzy["span"],
                        matched_by=fuzzy.get("matched_by", "fuzzy"),
                        location_status=LocationStatus.fulltext_fuzzy,
                    )
                    if add(q):
                        return found
                    break

    # 先找“别名 + 使用/评测/扩展线索”的句子；这比只取第一次别名出现更有信息量。
    cue_re = re.compile(
        r"\b(use|uses|used|using|adopt|employ|extend|improve|build|evaluat|"
        r"test|experiment|compare|baseline|dataset|benchmark)\w*\b",
        re.I,
    )
    for block in indexed:
        norm_block = normalize(block.get("text", ""))
        for alias in aliases:
            if not alias:
                continue
            for match in re.finditer(_alias_pattern(alias), norm_block, re.I):
                q = _quote_from_block(
                    block,
                    quote_id_value=f"{quote_id_prefix}-Q{len(found) + 1}",
                    span=(match.start(), match.end()),
                    matched_by="alias_cue_fulltext",
                    location_status=LocationStatus.fulltext_exact,
                )
                if q is None or not cue_re.search(q.text):
                    continue
                if add(q):
                    return found

    # 回退：全文里直接找目标别名。
    for alias in aliases:
        if not alias:
            continue
        for block in indexed:
            norm_block = normalize(block.get("text", ""))
            match = re.search(_alias_pattern(alias), norm_block, re.I)
            if not match:
                continue
            q = _quote_from_block(
                block,
                quote_id_value=f"{quote_id_prefix}-Q{len(found) + 1}",
                span=(match.start(), match.end()),
                matched_by="alias_fulltext",
                location_status=LocationStatus.fulltext_exact,
            )
            if add(q):
                return found
    return found
