"""最小规则分类器：impact_type + polarity。

Phase 0 只要求判对 fixture 这一条（TP-Link 的 “we choose the LGESQL…”），
但规则写成通用形态，Phase 1 可以继续加信号。
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

import cues

from core.schema import ConfidenceLevel, ImpactType, Polarity


# 规则表：名字 -> 正则。顺序即优先级（负向最先）。
_RULES = {
    "negative": [
        r"\bdid not\b",
        r"\bdo not\b",
        r"\bdoes not\b",
        r"\bnot\s+(?:employ|use|adopt|include|utilize)\b",
        r"\b(?:is|are|was|were)\s+not\s+(?:used|employed|adopted|included)\b",
        r"\bfail(s|ed)?\b",
        r"\bworse than\b",
        r"\blower than\b",
        r"\binferior to\b",
        r"\blimitation(s)?\b",
        r"\blimited\b",
        r"\bcannot\b",
    ],
    "extension": [
        r"\bextend(s|ed)?\b",
        r"\bextension\b",
        r"\baugment(s|ed)?\b",
        r"\benhance(s|d)?\b",
        r"\bimprove(s|d)?\b",
        r"\bbuild(s|ing)? (up)?on\b",
        r"\bbuilt (up)?on\b",
        r"\bvariant of\b",
    ],
    "dataset": [
        r"\bdatasets?\b",
        r"\bbenchmarks?\b",
        r"\bcorpus\b",
        r"\bcorpora\b",
        r"\bdata ?sets?\b",
        r"\b(?:the|this|our)\s+resources?\b",
        r"\bresource (?:for|of)\b",
    ],
    "model": [
        r"\bmodel\b",
        r"\bcheckpoint\b",
        r"\bpre-?trained (language )?model\b",
    ],
    "baseline": [
        r"\bbaseline\b",
        r"\bcompare(s|d)?\b",
        r"\bcomparison\b",
        r"\boutperform(s|ed)?\b",
        r"\bsurpass(es|ed)?\b",
    ],
    "positive_eval": [
        r"\beffective\b",
        r"\bpromising\b",
        r"\bstrong\b",
        r"\bstate-of-the-art\b",
        r"\bsota\b",
        r"\bexcellent\b",
        r"\bsuccessful\b",
        r"\bworks well\b",
    ],
    "adoption": [
        r"\bwe (choose|use|adopt|employ|integrate|incorporate|take)\b",
        r"\b(using|based on|built on|built upon)\b",
        r"\bas the downstream\b",
        r"\bdownstream model\b",
    ],
}

_POSITIVE_IMPACTS = {
    ImpactType.method_adoption,
    ImpactType.method_extension,
    ImpactType.dataset_or_resource_reuse,
    ImpactType.model_reuse,
    ImpactType.positive_evaluation,
}


def _matches(patterns: Iterable[str], text: str) -> List[str]:
    hits = []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            hits.append(match.group(0))
    return hits


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip()).lower()


def _sentences(text: str) -> List[str]:
    parts = re.split(r"(?<=[.!?。！？])\s+", text or "")
    return [p for p in parts if p.strip()] or [text or ""]


# ---------------------------------------------------------------------------
# v2.7 marker-aware anchor
# ---------------------------------------------------------------------------

_YEAR_IN_MARKER = re.compile(r"\b((?:19|20)\d{2})([a-z]?)\b")
_SURNAME_IN_MARKER = re.compile(r"[A-Z][A-Za-z'’\-]{1,30}")


def _parse_numeric_marker_group(group: str) -> List[int]:
    """``[21]`` / ``[9, 10]`` / ``[8–10]`` -> 数字列表。"""
    body = str(group or "").strip("[] ")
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


def marker_spans(text: str, marker: str) -> List[Tuple[int, int]]:
    """返回 quote 中目标 marker 的位置。

    数字 marker 容忍 ``[ 21 ]`` / ``[9, 10]`` / ``[8–10]`` 形式；
    作者-年份 marker 只要求“姓 … 年”在 50 字符内共现。
    """
    text = text or ""
    marker = str(marker or "").strip()
    if not text or not marker:
        return []
    spans: List[Tuple[int, int]] = []
    numeric = re.fullmatch(r"\[?\s*(\d{1,4})\s*\]?", marker)
    if numeric:
        wanted = int(numeric.group(1))
        for match in re.finditer(r"\[\s*[0-9][0-9\s,;\-–—]*\]", text):
            if wanted in _parse_numeric_marker_group(match.group(0)):
                spans.append((match.start(), match.end()))
        return spans

    year_match = _YEAR_IN_MARKER.search(marker)
    surnames = [item for item in _SURNAME_IN_MARKER.findall(marker) if len(item) >= 2]
    if year_match and surnames:
        year = year_match.group(1)
        for surname in surnames:
            if surname.lower() in {"et", "al", "and"}:
                continue
            pattern = re.compile(
                rf"\b{re.escape(surname)}\b[^;]{{0,50}}?\(?\b{year}[a-z]?\b\)?",
                re.I,
            )
            for match in pattern.finditer(text):
                spans.append((match.start(), match.end()))
        return spans

    if marker.lower() in text.lower():
        start = text.lower().find(marker.lower())
        spans.append((start, start + len(marker)))
    return spans


def _resolve_anchor_source(
    quote_text: str,
    aliases: Iterable[str],
    *,
    marker: str = "",
    target_ref_id: str = "",
    anchor_source: str = "",
) -> str:
    """返回 marker / alias / weak_context。

    marker 必须同时满足：调用方给了 target_ref_id 或 anchor_source=marker，
    且 quote 里确实出现了该 marker。这样不会把“别的文献的 [21]”当成目标。
    """
    text = quote_text or ""
    alias_present = any(
        alias and alias.lower() in text.lower() for alias in aliases
    )
    source = str(anchor_source or "").strip().lower()
    if source in ("weak_context", "none", "weak"):
        return "weak_context"
    spans = marker_spans(text, marker) if marker else []
    marker_is_target = bool(spans) and (
        source == "marker" or bool(str(target_ref_id or "").strip())
    )
    if source == "marker" and marker_is_target:
        return "marker"
    if source == "alias":
        return "alias" if alias_present else "weak_context"
    if marker_is_target:
        return "marker"
    if alias_present:
        return "alias"
    return "weak_context"


def _target_sentence(text: str, aliases: List[str], marker: str = "") -> str:
    for sentence in _sentences(text):
        lowered = sentence.lower()
        if any(alias.lower() in lowered for alias in aliases if alias):
            return sentence
    if marker:
        for sentence in _sentences(text):
            if marker_spans(sentence, marker):
                return sentence
    return text or ""


_DATASET_KINDS = {"dataset", "benchmark", "resource", "数据集", "评测基准", "数据/基准"}


# v1.0.1：cue 动词的主语守卫。
# 与采样共用 cues.subject_of 的 first_person / passive 口径，另外区分：
# - target_subject：目标自己作 cue 的主语（"F5-TTS extends this idea"）；
# - none：找不到 cue 动词或找不到主语。
# 目标作主语不代表施引论文采用/扩展了目标，不能直接算 positive。
_SUBJECT_CUE_VERB = re.compile(
    r"(?<![\w-])(?:use[sd]?|using|adopt(?:s|ed|ing)?|employ(?:s|ed|ing)?|"
    r"integrat(?:e|es|ed|ing)|incorporat(?:e|es|ed|ing)|leverag(?:e|es|ed|ing)|"
    r"utili[sz](?:e|es|ed|ing)|choos(?:e|es|ing)|chose|chosen|select(?:s|ed|ing)?|"
    r"extend(?:s|ed|ing)?|improv(?:e|es|ed|ing)|enhanc(?:e|es|ed|ing)|"
    r"augment(?:s|ed|ing)?|generali[sz](?:e|es|ed|ing)|"
    r"build(?:s|ing)?\s+(?:up\s+)?on|built\s+(?:up\s+)?on|"
    r"evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)?|experiment(?:s|ed|ing)?|"
    r"ablation(?:s)?|benchmark(?:s|ed|ing)?|fine-?tun(?:e|es|ed|ing)|"
    r"train(?:s|ed|ing)?|compar(?:e|es|ed|ing))(?![\w-])",
    re.I,
)
_SUBJECT_FIRST_PERSON = re.compile(
    r"\b(?:we|our|ours|us|this\s+paper|this\s+work|the\s+present\s+study)\b",
    re.I,
)
_PASSIVE_TAIL = re.compile(
    r"(?:is|are|was|were|has\s+been|have\s+been|been)\s+$", re.I
)
_PASSIVE_VERB = re.compile(
    r"\b(?:used|evaluated|tested|benchmarked|fine-?tuned|trained|adopted|"
    r"employed|integrated|incorporated|leveraged|applied)\b",
    re.I,
)


def _clause_before(text: str, pos: int) -> str:
    start = 0
    for match in re.finditer(r"[.;!?]\s+", text[:pos]):
        start = match.end()
    return text[start:pos]


def subject_of_cue(
    text: str, aliases: Iterable[str], *, radius: int = 120
) -> str:
    """判断离目标别名最近的 cue 动词由谁作主语。

    返回 first_person / passive / target_subject / third_party / none。
    目标别名之前或之后 120 字符内没有 cue 动词时返回 none。
    """
    lowered = (text or "").lower()
    alias_spans: List[tuple] = []
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias.lower()), lowered):
            alias_spans.append((match.start(), match.end()))
    if not alias_spans:
        return "none"
    verbs = [
        (match.start(), match.end(), match.group(0))
        for match in _SUBJECT_CUE_VERB.finditer(lowered)
    ]
    if not verbs:
        return "none"

    best = None  # (distance, verb_start, verb_end, alias_start, alias_end)
    for a_start, a_end in alias_spans:
        for v_start, v_end, _word in verbs:
            if v_start >= a_end:
                distance = v_start - a_end
            elif v_end <= a_start:
                distance = a_start - v_end
            else:
                distance = 0
            if distance <= radius and (best is None or distance < best[0]):
                best = (distance, v_start, v_end, a_start, a_end)
    if best is None:
        return "none"

    _distance, v_start, v_end, _a_start, a_end = best
    if v_start >= a_end:
        # 别名在 cue 动词之前：目标可能是主语或被动受事。
        between = lowered[a_end:v_start]
        if _PASSIVE_TAIL.search(between) and _PASSIVE_VERB.search(
            lowered[v_start:v_end]
        ):
            return "passive"
        clause = _clause_before(lowered, v_start)
        if _SUBJECT_FIRST_PERSON.search(clause):
            return "first_person"
        return "target_subject"

    # cue 动词在别名之前：看动词前的主语。
    clause = _clause_before(lowered, v_start)
    if _SUBJECT_FIRST_PERSON.search(clause):
        return "first_person"
    if _PASSIVE_TAIL.search(clause):
        return "passive"
    return "third_party"


# v0.3.1：baseline 优先。出现这些短语时，即使同句有 SOTA/strong/outperform，
# 也不升级为 positive。
_BASELINE_CONTEXT = re.compile(
    r"(?<![\w-])(?:as\s+(?:the\s+)?(?:benchmark|baseline)|"
    r"benchmark\s+approaches?|baseline\s+models?|baselines?)(?![\w-])",
    re.I,
)


def _baseline_near_alias(sentence: str, aliases: Iterable[str]) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), sentence, re.I):
            window = sentence[max(0, match.start() - 220) : match.end() + 220]
            if _BASELINE_CONTEXT.search(window):
                return True
    return False


# v0.3.1：数据集使用模式。不再要求 dataset/benchmark/corpus 紧挨别名。
_DATASET_ACTIVITY = re.compile(
    r"\b(?:evaluat|test|experiment|ablation|benchmark|fine-?tun|train)\w*\b"
    r"[^.;:!?]{0,90}?\bon\b[^.;:!?]{0,40}$",
    re.I,
)
_IMPROVE_VERB = re.compile(r"\b(?:improv|gain|increase|boost)\w*\b", re.I)
_BY_GAIN = re.compile(r"^\s*(?:by|with)\s*\+?\s*\d", re.I)
_ON_ALIAS = re.compile(r"\bon\s*$", re.I)

# v0.6.1：资源子类型与负向结果守卫。
_CODE_REUSE = re.compile(
    r"\b(?:official|source|released|public)\s+code\b|\bcodebase\b|"
    r"\bgithub\b|\brepositor(?:y|ies)\b|\bimplementation\s+(?:is\s+)?based\s+on\b|"
    r"\bbased\s+on\s+the\s+official\s+code\b",
    re.I,
)
_MODEL_RESOURCE = re.compile(
    r"\b(?:checkpoint|pre-?trained\s+(?:language\s+)?model|model\s+zoo|"
    r"pre-?trained\s+weights|weights)\b",
    re.I,
)
_NEGATIVE_RESULT = re.compile(
    r"\b(?:worse|drops?|dropped|decreas(?:e|es|ed|ing)|degrad(?:e|es|ed|ing)|"
    r"lower|underperform(?:s|ed|ing)?|fails?|failed|not\s+improve|"
    r"no\s+improvement|negative)\b",
    re.I,
)
_POSITIVE_RESULT = re.compile(
    r"\b(?:improv(?:e|es|ed|ing)|gain(?:s|ed)?|increas(?:e|es|ed|ing)|"
    r"boost(?:s|ed)?|higher|better|outperform(?:s|ed)?)\b",
    re.I,
)
# v2.7：positive_evaluation 只认定性评价词；按 SPEC 收紧到
# effective / strong / promising / superior（successful 作为近义词保留）。
_QUAL_EVAL = re.compile(
    r"\b(?:effective|strong|promising|superior|successful)\b",
    re.I,
)


def _result_near_alias(
    text: str, aliases: Iterable[str], pattern: re.Pattern, *, before: int = 220, after: int = 220
) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text or "", re.I):
            window = (text or "")[max(0, match.start() - before) : match.end() + after]
            if pattern.search(window):
                return True
    return False


def _resource_kind_for(quote: str, *, work_kind: str) -> str:
    if _CODE_REUSE.search(quote or ""):
        return "code"
    if _MODEL_RESOURCE.search(quote or ""):
        return "model"
    if (work_kind or "").strip().lower() in _DATASET_KINDS:
        return "dataset"
    return "na"


def _dataset_use_near_alias(sentence: str, aliases: Iterable[str]) -> bool:
    """evaluate/test/experiment/ablation/benchmark/fine-tune on <alias>，
    或 improves ... <alias> by +x / on <alias> by +x。"""
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), sentence, re.I):
            prefix = sentence[max(0, match.start() - 200) : match.start()]
            suffix = sentence[match.end() : match.end() + 50]
            if _DATASET_ACTIVITY.search(prefix):
                return True
            if _IMPROVE_VERB.search(prefix) and _BY_GAIN.match(suffix):
                return True
            if _ON_ALIAS.search(prefix[-20:]) and _BY_GAIN.match(suffix):
                return True
    return False


# v1.0.1：`evaluate/test/experiment/ablation/benchmark ... on <alias>`。
# 允许中间出现 "et al. (2011) and ..." 这类引用与并列；窗口固定 80 字符。
_EVAL_ON_ALIAS = re.compile(
    r"(?<![\w-])(?:evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)?|"
    r"experiment(?:s|ed|ing)?|ablation(?:s)?|benchmark(?:s|ed|ing)?)"
    r"(?![\w-]).{0,80}?\bon\b.{0,80}$",
    re.I | re.S,
)


def _evaluate_on_alias(
    text: str, aliases: Iterable[str], *, window: int = 80
) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text or "", re.I):
            prefix = (text or "")[max(0, match.start() - window) : match.start()]
            if _EVAL_ON_ALIAS.search(prefix):
                return True
    return False


# v1.0.1：`selected/chose/choose/adopt <alias>`（主动）或
# `<alias> is selected/chosen/adopted`（被动）。窗口 80 字符。
_ADOPT_VERB = re.compile(
    r"(?<![\w-])(?:select(?:s|ed|ing)?|choos(?:e|es|ing)|chose|chosen|"
    r"adopt(?:s|ed|ing)?)(?![\w-])",
    re.I,
)
_PASSIVE_ADOPT = re.compile(
    r"\b(?:is|are|was|were|has\s+been|have\s+been|been)\s+"
    r"(?:selected|chosen|adopted)\b",
    re.I,
)


def _adopt_near_alias(
    text: str, aliases: Iterable[str], *, window: int = 80
) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text or "", re.I):
            prefix = (text or "")[max(0, match.start() - window) : match.start()]
            suffix = (text or "")[match.end() : match.end() + 60]
            if _ADOPT_VERB.search(prefix) or _PASSIVE_ADOPT.search(suffix):
                return True
    return False


_DEFAULT_OFF_TOPIC_KEYWORDS = (
    "accounting",
    "sustainability",
    "audit",
    "medicine",
    "medical",
    "clinical",
    "chemistry",
    "chemical",
    "finance",
    "financial",
    "economics",
    "economic",
    "agriculture",
    "environmental",
    "geology",
    "law",
)


def _norm_keyword(text: str) -> str:
    return re.sub(r"[^a-z0-9一-鿿]+", " ", (text or "").lower()).strip()


def _keyword_hit(keyword: str, text: str) -> bool:
    kw = _norm_keyword(keyword)
    if not kw:
        return False
    return bool(re.search(r"\b" + re.escape(kw) + r"\b", _norm_keyword(text)))


def _off_topic_hits(
    citing_title: str,
    citing_venue: str,
    field_keywords: Iterable[str],
    off_topic_keywords: Iterable[str],
) -> List[str]:
    """领域不相关守卫：title+venue 与代表作领域词无重合，且命中无关领域词。"""
    field_keywords = [k for k in field_keywords or [] if k]
    if not field_keywords:
        return []
    text = f"{citing_title or ''} {citing_venue or ''}"
    if any(_keyword_hit(k, text) for k in field_keywords):
        return []
    off_topic = list(off_topic_keywords) if off_topic_keywords is not None else list(
        _DEFAULT_OFF_TOPIC_KEYWORDS
    )
    return [k for k in off_topic if _keyword_hit(k, text)]


_REUSE_VERB = re.compile(
    r"\b(use|uses|used|using|adopt|adopts|adopted|employ|employs|employed|"
    r"evaluate|evaluates|evaluated|test|tests|tested|experiment|experiments|"
    r"compare|compares|compared|collect|collects|collected|"
    r"train|trains|trained)\b",
    re.I,
)


def _reuse_near_alias(
    text: str, aliases: Iterable[str], *, before: int = 500, after: int = 220
) -> bool:
    """使用/评测动词必须出现在目标别名附近，避免把 evaluation 名词当复用。"""
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text, re.I):
            window = text[max(0, match.start() - before) : match.end() + after]
            if _REUSE_VERB.search(window):
                return True
    return False


# v2.7：`prompts from / examples from / data from <alias>`。
_FROM_ALIAS = re.compile(
    r"\b(?:prompts?|examples?|data|samples?|questions?|instances?|"
    r"instructions?|dialogues?|utterances?)\s+from\s*$",
    re.I,
)


def _from_alias(sentence: str, aliases: Iterable[str], *, window: int = 140) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), sentence, re.I):
            prefix = sentence[max(0, match.start() - window) : match.start()]
            if _FROM_ALIAS.search(prefix):
                return True
    return False


# v2.7：`our study incorporates/includes <...> <alias>`（第一人称）。
_INCORPORATE_VERB = re.compile(
    r"(?<![\w-])(?:incorporat(?:e|es|ed|ing)|includes?|included|including|"
    r"comprises?|comprised|draws?\s+(?:on|from))(?![\w-])",
    re.I,
)
_FIRST_PERSON_TOKEN = re.compile(
    r"\b(?:we|our|ours|us|this\s+paper|this\s+study|the\s+present\s+study)\b",
    re.I,
)


def _incorporate_near_alias(
    text: str, aliases: Iterable[str], *, before: int = 520
) -> bool:
    """`incorporates/includes/uses ... <alias>`，但主语必须是本文。"""
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text, re.I):
            prefix = text[max(0, match.start() - before) : match.start()]
            verbs = list(_INCORPORATE_VERB.finditer(prefix))
            if not verbs:
                continue
            verb = verbs[-1]
            clause_start = max(
                0,
                prefix.rfind(".", 0, verb.start()) + 1,
                prefix.rfind(";", 0, verb.start()) + 1,
            )
            if _FIRST_PERSON_TOKEN.search(prefix[clause_start : verb.start()]):
                return True
    return False


# v2.7：`fine-tune / adapt <alias>` -> method adoption。
_FINETUNE_ADAPT = re.compile(
    r"(?<![\w-])(?:fine-?tun(?:e|es|ed|ing)|"
    r"post-?train(?:s|ed|ing)?|adapt(?:s|ed|ing)?)(?![\w-])",
    re.I,
)


def _finetune_near_alias(
    text: str, aliases: Iterable[str], *, window: int = 150
) -> bool:
    for alias in aliases:
        if not alias:
            continue
        for match in re.finditer(re.escape(alias), text, re.I):
            prefix = text[max(0, match.start() - window) : match.start()]
            if _FINETUNE_ADAPT.search(prefix):
                return True
    return False


_MARKER_DATASET_ACTIVITY = re.compile(
    r"(?<![\w-])(?:evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)?|"
    r"experiment(?:s|ed|ing)?|ablation(?:s)?|benchmark(?:s|ed|ing)?|"
    r"train(?:s|ed|ing)?|fine-?tun(?:e|es|ed|ing))"
    r"(?![\w-]).{0,240}?\bon\b.{0,260}$",
    re.I | re.S,
)


def _marker_reuse_pattern(text: str, spans: Iterable[Tuple[int, int]]) -> bool:
    """`experiments on <...> [21]` / `evaluated on <...> (Zheng 2015)`。"""
    for start, _end in spans:
        prefix = (text or "")[:start][-360:]
        if _MARKER_DATASET_ACTIVITY.search(prefix):
            return True
    return False


def _classify_impl(
    quote_text: str,
    *,
    work_aliases: List[str],
    citing_authors: Iterable[str] = (),
    work_authors: Iterable[str] = (),
    work_kind: str = "",
    citing_title: str = "",
    citing_venue: str = "",
    field_keywords: Iterable[str] = (),
    off_topic_keywords: Iterable[str] = None,
    marker_anchor: bool = False,
    marker: str = "",
) -> Dict[str, Any]:
    """规则实现；``classify`` 负责补 ``anchor_source``。"""
    text = (quote_text or "").lower()
    sentence = _target_sentence(
        quote_text, work_aliases, marker=marker if marker_anchor else ""
    )
    lowered_sentence = sentence.lower()
    signals: List[str] = []
    # v1.0.1：主语按整段 quote 里离别名最近的 cue 动词判断。
    # 不按 target sentence 判断，避免 "Hao et al. (2011)" 被句号切碎后
    # 丢掉前面的 "We evaluate ... on"。
    subject = subject_of_cue(quote_text, work_aliases)
    is_dataset_work = (work_kind or "").strip().lower() in _DATASET_KINDS

    # 1) 自引：引用者与代表作作者名单有重合。
    citing_set = {_norm_name(x) for x in citing_authors if _norm_name(x)}
    work_set = {_norm_name(x) for x in work_authors if _norm_name(x)}
    if citing_set & work_set:
        return {
            "impact_type": ImpactType.self_citation,
            "polarity": Polarity.neutral,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": ["author_overlap:" + ", ".join(sorted(citing_set & work_set))],
            "rule_id": "phase0.rule.v1:self_citation",
            "rationale": "引用者与代表作作者名单重合，按自引处理。",
            "subject": subject,
        }

    # 1.5) 守卫：quote 里既没有目标别名、也没有指向目标的 marker 时，
    #      任何方向性规则都不应擅自判性质。
    alias_present = any(alias.lower() in text for alias in work_aliases if alias)
    if not alias_present and not marker_anchor:
        generic_background = bool(
            re.search(
                r"\b(?:previous|prior|existing|recent)\s+"
                r"(?:work|works|studies|methods|approaches)\b|"
                r"\bsurvey\b|\brelated work\b",
                text,
            )
        )
        return {
            "impact_type": (
                ImpactType.background_mention if generic_background else ImpactType.other
            ),
            "polarity": Polarity.neutral if generic_background else Polarity.unclear,
            "evidence_confidence": ConfidenceLevel.low,
            "signal_refs": ["no_target_alias"],
            "rule_id": "phase1.rule.v2:no_alias_guard",
            "rationale": "quote 中没有目标别名，不判采用/扩展/评价。",
            "subject": subject,
        }

    # 1.8) 领域相关性守卫：领域完全不重合的施引论文单独标记，不直接算正向。
    off_topic = _off_topic_hits(
        citing_title, citing_venue, field_keywords, off_topic_keywords
    )
    if off_topic:
        signals.extend(["off_topic:" + k for k in off_topic])
        signals.append("field_keywords_missing")
        return {
            "impact_type": ImpactType.off_topic_citation,
            "polarity": Polarity.unclear,
            "evidence_confidence": ConfidenceLevel.low,
            "signal_refs": signals,
            "rule_id": "phase2a1.rule.v1:off_topic_citation",
            "rationale": (
                "施引论文 title/venue 与代表作领域关键词无重合，且命中无关领域词（"
                + "、".join(off_topic)
                + "）；保留证据行，但不计入正向，转人工复核。"
            ),
            "subject": subject,
            "needs_review": True,
        }

    # 2) 负向优先：否定/失败/局限。
    negative_hits = _matches(_RULES["negative"], lowered_sentence)
    if negative_hits:
        positive_hits = _matches(_RULES["positive_eval"] + _RULES["adoption"], lowered_sentence)
        signals.extend(negative_hits)
        polarity = Polarity.mixed if positive_hits else Polarity.negative
        return {
            "impact_type": ImpactType.negative_critique,
            "polarity": polarity,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase0.rule.v1:negative_critique",
            "rationale": "检测到否定/失败/局限线索，按负向批评处理。",
            "subject": subject,
        }

    # 2.4) v0.6.1 代码复用：数据集类工作的官方代码被复用。
    #      必须先于 baseline：GitHub URL 里的 "WebSRC-Baseline" 会误触 baseline 正则。
    if is_dataset_work and _result_near_alias(
        sentence, work_aliases, _CODE_REUSE, before=260, after=220
    ):
        signals.append("code_reuse")
        return {
            "impact_type": ImpactType.dataset_or_resource_reuse,
            "polarity": Polarity.positive,
            "resource_kind": "code",
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase3.3.rule.v1:code_reuse",
            "rationale": "目标数据集/基准的官方代码被复用；按资源复用记录，资源子类型为 code。",
            "subject": subject,
        }

    # 2.5) baseline 优先：`as the benchmark / baseline models / benchmark approaches`
    #      出现在别名附近时，即使同句有 SOTA/strong/outperform，也按 baseline 处理。
    if _baseline_near_alias(quote_text, work_aliases):
        baseline_signals = ["baseline_context"]
        if _matches(_RULES["positive_eval"], lowered_sentence):
            baseline_signals.append("positive_word_overridden")
        if re.search(r"\boutperform", lowered_sentence):
            baseline_signals.append("outperform_overridden")
        return {
            "impact_type": ImpactType.baseline_comparison,
            "polarity": Polarity.neutral,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": baseline_signals,
            "rule_id": "phase2a1.rule.v1:baseline_priority",
            "rationale": (
                "目标被明确写作 benchmark / baseline；同句的 SOTA/strong/outperform "
                "不把 baseline 升级为正面评价。"
            ),
            "subject": subject,
        }

    # 2.7) v2.7：marker 指向目标时，marker 本身就是 anchor。
    #      `experiments on SEED [21]` 即使没有目标别名，也说明正文在使用目标数据集。
    if marker_anchor and marker:
        spans = marker_spans(quote_text, marker)
        if spans and _marker_reuse_pattern(quote_text, spans):
            negative_hit = bool(
                _result_near_alias(
                    sentence, work_aliases, _NEGATIVE_RESULT, before=240, after=200
                )
            ) if work_aliases else False
            signals.append("marker_anchor")
            signals.append("marker_reuse_pattern")
            if negative_hit:
                signals.append("negative_result_on_target")
            return {
                "impact_type": ImpactType.dataset_or_resource_reuse,
                "polarity": Polarity.neutral if negative_hit else Polarity.positive,
                "resource_kind": _resource_kind_for(sentence, work_kind=work_kind),
                "evidence_confidence": ConfidenceLevel.medium,
                "signal_refs": signals,
                "rule_id": "phaseE.rule.v2.7:marker_dataset_reuse",
                "rationale": (
                    "正文 marker 指向目标参考文献，且 marker 所在句是 "
                    "evaluated/tested/experiments on …；按 dataset_or_resource_reuse "
                    "记录，不要求 quote 里出现目标别名。"
                ),
                "subject": subject,
                "needs_review": negative_hit,
            }

    # 2.8) v2.7：marker-only quote 不走泛化的别名规则（"model" / "using"
    #      随处出现会误判）。只允许 marker 复用、定性评价，其余转人工复核。
    if marker_anchor and not alias_present:
        qualitative = _QUAL_EVAL.findall(lowered_sentence)
        if qualitative:
            signals.append("marker_anchor")
            signals.extend(qualitative)
            return {
                "impact_type": ImpactType.positive_evaluation,
                "polarity": Polarity.positive,
                "evidence_confidence": ConfidenceLevel.medium,
                "signal_refs": signals,
                "rule_id": "phaseE.rule.v2.7:marker_positive_evaluation",
                "rationale": (
                    "marker 指向目标，且 marker 所在句含 effective/strong/promising/"
                    "superior 类定性评价；按 positive_evaluation 记录。"
                ),
                "subject": subject,
            }
        return {
            "impact_type": ImpactType.other,
            "polarity": Polarity.unclear,
            "evidence_confidence": ConfidenceLevel.low,
            "signal_refs": signals + ["marker_anchor_no_direction"],
            "rule_id": "phaseE.rule.v2.7:marker_anchor_unclear",
            "rationale": (
                "marker 指向目标参考文献，但 quote 没有可判定的采用/复用/定性评价线索；"
                "不硬判 positive，转 needs_review。"
            ),
            "subject": subject,
            "needs_review": True,
        }

    # 3) 数据/资源复用。v0.3.1：识别 evaluate/test/ablation/benchmark/fine-tune
    #    on <alias> 与 improves ... <alias> by +x，不再要求 dataset 名词紧挨别名。
    dataset_use = bool(
        is_dataset_work
        and (
            _dataset_use_near_alias(sentence, work_aliases)
            or _evaluate_on_alias(quote_text, work_aliases)
        )
    )
    # v0.4.1：数据集类工作在正文里被第一人称 `we use <alias>` 使用时，
    # 也是资源复用，而不是方法采用（例如 "We use WebSRC [3], ..."）。
    # v2.7 守卫：目标自己作主语时（"SciEval uses the 10,704 items"）不是本文复用。
    dataset_reuse_verb = bool(
        is_dataset_work
        and _reuse_near_alias(lowered_sentence, work_aliases)
        and subject in ("first_person", "passive")
    )
    # v2.7：`prompts/examples/data from <alias>` 与
    #       `our study incorporates/includes ... <alias>`。
    dataset_from = bool(
        is_dataset_work and _from_alias(lowered_sentence, work_aliases)
    )
    dataset_incorporate = bool(
        is_dataset_work
        and _incorporate_near_alias(lowered_sentence, work_aliases)
        and subject in ("first_person", "none")
    )
    # v0.6.1：dataset/benchmark 名词只在数据集类工作里算复用线索；
    # 方法类工作句子里出现 "this dataset" 不能被判成数据集复用。
    dataset_hits = (
        _matches(_RULES["dataset"], lowered_sentence) if is_dataset_work else []
    )
    # v0.6.1：目标上报告的负向/正向结果本身也说明数据集被使用；
    # 避免 "e.g." 把句子切碎后丢失 use/evaluate 动词。
    negative_near = bool(
        is_dataset_work
        and _result_near_alias(
            sentence, work_aliases, _NEGATIVE_RESULT, before=240, after=200
        )
    )
    positive_near = bool(
        is_dataset_work
        and _result_near_alias(
            sentence, work_aliases, _POSITIVE_RESULT, before=240, after=200
        )
    )
    if (
        dataset_hits
        or dataset_use
        or dataset_reuse_verb
        or dataset_from
        or dataset_incorporate
        or negative_near
    ):
        signals.extend(dataset_hits)
        if dataset_use:
            signals.append("dataset_use_pattern")
        if dataset_reuse_verb:
            signals.append("dataset_reuse_verb")
        if dataset_from:
            signals.append("dataset_from_pattern")
        if dataset_incorporate:
            signals.append("dataset_incorporate_pattern")
        if subject == "third_party":
            signals.append("third_party")
        # “introduced/proposed the X dataset”是背景，不是复用。
        introduce_hit = bool(
            re.search(r"\b(introduc|propos|present|releas|construct)\w*\b", lowered_sentence)
        )
        reuse_near = _reuse_near_alias(lowered_sentence, work_aliases)
        reuse_close = _reuse_near_alias(
            lowered_sentence, work_aliases, before=120, after=120
        )
        # 第一人称/被动句里的 collect/use/evaluate 可以稍远；第三方句必须
        # 动词紧贴别名，避免把“benchmarks collected ... such as SciEval”判成复用。
        reuse_hit = (
            dataset_use
            or reuse_close
            or negative_near
            or dataset_from
            or dataset_incorporate
            or (reuse_near and subject in ("first_person", "passive"))
        )
        if is_dataset_work and introduce_hit and not reuse_hit:
            return {
                "impact_type": ImpactType.background_mention,
                "polarity": Polarity.neutral,
                "evidence_confidence": ConfidenceLevel.low,
                "signal_refs": signals + ["dataset_introduced_not_reused"],
                "rule_id": "phase1.rule.v2:dataset_introduced",
                "rationale": "只是介绍/提出目标数据集，没有使用或评测线索，按背景处理。",
                "subject": subject,
            }
        if is_dataset_work and not reuse_hit:
            return {
                "impact_type": ImpactType.background_mention,
                "polarity": Polarity.neutral,
                "evidence_confidence": ConfidenceLevel.low,
                "signal_refs": signals + ["dataset_mention_no_reuse"],
                "rule_id": "phase1.rule.v2:dataset_mention",
                "rationale": "提到目标数据集但没有使用/评测线索，按背景处理。",
                "subject": subject,
            }
        # v0.6.1：使用数据集但报告负向/下降结果，不升 clean positive。
        if negative_near:
            signals.append("negative_result_on_target")
            polarity = Polarity.mixed if positive_near else Polarity.neutral
        else:
            polarity = Polarity.positive
        resource_kind = _resource_kind_for(sentence, work_kind=work_kind)
        if dataset_use:
            rationale = (
                "在目标数据集/基准上做了评测、实验、消融或微调，"
                "或报告了在其上的性能提升；按 dataset_or_resource_reuse 记录。"
            )
        elif dataset_reuse_verb:
            rationale = (
                "数据集类工作被第一人称使用（we use <alias>），"
                "按数据/资源复用记录，而不是方法采用。"
            )
        elif dataset_from:
            rationale = (
                "正文明确说数据/样例/提示来自目标数据集（prompts/data from <alias>），"
                "按 dataset_or_resource_reuse 记录。"
            )
        elif dataset_incorporate:
            rationale = (
                "本文明确把目标数据集纳入（incorporates/includes … <alias>），"
                "按 dataset_or_resource_reuse 记录。"
            )
        else:
            rationale = "目标别名出现在 dataset/benchmark/corpus 语境中，按资源复用处理。"
        if negative_near:
            rationale += " 但目标上报告了负向/下降结果，按 neutral/mixed 记录，不算 clean positive。"
        return {
            "impact_type": ImpactType.dataset_or_resource_reuse,
            "polarity": polarity,
            "resource_kind": resource_kind,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase1.rule.v2:dataset_reuse",
            "rationale": rationale,
            "subject": subject,
        }

    # 4) 方法扩展。守卫：扩展线索必须落在目标别名附近，避免把
    #    “A, B, LGESQL, C ... further improved”这类列表句误判成扩展。
    extension_hits = _matches(_RULES["extension"], lowered_sentence)
    if extension_hits:
        direct = False
        for alias in work_aliases:
            if not alias:
                continue
            for match in re.finditer(re.escape(alias), lowered_sentence, re.I):
                window = lowered_sentence[max(0, match.start() - 80) : match.end() + 80]
                if any(re.search(pattern, window) for pattern in _RULES["extension"]):
                    direct = True
                    break
            if direct:
                break
        if direct:
            signals.extend(extension_hits)
            # v1.0.1 主语守卫：目标自己作主语时，这句在描述目标本身
            # （"F5-TTS ... extend this idea"），不是施引论文在扩展目标。
            if subject in ("target_subject", "none"):
                signals.append(
                    "target_subject_extension"
                    if subject == "target_subject"
                    else "subject_unknown_extension"
                )
                return {
                    "impact_type": ImpactType.background_mention,
                    "polarity": Polarity.neutral,
                    "evidence_confidence": ConfidenceLevel.low,
                    "signal_refs": signals,
                    "rule_id": "phase1.rule.v2:subject_guard_extension",
                    "rationale": (
                        "扩展线索的主语是目标自身（<alias> extends/improves ...），"
                        "或找不到 cue 动词主语；不是施引论文在扩展目标，"
                        "按背景处理，不算 positive。"
                    ),
                    "subject": subject,
                }
            return {
                "impact_type": ImpactType.method_extension,
                "polarity": Polarity.positive,
                "evidence_confidence": ConfidenceLevel.medium,
                "signal_refs": signals,
                "rule_id": "phase1.rule.v2:method_extension",
                "rationale": "扩展线索与目标别名相邻，按方法扩展处理。",
                "subject": subject,
            }

    # 5) 模型复用（先于泛化的 “we use” 采用规则）。
    model_hits = _matches(_RULES["model"], lowered_sentence)
    reuse_hits = _matches([r"\bwe (use|reuse|load|fine-?tune)\b", r"\busing\b"], lowered_sentence)
    if model_hits and reuse_hits:
        signals.extend(model_hits + reuse_hits)
        return {
            "impact_type": ImpactType.model_reuse,
            "polarity": Polarity.positive,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase0.rule.v1:model_reuse",
            "rationale": "检测到复用目标模型/checkpoint 的线索。",
            "subject": subject,
        }

    # 6) 基线对比。
    baseline_hits = _matches(_RULES["baseline"], lowered_sentence)
    if baseline_hits:
        signals.extend(baseline_hits)
        return {
            "impact_type": ImpactType.baseline_comparison,
            "polarity": Polarity.neutral,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase0.rule.v1:baseline_comparison",
            "rationale": "目标作为 baseline/对照出现，不自动算正向。",
            "subject": subject,
        }

    # 7) 显式正面评价。v0.6.1：只认定性评价词；SOTA/最高准确率/纯数字结果
    #    不算 positive_evaluation，按 baseline_comparison 处理。
    positive_hits = _matches(_RULES["positive_eval"], lowered_sentence)
    if positive_hits:
        signals.extend(positive_hits)
        qualitative_hits = _QUAL_EVAL.findall(lowered_sentence)
        if not qualitative_hits:
            signals.append("positive_word_without_qualitative_evaluation")
            return {
                "impact_type": ImpactType.baseline_comparison,
                "polarity": Polarity.neutral,
                "evidence_confidence": ConfidenceLevel.medium,
                "signal_refs": signals,
                "rule_id": "phase3.3.rule.v1:metric_result_not_positive",
                "rationale": (
                    "只有 SOTA/最好成绩等指标性表述，没有 effective/strong/promising "
                    "类定性评价；按 baseline_comparison / neutral 处理。"
                ),
                "subject": subject,
            }
        return {
            "impact_type": ImpactType.positive_evaluation,
            "polarity": Polarity.positive,
            "evidence_confidence": ConfidenceLevel.medium,
            "signal_refs": signals,
            "rule_id": "phase0.rule.v1:positive_evaluation",
            "rationale": "检测到 effective/strong/promising 等定性评价词。",
            "subject": subject,
        }

    # 8) 方法采用。
    adoption_hits = _matches(_RULES["adoption"], lowered_sentence)
    # v1.0.1：补 `selected/chose/choose/adopt <alias>`（±80 字符），
    # 覆盖 "We selected F5-TTS" 与 "adopts the RoPE ... used in F5-TTS"。
    adopt_alias = _adopt_near_alias(quote_text, work_aliases)
    # v2.7：补 `fine-tune / adapt <alias>`（方法采用）。
    finetune_alias = _finetune_near_alias(quote_text, work_aliases)
    if adoption_hits or adopt_alias or finetune_alias:
        signals.extend(adoption_hits)
        if adopt_alias:
            signals.append("adopt_alias_pattern")
        if finetune_alias:
            signals.append("finetune_alias_pattern")
        # v1.0.1 主语守卫：目标自己作主语时不算施引论文采用；
        # 找不到主语时也不升级为 positive。
        if subject == "target_subject":
            signals.append("target_subject_adoption")
            return {
                "impact_type": ImpactType.background_mention,
                "polarity": Polarity.neutral,
                "evidence_confidence": ConfidenceLevel.low,
                "signal_refs": signals,
                "rule_id": "phase1.rule.v2:target_subject_adoption",
                "rationale": (
                    "采用线索的主语是目标自身（<alias> uses/adopts ...），"
                    "不是施引论文采用目标；按背景处理，不算 positive。"
                ),
                "subject": subject,
            }
        if subject == "none":
            signals.append("subject_unknown")
            return {
                "impact_type": ImpactType.background_mention,
                "polarity": Polarity.neutral,
                "evidence_confidence": ConfidenceLevel.low,
                "signal_refs": signals,
                "rule_id": "phase1.rule.v2:subject_unknown",
                "rationale": "有采用线索但找不到 cue 动词主语；不判 positive。",
                "subject": subject,
            }
        if subject == "third_party":
            signals.append("third_party")
            return {
                "impact_type": ImpactType.third_party_adoption,
                "polarity": Polarity.positive,
                "evidence_confidence": ConfidenceLevel.medium,
                "signal_refs": signals,
                "rule_id": "phase1.rule.v2:third_party_adoption",
                "rationale": (
                    "检测到第三方工作采用目标；按 third_party_adoption 记录，"
                    "保留 positive 并标记 third_party。"
                ),
                "subject": subject,
            }
        rationale = "检测到第一人称/被动采用线索（we choose / selected / is adopted）。"
        return {
            "impact_type": ImpactType.method_adoption,
            "polarity": Polarity.positive,
            "evidence_confidence": ConfidenceLevel.high,
            "signal_refs": signals,
            "rule_id": "phase1.rule.v2:method_adoption",
            "rationale": rationale,
            "subject": subject,
        }

    # 8.5) v2.7：marker 是目标 anchor，但句子没有可判定的方向性线索。
    #      不硬判 positive，转人工复核（例如 F004 的 “good performance”）。
    if marker_anchor:
        return {
            "impact_type": ImpactType.other,
            "polarity": Polarity.unclear,
            "evidence_confidence": ConfidenceLevel.low,
            "signal_refs": signals + ["marker_anchor_no_direction"],
            "rule_id": "phaseE.rule.v2.7:marker_anchor_unclear",
            "rationale": (
                "marker 指向目标参考文献，但 quote 没有可判定的采用/复用/定性评价线索；"
                "不硬判 positive，转 needs_review。"
            ),
            "subject": subject,
            "needs_review": True,
        }

    # 9) 只提到别名，没有方向性线索。
    alias_hit = any(alias.lower() in text for alias in work_aliases if alias)
    if alias_hit:
        return {
            "impact_type": ImpactType.background_mention,
            "polarity": Polarity.neutral,
            "evidence_confidence": ConfidenceLevel.low,
            "signal_refs": ["alias_only"],
            "rule_id": "phase0.rule.v1:background",
            "rationale": "目标别名出现，但没有采用/扩展/评价等方向性线索。",
            "subject": subject,
        }

    return {
        "impact_type": ImpactType.other,
        "polarity": Polarity.unclear,
        "evidence_confidence": ConfidenceLevel.low,
        "signal_refs": [],
        "rule_id": "phase0.rule.v1:other",
        "rationale": "quote 中没有识别到目标别名。",
        "subject": subject,
    }


def classify(
    quote_text: str,
    *,
    work_aliases: List[str],
    citing_authors: Iterable[str] = (),
    work_authors: Iterable[str] = (),
    work_kind: str = "",
    citing_title: str = "",
    citing_venue: str = "",
    field_keywords: Iterable[str] = (),
    off_topic_keywords: Iterable[str] = None,
    target_ref_id: str = "",
    marker: str = "",
    anchor_source: str = "",
) -> Dict[str, Any]:
    """返回 impact_type / polarity / 置信度 / 信号 / 理由 / anchor_source。

    v2.7 marker-aware：
    - quote 里没有目标别名，但 marker 指向 ``target_ref_id`` → ``anchor_source=marker``；
    - 只有别名、没有 marker → ``anchor_source=alias``；
    - 两者都没有 → ``anchor_source=weak_context``，任何规则都不判 positive。
    """
    final_source = _resolve_anchor_source(
        quote_text,
        work_aliases,
        marker=marker,
        target_ref_id=target_ref_id,
        anchor_source=anchor_source,
    )
    result = _classify_impl(
        quote_text,
        work_aliases=work_aliases,
        citing_authors=citing_authors,
        work_authors=work_authors,
        work_kind=work_kind,
        citing_title=citing_title,
        citing_venue=citing_venue,
        field_keywords=field_keywords,
        off_topic_keywords=off_topic_keywords,
        marker_anchor=(final_source == "marker"),
        marker=marker,
    )
    result["anchor_source"] = final_source
    signals = list(result.get("signal_refs") or [])
    if final_source == "marker":
        if "marker_anchor" not in signals:
            signals.append("marker_anchor")
    elif final_source == "weak_context":
        signals.append("weak_context")
    result["signal_refs"] = signals
    if final_source != "marker":
        result.pop("marker_anchor", None)
    if final_source == "weak_context":
        result["needs_review"] = True
        if result.get("polarity") == Polarity.positive:
            result["polarity"] = Polarity.unclear
            result["positive_suppressed"] = True
    return result
