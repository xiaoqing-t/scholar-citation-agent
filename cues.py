"""Phase 2a.1 共享 cue / 主语判断。

采样（sampling.positive_cue）与分类（extract.classify）必须使用同一套
「别名附近的方向性线索 + 主语」判断，避免采样把 Related Work 的
"models like X incorporated ..." 当成 positive cue，而分类又按另一套
规则解释同一句。

本模块只依赖标准库，不导入 sampling / classify，避免循环依赖。

v0.3.1 口径：
- cue 只在「第一人称 we/our 的使用/评测」或「被动 is used/evaluated/tested」
  时成立；
- 列表语境（models like / works like / such as / e.g. / including）与表格/数字串
  不进入 cue_context；
- 第三方主动句（X incorporated / X employed）不算 cue。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Tuple

# 列表语境标记：前缀里出现即视为列表，不进入 cue_context。
LIST_MARKER = re.compile(
    r"\b(?:such\s+as|e\.g\.|eg\.|including|"
    r"models?\s+like|works?\s+like|methods?\s+like|approaches?\s+like|"
    r"frameworks?\s+like|systems?\s+like)\b",
    re.I,
)

FIRST_PERSON = re.compile(
    r"\b(?:we|our|ours|us|this\s+paper|this\s+work|the\s+present\s+study)\b",
    re.I,
)

# 被动复用：只认这些动词，避免 "X is incorporated" 被当成第一方使用。
PASSIVE_REUSE = re.compile(
    r"\b(?:is|are|was|were|has\s+been|have\s+been|been)\s+"
    r"(?:used|evaluated|tested|benchmarked|fine-?tuned|trained|adopted|employed)\b",
    re.I,
)

# 分类的主语判断沿用更宽的口径（含 integrated/incorporated 等）。
PASSIVE_ANY = re.compile(
    r"\b(?:is|are|was|were|has\s+been|have\s+been|been)\s+"
    r"(?:used|evaluated|tested|benchmarked|fine-?tuned|trained|adopted|employed|"
    r"integrated|incorporated|leveraged|applied)\b",
    re.I,
)

# 采样 cue 词表：(canonical, regex)。与 SPEC v0.3 的 cue 词表兼容，
# 并补 ablation / benchmark / fine-tune / train / compare 等 v0.3.1 数据集用法。
CUE_PATTERNS: List[Tuple[str, str]] = [
    ("use", r"\buse[sd]?\b|\busing\b"),
    ("adopt", r"\badopt(?:s|ed|ing)?\b"),
    ("employ", r"\bemploy(?:s|ed|ing)?\b"),
    ("leverage", r"\bleverag(?:e|es|ed|ing)\b"),
    ("integrate", r"\bintegrat(?:e|es|ed|ing)\b"),
    ("incorporate", r"\bincorporat(?:e|es|ed|ing)\b"),
    ("utilize", r"\butili[sz](?:e|es|ed|ing)\b"),
    ("choose/select", r"\bchoos(?:e|es|ing)\b|\bchose\b|\bchosen\b|\bselect(?:s|ed|ing)?\b"),
    ("build on", r"\bbuild(?:s|ing)?\s+(?:up\s+)?on\b|\bbuilt\s+(?:up\s+)?on\b"),
    ("extend", r"\bextend(?:s|ed|ing)?\b"),
    ("improve", r"\bimprov(?:e|es|ed|ing)\b"),
    ("enhance", r"\benhanc(?:e|es|ed|ing)\b"),
    ("augment", r"\baugment(?:s|ed|ing)?\b"),
    ("generalize", r"\bgenerali[sz](?:e|es|ed|ing)\b"),
    ("evaluate", r"\bevaluat(?:e|es|ed|ing)\b"),
    ("experiment", r"\bexperiment(?:s|ed|ing)?\b"),
    ("test", r"\btest(?:s|ed|ing)?\b"),
    ("ablation", r"\bablation(?:s)?\b"),
    ("benchmark", r"\bbenchmark(?:s|ed|ing)?\b"),
    ("fine-tune", r"\bfine-?tun(?:e|es|ed|ing)\b"),
    ("train", r"\btrain(?:s|ed|ing)?\b"),
    ("compare", r"\bcompar(?:e|es|ed|ing)\b"),
]
CUE_COMPILED = [(name, re.compile(pattern, re.I)) for name, pattern in CUE_PATTERNS]

TABLE_HEAD = re.compile(r"^\s*(?:table|tab\.)\s*\d*\b", re.I)
TABLE_INLINE = re.compile(r"\btable\s+\d+\b", re.I)
# 三个以上小数（如 75.1 72.0 61.9）视作表格/数字串。
NUMERIC_TABLE = re.compile(r"\b\d+(?:\.\d+)?\b")


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def subject_of(text: str, *, cue: bool = False) -> str:
    """返回 first_person / passive / third_party。

    cue=True 时只认第一人称或 `is used/evaluated/tested` 类被动；
    cue=False 时保留分类器的宽口径（含 integrated/incorporated）。
    """
    lowered = (text or "").lower()
    if FIRST_PERSON.search(lowered):
        return "first_person"
    passive = PASSIVE_REUSE if cue else PASSIVE_ANY
    if passive.search(lowered):
        return "passive"
    return "third_party"


def is_table_like(text: str) -> bool:
    text = text or ""
    if TABLE_HEAD.match(text):
        return True
    if TABLE_INLINE.search(text[:80]):
        return True
    if text.count("|") >= 2:
        return True
    # 数字串：>=6 个数字 token，且数字字符占比高。
    digits = NUMERIC_TABLE.findall(text)
    if len(digits) >= 6 and len(re.findall(r"\d", text)) / max(1, len(text)) >= 0.15:
        return True
    return False


def alias_windows(
    text: str, aliases: Iterable[str], *, radius: int = 120
) -> List[Tuple[str, str, int, int]]:
    """返回 (window, prefix_before_alias, start, end) 列表。"""
    text = normalize(text)
    out: List[Tuple[str, str, int, int]] = []
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text, re.I):
            start = max(0, match.start() - radius)
            end = min(len(text), match.end() + radius)
            out.append((text[start:end], text[start : match.start()], match.start(), match.end()))
    return out


def cue_hits_in(window: str) -> List[str]:
    hits: List[str] = []
    for name, pattern in CUE_COMPILED:
        if pattern.search(window) and name not in hits:
            hits.append(name)
    return hits


def analyze_contexts(
    contexts: Iterable[str], aliases: Iterable[str], *, radius: int = 120
) -> Dict[str, Any]:
    """采样与分类共用的 cue 汇总。

    返回 alias_in_context / cue_hits / cue_score / cue_ok / cue_subject /
    first_person / passive / in_list_context / table_like。
    """
    contexts = [c for c in (contexts or []) if c]
    aliases = [a for a in aliases if a]
    alias_in_context = False
    cue_hits: List[str] = []
    in_list_context = False
    table_like = False
    first_person = False
    passive = False
    cue_ok = False

    for context in contexts:
        text = normalize(context)
        lowered = text.lower()
        if any(alias.lower() in lowered for alias in aliases):
            alias_in_context = True
        if is_table_like(text):
            table_like = True
        windows = alias_windows(context, aliases, radius=radius)
        for window, prefix, _start, _end in windows:
            if LIST_MARKER.search(prefix):
                in_list_context = True
            hits = cue_hits_in(window)
            for hit in hits:
                if hit not in cue_hits:
                    cue_hits.append(hit)
            subject = subject_of(window, cue=True)
            if subject == "first_person":
                first_person = True
            elif subject == "passive":
                passive = True
            # 有方向性词 + 第一人称/合格被动，才算 positive cue。
            if hits and subject in ("first_person", "passive"):
                cue_ok = True

    cue_subject = (
        "first_person" if first_person else ("passive" if passive else "third_party")
    )
    cue_score = len(cue_hits) + (1 if first_person and cue_hits else 0)
    return {
        "alias_in_context": alias_in_context,
        "cue_hits": cue_hits,
        "cue_score": cue_score,
        "cue_ok": cue_ok,
        "cue_subject": cue_subject,
        "first_person": first_person,
        "passive": passive,
        "in_list_context": in_list_context,
        "table_like": table_like,
    }
