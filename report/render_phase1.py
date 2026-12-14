"""Phase 1 HTML 报告：按 3 篇代表作分节。

所有数字都由 evidence_rows / screen_rows 现算；work_reports 只提供框与抽样元数据。
"""

from __future__ import annotations

import html
from collections import Counter
from typing import Any, Dict, List, Optional

from core.schema import EvidenceRow, TextStatus, Polarity, evidence_counts


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _val(value: Any) -> str:
    return getattr(value, "value", value)


def _stat(metric: str, label: str, value: Any) -> str:
    return (
        f'<div class="stat"><div class="num" data-metric="{_e(metric)}">{_e(value)}</div>'
        f'<div class="label">{_e(label)}</div></div>'
    )


def _badge(text: str, cls: str = "") -> str:
    return f'<span class="badge {cls}">{_e(text)}</span>'


def _quote_html(quote) -> str:
    page = "—" if quote.page is None else str(quote.page)
    return f"""
    <blockquote>
      <p>{_e(quote.text)}</p>
      <div class="meta">
        <span>section：<b>{_e(quote.section or "—")}</b></span>
        <span>page：<b>{_e(page)}</b></span>
        <span>location：<b>{_e(_val(quote.location_status))}</b></span>
        <span>type：<b>{_e(_val(quote.location_type))}</b></span>
        <span>matched_by：<b>{_e(quote.matched_by or "—")}</b></span>
        <span>span：<b>{_e(list(quote.span))}</b></span>
      </div>
    </blockquote>"""


def _identity_html(identity, identity_confidence: Any) -> str:
    if identity is None:
        return '<p class="note">citation_only：没有可核验的引用者身份。</p>'
    return f"""
    <div class="kv">
      <div><span>作者</span><b>{_e(identity.author)}</b></div>
      <div><span>角色</span><b>{_e(identity.role)}</b></div>
      <div><span>身份状态</span><b>{_e(_val(identity.status))}</b></div>
      <div><span>ORCID</span><b>{_e(identity.orcid or "—")}</b></div>
      <div><span>机构</span><b>{_e(identity.institution or "—")}</b></div>
      <div><span>身份置信度</span><b>{_e(_val(identity_confidence))}</b></div>
    </div>
    <p class="note">核验依据：{_e(identity.evidence or "—")}</p>"""


def _evidence_card(row: EvidenceRow) -> str:
    pid = row.citing_ref.get("paper_group_id", "")
    title = row.citing_ref.get("title", "")
    year = row.citing_ref.get("year", "")
    venue = row.citing_ref.get("venue", "")
    doi = row.citing_ref.get("doi", "")
    authors = "; ".join(row.citing_ref.get("authors") or [])

    quotes_html = "".join(_quote_html(q) for q in row.quotes)
    versions_html = "".join(
        f"<li><code>{_e(v.url)}</code>"
        f"<span class=\"meta\">format {_e(v.format)} · fetched {_e(v.fetched_at)}"
        f" · sha256 {_e((v.content_sha256 or '—')[:16])}…</span></li>"
        for v in row.version_reads
    )
    judgments_html = "".join(
        f"<li><b>{_e(_val(j.impact_type))}</b> / {_e(_val(j.polarity))}；"
        f"signals：{_e('、'.join(j.signal_refs) or '—')}；"
        f"rule：<code>{_e(j.rule_id)}</code>；status：{_e(_val(j.status))}</li>"
        for j in row.nature_judgments
    )

    return f"""
    <article class="card" id="{_e(row.evidence_id)}">
      <div class="card-head">
        <div>
          <h3>{_e(row.evidence_id)} · {_e(title)}</h3>
          <p class="sub">{_e(year)} · {_e(venue or "—")} · DOI {_e(doi or "—")}</p>
          <p class="sub">引用者：{_e(authors or "—")}</p>
        </div>
        <div class="badges">
          {_badge(_val(row.record_kind), "kind")}
          {_badge(_val(row.primary_impact_type), "impact")}
          {_badge(_val(row.polarity), "polarity")}
          {_badge(_val(row.text_status), "status")}
        </div>
      </div>

      <div class="kv">
        <div><span>paper_group_id</span><b>{_e(pid)}</b></div>
        <div><span>证据置信度</span><b>{_e(_val(row.evidence_confidence))}</b></div>
        <div><span>身份置信度</span><b>{_e(_val(row.identity_confidence))}</b></div>
      </div>

      <h4>原文 quote</h4>
      {quotes_html or '<p class="note">没有可定位 quote（citation_only）。</p>'}

      <h4>所读版本</h4>
      <ul class="versions">{versions_html or "<li>无全文版本</li>"}</ul>

      <h4>引用者身份</h4>
      {_identity_html(row.primary_identity, row.identity_confidence)}

      <h4>规则判断</h4>
      <ul class="judgments">{judgments_html or "<li>citation_only：不判性质。</li>"}</ul>

      <h4>能证明 / 不能证明</h4>
      <p class="note"><b>能：</b>{_e(row.claim or "—")}</p>
      <p class="note"><b>不能：</b>{_e(row.non_claim or "—")}</p>
    </article>"""


def _work_counts(
    rows: List[EvidenceRow], screen: List[Dict[str, Any]], frame_id: str
) -> Dict[str, int]:
    screen_rows = [r for r in screen if r.get("frame_id") == frame_id]
    selected = [
        r
        for r in screen_rows
        if r.get("status") in ("selected", "deep_read", "evidence_created")
    ]
    located = [
        r
        for r in rows
        if _val(r.text_status) == TextStatus.fulltext_located.value
    ]
    positive = [r for r in rows if _val(r.polarity) == Polarity.positive.value]
    unknown = [
        r
        for r in rows
        if _val(r.text_status)
        in (
            TextStatus.no_context_no_fulltext.value,
            TextStatus.context_only.value,
            TextStatus.fulltext_not_located.value,
        )
    ]
    return {
        "screen_rows": len(screen_rows),
        "selected": len(selected),
        "located": len(located),
        "positive": len(positive),
        "unknown": len(unknown),
        "evidence": len(rows),
        "citation_only": sum(1 for r in rows if _val(r.record_kind) == "citation_only"),
    }


def _funnel_html(frame: Dict[str, Any], counts: Dict[str, int]) -> str:
    n_source = frame.get("N_source_reported")
    cap = frame.get("cap", 200)
    n_frame = frame.get("N_frame", 0)
    n_after = frame.get("N_after_exclusion", n_frame)
    truncated = bool(frame.get("truncated"))
    unavailable = int(frame.get("fulltext_unavailable") or 0)
    rows = [
        ("N_source_reported", n_source if n_source is not None else "—"),
        ("cap", cap),
        ("N_frame", n_frame),
        ("N_after_exclusion", n_after),
        ("selected", counts["selected"]),
        ("located（正文 quote 定位）", counts["located"]),
        ("positive", counts["positive"]),
        ("unknown", counts["unknown"]),
        ("fulltext_unavailable", unavailable),
        ("truncated", "true" if truncated else "false"),
    ]
    body = "".join(
        f"<tr><th>{_e(k)}</th><td>{_e(v)}</td></tr>" for k, v in rows
    )
    return f'<table class="funnel">{body}</table>'


def _sampling_html(sampling: Dict[str, Any]) -> str:
    if not sampling:
        return '<p class="note">本次没有抽样记录。</p>'
    pool = sampling.get("pool_sizes") or {}
    requested = sampling.get("requested") or {}
    selected = sampling.get("selected_by_pool") or {}
    empty = sampling.get("empty_stratum") or []
    reallocated = sampling.get("reallocated") or []
    strata = (sampling.get("stratification") or {}).get("stratum_counts") or {}
    return f"""
    <div class="kv">
      <div><span>random_seed</span><b>{_e(sampling.get("seed", "—"))}</b></div>
      <div><span>pool sizes</span><b>{_e(pool)}</b></div>
      <div><span>requested</span><b>{_e(requested)}</b></div>
      <div><span>selected_by_pool</span><b>{_e(selected)}</b></div>
      <div><span>Spec stratum counts</span><b>{_e(strata)}</b></div>
      <div><span>empty_stratum</span><b>{_e(empty or "—")}</b></div>
    </div>
    <p class="note">复现规则：{_e(sampling.get("reproducible", "—"))}。coverage 是 random 层里的低质池
    （无 context / 付费墙 / 老论文），不是第四个 Spec 层；报告按 context / coverage / random 三池抽样，
    Spec 层仍是 prestige / context / random。重分配：{_e(reallocated or "无")}。</p>"""


def _filter_trace(rows: List[EvidenceRow]) -> str:
    if not rows:
        return '<p class="note">没有证据行。</p>'
    items = []
    for row in rows:
        keep = (
            _val(row.polarity) in ("positive", "mixed")
            and _val(row.text_status) == TextStatus.fulltext_located.value
        )
        reason = (
            "进入正向/混合结论"
            if keep
            else (
                "仅 S2 context / 未定位全文"
                if _val(row.text_status) != TextStatus.fulltext_located.value
                else f"未计入正向：polarity={_val(row.polarity)}"
            )
        )
        items.append(
            f"<li><b>{_e(row.evidence_id)}</b> · {_e(row.citing_ref.get('title', ''))} · "
            f"{_e(_val(row.record_kind))} / {_e(_val(row.polarity))} / "
            f"{_e(_val(row.text_status))} — {_e(reason)}</li>"
        )
    return "<ul class=\"trace\">" + "".join(items) + "</ul>"


def _conclusion(rows: List[EvidenceRow], counts: Dict[str, int]) -> str:
    if not rows:
        return "本次没有形成证据行；不能把“没找到”写成“不存在”。"
    impacts = Counter(_val(r.primary_impact_type) for r in rows)
    identities = Counter(
        _val(r.primary_identity.status) if r.primary_identity else "none" for r in rows
    )
    positive_impacts = Counter(
        _val(r.primary_impact_type)
        for r in rows
        if _val(r.polarity) == Polarity.positive.value
    )
    return (
        f"抽样 {counts['selected']} 条，形成 {counts['evidence']} 条证据行；"
        f"{counts['located']} 条在正文中定位到 quote，{counts['positive']} 条判为正向，"
        f"{counts['unknown']} 条为未知/仅上下文。"
        f"正向类型分布：{dict(positive_impacts) or '无'}。"
        f"全部证据的 impact_type 分布：{dict(impacts)}；"
        f"身份状态分布：{dict(identities)}。"
        "这些数字只代表 S2/OpenAlex 框内的抽样，不代表全部引用或学者总体影响力。"
    )


def _decisions_html(decisions: List[Dict[str, Any]]) -> str:
    if not decisions:
        return '<p class="note">没有 Decision 记录。</p>'
    items = []
    for d in decisions:
        items.append(
            f"<li><b>{_e(d.get('decision_id', '—'))}</b> · stage={_e(d.get('stage', '—'))} · "
            f"trigger={_e(d.get('trigger', '—'))} · rule={_e(d.get('rule', '—'))} · "
            f"chosen={_e(d.get('chosen', '—'))}</li>"
        )
    return '<ul class="trace">' + ''.join(items) + '</ul>'


def render_report(
    *,
    scholar: Dict[str, Any],
    work_reports: List[Dict[str, Any]],
    evidence_rows: List[EvidenceRow],
    screen_rows: List[Dict[str, Any]],
    manifest: Dict[str, Any],
    cache_stats: Optional[Dict[str, Any]] = None,
    decisions: Optional[List[Dict[str, Any]]] = None,
) -> str:
    counts = evidence_counts(evidence_rows) if evidence_rows else {
        "evidence_count": 0,
        "quote_count": 0,
        "positive_count": 0,
        "fulltext_located_count": 0,
        "fulltext_exact_count": 0,
        "fulltext_fuzzy_count": 0,
        "evidence_record_count": 0,
        "citation_only_count": 0,
    }
    selected_count = sum(
        1
        for r in screen_rows
        if r.get("status") in ("selected", "deep_read", "evidence_created")
    )
    cache_stats = cache_stats or {}
    by_source = cache_stats.get("by_source") or {}
    rate_limited = cache_stats.get("rate_limited", 0)
    cache_hits = cache_stats.get("cache_hits", 0)

    stats_html = "".join(
        [
            _stat("evidence_count", "证据行", counts["evidence_count"]),
            _stat("positive_count", "正向", counts["positive_count"]),
            _stat("fulltext_located_count", "正文定位", counts["fulltext_located_count"]),
            _stat("screen_row_count", "ScreenRow", len(screen_rows)),
            _stat("selected_count", "抽样", selected_count),
            _stat("cache_hits", "缓存命中", cache_hits),
            _stat("rate_limited", "429", rate_limited),
        ]
    )

    sections = []
    for i, wr in enumerate(work_reports, start=1):
        work = wr.get("work") or {}
        frame = wr.get("frame") or {}
        wid = work.get("work_id", "")
        frame_id = frame.get("frame_id", "")
        rows = [r for r in evidence_rows if r.work_id == wid]
        wc = _work_counts(rows, screen_rows, frame_id)
        aliases = work.get("aliases") or []
        sections.append(
            f"""
        <section class="work" id="work-{_e(work.get("work_key", i))}">
          <div class="work-head">
            <div>
              <h2>{_e(i)}. {_e(work.get("title", ""))} ({_e(work.get("year", ""))})</h2>
              <p class="sub">{_e(work.get("kind_zh") or work.get("kind") or "—")} · 别名 {_e("、".join(aliases) or "—")} · work_id <code>{_e(wid)}</code></p>
            </div>
            <div class="badges">
              {_badge(f"selected {wc['selected']}", "impact")}
              {_badge(f"located {wc['located']}", "kind")}
              {_badge(f"positive {wc['positive']}", "polarity")}
            </div>
          </div>

          <p><b>贡献：</b>{_e(work.get("contribution", "—"))}</p>
          <p><b>筛选依据：</b>{_e(work.get("selection_reason", "—"))}</p>

          <h3>漏斗</h3>
          {_funnel_html(frame, wc)}

          <h3>抽样依据</h3>
          {_sampling_html(wr.get("sampling") or {})}

          <h3>7 条证据</h3>
          {''.join(_evidence_card(r) for r in rows) or '<p class="note">本次没有证据行。</p>'}

          <h3>过滤留痕</h3>
          {_filter_trace(rows)}

          <h3>未知</h3>
          <p class="note">{_e(
              f"未取得全文或未定位 quote：{wc['unknown']} 条；fulltext_unavailable：{frame.get('fulltext_unavailable', 0)}。"
              if wc['unknown'] or frame.get('fulltext_unavailable')
              else "本次抽样没有标记为未知的行。"
          )}</p>

          <h3>单篇结论</h3>
          <p class="conclusion">{_e(_conclusion(rows, wc))}</p>
        </section>"""
        )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>引用影响力报告 · {_e(scholar.get("name", ""))} · Phase 1</title>
<style>
  :root {{ --ink:#1f2328; --muted:#59636e; --line:#d8dee4; --paper:#fbfaf7; --accent:#7a4b2a; --good:#1f6f3f; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--paper); color:var(--ink);
         font:15px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  header {{ padding:28px 32px 18px; border-bottom:1px solid var(--line); background:#fff; }}
  header h1 {{ margin:0 0 6px; font-size:24px; }}
  header p {{ margin:2px 0; color:var(--muted); }}
  main {{ max-width:1080px; margin:0 auto; padding:24px 20px 48px; }}
  .stats {{ display:grid; grid-template-columns:repeat(7,1fr); gap:10px; margin:18px 0 24px; }}
  .stat {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px; text-align:center; }}
  .num {{ font-size:24px; font-weight:700; color:var(--accent); }}
  .label {{ color:var(--muted); font-size:12px; }}
  .work {{ background:#fff; border:1px solid var(--line); border-radius:14px; padding:22px; margin:22px 0; }}
  .work-head {{ display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap; }}
  .work h2 {{ margin:0 0 4px; font-size:21px; }}
  .sub {{ margin:0; color:var(--muted); font-size:13px; }}
  .badges {{ display:flex; gap:6px; align-items:flex-start; flex-wrap:wrap; }}
  .badge {{ border-radius:999px; padding:2px 10px; font-size:12px; border:1px solid var(--line); background:#f6f8fa; }}
  .badge.impact {{ background:#eef6ee; border-color:#b7d7b7; }}
  .badge.polarity {{ background:#fff4e5; border-color:#e8c9a0; }}
  .badge.kind {{ background:#eef2fb; border-color:#b9c8e8; }}
  .kv {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:4px 16px; margin:10px 0; }}
  .kv span {{ color:var(--muted); font-size:12px; margin-right:6px; }}
  table.funnel {{ border-collapse:collapse; margin:6px 0 12px; width:min(620px,100%); }}
  table.funnel th, table.funnel td {{ border-bottom:1px solid var(--line); padding:4px 8px; text-align:left; font-size:13px; }}
  table.funnel th {{ color:var(--muted); font-weight:500; }}
  .card {{ border:1px solid var(--line); border-radius:12px; padding:18px; margin:16px 0; background:#fdfdfc; }}
  .card-head {{ display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap; }}
  .card h3 {{ margin:0 0 4px; font-size:17px; }}
  h3 {{ margin:22px 0 6px; font-size:16px; }}
  h4 {{ margin:16px 0 6px; font-size:14px; }}
  blockquote {{ margin:8px 0; padding:12px 16px; background:#f6f8fa; border-left:4px solid var(--accent); border-radius:0 8px 8px 0; }}
  blockquote p {{ margin:0 0 8px; font-family:Georgia,"Times New Roman",serif; font-size:16px; }}
  .meta {{ color:var(--muted); font-size:12px; display:flex; gap:14px; flex-wrap:wrap; }}
  .versions {{ margin:4px 0; padding-left:20px; }}
  .versions code {{ word-break:break-all; }}
  .note {{ color:var(--muted); font-size:13px; }}
  ul.judgments, ul.trace {{ margin:4px 0; padding-left:20px; }}
  .conclusion {{ background:#f3f8f3; border:1px solid #cfe2cf; border-radius:8px; padding:10px 14px; }}
  .boundary {{ background:#fff8e6; border:1px solid #ecd9a6; border-radius:8px; padding:10px 14px; font-size:13px; }}
  footer {{ border-top:1px solid var(--line); padding:18px 32px 36px; color:var(--muted); font-size:12px; background:#fff; }}
  footer code {{ word-break:break-all; }}
  @media (max-width:820px) {{ .stats {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<header>
  <h1>{_e(scholar.get("name", ""))} · 引用影响力证据链 · Phase 1</h1>
  <p>{_e(scholar.get("institution", ""))} · 3 篇代表作 · 每篇 7 条施引论文</p>
  <p>Spec {_e(manifest.get("spec_version", "0.2"))} · run_id <code>{_e(manifest.get("run_id", ""))}</code> · exit_status <b>{_e(manifest.get("exit_status", ""))}</b></p>
</header>
<main>
  <p class="boundary"><b>Phase 1 边界：</b>真实数据源（S2 主抓被引/contexts，OpenAlex 主抓作者/机构），cache-first；
  不接 roster/声望，<code>prestige_matches[]</code> 为空；不调用 LLM；分类是确定性规则；未做 G1/G2/G3 评测。
  结论只代表 S2/OpenAlex 框内抽样，不代表全部引用或学者总体影响力。</p>

  <section class="stats">{stats_html}</section>

  <p class="note">缓存命中 {_e(cache_hits)} 次；网络请求 {_e(cache_stats.get("network_requests", 0))} 次；
  重试 {_e(cache_stats.get("retries", 0))} 次；429 {_e(rate_limited)} 次；全文下载 {_e(cache_stats.get("fulltext_downloads", 0))} 次。
  分源统计：<code>{_e(by_source)}</code>。</p>

  {''.join(sections)}

  <section class="work">
    <h2>降级与决策记录</h2>
    <p class="note">包括 S2 路由降级（DOI → arXiv → title）、fulltext 不可得、身份源降级、
    抽样空层重分配与可读性偏好。完整记录见 evidence.json / frames.json / run_log.jsonl。</p>
    {_decisions_html(decisions or [])}
  </section>
</main>
<footer>
  <p>计数：{_e(", ".join(f"{k}={v}" for k, v in counts.items()))}</p>
  <p>started_at：{_e(manifest.get("started_at", ""))} · ended_at：{_e(manifest.get("ended_at", ""))}</p>
  <p>input_hash：<code>{_e(manifest.get("input_hash", ""))}</code></p>
  <p>code_sha：<code>{_e(manifest.get("code_sha", ""))}</code></p>
  <p>notes：{_e(manifest.get("notes", ""))}</p>
</footer>
</body>
</html>
"""
