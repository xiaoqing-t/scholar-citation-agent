"""Phase 0 合同层：枚举、dataclass 与 validate()。

设计要点（对应 SPEC v0.2）：
- impact_type / polarity / text_status 三轴拆开，class 不再是独立字段；
- EvidenceRow 用 record_kind 区分 evidence 与 citation_only；
- confidence 拆成 evidence_confidence 与 identity_confidence；
- 正向结论的硬不变量：至少一条 quote 的 location_status 是全文精确/模糊定位。
"""

from __future__ import annotations

from dataclasses import dataclass, field, is_dataclass, fields
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple


class ValidationError(ValueError):
    """schema 校验失败。"""


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class ImpactType(str, Enum):
    method_adoption = "method_adoption"
    # v1.0.1：第三方工作（不是施引论文自己）采用目标。保留 positive，
    # 但用独立类型标出主语，避免和第一人称采用混在一起。
    third_party_adoption = "third_party_adoption"
    method_extension = "method_extension"
    dataset_or_resource_reuse = "dataset_or_resource_reuse"
    model_reuse = "model_reuse"
    positive_evaluation = "positive_evaluation"
    baseline_comparison = "baseline_comparison"
    background_mention = "background_mention"
    off_topic_citation = "off_topic_citation"
    negative_critique = "negative_critique"
    self_citation = "self_citation"
    other = "other"


class Polarity(str, Enum):
    positive = "positive"
    mixed = "mixed"
    neutral = "neutral"
    negative = "negative"
    unclear = "unclear"


class TextStatus(str, Enum):
    fulltext_located = "fulltext_located"
    fulltext_not_located = "fulltext_not_located"
    context_only = "context_only"
    reference_only = "reference_only"
    no_context_no_fulltext = "no_context_no_fulltext"


class LocationStatus(str, Enum):
    fulltext_exact = "fulltext_exact"
    fulltext_fuzzy = "fulltext_fuzzy"
    context_only = "context_only"
    reference_only = "reference_only"
    not_located = "not_located"


class LocationType(str, Enum):
    abstract = "abstract"
    body = "body"
    table = "table"
    caption = "caption"
    footnote = "footnote"
    reference = "reference"
    other = "other"


class RecordKind(str, Enum):
    evidence = "evidence"
    citation_only = "citation_only"


class IdentityStatus(str, Enum):
    verified_manual = "verified_manual"
    verified = "verified"
    partial = "partial"
    openalex_only = "openalex_only"
    s2_only = "s2_only"
    unverified = "unverified"


class ConfidenceLevel(str, Enum):
    high = "high"
    medium = "medium"
    low = "low"


class JudgmentStatus(str, Enum):
    accepted = "accepted"
    rejected = "rejected"
    needs_review = "needs_review"


class Stratum(str, Enum):
    prestige = "prestige"
    cue_context = "cue_context"
    coverage = "coverage"
    random = "random"
    # Phase 1 legacy：保留旧值，Phase 2a 不再产生。
    context = "context"


class ScreenStatus(str, Enum):
    in_frame = "in_frame"
    excluded = "excluded"
    unreachable = "unreachable"
    selected = "selected"
    deep_read = "deep_read"
    evidence_created = "evidence_created"


class OaStatus(str, Enum):
    oa = "oa"
    closed = "closed"
    unknown = "unknown"


# ---------------------------------------------------------------------------
# 序列化辅助
# ---------------------------------------------------------------------------

def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {f.name: _jsonable(getattr(value, f.name)) for f in fields(value)}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


class _DictMixin:
    def to_dict(self) -> Dict[str, Any]:
        return _jsonable(self)


def _as_enum(enum_cls, value, default=None):
    """把字符串/枚举统一成枚举；非法值原样返回，交给 validate 报错。"""
    if value is None:
        return default
    if isinstance(value, enum_cls):
        return value
    try:
        return enum_cls(value)
    except (ValueError, TypeError):
        return value


# ---------------------------------------------------------------------------
# 嵌套结构
# ---------------------------------------------------------------------------

@dataclass
class Quote(_DictMixin):
    quote_id: str
    text: str
    span: Tuple[int, int]
    location_status: LocationStatus
    location_type: LocationType
    section: str
    page: Optional[int] = None
    block_id: str = ""
    matched_by: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "Quote":
        span = d.get("span") or (0, 0)
        if isinstance(span, list):
            span = tuple(span)
        return cls(
            quote_id=d.get("quote_id", ""),
            text=d.get("text", ""),
            span=span,
            location_status=_as_enum(LocationStatus, d.get("location_status")),
            location_type=_as_enum(LocationType, d.get("location_type")),
            section=d.get("section", ""),
            page=d.get("page"),
            block_id=d.get("block_id", ""),
            matched_by=d.get("matched_by", ""),
        )


@dataclass
class VersionRead(_DictMixin):
    url: str
    format: str
    fetched_at: str
    content_sha256: str = ""
    status: Optional[int] = None

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "VersionRead":
        return cls(
            url=d.get("url", ""),
            format=d.get("format", ""),
            fetched_at=d.get("fetched_at", ""),
            content_sha256=d.get("content_sha256", ""),
            status=d.get("status"),
        )


@dataclass
class NatureJudgment(_DictMixin):
    impact_type: ImpactType
    polarity: Polarity
    quote_id: str
    span: Tuple[int, int]
    signal_refs: List[str] = field(default_factory=list)
    rule_id: str = ""
    model_version: str = ""
    judged_by: str = "rule"
    evidence_confidence: ConfidenceLevel = ConfidenceLevel.medium
    status: JudgmentStatus = JudgmentStatus.accepted
    rationale: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "NatureJudgment":
        span = d.get("span") or (0, 0)
        if isinstance(span, list):
            span = tuple(span)
        return cls(
            impact_type=_as_enum(ImpactType, d.get("impact_type")),
            polarity=_as_enum(Polarity, d.get("polarity")),
            quote_id=d.get("quote_id", ""),
            span=span,
            signal_refs=list(d.get("signal_refs") or []),
            rule_id=d.get("rule_id", ""),
            model_version=d.get("model_version", ""),
            judged_by=d.get("judged_by", "rule"),
            evidence_confidence=_as_enum(
                ConfidenceLevel, d.get("evidence_confidence"), ConfidenceLevel.medium
            ),
            status=_as_enum(JudgmentStatus, d.get("status"), JudgmentStatus.accepted),
            rationale=d.get("rationale", ""),
        )


@dataclass
class PrimaryIdentity(_DictMixin):
    author: str
    role: str
    status: IdentityStatus
    orcid: str = ""
    institution: str = ""
    evidence: str = ""
    sources: List[str] = field(default_factory=list)
    # Phase 2a：逐步记录 ORCID 姓名/机构核验过了哪一步、卡在哪一步。
    identity_evidence: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PrimaryIdentity":
        return cls(
            author=d.get("author", ""),
            role=d.get("role", ""),
            status=_as_enum(IdentityStatus, d.get("status")),
            orcid=d.get("orcid", ""),
            institution=d.get("institution", ""),
            evidence=d.get("evidence", ""),
            sources=list(d.get("sources") or []),
            identity_evidence=dict(d.get("identity_evidence") or {}),
        )


# ---------------------------------------------------------------------------
# 证据行 / 轻扫行 / 框
# ---------------------------------------------------------------------------

@dataclass
class EvidenceRow(_DictMixin):
    evidence_id: str
    work_id: str
    citing_ref: Dict[str, Any] = field(default_factory=dict)
    record_kind: RecordKind = RecordKind.evidence
    external_ids: Dict[str, str] = field(default_factory=dict)
    quotes: List[Quote] = field(default_factory=list)
    version_reads: List[VersionRead] = field(default_factory=list)
    nature_judgments: List[NatureJudgment] = field(default_factory=list)
    primary_impact_type: ImpactType = ImpactType.other
    polarity: Polarity = Polarity.unclear
    text_status: TextStatus = TextStatus.no_context_no_fulltext
    primary_identity: Optional[PrimaryIdentity] = None
    prestige_matches: List[Dict[str, Any]] = field(default_factory=list)
    evidence_confidence: ConfidenceLevel = ConfidenceLevel.low
    identity_confidence: ConfidenceLevel = ConfidenceLevel.low
    manual_override: Optional[Dict[str, Any]] = None
    sources: List[str] = field(default_factory=list)
    cache_refs: List[str] = field(default_factory=list)
    decision_ref: str = ""
    claim: str = ""
    non_claim: str = ""

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "EvidenceRow":
        identity = d.get("primary_identity")
        return cls(
            evidence_id=d.get("evidence_id", ""),
            work_id=d.get("work_id", ""),
            citing_ref=dict(d.get("citing_ref") or {}),
            record_kind=_as_enum(RecordKind, d.get("record_kind"), RecordKind.evidence),
            external_ids=dict(d.get("external_ids") or {}),
            quotes=[Quote.from_dict(x) for x in (d.get("quotes") or [])],
            version_reads=[
                VersionRead.from_dict(x) for x in (d.get("version_reads") or [])
            ],
            nature_judgments=[
                NatureJudgment.from_dict(x) for x in (d.get("nature_judgments") or [])
            ],
            primary_impact_type=_as_enum(
                ImpactType, d.get("primary_impact_type"), ImpactType.other
            ),
            polarity=_as_enum(Polarity, d.get("polarity"), Polarity.unclear),
            text_status=_as_enum(
                TextStatus, d.get("text_status"), TextStatus.no_context_no_fulltext
            ),
            primary_identity=PrimaryIdentity.from_dict(identity) if identity else None,
            prestige_matches=list(d.get("prestige_matches") or []),
            evidence_confidence=_as_enum(
                ConfidenceLevel, d.get("evidence_confidence"), ConfidenceLevel.low
            ),
            identity_confidence=_as_enum(
                ConfidenceLevel, d.get("identity_confidence"), ConfidenceLevel.low
            ),
            manual_override=d.get("manual_override"),
            sources=list(d.get("sources") or []),
            cache_refs=list(d.get("cache_refs") or []),
            decision_ref=d.get("decision_ref", ""),
            claim=d.get("claim", ""),
            non_claim=d.get("non_claim", ""),
        )


@dataclass
class ScreenRow(_DictMixin):
    frame_id: str
    paper_group_id: str
    title: str
    year: int
    doi: str = ""
    arxiv: str = ""
    first_author: str = ""
    last_author: str = ""
    corresponding_authors: List[str] = field(default_factory=list)
    has_context: bool = False
    alias_in_context: bool = False
    roster_matches: List[Dict[str, Any]] = field(default_factory=list)
    location_type: LocationType = LocationType.other
    oa_status: OaStatus = OaStatus.unknown
    stratum: Stratum = Stratum.random
    status: ScreenStatus = ScreenStatus.in_frame
    exclusion_reason: str = ""
    # Phase 2a：positive-cue 预筛与正式 coverage 层。
    cue_score: int = 0
    cue_hits: List[str] = field(default_factory=list)
    in_list_context: bool = False
    table_like: bool = False
    pool_size: int = 0

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "ScreenRow":
        return cls(
            frame_id=d.get("frame_id", ""),
            paper_group_id=d.get("paper_group_id", ""),
            title=d.get("title", ""),
            year=d.get("year", 0),
            doi=d.get("doi", ""),
            arxiv=d.get("arxiv", ""),
            first_author=d.get("first_author", ""),
            last_author=d.get("last_author", ""),
            corresponding_authors=list(d.get("corresponding_authors") or []),
            has_context=bool(d.get("has_context", False)),
            alias_in_context=bool(d.get("alias_in_context", False)),
            roster_matches=list(d.get("roster_matches") or []),
            location_type=_as_enum(
                LocationType, d.get("location_type"), LocationType.other
            ),
            oa_status=_as_enum(OaStatus, d.get("oa_status"), OaStatus.unknown),
            stratum=_as_enum(Stratum, d.get("stratum"), Stratum.random),
            status=_as_enum(ScreenStatus, d.get("status"), ScreenStatus.in_frame),
            exclusion_reason=d.get("exclusion_reason", ""),
            cue_score=int(d.get("cue_score") or 0),
            cue_hits=list(d.get("cue_hits") or []),
            in_list_context=bool(d.get("in_list_context", False)),
            table_like=bool(d.get("table_like", False)),
            pool_size=int(d.get("pool_size") or 0),
        )


@dataclass
class Frame(_DictMixin):
    frame_id: str
    work_id: str
    source: str
    N_frame: int
    N_after_exclusion: int
    N_unreachable: int
    truncated: bool
    retrieved_at: str
    N_source_reported: Optional[int] = None


@dataclass
class RunInput(_DictMixin):
    scholar_name: str
    institution: str
    fixture_dir: str
    max_works: int = 1
    max_citing_per_work: int = 1
    year_from: Optional[int] = None
    year_to: Optional[int] = None
    spec_version: str = "0.2"


@dataclass
class RunManifest(_DictMixin):
    run_id: str
    spec_version: str
    input_hash: str
    code_sha: str
    started_at: str
    ended_at: str
    exit_status: str
    counts: Dict[str, int] = field(default_factory=dict)
    outputs: Dict[str, str] = field(default_factory=dict)
    notes: str = ""


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def _require(d: Dict[str, Any], key: str, ctx: str) -> Any:
    if key not in d or d[key] is None or d[key] == "":
        raise ValidationError(f"{ctx}: 缺少必填字段 {key!r}")
    return d[key]


def _require_list(d: Dict[str, Any], key: str, ctx: str) -> List[Any]:
    value = d.get(key)
    if not isinstance(value, list):
        raise ValidationError(f"{ctx}: {key!r} 必须是 list")
    return value


def _check_enum(enum_cls, value, ctx: str):
    try:
        return enum_cls(value)
    except (ValueError, TypeError):
        allowed = ", ".join(x.value for x in enum_cls)
        raise ValidationError(f"{ctx}: 非法取值 {value!r}，允许 {allowed}")


def _check_span(span: Any, ctx: str) -> Tuple[int, int]:
    if not isinstance(span, (list, tuple)) or len(span) != 2:
        raise ValidationError(f"{ctx}: span 必须是 [start, end]")
    start, end = span
    if not isinstance(start, int) or not isinstance(end, int):
        raise ValidationError(f"{ctx}: span 两端必须是整数")
    if start < 0 or end < start:
        raise ValidationError(f"{ctx}: span 非法 {span!r}")
    return start, end


def validate_evidence_row(d: Dict[str, Any]) -> None:
    ctx = "EvidenceRow"
    _require(d, "evidence_id", ctx)
    _require(d, "work_id", ctx)
    citing = d.get("citing_ref")
    if not isinstance(citing, dict):
        raise ValidationError(f"{ctx}: citing_ref 必须是对象")
    _require(citing, "paper_group_id", f"{ctx}.citing_ref")
    _require(citing, "title", f"{ctx}.citing_ref")

    kind = _check_enum(RecordKind, d.get("record_kind"), f"{ctx}.record_kind")
    for key in (
        "primary_impact_type",
        "polarity",
        "text_status",
        "evidence_confidence",
        "identity_confidence",
    ):
        _require(d, key, ctx)

    _check_enum(ImpactType, d["primary_impact_type"], f"{ctx}.primary_impact_type")
    polarity = _check_enum(Polarity, d["polarity"], f"{ctx}.polarity")
    text_status = _check_enum(TextStatus, d["text_status"], f"{ctx}.text_status")
    _check_enum(ConfidenceLevel, d["evidence_confidence"], f"{ctx}.evidence_confidence")
    _check_enum(ConfidenceLevel, d["identity_confidence"], f"{ctx}.identity_confidence")

    quotes = _require_list(d, "quotes", ctx)
    versions = _require_list(d, "version_reads", ctx)
    judgments = _require_list(d, "nature_judgments", ctx)

    if kind == RecordKind.evidence:
        if not quotes:
            raise ValidationError(f"{ctx}: record_kind=evidence 至少需要一条 quote")
        if not versions:
            raise ValidationError(f"{ctx}: record_kind=evidence 至少需要一条 version_read")
        if not judgments:
            raise ValidationError(f"{ctx}: record_kind=evidence 至少需要一条 nature_judgment")
        if not isinstance(d.get("primary_identity"), dict):
            raise ValidationError(f"{ctx}: record_kind=evidence 需要 primary_identity")

    quote_ids = set()
    for i, q in enumerate(quotes):
        qctx = f"{ctx}.quotes[{i}]"
        if not isinstance(q, dict):
            raise ValidationError(f"{qctx}: 必须是对象")
        qid = _require(q, "quote_id", qctx)
        if qid in quote_ids:
            raise ValidationError(f"{qctx}: quote_id 重复 {qid!r}")
        quote_ids.add(qid)
        _require(q, "text", qctx)
        _check_span(q.get("span"), qctx)
        location = _check_enum(
            LocationStatus, q.get("location_status"), f"{qctx}.location_status"
        )
        _check_enum(LocationType, q.get("location_type"), f"{qctx}.location_type")
        if location in (LocationStatus.fulltext_exact, LocationStatus.fulltext_fuzzy):
            _require(q, "section", f"{qctx}.section")
            page = q.get("page")
            if page is not None and (not isinstance(page, int) or page < 1):
                raise ValidationError(f"{qctx}.page: 必须是 >=1 的整数或 null")

    for i, v in enumerate(versions):
        vctx = f"{ctx}.version_reads[{i}]"
        if not isinstance(v, dict):
            raise ValidationError(f"{vctx}: 必须是对象")
        for key in ("url", "format", "fetched_at"):
            _require(v, key, vctx)

    for i, n in enumerate(judgments):
        nctx = f"{ctx}.nature_judgments[{i}]"
        if not isinstance(n, dict):
            raise ValidationError(f"{nctx}: 必须是对象")
        _check_enum(ImpactType, n.get("impact_type"), f"{nctx}.impact_type")
        _check_enum(Polarity, n.get("polarity"), f"{nctx}.polarity")
        qid = _require(n, "quote_id", nctx)
        if quote_ids and qid not in quote_ids:
            raise ValidationError(f"{nctx}: quote_id {qid!r} 不在 quotes[] 中")
        _check_span(n.get("span"), nctx)
        _check_enum(
            ConfidenceLevel,
            n.get("evidence_confidence", ConfidenceLevel.medium),
            f"{nctx}.evidence_confidence",
        )
        _check_enum(
            JudgmentStatus,
            n.get("status", JudgmentStatus.accepted),
            f"{nctx}.status",
        )

    identity = d.get("primary_identity")
    if identity is not None:
        ictx = f"{ctx}.primary_identity"
        if not isinstance(identity, dict):
            raise ValidationError(f"{ictx}: 必须是对象")
        _require(identity, "author", ictx)
        _require(identity, "role", ictx)
        _check_enum(IdentityStatus, identity.get("status"), f"{ictx}.status")
        if not isinstance(identity.get("identity_evidence", {}), dict):
            raise ValidationError(f"{ictx}.identity_evidence: 必须是对象")

    if not isinstance(d.get("prestige_matches", []), list):
        raise ValidationError(f"{ctx}: prestige_matches 必须是 list")

    # 硬不变量：正向结论必须有全文精确/模糊定位的 quote。
    if polarity == Polarity.positive:
        if text_status != TextStatus.fulltext_located:
            raise ValidationError(
                f"{ctx}: polarity=positive 要求 text_status=fulltext_located"
            )
        located = {
            q.get("location_status")
            for q in quotes
            if q.get("location_status")
            in (LocationStatus.fulltext_exact.value, LocationStatus.fulltext_fuzzy.value)
        }
        if not located:
            raise ValidationError(
                f"{ctx}: polarity=positive 但没有任何 "
                "location_status in {fulltext_exact, fulltext_fuzzy} 的 quote"
            )


def validate_screen_row(d: Dict[str, Any]) -> None:
    ctx = "ScreenRow"
    for key in ("frame_id", "paper_group_id", "title", "year"):
        _require(d, key, ctx)
    if not isinstance(d["year"], int):
        raise ValidationError(f"{ctx}: year 必须是整数")
    _check_enum(Stratum, d.get("stratum"), f"{ctx}.stratum")
    _check_enum(ScreenStatus, d.get("status"), f"{ctx}.status")
    _check_enum(LocationType, d.get("location_type"), f"{ctx}.location_type")
    _check_enum(OaStatus, d.get("oa_status"), f"{ctx}.oa_status")
    _require_list(d, "corresponding_authors", ctx)
    _require_list(d, "roster_matches", ctx)
    if not isinstance(d.get("has_context"), bool):
        raise ValidationError(f"{ctx}: has_context 必须是 bool")
    if not isinstance(d.get("alias_in_context"), bool):
        raise ValidationError(f"{ctx}: alias_in_context 必须是 bool")
    for flag in ("in_list_context", "table_like"):
        if not isinstance(d.get(flag, False), bool):
            raise ValidationError(f"{ctx}: {flag} 必须是 bool")
    for key in ("cue_score", "pool_size"):
        value = d.get(key, 0)
        if not isinstance(value, int) or value < 0:
            raise ValidationError(f"{ctx}: {key} 必须是 >=0 的整数")
    if not isinstance(d.get("cue_hits", []), list):
        raise ValidationError(f"{ctx}: cue_hits 必须是 list")


def validate_frame(d: Dict[str, Any]) -> None:
    ctx = "Frame"
    _require(d, "frame_id", ctx)
    _require(d, "work_id", ctx)
    _require(d, "source", ctx)
    _require(d, "retrieved_at", ctx)
    for key in ("N_frame", "N_after_exclusion", "N_unreachable"):
        value = d.get(key)
        if not isinstance(value, int) or value < 0:
            raise ValidationError(f"{ctx}: {key} 必须是 >=0 的整数")
    if d["N_after_exclusion"] > d["N_frame"]:
        raise ValidationError(f"{ctx}: N_after_exclusion 不能大于 N_frame")
    if d["N_unreachable"] > d["N_frame"]:
        raise ValidationError(f"{ctx}: N_unreachable 不能大于 N_frame")
    if not isinstance(d.get("truncated"), bool):
        raise ValidationError(f"{ctx}: truncated 必须是 bool")


def validate_run_input(d: Dict[str, Any]) -> None:
    ctx = "RunInput"
    for key in ("scholar_name", "institution", "fixture_dir", "spec_version"):
        _require(d, key, ctx)
    for key in ("max_works", "max_citing_per_work"):
        value = d.get(key)
        if not isinstance(value, int) or value < 1:
            raise ValidationError(f"{ctx}: {key} 必须是 >=1 的整数")
    year_from, year_to = d.get("year_from"), d.get("year_to")
    if year_from is not None and year_to is not None and year_from > year_to:
        raise ValidationError(f"{ctx}: year_from 不能大于 year_to")


def validate_run_manifest(d: Dict[str, Any]) -> None:
    ctx = "RunManifest"
    for key in (
        "run_id",
        "spec_version",
        "input_hash",
        "code_sha",
        "started_at",
        "ended_at",
        "exit_status",
    ):
        _require(d, key, ctx)
    if d["exit_status"] not in ("success", "failed", "partial"):
        raise ValidationError(f"{ctx}: exit_status 必须是 success/failed/partial")
    if not isinstance(d.get("counts", {}), dict):
        raise ValidationError(f"{ctx}: counts 必须是对象")
    if not isinstance(d.get("outputs", {}), dict):
        raise ValidationError(f"{ctx}: outputs 必须是对象")


def validate(obj: Any) -> None:
    """统一入口：接受 dataclass 或 dict。"""
    if isinstance(obj, EvidenceRow):
        return validate_evidence_row(obj.to_dict())
    if isinstance(obj, ScreenRow):
        return validate_screen_row(obj.to_dict())
    if isinstance(obj, Frame):
        return validate_frame(obj.to_dict())
    if isinstance(obj, RunInput):
        return validate_run_input(obj.to_dict())
    if isinstance(obj, RunManifest):
        return validate_run_manifest(obj.to_dict())
    if isinstance(obj, dict):
        if "evidence_id" in obj:
            return validate_evidence_row(obj)
        if "N_frame" in obj:
            return validate_frame(obj)
        if "paper_group_id" in obj and "title" in obj:
            return validate_screen_row(obj)
        if "exit_status" in obj:
            return validate_run_manifest(obj)
        if "scholar_name" in obj:
            return validate_run_input(obj)
    raise ValidationError(f"validate: 不认识的 schema 对象 {type(obj).__name__}")


# ---------------------------------------------------------------------------
# 统计（报告与 run_manifest 共用，避免手写数字）
# ---------------------------------------------------------------------------

def evidence_counts(rows: List[EvidenceRow]) -> Dict[str, int]:
    quote_count = sum(len(r.quotes) for r in rows)
    exact_count = sum(
        1 for r in rows for q in r.quotes
        if _jsonable(q.location_status) == LocationStatus.fulltext_exact.value
    )
    fuzzy_count = sum(
        1 for r in rows for q in r.quotes
        if _jsonable(q.location_status) == LocationStatus.fulltext_fuzzy.value
    )
    return {
        "evidence_count": len(rows),
        "quote_count": quote_count,
        "positive_count": sum(
            1 for r in rows if _jsonable(r.polarity) == Polarity.positive.value
        ),
        "fulltext_located_count": sum(
            1 for r in rows
            if _jsonable(r.text_status) == TextStatus.fulltext_located.value
        ),
        "fulltext_exact_count": exact_count,
        "fulltext_fuzzy_count": fuzzy_count,
        "evidence_record_count": sum(
            1 for r in rows if _jsonable(r.record_kind) == RecordKind.evidence.value
        ),
        "citation_only_count": sum(
            1 for r in rows
            if _jsonable(r.record_kind) == RecordKind.citation_only.value
        ),
    }
