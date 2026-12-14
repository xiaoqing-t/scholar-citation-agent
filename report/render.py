"""一页 HTML 报告：所有数字从 evidence_rows 现算，不手写。"""

from __future__ import annotations

import html
from typing import Any, Dict, List

from core.schema import EvidenceRow, evidence_counts


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _val(value: Any) -> str:
    return getattr(value, "value", value)


def _stat(metric: str, label: str, value: int) -> str:
    return (
        f'<div class="stat"><div class="num" data-metric="{metric}">{value}</div>'
        f'<div class="label">{_e(label)}</div></div>'
    )


def _quote_html(quote) -> str:
    page = "—" if quote.page is None else str(quote.page)
    return f"""
    <blockquote>
      <p>{_e(quote.text)}</p>
      <div class="meta">
        <span>章节：<b>{_e(quote.section or "—")}</b></span>
        <span>页码：<b>{_e(page)}</b></span>
        <span>定位：<b>{_e(_val(quote.location_status))}</b></span>
        <span>类型：<b>{_e(_val(quote.location_type))}</b></span>
        <span>block：<b>{_e(quote.block_id or "—")}</b></span>
        <span>span：<b>{_e(list(quote.span))}</b></span>
      </div>
    </blockquote>"""


def render_report(
    *,
    scholar: Dict[str, Any],
    work: Dict[str, Any],
    citing_papers: Dict[str, Dict[str, Any]],
    evidence_rows: List[EvidenceRow],
    manifest: Dict[str, Any],
) -> str:
    counts = evidence_counts(evidence_rows)
    stats_html = "".join(
        [
            _stat("evidence_count", "证据行", counts["evidence_count"]),
            _stat("quote_count", "quote", counts["quote_count"]),
            _stat("positive_count", "正向", counts["positive_count"]),
            _stat("fulltext_exact_count", "全文精确定位", counts["fulltext_exact_count"]),
            _stat("fulltext_fuzzy_count", "全文模糊定位", counts["fulltext_fuzzy_count"]),
        ]
    )

    cards = []
    for row in evidence_rows:
        pid = row.citing_ref.get("paper_group_id", "")
        citing = citing_papers.get(pid, {})
        title = citing.get("title") or row.citing_ref.get("title", "")
        year = citing.get("year") or row.citing_ref.get("year", "")
        venue = citing.get("venue", "")
        doi = citing.get("doi", "")
        authors = "; ".join(citing.get("authors") or [])

        quotes_html = "".join(_quote_html(q) for q in row.quotes)
        versions_html = ""
        for version in row.version_reads:
            versions_html += (
                f"<li><code>{_e(version.url)}</code>"
                f"<span class=\"meta\">格式 {_e(version.format)} · 抓取 {_e(version.fetched_at)}"
                f" · sha256 {_e(version.content_sha256[:16] or '—')}…</span></li>"
            )

        identity = row.primary_identity
        if identity is not None:
            identity_html = f"""
            <div class="kv">
              <div><span>作者</span><b>{_e(identity.author)}</b></div>
              <div><span>角色</span><b>{_e(identity.role)}</b></div>
              <div><span>身份状态</span><b>{_e(_val(identity.status))}</b></div>
              <div><span>ORCID</span><b>{_e(identity.orcid or "—")}</b></div>
              <div><span>机构</span><b>{_e(identity.institution or "—")}</b></div>
            </div>
            <p class="note">核验依据：{_e(identity.evidence or "—")}</p>"""
        else:
            identity_html = '<p class="note">citation_only：无身份核验。</p>'

        judgments_html = ""
        for judgment in row.nature_judgments:
            signals = "、".join(judgment.signal_refs) if judgment.signal_refs else "—"
            judgments_html += (
                f"<li><b>{_e(_val(judgment.impact_type))}</b> / "
                f"{_e(_val(judgment.polarity))}；信号：{_e(signals)}；"
                f"规则：<code>{_e(judgment.rule_id)}</code>；"
                f"证据置信度：{_e(_val(judgment.evidence_confidence))}</li>"
            )

        cards.append(f"""
        <article class="card" id="{_e(row.evidence_id)}">
          <div class="card-head">
            <div>
              <h3>{_e(row.evidence_id)} · {_e(title)}</h3>
              <p class="sub">{_e(year)} · {_e(venue or "—")} · DOI {_e(doi or "—")}</p>
              <p class="sub">作者：{_e(authors or "—")}</p>
            </div>
            <div class="badges">
              <span class="badge impact">{_e(_val(row.primary_impact_type))}</span>
              <span class="badge polarity">{_e(_val(row.polarity))}</span>
              <span class="badge status">{_e(_val(row.text_status))}</span>
            </div>
          </div>

          <div class="kv">
            <div><span>记录类型</span><b>{_e(_val(row.record_kind))}</b></div>
            <div><span>论文组</span><b>{_e(pid or "—")}</b></div>
            <div><span>代表作 work_id</span><b>{_e(row.work_id)}</b></div>
            <div><span>证据置信度</span><b>{_e(_val(row.evidence_confidence))}</b></div>
            <div><span>身份置信度</span><b>{_e(_val(row.identity_confidence))}</b></div>
          </div>

          <h4>原文 quote</h4>
          {quotes_html or '<p class="note">无 quote（citation_only 行）。</p>'}

          <h4>所读版本</h4>
          <ul class="versions">{versions_html or "<li>无</li>"}</ul>

          <h4>引用者身份</h4>
          {identity_html}

          <h4>规则判断</h4>
          <ul class="judgments">{judgments_html or "<li>无</li>"}</ul>

          <h4>能证明 / 不能证明</h4>
          <p class="note"><b>能：</b>{_e(row.claim or "—")}</p>
          <p class="note"><b>不能：</b>{_e(row.non_claim or "—")}</p>
        </article>""")

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>引用影响力报告 · {_e(scholar.get("name", ""))} · Phase 0</title>
<style>
  :root {{ --ink:#1f2328; --muted:#59636e; --line:#d8dee4; --paper:#fbfaf7; --accent:#7a4b2a; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--paper); color:var(--ink);
         font:15px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  header {{ padding:28px 32px 18px; border-bottom:1px solid var(--line); background:#fff; }}
  header h1 {{ margin:0 0 6px; font-size:24px; }}
  header p {{ margin:2px 0; color:var(--muted); }}
  main {{ max-width:1040px; margin:0 auto; padding:24px 20px 48px; }}
  .stats {{ display:grid; grid-template-columns:repeat(5,1fr); gap:10px; margin:18px 0 24px; }}
  .stat {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px; text-align:center; }}
  .num {{ font-size:26px; font-weight:700; color:var(--accent); }}
  .label {{ color:var(--muted); font-size:12px; }}
  .card {{ background:#fff; border:1px solid var(--line); border-radius:12px; padding:20px; margin:16px 0; }}
  .card-head {{ display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap; }}
  .card h3 {{ margin:0 0 4px; font-size:18px; }}
  .sub {{ margin:0; color:var(--muted); font-size:13px; }}
  .badges {{ display:flex; gap:6px; align-items:flex-start; flex-wrap:wrap; }}
  .badge {{ border-radius:999px; padding:2px 10px; font-size:12px; border:1px solid var(--line); background:#f6f8fa; }}
  .badge.impact {{ background:#eef6ee; border-color:#b7d7b7; }}
  .badge.polarity {{ background:#fff4e5; border-color:#e8c9a0; }}
  .kv {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:4px 16px; margin:12px 0; }}
  .kv span {{ color:var(--muted); font-size:12px; margin-right:6px; }}
  h4 {{ margin:18px 0 6px; font-size:14px; }}
  blockquote {{ margin:8px 0; padding:12px 16px; background:#f6f8fa; border-left:4px solid var(--accent); border-radius:0 8px 8px 0; }}
  blockquote p {{ margin:0 0 8px; font-family:Georgia,"Times New Roman",serif; font-size:16px; }}
  .meta {{ color:var(--muted); font-size:12px; display:flex; gap:14px; flex-wrap:wrap; }}
  .versions {{ margin:4px 0; padding-left:20px; }}
  .versions code {{ word-break:break-all; }}
  .note {{ color:var(--muted); font-size:13px; }}
  ul.judgments {{ margin:4px 0; padding-left:20px; }}
  footer {{ border-top:1px solid var(--line); padding:18px 32px 36px; color:var(--muted); font-size:12px; background:#fff; }}
  footer code {{ word-break:break-all; }}
  .boundary {{ background:#fff8e6; border:1px solid #ecd9a6; border-radius:8px; padding:10px 14px; font-size:13px; }}
  @media (max-width:720px) {{ .stats {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<header>
  <h1>{_e(scholar.get("name", ""))} · 引用影响力证据链</h1>
  <p>{_e(scholar.get("institution", ""))} · {_e(work.get("title", ""))} ({_e(work.get("year", ""))})</p>
  <p>Spec {_e(manifest.get("spec_version", "0.2"))} · run_id <code>{_e(manifest.get("run_id", ""))}</code></p>
</header>
<main>
  <p class="boundary"><b>Phase 0 边界：</b>本地 fixture、单条链路、不联网、不调用 LLM。
  数字来自 evidence 行现算；结论只用于验证骨架，不代表真实全量调研。</p>

  <section class="stats">{stats_html}</section>

  <h2>证据</h2>
  {''.join(cards) if cards else '<p class="note">本次运行没有证据行。</p>'}
</main>
<footer>
  <p>exit_status：<b>{_e(manifest.get("exit_status", ""))}</b> ·
     started_at：{_e(manifest.get("started_at", ""))} ·
     ended_at：{_e(manifest.get("ended_at", ""))}</p>
  <p>input_hash：<code>{_e(manifest.get("input_hash", ""))}</code></p>
  <p>code_sha：<code>{_e(manifest.get("code_sha", ""))}</code></p>
  <p>计数：{_e(", ".join(f"{k}={v}" for k, v in counts.items()))}</p>
</footer>
</body>
</html>
"""
