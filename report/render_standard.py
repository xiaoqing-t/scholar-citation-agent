"""标准报告渲染器（SPEC v2.8.1）。

input-only 运行统一生成两份同源产物：

- ``report.md``：人读源；
- ``report.html``：自包含 HTML（内联 CSS，无外部依赖）。

所有数字都从 ``evidence_finding.json`` / ``evidence_estimation.json`` /
``run_manifest.json`` / ``fulltext_sources.json`` 现算；报告里不写死学者、
阶段或计数。``report_pipeline.md`` 保留 pipeline 原始报告，不拼进本报告。
"""

from __future__ import annotations

import html
import json
import re
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPORT_SPEC_VERSION = "2.8.1"

SECTION_TITLES = [
    "0. 输入与范围",
    "1. 身份门",
    "2. 代表作",
    "3. 证据与覆盖",
    "4. finding（逐篇证据）",
    "5. estimation（覆盖层）",
    "6. 全文源",
    "7. 失败与未知",
    "8. 局限",
    "9. 复现",
]

SOURCE_LABELS = {
    "semantic_scholar": "S2",
    "s2": "S2",
    "openalex": "OpenAlex",
    "crossref": "Crossref",
    "orcid": "ORCID",
    "unpaywall": "Unpaywall",
    "europepmc": "Europe PMC",
    "arxiv": "arXiv",
    "iop": "IOP",
    "oa": "OA",
    "bcmi": "BCMI",
    "paywalled": "出版社付费墙",
    "crossref-only": "Crossref-only",
    "none": "其他/未知",
    "fulltext": "",
}
SOURCE_ORDER = [
    "S2",
    "OpenAlex",
    "Crossref",
    "ORCID",
    "Unpaywall",
    "Europe PMC",
    "作者主页",
    "BCMI",
    "arXiv",
    "IOP",
    "OA",
    "出版社付费墙",
    "Crossref-only",
    "其他",
]
# ---------------------------------------------------------------------------
# Markdown / HTML 同源渲染
# ---------------------------------------------------------------------------
class _Doc:
    """同一组 block 同时渲染 Markdown 与自包含 HTML。"""

    def __init__(self) -> None:
        self.blocks: List[Tuple[str, Any]] = []

    def h1(self, text: str) -> None:
        self.blocks.append(("h1", text))

    def h2(self, text: str) -> None:
        self.blocks.append(("h2", text))

    def h3(self, text: str) -> None:
        self.blocks.append(("h3", text))

    def h4(self, text: str) -> None:
        self.blocks.append(("h4", text))

    def p(self, text: str) -> None:
        self.blocks.append(("p", text))

    def bullets(self, items: Sequence[str]) -> None:
        self.blocks.append(("bullets", [str(item) for item in items]))

    def quote(self, text: str) -> None:
        self.blocks.append(("quote", text))

    def table(self, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
        self.blocks.append(
            (
                "table",
                (
                    [str(item) for item in headers],
                    [[str(cell) for cell in row] for row in rows],
                ),
            )
        )

    def code(self, text: str) -> None:
        self.blocks.append(("code", text))

    def to_markdown(self) -> str:
        out: List[str] = []
        for kind, payload in self.blocks:
            if kind in ("h1", "h2", "h3", "h4"):
                level = {"h1": "#", "h2": "##", "h3": "###", "h4": "####"}[kind]
                out.append(f"{level} {payload}")
            elif kind == "p":
                out.append(str(payload))
            elif kind == "bullets":
                out.extend(f"- {item}" for item in payload)
            elif kind == "quote":
                out.extend(f"> {line}" for line in str(payload).splitlines() or [""])
            elif kind == "table":
                headers, rows = payload
                out.append("| " + " | ".join(_md_cell(h) for h in headers) + " |")
                out.append("|" + "|".join("---" for _ in headers) + "|")
                for row in rows:
                    out.append("| " + " | ".join(_md_cell(c) for c in row) + " |")
            elif kind == "code":
                out.append("```text")
                out.append(str(payload).rstrip())
                out.append("```")
            out.append("")
        return "\n".join(out).rstrip() + "\n"

    def to_html(self) -> str:
        title = ""
        for kind, payload in self.blocks:
            if kind == "h1":
                title = _plain(str(payload))
                break
        body: List[str] = []
        for kind, payload in self.blocks:
            if kind == "h1":
                body.append(f"<h1>{_inline_html(payload)}</h1>")
            elif kind == "h2":
                body.append(f"<h2>{_inline_html(payload)}</h2>")
            elif kind == "h3":
                body.append(f"<h3>{_inline_html(payload)}</h3>")
            elif kind == "h4":
                body.append(f"<h4>{_inline_html(payload)}</h4>")
            elif kind == "p":
                body.append(f"<p>{_inline_html(payload)}</p>")
            elif kind == "bullets":
                body.append("<ul>")
                body.extend(f"<li>{_inline_html(item)}</li>" for item in payload)
                body.append("</ul>")
            elif kind == "quote":
                body.append(f"<blockquote>{_inline_html(payload)}</blockquote>")
            elif kind == "table":
                headers, rows = payload
                body.append("<table><thead><tr>")
                body.extend(f"<th>{_inline_html(h)}</th>" for h in headers)
                body.append("</tr></thead><tbody>")
                for row in rows:
                    body.append("<tr>")
                    body.extend(f"<td>{_inline_html(c)}</td>" for c in row)
                    body.append("</tr>")
                body.append("</tbody></table>")
            elif kind == "code":
                body.append(f"<pre><code>{html.escape(str(payload))}</code></pre>")
        style = """
:root { color-scheme: light dark; }
body { margin: 0 auto; max-width: 1100px; padding: 2rem 1.2rem 4rem;
       font: 15px/1.65 -apple-system, BlinkMacSystemFont, "Segoe UI",
       "Noto Sans SC", "Microsoft YaHei", sans-serif; color: #1f2328; background: #fff; }
h1 { font-size: 1.75rem; line-height: 1.3; border-bottom: 1px solid #d0d7de; padding-bottom: .55rem; }
h2 { font-size: 1.3rem; margin-top: 2.2rem; border-bottom: 1px solid #eaeef2; padding-bottom: .35rem; }
h3 { font-size: 1.05rem; margin-top: 1.5rem; }
h4 { font-size: .98rem; margin: 1.15rem 0 .3rem; }
p { margin: .55rem 0; }
ul { margin: .45rem 0 .8rem 1.3rem; padding: 0; }
li { margin: .2rem 0; }
blockquote { margin: .6rem 0; padding: .55rem .9rem; border-left: 3px solid #8c959f;
             background: #f6f8fa; color: #30363d; }
table { border-collapse: collapse; width: 100%; margin: .7rem 0 1.1rem; font-size: .93rem; }
th, td { border: 1px solid #d0d7de; padding: .38rem .5rem; vertical-align: top; text-align: left; }
th { background: #f6f8fa; font-weight: 600; }
tbody tr:nth-child(even) { background: #f6f8fa; }
code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: .9em;
       background: #f6f8fa; padding: .1em .3em; border-radius: 3px; }
pre { background: #f6f8fa; padding: .8rem; overflow-x: auto; border-radius: 6px; }
pre code { background: none; padding: 0; }
a { color: #0969da; }
@media (prefers-color-scheme: dark) {
  body { color: #e6edf3; background: #0d1117; }
  h1, h2 { border-color: #30363d; }
  th, td { border-color: #30363d; }
  th, pre, code, blockquote, tbody tr:nth-child(even) { background: #161b22; }
  blockquote { color: #c9d1d9; border-left-color: #6e7681; }
  a { color: #58a6ff; }
}
"""
        return (
            "<!doctype html>\n<html lang=\"zh-CN\">\n<head>\n"
            "<meta charset=\"utf-8\">\n"
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
            f"<title>{html.escape(title or '引用影响力调研报告')}</title>\n"
            f"<style>{style}</style>\n</head>\n<body>\n"
            + "\n".join(body)
            + "\n</body>\n</html>\n"
        )


def _md_cell(value: str) -> str:
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def _plain(text: str) -> str:
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1", text)
    return text


def _inline_html(text: str) -> str:
    escaped = html.escape(str(text))
    escaped = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        r'<a href="\2">\1</a>',
        escaped,
    )
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    return escaped.replace("\n", "<br>")


# ---------------------------------------------------------------------------
# 数据读取与小工具
# ---------------------------------------------------------------------------
def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _read_rows(path: Path) -> List[Dict[str, Any]]:
    doc = _read_json(path, {}) or {}
    return list(doc.get("evidence_rows") or [])


def _as_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _status(row: Dict[str, Any]) -> str:
    return str(row.get("text_status") or "")


def _is_located(row: Dict[str, Any]) -> bool:
    return _status(row) == "fulltext_located"


def _is_positive(row: Dict[str, Any]) -> bool:
    return str(row.get("polarity") or "") == "positive"


def _is_not_cited(row: Dict[str, Any]) -> bool:
    return bool(row.get("not_cited")) or _status(row) == "not_cited"


def _is_reference_only(row: Dict[str, Any]) -> bool:
    return bool(row.get("reference_only")) or _status(row) == "reference_only"


def _is_needs_review(row: Dict[str, Any]) -> bool:
    return bool(row.get("needs_review")) or _status(row) == "needs_review"


def _is_unknown(row: Dict[str, Any]) -> bool:
    """未定位全文，或规则判为 unclear / off_topic（与 pipeline 口径一致）。"""
    if not _is_located(row):
        return True
    return str(row.get("polarity") or "") in ("", "unclear", "off_topic")


def _primary_quote(row: Dict[str, Any]) -> Dict[str, Any]:
    quotes = row.get("quotes") or []
    for quote in quotes:
        if quote.get("is_primary"):
            return quote
    return quotes[0] if quotes else {}


def _quote_text(row: Dict[str, Any]) -> str:
    quote = _primary_quote(row)
    text = str(quote.get("text") or "").strip()
    if text:
        return text
    if _is_not_cited(row):
        return "（not_cited：目标文献未被正文引用）"
    if _is_reference_only(row):
        return "（reference_only：只命中参考文献列表，未进入正文）"
    if _status(row) == "context_only":
        return "（context_only：只有 S2 context，没有合法全文）"
    return "（未定位到可引 quote）"


def _quote_section(row: Dict[str, Any]) -> str:
    quote = _primary_quote(row)
    return str(quote.get("section") or "—")


def _version(row: Dict[str, Any]) -> str:
    for item in row.get("version_reads") or []:
        if item.get("url"):
            return str(item["url"])
    deep = row.get("deep_read") or {}
    value = str(
        row.get("fulltext_url")
        or deep.get("fulltext_url")
        or row.get("fulltext_source")
        or ""
    )
    return "—" if value in ("", "none") else value


def _identity(row: Dict[str, Any]) -> Dict[str, Any]:
    return row.get("primary_identity") or {}


def _identity_cell(row: Dict[str, Any]) -> str:
    identity = _identity(row)
    if not identity:
        return "—"
    return " / ".join(
        [
            str(identity.get("status") or "—"),
            str(identity.get("author") or "—"),
            str(identity.get("orcid") or "—"),
            str(identity.get("institution") or "—"),
        ]
    )


def _row_counts(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    return {
        "located": sum(1 for row in rows if _is_located(row)),
        "positive": sum(1 for row in rows if _is_positive(row)),
        "context_only": sum(1 for row in rows if _status(row) == "context_only"),
        "needs_review": sum(1 for row in rows if _is_needs_review(row)),
        "not_cited": sum(1 for row in rows if _is_not_cited(row)),
        "unknown": sum(1 for row in rows if _is_unknown(row)),
    }


CANONICAL_FULLTEXT_SOURCES = (
    "BCMI",
    "arXiv",
    "IOP",
    "OA",
    "Crossref",
    "publisher_paywall",
    "none",
)
FULLTEXT_SOURCE_LABELS = {
    "BCMI": "BCMI",
    "arXiv": "arXiv",
    "IOP": "IOP",
    "OA": "OA",
    "Crossref": "Crossref-only",
    "publisher_paywall": "paywalled（出版社付费墙）",
    "none": "其他/未知",
}
FULLTEXT_STATUS_KEYS = (
    "located",
    "context_only",
    "not_cited",
    "reference_only",
    "paywalled",
    "crossref_only",
    "other",
)


def _fulltext_counts(fulltext_doc: Dict[str, Any]) -> Dict[str, Any]:
    """从 ``fulltext_sources.json`` 的 citing_papers 现算，不回退到 evidence 行。"""
    rows = [row for row in (fulltext_doc.get("citing_papers") or []) if row]
    selected = sum(1 for row in rows if row.get("selected") is not False)
    sources = {key: 0 for key in CANONICAL_FULLTEXT_SOURCES}
    statuses = {key: 0 for key in FULLTEXT_STATUS_KEYS}
    located = 0
    positive = 0
    for row in rows:
        source = str(row.get("source") or "")
        status = str(row.get("status") or "")
        if source in sources:
            sources[source] += 1
        if status in statuses:
            statuses[status] += 1
        if status == "located":
            located += 1
        if row.get("positive"):
            positive += 1
    return {
        "rows": rows,
        "selected": selected,
        "sources": sources,
        "statuses": statuses,
        "located": located,
        "positive": positive,
        # 与历史口径对齐：paywalled / Crossref-only 按全文源计。
        "paywalled": sources.get("publisher_paywall", 0),
        "crossref_only": sources.get("Crossref", 0),
    }


# 领域词只用于决定「要不要写 BCI 付费墙」；来自 run 的 seed works 字段，
# 不在模板里绑定任何学者姓名。
BCI_DOMAIN_TERMS = (
    "bci",
    "brain-computer",
    "brain computer",
    "eeg",
    "affective computing",
    "emotion recognition",
    "physiological signal",
)


def _work_text(work: Dict[str, Any]) -> str:
    parts = [
        str(work.get("title") or ""),
        str(work.get("work_key") or ""),
        " ".join(str(item) for item in work.get("field_keywords") or []),
    ]
    return " ".join(parts).lower()


def _is_bci_run(config: Dict[str, Any], summary: Dict[str, Any]) -> bool:
    """按 run 字段判断领域；只看代表作，避免把施引论文领域误当学者领域。"""
    works = list(config.get("seed_works") or []) or list(summary.get("works") or [])
    text = " ".join(_work_text(work) for work in works)
    scholar = config.get("scholar") or {}
    text += " " + " ".join(str(item) for item in scholar.get("field_keywords") or []).lower()
    return any(term in text for term in BCI_DOMAIN_TERMS)


def _natural_key(value: str) -> Tuple[str, int, str]:
    match = re.match(r"^([A-Za-z]*)(\d+)(.*)$", value)
    if not match:
        return (value, 0, "")
    return (match.group(1), int(match.group(2)), match.group(3))


def _display_path(path: Any) -> str:
    text = str(path or "")
    if not text:
        return "—"
    root = Path(__file__).resolve().parents[1]
    try:
        return Path(text).resolve().relative_to(root).as_posix()
    except (ValueError, OSError):
        return text


def _manifest_run_id(manifest: Dict[str, Any], out_dir: Path) -> str:
    # run_phase4 把权威 run_id 写在 evidence.json；单文件 evidence_* 没有该字段。
    evidence = _read_json(Path(out_dir) / "evidence.json", {}) or {}
    evidence_run_id = str(evidence.get("run_id") or "")
    if evidence_run_id:
        return evidence_run_id
    run_id = str(manifest.get("run_id") or "")
    if run_id:
        return run_id
    generated = str(manifest.get("generated_at") or "")
    try:
        stamp = datetime.fromisoformat(generated).strftime("%Y%m%d-%H%M%S")
    except ValueError:
        stamp = "unknown"
    return f"{stamp}-{out_dir.name}"


def _phase_label(config: Dict[str, Any], manifest: Dict[str, Any]) -> str:
    """阶段只作展示；本渲染器只服务 input-only，因此无字段时写 input-only。"""
    phase = str(config.get("phase") or manifest.get("phase") or "").lower()
    if "input" in phase or phase.startswith("phase4"):
        return "input-only"
    return "input-only"


def _source_label(value: Any) -> str:
    text = str(value or "").strip()
    return SOURCE_LABELS.get(text.lower(), text)


def _scope_sources(scope: Dict[str, Any], scholar: Dict[str, Any]) -> List[str]:
    """input 的 sources 在自动 config 里可能被省略；按身份路线补默认值。"""
    sources = [str(item) for item in scope.get("sources") or [] if str(item).strip()]
    if sources:
        return sources
    if scholar.get("s2_author_id") and not scholar.get("author_ids"):
        return ["semantic_scholar"]
    return ["openalex", "semantic_scholar"]


def _collect_data_sources(
    *,
    config: Dict[str, Any],
    manifest: Dict[str, Any],
    fulltext_doc: Dict[str, Any],
    rows: Sequence[Dict[str, Any]],
) -> List[str]:
    scholar = config.get("scholar") or {}
    scope = config.get("scope") or {}
    found: set[str] = set()

    for item in _scope_sources(scope, scholar):
        label = _source_label(item)
        if label:
            found.add(label)
    if scholar.get("s2_author_id"):
        found.add("S2")
    if scholar.get("author_ids"):
        found.add("OpenAlex")
    author_ids = [str(item) for item in scholar.get("author_ids") or []]
    if any(item.startswith("A") for item in author_ids) or scholar.get("orcid"):
        found.add("OpenAlex")

    by_source = (manifest.get("source_stats") or {}).get("by_source") or {}
    for key in by_source:
        label = _source_label(key)
        if label:
            found.add(label)

    homepage_host = ""
    homepage = str(scholar.get("homepage") or "")
    if homepage:
        homepage_host = re.sub(r"^https?://", "", homepage).split("/")[0].lower()
    for row in rows:
        source = _source_label(row.get("fulltext_source"))
        if source:
            found.add(source)
        urls = [str((row.get("deep_read") or {}).get("fulltext_url") or "")]
        urls.extend(str(item.get("url") or "") for item in row.get("version_reads") or [])
        for url in urls:
            lower = url.lower()
            if "bcmi" in lower:
                found.add("BCMI")
                found.add("作者主页")
            if homepage_host and homepage_host in lower:
                found.add("作者主页")

    dist = fulltext_doc.get("citing_paper_source_distribution") or {}
    for key in dist:
        label = _source_label(key)
        if label:
            found.add(label)
    for work in fulltext_doc.get("works") or []:
        for item in work.get("sources") or []:
            label = _source_label(item.get("source"))
            if label:
                found.add(label)
            if str(item.get("source") or "") == "BCMI":
                found.add("作者主页")

    ordered = [item for item in SOURCE_ORDER if item in found]
    ordered.extend(sorted(item for item in found if item not in SOURCE_ORDER))
    return ordered or ["—"]


# ---------------------------------------------------------------------------
# 报告主体
# ---------------------------------------------------------------------------

IMPACT_ZH = {
    "method_adoption": "方法采用",
    "method_extension": "方法扩展",
    "dataset_or_resource_reuse": "数据/资源复用",
    "positive_evaluation": "正面评价",
    "baseline_comparison": "基线对比",
    "background_mention": "背景提及",
    "negative_critique": "负向批评",
    "off_topic": "领域不符",
    "unclear": "未判定",
}
POLARITY_ZH = {
    "positive": "正向",
    "neutral": "中性",
    "negative": "负向",
    "mixed": "混合",
    "unclear": "未判定",
}
STATUS_ZH = {
    "fulltext_located": "正文已定位",
    "context_only": "仅 S2 上下文",
    "not_cited": "正文未引用",
    "reference_only": "仅参考文献",
    "paywalled": "付费墙",
    "crossref_only": "Crossref-only",
    "other": "其他/未知",
}
CONF_ZH = {"high": "高置信", "medium": "中置信", "low": "低置信"}


def _zh(mapping: Dict[str, str], value: Any) -> str:
    key = str(value or "")
    return mapping.get(key, key or "—")


def _confidence(row: Dict[str, Any]) -> str:
    value = row.get("evidence_confidence")
    if not value:
        judgments = row.get("nature_judgments") or []
        if judgments and isinstance(judgments[0], dict):
            value = judgments[0].get("confidence")
    if not value:
        value = (row.get("llm_judgment") or {}).get("confidence")
    return str(value or "").lower()


def _is_high_confidence_positive(row: Dict[str, Any]) -> bool:
    return (
        _is_positive(row)
        and _confidence(row) == "high"
        and str(row.get("llm_mode") or "") != "fallback"
    )


def _is_llm_report(manifest: Dict[str, Any]) -> bool:
    phase = str(manifest.get("phase") or "")
    return bool(manifest.get("llm")) or phase.startswith("phaseG") or "llm" in phase.lower()


def _short(text: Any, limit: int = 88) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[:limit].rstrip() + "…"


def _work_summary_text(
    work: Dict[str, Any],
    rows: Sequence[Dict[str, Any]],
    work_stats: Dict[str, Any],
) -> str:
    work_key = str(work.get("work_key") or "")
    work_rows = [r for r in rows if str(r.get("work_key") or "") == work_key]
    selected_n = _as_int((work_stats or {}).get("selected"))
    located_n = sum(1 for r in work_rows if _is_located(r))
    pos = [r for r in work_rows if _is_positive(r)]
    high = [r for r in pos if _is_high_confidence_positive(r)]
    text = (
        f"**{work_key}**：核查 {selected_n or len(work_rows)} 篇，形成 {len(work_rows)} 条证据，"
        f"{located_n} 条完成正文定位，{len(pos)} 条判为正向（其中 {len(high)} 条高置信）。"
    )
    if pos:
        counts: Dict[str, int] = {}
        for r in pos:
            key = str(r.get("primary_impact_type") or "unclear")
            counts[key] = counts.get(key, 0) + 1
        type_text = "、".join(
            f"{_zh(IMPACT_ZH, key)} {value} 条"
            for key, value in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
        )
        reps = sorted(
            high or pos, key=lambda r: _natural_key(str(r.get("evidence_id") or ""))
        )[:3]
        rep_parts = []
        for r in reps:
            title = _short((r.get("citing_ref") or {}).get("title"), 64)
            rep_parts.append(
                f"{title} [{r.get('evidence_id')}]（{_zh(IMPACT_ZH, r.get('primary_impact_type'))}）"
            )
        text += f"主要类型：{type_text}。代表证据：" + "；".join(rep_parts) + "。"
    else:
        text += "本次未判出正向证据；未发现不等于没有影响。"
    return text


def build_report(out_dir: Path) -> _Doc:
    """从 out_dir 的 JSON 产物构建标准报告（不读旧 report.md）。"""
    out_dir = Path(out_dir)
    config = _read_json(out_dir / "config_auto.json", {}) or {}
    manifest = _read_json(out_dir / "run_manifest.json", {}) or {}
    finding = _read_rows(out_dir / "evidence_finding.json")
    estimation = _read_rows(out_dir / "evidence_estimation.json")
    rows = finding + estimation
    fulltext_doc = _read_json(out_dir / "fulltext_sources.json", {}) or {}
    frames_doc = _read_json(out_dir / "frames.json", {}) or {}
    summary = _read_json(out_dir / "phaseA_summary.json", {}) or {}

    scholar = config.get("scholar") or {}
    scope = dict(config.get("scope") or {})
    raw_input_path = (
        (config.get("input") or {}).get("path")
        or (summary.get("input") or {}).get("input_path")
        or ""
    )
    if raw_input_path:
        input_doc = _read_json(Path(raw_input_path), {}) or {}
        input_scope = input_doc.get("scope") or {}
        for key, value in input_scope.items():
            if key not in scope or scope.get(key) in (None, [], {}):
                scope[key] = value
    totals = (manifest.get("summary") or {}).get("totals") or {}
    by_work = (manifest.get("summary") or {}).get("by_work") or {}
    works = list(config.get("seed_works") or [])
    if not works:
        works = list(summary.get("works") or [])

    name = str(scholar.get("name") or summary.get("scholar", {}).get("name") or "—")
    name_en = str(
        scholar.get("name_en") or summary.get("scholar", {}).get("name_en") or ""
    )
    input_path = _display_path(
        (config.get("input") or {}).get("path")
        or (summary.get("input") or {}).get("input_path")
        or manifest.get("input_path")
    )
    manual_items = _as_int(
        (config.get("input") or {}).get("manual_config_items")
        if isinstance(config.get("input"), dict)
        else None,
        _as_int((summary.get("input") or {}).get("manual_config_items"), 0),
    )
    run_id = _manifest_run_id(manifest, out_dir)
    spec_version = str(manifest.get("report_spec_version") or REPORT_SPEC_VERSION)
    generated_at = str(manifest.get("generated_at") or "—")
    data_sources = _collect_data_sources(
        config=config, manifest=manifest, fulltext_doc=fulltext_doc, rows=rows
    )

    counting = _row_counts(rows)
    finding_counts = _row_counts(finding)
    estimation_counts = _row_counts(estimation)
    ft = _fulltext_counts(fulltext_doc)
    # §3/§6 的 paywalled 与 citing_papers 必须来自 fulltext_sources.json。
    paywalled = _as_int(ft["paywalled"])
    citing_papers = _as_int(ft["selected"])
    selected = _as_int(totals.get("selected"))
    if not selected:
        selected = sum(_as_int(item.get("selected")) for item in by_work.values())

    doc = _Doc()
    doc.h1(f"{name}（{name_en or '—'}）引用影响力调研报告")
    doc.bullets(
        [
            f"生成时间：{generated_at}",
            f"run_id：{run_id}",
            f"spec：{spec_version}",
            f"输入：{input_path}",
            f"数据源：{' / '.join(data_sources)}",
            f"人工配置项：{manual_items}",
        ]
    )
    pipeline_note = (
        "pipeline 为 marker-first + 规则判定（`--no-llm`）。"
        if manifest.get("no_llm")
        else "pipeline 为 marker-first + LLM 逐条判定（同时保留规则 baseline 对照）。"
    )
    doc.quote(
        f"阶段：{_phase_label(config, manifest)}。只给 scholar + scope；"
        "代表作、别名、field keywords、身份门全部自动生成；"
        + pipeline_note
    )

    doc.h2("摘要")
    high_confirmed = sum(1 for row in rows if _is_high_confidence_positive(row))
    doc.p(
        f"本次调研覆盖 {len(works)} 篇代表作、{len(rows)} 条证据；"
        f"{counting['located']} 条完成正文定位，{counting['positive']} 条判为正向"
        f"（其中 {high_confirmed} 条高置信）。"
    )
    dual = manifest.get("dual_review")
    if dual:
        doc.p(
            f"双模型审核覆盖 {dual['comparable']} 条，其中 {dual['agree']} 条标签一致，"
            f"{dual['disagree']} 条分歧。另有 {dual['missing_text']} 条缺少原句，"
            f"{dual['fallback']} 条使用规则回退，{dual['missing_model']} 条缺少 SciBERT 结果。"
        )
        doc.p(
            f"原系统高置信正向中有 {dual['high_conflict']} 条存在标签分歧。"
            f"共 {dual['pending']} 条需复核，明细见 review_queue.json。"
            "原始正向和高置信计数保留，模型一致不代表人工确认。"
        )
        if "joint_added" in dual:
            doc.p(f"多段原文与实验表格联合核查找到 {dual['joint_tables']} 条有对照数据的记录，"
                  f"建议补充标签 {dual['joint_added']} 条。补判与冲突见 joint_review.json，均待复核。")
    summaries_top = _read_json(out_dir / "work_summaries.json", []) or []
    if summaries_top:
        for item in summaries_top:
            doc.p(f"**{item.get('work_key') or '—'}**：{item.get('summary') or '—'}")
    else:
        for work in works:
            work_key = str(work.get("work_key") or "")
            doc.p(_work_summary_text(work, rows, by_work.get(work_key) or {}))
    doc.p(
        "所有结论限定于实际核查材料；not_cited、paywalled、context_only、needs_review "
        "单独记录，不当作「没有引用」。"
    )

    # 0 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[0])
    focus = ", ".join(scope.get("focus") or []) or "—"
    scope_sources = _scope_sources(scope, scholar)
    budget = scope.get("budget") or scope
    if str(config.get("selection_mode") or "") == "cue_first_all":
        per_work_label = (
            f"cue 候选全读（上限 {config.get('cue_cap') or 200}）；"
            "无 cue 篇 6 条覆盖"
        )
    else:
        per_work_label = str(scope.get("max_citing_per_work", "—"))
    doc.table(
        ["字段", "值"],
        [
            ["学者", f"{name}（{name_en or '—'}）"],
            ["机构", str(scholar.get("institution") or "—")],
            ["主页", str(scholar.get("homepage") or "—")],
            ["ORCID", str(scholar.get("orcid") or "—")],
            ["scope 年份", f"{scope.get('year_from', '—')}–{scope.get('year_to', '—')}"],
            ["scope 数据源", ", ".join(scope_sources) or "—"],
            ["focus", focus],
            ["代表作上限", str(scope.get("max_works", "—"))],
            ["每篇施引论文上限", per_work_label],
            [
                "预算",
                "请求/源 {0}；全文下载 {1}；分钟 {2}".format(
                    budget.get("max_requests_per_source", "—"),
                    budget.get("max_fulltext_downloads", "—"),
                    budget.get("max_minutes", "—"),
                ),
            ],
            ["人工配置项", str(manual_items)],
        ],
    )
    doc.p(
        f"输入文件：`{input_path}`；阶段：{_phase_label(config, manifest)}。"
        "所有输入均来自该文件，未读取 `priority_citers` / `identity_overrides` / 手填代表作。"
    )

    # 1 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[1])
    identity_doc = _read_json(out_dir / "identity_gate.json", {}) or {}
    identity_fallback = _read_json(out_dir / "identity.json", {}) or {}
    if not identity_doc.get("accepted_ids") and identity_fallback:
        identity_doc = {**identity_fallback, **{k: v for k, v in identity_doc.items() if v}}
    audit = list(identity_doc.get("author_id_audit") or [])
    if not audit:
        audit = list(identity_fallback.get("author_id_audit") or [])
    if audit:
        audit_rows = []
        for item in audit:
            reasons = [str(reason) for reason in item.get("reasons") or []]
            audit_rows.append(
                [
                    f"`{item.get('id') or '—'}`",
                    str(item.get("display_name") or "—"),
                    str(item.get("status") or "—"),
                    str(item.get("orcid") or "—"),
                    "; ".join(item.get("institutions") or []) or "—",
                    "；".join(reasons) or str(item.get("identity_evidence", {}).get("reason") or "—"),
                ]
            )
        doc.table(
            ["author id", "姓名", "状态", "ORCID", "机构", "依据"],
            audit_rows,
        )
    else:
        doc.p("本 run 没有 author id 审计记录（身份门未返回候选）。")
    accepted = identity_doc.get("accepted_ids") or []
    rejected = identity_doc.get("rejected_ids") or []
    suspect = identity_doc.get("suspect_ids") or []
    doc.bullets(
        [
            f"accepted：{', '.join(accepted) or '—'}",
            f"rejected：{', '.join(rejected) or '—'}",
            f"suspect：{', '.join(suspect) or '—'}",
            f"身份路线：{(summary.get('identity') or {}).get('route') or (config.get('bootstrap') or {}).get('identity', {}).get('route') or '—'}"
            f"；状态：{(summary.get('identity') or {}).get('status') or '—'}",
        ]
    )
    if rejected:
        doc.p(
            "被拒绝的 id 只停在身份门，不参与代表作、引用框或证据生成；"
            "报告不静默丢弃，也不把它们写成「没有引用」。"
        )

    # 2 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[2])
    work_rows = []
    for index, work in enumerate(works, start=1):
        work_rows.append(
            [
                f"`{work.get('work_key') or work.get('work_id') or index}`",
                str(work.get("title") or "—"),
                str(work.get("year") or "—"),
                str(work.get("citation_count", work.get("cited_by_count", "—"))),
                str(work.get("type") or work.get("kind") or "—"),
                str(work.get("selection_rule") or "—"),
                str(work.get("selection_reason") or "—"),
            ]
        )
    doc.table(
        ["work_key", "标题", "年份", "被引", "type", "selection_rule", "选择理由"],
        work_rows or [["—", "—", "—", "—", "—", "—", "—"]],
    )
    selection_pool = (
        ((config.get("bootstrap") or {}).get("selection_audit") or {}).get("pool") or []
    )
    doc.p(
        f"候选池：{len(selection_pool)} 篇；selection_rule："
        f"`{scope.get('selection_rule') or 'auto_top_cited_soft_diverse'}`。"
        "代表作按被引 + 类型软多样性自动选择，不是组内人工认定。"
    )

    # 3 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[3])
    doc.table(
        ["指标", "数量", "口径"],
        [
            ["selected（选中施引论文）", selected, "manifest.totals.selected"],
            ["evidence（证据行）", len(rows), "finding + estimation evidence_rows"],
            ["finding（发现层）", len(finding), "evidence_finding.json"],
            ["estimation（覆盖层）", len(estimation), "evidence_estimation.json"],
            ["located（全文定位）", counting["located"], "text_status=fulltext_located"],
            ["positive", counting["positive"], "polarity=positive"],
            ["context_only", counting["context_only"], "只有 S2 context"],
            ["paywalled", paywalled, "fulltext_sources 分布"],
            ["needs_review（证据行）", counting["needs_review"], "行级 needs_review"],
            [
                "finding：located / positive",
                f"{finding_counts['located']} / {finding_counts['positive']}",
                "finding 单独口径",
            ],
            [
                "estimation：located / positive",
                f"{estimation_counts['located']} / {estimation_counts['positive']}",
                "estimation 只作覆盖",
            ],
        ],
    )
    doc.p(
        f"selected 共 {selected} 条，其中 {len(rows)} 条落到证据行；"
        f"全文源覆盖 {citing_papers} 条。finding 与 estimation 分开计数，"
        "不把 estimation 的 positive 并入 finding 的正向率。"
    )
    pos_citing: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        if row.get("polarity") != "positive":
            continue
        citing = row.get("citing_ref") or {}
        key = (
            citing.get("paper_group_id")
            or str(citing.get("doi") or "").lower()
            or str(citing.get("title") or "").strip().lower()
        )
        item = pos_citing.setdefault(
            key, {"title": citing.get("title") or "", "works": set()}
        )
        item["works"].add(row.get("work_key") or "")
    dup = [item for item in pos_citing.values() if len(item["works"]) > 1]
    if pos_citing:
        dedupe_text = (
            f"正向行去重：{counting['positive']} 条正向行对应 "
            f"{len(pos_citing)} 篇唯一施引论文"
        )
        if dup:
            names = "；".join(
                f"{item['title'] or '—'}（跨 {len(item['works'])} 篇代表作）"
                for item in dup
            )
            dedupe_text += (
                f"；跨代表作重复 {len(dup)} 篇：{names}。"
                "同一施引论文不重复计为多份独立支持。"
            )
        else:
            dedupe_text += "；没有跨代表作重复。"
        doc.p(dedupe_text)

    # 4 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[4])
    doc.p(
        "每条证据对应一组“目标代表作 × 施引论文”。下面按代表作先列正向证据，"
        "保留原句、章节与来源；其余证据列成简表，完整字段（题录、身份、定位方式、LLM 理由等）"
        "见 evidence_finding.json / evidence_estimation.json。"
    )
    for work in works:
        work_key = str(work.get("work_key") or "")
        work_rows_finding = [row for row in finding if str(row.get("work_key")) == work_key]
        work_rows_all = [row for row in rows if str(row.get("work_key")) == work_key]
        located = sum(1 for row in work_rows_finding if _is_located(row))
        positive_rows = [row for row in work_rows_finding if _is_positive(row)]
        other_rows = [row for row in work_rows_finding if not _is_positive(row)]
        stats = by_work.get(work_key) or {}
        doc.h3(f"{work_key} · {work.get('title') or ''}")
        doc.p(
            f"核查 {_as_int(stats.get('selected')) or len(work_rows_all)} 篇，finding 证据 "
            f"{len(work_rows_finding)} 条：正向 {len(positive_rows)} 条、其余 {len(other_rows)} 条；"
            f"正文定位 {located} 条。"
            + (
                f"本代表作另有 {len(work_rows_all) - len(work_rows_finding)} 条覆盖层证据，见 §5。"
                if len(work_rows_all) > len(work_rows_finding)
                else ""
            )
        )
        if positive_rows:
            doc.h4(f"正向证据（{len(positive_rows)} 条）")
            for row in positive_rows:
                evidence_id = str(row.get("evidence_id") or "—")
                citing = row.get("citing_ref") or {}
                year = str(citing.get("year") or "")
                venue = str(citing.get("venue") or "")
                meta = "，".join(x for x in (year, venue) if x)
                title = str(citing.get("title") or "—")
                if meta:
                    title += f"（{meta}）"
                impact = row.get("primary_impact_type")
                conf = _confidence(row) or "—"
                doc.h4(
                    f"{evidence_id} · {_zh(IMPACT_ZH, impact)} · {_zh(CONF_ZH, conf)}"
                )
                doc.bullets(
                    [
                        f"施引论文：{title}",
                        f"判定：{_zh(IMPACT_ZH, impact)}（{impact or '—'}）｜"
                        f"极性：{_zh(POLARITY_ZH, row.get('polarity'))}｜"
                        f"正文状态：{_zh(STATUS_ZH, _status(row))}",
                        f"引用位置：{_quote_section(row) or '—'}；来源：{_version(row)}",
                        f"引用者：{_identity_cell(row)}",
                    ]
                )
                doc.quote(_quote_text(row))
        if other_rows:
            doc.h4(f"其余证据（{len(other_rows)} 条）")
            doc.table(
                ["ID", "施引论文", "判定", "正文状态", "原句节选"],
                [
                    [
                        str(row.get("evidence_id") or "—"),
                        str((row.get("citing_ref") or {}).get("title") or "—"),
                        f"{_zh(IMPACT_ZH, row.get('primary_impact_type'))} / "
                        f"{_zh(POLARITY_ZH, row.get('polarity'))}",
                        _zh(STATUS_ZH, _status(row)),
                        _short(_quote_text(row), 88),
                    ]
                    for row in other_rows
                ],
            )

    # 5 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[5])
    doc.p(
        "estimation 只用于覆盖/比例描述，不并入 finding 的正向结论。"
        "`n_h` 取 manifest 的层内选中数；located / unknown / positive 从 estimation 证据行现算。"
    )
    strata_order = ["coverage", "random"]
    estimate_rows = []
    for work in works:
        work_key = str(work.get("work_key") or "")
        stats = by_work.get(work_key) or {}
        observed = [
            row for row in estimation if str(row.get("work_key")) == work_key
        ]
        used_strata = OrderedDict()
        for name in strata_order:
            if _as_int(stats.get(name)) > 0:
                used_strata[name] = _as_int(stats.get(name))
        for row in observed:
            stratum = str(
                (row.get("selection_context") or {}).get("stratum_v32")
                or (row.get("selection_context") or {}).get("selection_stratum")
                or "coverage"
            )
            used_strata.setdefault(stratum, 0)
        for stratum, n_h in used_strata.items():
            group = [
                row
                for row in observed
                if str(
                    (row.get("selection_context") or {}).get("stratum_v32")
                    or (row.get("selection_context") or {}).get("selection_stratum")
                    or "coverage"
                )
                == stratum
            ]
            group_counts = _row_counts(group)
            missing = max(n_h - len(group), 0)
            estimate_rows.append(
                [
                    work_key,
                    stratum,
                    n_h,
                    group_counts["located"],
                    group_counts["unknown"] + missing,
                    group_counts["positive"],
                    ", ".join(str(row.get("evidence_id")) for row in group) or "—",
                ]
            )
    doc.table(
        ["work", "层", "n_h", "located", "unknown", "positive", "E 编号"],
        estimate_rows or [["—", "—", 0, 0, 0, 0, "—"]],
    )
    doc.p(
        f"estimation 证据行 {len(estimation)} 条；located {estimation_counts['located']} 条，"
        f"positive {estimation_counts['positive']} 条。unknown 含未定位全文与 unclear/off_topic。"
    )
    doc.h4("estimation 证据明细（仅作覆盖）")
    doc.table(
        ["ID", "代表作", "层", "施引论文", "判定", "正文状态", "原句节选"],
        [
            [
                str(row.get("evidence_id") or "—"),
                str(row.get("work_key") or "—"),
                str(
                    (row.get("selection_context") or {}).get("stratum_v32")
                    or (row.get("selection_context") or {}).get("selection_stratum")
                    or "coverage"
                ),
                str((row.get("citing_ref") or {}).get("title") or "—"),
                f"{_zh(IMPACT_ZH, row.get('primary_impact_type'))} / "
                f"{_zh(POLARITY_ZH, row.get('polarity'))}",
                _zh(STATUS_ZH, _status(row)),
                _short(_quote_text(row), 88),
            ]
            for row in sorted(
                estimation, key=lambda item: _natural_key(str(item.get("evidence_id") or ""))
            )
        ]
        or [["—", "—", "—", "—", "—", "—", "—"]],
    )

    # 6 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[6])
    doc.p(
        "以下计数全部从 `fulltext_sources.json` 的 `citing_papers` 现算；"
        "每篇选中施引论文一行，状态与全文源互不混淆。"
    )
    dist_rows = []
    observed_legal = []
    for key in CANONICAL_FULLTEXT_SOURCES:
        count = _as_int(ft["sources"].get(key))
        if count <= 0:
            continue
        dist_rows.append([FULLTEXT_SOURCE_LABELS[key], count])
        if key not in ("none", "publisher_paywall", "Crossref"):
            observed_legal.append(FULLTEXT_SOURCE_LABELS[key])
    if not dist_rows:
        dist_rows = [["其他/未知", 0]]
    doc.table(["全文源", "施引论文数"], dist_rows)
    statuses = ft["statuses"]
    legal_text = "、".join(observed_legal) or "作者主页 / arXiv / OA"
    doc.p(
        f"citing_papers={ft['selected']}；located={ft['located']}；positive={ft['positive']}；"
        f"paywalled={ft['paywalled']}（publisher_paywall 源）；"
        f"Crossref-only={ft['crossref_only']}（Crossref 源）。"
        f"{legal_text} 为合法全文源；"
        "IEEE/ACM/T&F 等出版社付费墙只记 paywalled，不抓全文。"
    )
    doc.p(
        "状态（互斥，来自同一文件）："
        + "；".join(f"{key} {_as_int(statuses.get(key))}" for key in FULLTEXT_STATUS_KEYS)
        + "。"
    )
    source_rows = []
    for work in fulltext_doc.get("works") or []:
        sources = sorted(
            {str(item.get("source") or "") for item in work.get("sources") or []} - {""}
        )
        source_rows.append(
            [
                f"`{work.get('work_key') or '—'}`",
                str(work.get("best_source") or "—"),
                ", ".join(sources) or "—",
            ]
        )
    if source_rows:
        doc.table(["代表作", "最佳源", "可用源"], source_rows)

    # 7 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[7])
    paywalled_ids = [
        str(row.get("evidence_id") or "—")
        for row in (fulltext_doc.get("citing_papers") or [])
        if str(row.get("status") or "") == "paywalled"
    ]
    publisher_paywall_ids = [
        str(row.get("evidence_id") or "—")
        for row in (fulltext_doc.get("citing_papers") or [])
        if str(row.get("source") or "") == "publisher_paywall"
    ]
    weak_ids = [str(row.get("evidence_id")) for row in rows if row.get("weak_context")]
    unverified_ids = [
        str(row.get("evidence_id")) for row in rows if row.get("marker_unverified")
    ]
    alias_ids = [
        str(row.get("evidence_id"))
        for row in rows
        if str(row.get("location_method") or "") == "alias"
    ]
    not_cited_ids = [str(row.get("evidence_id")) for row in rows if _is_not_cited(row)]
    context_ids = [
        str(row.get("evidence_id")) for row in rows if _status(row) == "context_only"
    ]
    review_ids = [str(row.get("evidence_id")) for row in rows if _is_needs_review(row)]
    empty_frames = [
        str(frame.get("work_key") or "")
        for frame in frames_doc.get("frames") or []
        if frame.get("frame_empty")
    ]
    doc.table(
        ["类别", "数量", "证据编号 / work"],
        [
            ["not_cited", len(not_cited_ids), ", ".join(not_cited_ids) or "—"],
            ["alias_fallback", len(alias_ids), ", ".join(alias_ids) or "—"],
            ["weak_context", len(weak_ids), ", ".join(weak_ids) or "—"],
            ["marker_unverified", len(unverified_ids), ", ".join(unverified_ids) or "—"],
            ["paywalled（状态）", len(paywalled_ids), ", ".join(paywalled_ids) or "—"],
            [
                "publisher_paywall（全文源）",
                len(publisher_paywall_ids),
                ", ".join(publisher_paywall_ids) or "—",
            ],
            ["frame_empty", len(empty_frames), ", ".join(empty_frames) or "—"],
            ["context_only", len(context_ids), ", ".join(context_ids) or "—"],
            ["needs_review", len(review_ids), ", ".join(review_ids) or "—"],
        ],
    )
    doc.p(
        "`paywalled`、`not_cited`、`context_only` 分开列：前者是全文覆盖问题，"
        "中者是正文未引用，后者只有 S2 context；三者都不算 positive。"
    )

    # 8 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[8])
    roster = summary.get("roster") or {}
    statuses = ft["statuses"]
    if _is_bci_run(config, summary):
        coverage_bullets = [
            "BCI 付费墙：IEEE Xplore / ACM DL / T&F 的付费或登录全文不抓、不绕过；"
            f"本次 paywalled {ft['paywalled']} 条。BCI 的 located/positive 偏低首先是"
            "全文覆盖问题，不是「没有引用」。",
        ]
    else:
        coverage_bullets = [
            "全文源限制：IEEE Xplore / ACM DL / T&F 等出版社付费墙的登录全文不抓、不绕过；"
            f"本次 paywalled {ft['paywalled']} 条（按全文源计）。",
        ]
    coverage_bullets.append(
        f"全文覆盖状态：located {ft['located']}/{ft['selected']}，"
        f"context_only {_as_int(statuses.get('context_only'))} 条，"
        f"not_cited {_as_int(statuses.get('not_cited'))} 条，"
        f"reference_only {_as_int(statuses.get('reference_only'))} 条，"
        f"Crossref-only {_as_int(statuses.get('crossref_only'))} 条，"
        f"其他/未知 {_as_int(statuses.get('other'))} 条。"
        "全文不可得首先是覆盖问题，不等于「没有引用」。"
    )
    roster_line = (
        "别名/roster 覆盖：别名由标题/摘要自动生成；roster 状态 "
        f"{roster.get('status') or 'not_run'}，命中 {_as_int(roster.get('hits'))}。"
    )
    if (roster.get("status") or "") == "done":
        tiers = roster.get("tiers") or {}
        roster_line += (
            f"候选 {_as_int(roster.get('candidates'))} 人，"
            f"T1 {_as_int(tiers.get('T1'))} / T2 {_as_int(tiers.get('T2'))} / "
            f"T3 {_as_int(tiers.get('T3'))}。"
        )
        named = [x for x in (roster.get("top") or []) if x.get("tier") in ("T1", "T2")]
        if named:
            parts = []
            for item in named:
                status_map = item.get("evidence_status") or {}
                details = []
                for eid in item.get("evidence_ids") or []:
                    status = status_map.get(eid) or {}
                    details.append(
                        f"{eid} {status.get('polarity') or '—'}/"
                        f"{status.get('text_status') or '—'}"
                    )
                evidence_text = (
                    "证据行 " + "，".join(details) if details else "未命中证据行"
                )
                parts.append(
                    f"{item.get('name')}（{item.get('tier')}，"
                    f"{item.get('honor_type') or '—'}，{evidence_text}）"
                )
            roster_line += "T1/T2 名单：" + "；".join(parts) + "。"
        else:
            roster_line += "T1/T2 本次 0 命中。"
    roster_line += (
        "通用词被黑名单挡住，社区昵称可能漏掉；"
        "roster 覆盖不足不等于没有高声誉引用。"
    )
    doc.bullets(
        coverage_bullets
        + [
            (
                "LLM 标签不是 human gold：正向来自 LLM 逐条判定加确定性守卫，"
                "不是独立人工标注；高置信指 confidence=high 且不是规则回退。"
                if _is_llm_report(manifest)
                else "G1 不是 human gold：positive 标签来自规则 + 审计员候选标签，"
                "不能当独立人工 gold；报告同时保留 finding 与 estimation 的原始计数。"
            ),
            f"样本量：selected {selected} 条，证据行 {len(rows)} 条"
            f"（finding {len(finding)} + estimation {len(estimation)}）。"
            "finding 只说明「找到这些条」，不把选中论文的正向比例当总体率。",
            roster_line,
        ]
    )

    additional = _read_json(out_dir / "coauthor_review.json", {}) or {}
    if additional and additional.get("scholar") == scholar.get("name"):
        doc.h3("共同作者补查 · 与原始名单分列")
        doc.p(additional.get("scope") or "")
        doc.p(
            f"核实 {additional.get('verified_papers', 0)} 篇团队采用或复用案例。"
            "逐条决策见 coauthor_decisions.jsonl，来源见 coauthor_review.json。"
        )
        for case in additional.get("results") or []:
            if case.get("status") != "verified_team":
                continue
            doc.h4(f"{case.get('id')} · {case.get('work')} · {case.get('title')}")
            doc.p(f"[施引正文]({case.get('url')}) · {case.get('section')} · {case.get('marker')}")
            doc.quote(case.get("quote") or "")
            for person in case.get("matches") or []:
                doc.p(
                    f"[{person.get('author')}]({person.get('profile')}) · "
                    f"{person.get('institution')} · {', '.join(person.get('honors') or [])}"
                )
            doc.bullets(case.get("steps") or [])

    # 9 ------------------------------------------------------------------
    doc.h2(SECTION_TITLES[9])
    rel_input = input_path
    rel_out = _display_path(out_dir)
    if _is_llm_report(manifest):
        doc.code(
            "PYTHONUTF8=1 python run_llm_system.py --scholars "
            f"{out_dir.name} --out-dir {rel_out} --cache-only\n"
            "PYTHONUTF8=1 python -m dual_review.evaluate\n"
            "PYTHONUTF8=1 python ui_demo/build_data.py"
        )
    else:
        doc.code(
            "PYTHONUTF8=1 python run_input_only.py "
            f"--input {rel_input} --out-dir {rel_out} --offline\n"
            f"PYTHONUTF8=1 python run_input_only.py --out-dir {rel_out} --render-only"
        )
    artifacts = (
        "report.md / report.html / evidence_finding.json / evidence_estimation.json / "
        "run_manifest.json / llm_metrics.json / fulltext_sources.json"
        if _is_llm_report(manifest)
        else "report.md / report.html / evidence_finding.json / evidence_estimation.json / "
        "run_manifest.json / run_log.jsonl / fulltext_sources.json"
    )
    rows9 = [
        ["输入", rel_input],
        ["输出目录", rel_out],
        ["run_id", run_id],
        ["spec", spec_version],
        ["产物", artifacts],
    ]
    if not _is_llm_report(manifest):
        rows9.append(
            ["pipeline 原始报告", f"{rel_out}/report_pipeline.md（保留，不拼进本报告）"]
        )
    doc.table(["项", "值"], rows9)
    doc.p(
        "复现命令只读缓存（`--cache-only`）；`--render-only` 只重渲染报告，"
        "不改 evidence / frames / screen_rows。"
        if not _is_llm_report(manifest)
        else "`--cache-only` 只回放本地 LLM 缓存，不发起网络请求，也不读取审计标签。"
    )
    return doc


def write_reports(
    out_dir: Path,
    *,
    extra_manifest: Optional[Dict[str, Any]] = None,
) -> Dict[str, str]:
    """写出 report.md / report.html，并把 run 元数据补进 run_manifest.json。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    config = _read_json(out_dir / "config_auto.json", {}) or {}
    manifest = _read_json(out_dir / "run_manifest.json", {}) or {}
    scholar = config.get("scholar") or {}
    input_path = (
        (config.get("input") or {}).get("path")
        or ((_read_json(out_dir / "phaseA_summary.json", {}) or {}).get("input") or {}).get(
            "input_path"
        )
        or manifest.get("input_path")
        or ""
    )
    fulltext_doc = _read_json(out_dir / "fulltext_sources.json", {}) or {}
    rows = _read_rows(out_dir / "evidence_finding.json") + _read_rows(
        out_dir / "evidence_estimation.json"
    )

    manifest.update(
        {
            "run_id": _manifest_run_id(manifest, out_dir),
            "report_spec_version": REPORT_SPEC_VERSION,
            "input_path": str(input_path),
            "scholar": {
                "name": scholar.get("name") or manifest.get("scholar", {}).get("name"),
                "name_en": scholar.get("name_en")
                or manifest.get("scholar", {}).get("name_en"),
                "institution": scholar.get("institution")
                or manifest.get("scholar", {}).get("institution"),
            },
            "data_sources": _collect_data_sources(
                config=config,
                manifest=manifest,
                fulltext_doc=fulltext_doc,
                rows=rows,
            ),
            "report_outputs": ["report.md", "report.html"],
        }
    )
    if extra_manifest:
        manifest.update(extra_manifest)
    (out_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    doc = build_report(out_dir)
    markdown = doc.to_markdown()
    html_doc = doc.to_html()
    (out_dir / "report.md").write_text(markdown, encoding="utf-8")
    (out_dir / "report.html").write_text(html_doc, encoding="utf-8")
    return {
        "report_md": str(out_dir / "report.md"),
        "report_html": str(out_dir / "report.html"),
        "run_manifest": str(out_dir / "run_manifest.json"),
    }
