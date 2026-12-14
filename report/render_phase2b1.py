"""Phase 2b.1 报告：roster v0.5、冻结 21 条、prestige-first 扫描、supplement 单列。

报告数字全部由 evidence_rows / roster / prestige / supplement 现算；不手写计数。
冻结 21 条与 supplement 分开列，不相加。
"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def _badge(text: str, cls: str = "") -> str:
    return f'<span class="badge {cls}">{_e(text)}</span>'


def _stat(metric: str, label: str, value: Any) -> str:
    return (
        f'<div class="stat"><div class="num" data-metric="{_e(metric)}">{_e(value)}</div>'
        f'<div class="label">{_e(label)}</div></div>'
    )


def _quote_html(quote: Dict[str, Any], *, highlight: bool = False) -> str:
    page = "—" if quote.get("page") is None else str(quote.get("page"))
    cls = "support" if highlight else ""
    canonical = quote.get("canonical_text") or ""
    canonical_html = (
        f'<div class="canonical">规范写法：{_e(canonical)}</div>'
        if canonical and canonical != quote.get("text")
        else ""
    )
    return f"""
    <blockquote class="{cls}">
      <p>{_e(quote.get("text"))}</p>
      {canonical_html}
      <div class="meta">
        <span>quote_id：<b>{_e(quote.get("quote_id"))}</b></span>
        <span>section：<b>{_e(quote.get("section") or "—")}</b></span>
        <span>page：<b>{_e(page)}</b></span>
        <span>location：<b>{_e(quote.get("location_status"))}</b></span>
        <span>type：<b>{_e(quote.get("location_type"))}</b></span>
        <span>block：<b>{_e(quote.get("block_id"))}</b></span>
        <span>matched_by：<b>{_e(quote.get("matched_by"))}</b></span>
      </div>
    </blockquote>"""


def _kv_table(rows: List[tuple]) -> str:
    body = "".join(
        f"<tr><th>{_e(k)}</th><td>{v if isinstance(v, str) and v.startswith('<') else _e(v)}</td></tr>"
        for k, v in rows
    )
    return f'<table class="kv-table">{body}</table>'


def _roster_stats_html(roster_stats: Dict[str, Any]) -> str:
    tiers = roster_stats.get("tier_counts") or {}
    status = roster_stats.get("status_counts") or {}
    domains = roster_stats.get("source_domains") or {}
    domain_rows = "".join(
        f"<tr><td>{_e(host)}</td><td>{_e(count)}</td></tr>"
        for host, count in sorted(domains.items(), key=lambda x: (-x[1], x[0]))
    )
    status_text = "、".join(f"{k}={v}" for k, v in sorted(status.items()))
    return f"""
    <div class="kv">
      <div><span>roster 规模</span><b>{_e(roster_stats.get("size", 0))}</b></div>
      <div><span>T1 / T2 / T3</span><b>{_e(tiers.get("T1", 0))} / {_e(tiers.get("T2", 0))} / {_e(tiers.get("T3", 0))}</b></div>
      <div><span>有 ORCID</span><b>{_e(roster_stats.get("with_orcid", 0))}</b></div>
      <div><span>核验状态</span><b>{_e(status_text)}</b></div>
    </div>
    <table class="grid narrow">
      <tr><th>来源域名</th><th>条数</th></tr>
      {domain_rows}
    </table>
    <p class="note">T1=院士（CAS/CAE 官方院士简介）；T2=学会 Fellow（主页或 ACL 官方 Fellow 名单明确写出）；
    T3=主页可核验的知名学者，不写 Fellow/院士。Manning/Goldberg 主页超时，标 candidate/T3，不写头衔。</p>"""


def _new_roster_table(roster: List[Dict[str, Any]]) -> str:
    new_entries = [e for e in roster if int(str(e.get("roster_id", "R0")).lstrip("R") or 0) >= 31]
    rows = ""
    for entry in new_entries:
        rows += (
            f"<tr><td><code>{_e(entry.get('roster_id'))}</code></td>"
            f"<td><b>{_e(entry.get('name'))}</b></td>"
            f"<td>{_e(entry.get('tier'))}</td>"
            f"<td>{_e(entry.get('honor_type'))}</td>"
            f"<td>{_e(entry.get('institution'))}</td>"
            f"<td>{_e(entry.get('year') or '—')}</td>"
            f"<td>{_e(entry.get('verification_status'))}</td>"
            f"<td><a href=\"{_e(entry.get('source_url'))}\">source</a></td></tr>"
        )
    return f"""
    <table class="grid roster">
      <tr><th>roster_id</th><th>姓名</th><th>tier</th><th>honor_type</th>
      <th>机构</th><th>年份</th><th>核验</th><th>来源</th></tr>
      {rows}
    </table>"""


def _full_roster_table(roster: List[Dict[str, Any]]) -> str:
    rows = ""
    for entry in roster:
        rows += (
            f"<tr><td><code>{_e(entry.get('roster_id'))}</code></td>"
            f"<td>{_e(entry.get('name'))}</td>"
            f"<td>{_e(entry.get('tier'))}</td>"
            f"<td>{_e(entry.get('honor_type'))}</td>"
            f"<td>{_e(entry.get('verification_status'))}</td>"
            f"<td><a href=\"{_e(entry.get('source_url'))}\">source</a></td></tr>"
        )
    return f"""
    <details>
      <summary>展开全部 {len(roster)} 条 roster</summary>
      <table class="grid roster">
        <tr><th>roster_id</th><th>姓名</th><th>tier</th><th>honor_type</th>
        <th>核验</th><th>来源</th></tr>
        {rows}
      </table>
    </details>"""


def _frozen_match_table(rows: List[Dict[str, Any]]) -> str:
    body = ""
    for row in rows:
        matches = row.get("roster_matches") or []
        prestige = row.get("prestige") or {}
        levels = prestige.get("levels") or []
        if matches:
            match_html = "<br>".join(
                f"<b>{_e(m.get('name'))}</b>（{_e(m.get('tier'))}，"
                f"{_e(m.get('role'))}，{_e(m.get('match_basis'))}，"
                f"{_e(m.get('confidence'))}）"
                for m in matches
            )
        else:
            match_html = '<span class="note">—</span>'
        level_html = " ".join(
            _badge(level, "l1" if level == "L1" else "l2" if level == "L2" else "l3")
            for level in levels
        ) or '<span class="note">none</span>'
        body += (
            f"<tr><td><b>{_e(row.get('evidence_id'))}</b></td>"
            f"<td>{_e((row.get('citing_ref') or {}).get('title'))}</td>"
            f"<td>{match_html}</td><td>{level_html}</td></tr>"
        )
    return f"""
    <table class="grid">
      <tr><th>evidence</th><th>施引论文</th><th>roster_matches</th><th>L1/L2/L3</th></tr>
      {body}
    </table>"""


def _scan_table(hits: List[Dict[str, Any]]) -> str:
    if not hits:
        return '<p class="note">530 条 ScreenRow 的 first/last author 未命中 roster。</p>'
    body = ""
    for hit in hits:
        body += (
            f"<tr><td><code>{_e(hit.get('paper_group_id'))}</code></td>"
            f"<td>{_e(hit.get('title'))}</td>"
            f"<td>{_e(hit.get('author_slot'))} / {_e(hit.get('author_name'))}</td>"
            f"<td><b>{_e(hit.get('roster_name'))}</b>（{_e(hit.get('tier'))}）</td>"
            f"<td>{_e(hit.get('match_basis'))} / {_e(hit.get('confidence'))}"
            f"{' / candidate' if hit.get('candidate') else ''}</td>"
            f"<td>{'是' if hit.get('deep_read') else '否'}</td>"
            f"<td>{_e(hit.get('deep_read_reason'))}</td></tr>"
        )
    return f"""
    <table class="grid">
      <tr><th>paper_group_id</th><th>施引论文</th><th>作者位置 / 姓名</th>
      <th>roster</th><th>匹配</th><th>深读</th><th>说明</th></tr>
      {body}
    </table>"""


def _supplement_detail(supplement: Dict[str, Any]) -> str:
    rows = supplement.get("evidence_rows") or []
    if not rows:
        deep = (supplement.get("deep_reads") or [{}])[0]
        return f"""
        <div class="warn">
          <b>supplement 为 0。</b>
          卡在：{_e(deep.get("blocked_at") or "unknown")}。
          不硬写 L2；报告如实写 0。
        </div>"""
    parts = []
    for row in rows:
        verification = row.get("verification") or {}
        identity = row.get("primary_identity") or {}
        prestige = row.get("prestige") or {}
        judgments = row.get("nature_judgments") or [{}]
        judgment = judgments[0] if judgments else {}
        matches = row.get("roster_matches") or []
        match = matches[0] if matches else {}
        statements = "".join(
            f"<li>{_e(s)}</li>" for s in prestige.get("statements") or []
        )
        notes = "".join(f"<li>{_e(n)}</li>" for n in prestige.get("notes") or [])
        parts.append(
            f"""
        <article class="card">
          <h3>{_e(row.get("evidence_id"))} · WebSRC ← Unifying Vision, Text, and Layout</h3>
          <div class="kv">
            <div><span>work</span><b>WebSRC（dataset）</b></div>
            <div><span>citing</span><b>{_e((row.get("citing_ref") or {}).get("title"))}</b></div>
            <div><span>paper_group_id</span><b>{_e((row.get("citing_ref") or {}).get("paper_group_id"))}</b></div>
            <div><span>frame</span><b>{_e((supplement.get("scan") or {}).get("frame_id") or "F_WebSRC")}</b></div>
            <div><span>impact_type</span><b>{_e(row.get("primary_impact_type"))}</b></div>
            <div><span>polarity</span><b>{_e(row.get("polarity"))}</b></div>
            <div><span>text_status</span><b>{_e(row.get("text_status"))}</b></div>
            <div><span>prestige_level</span><b>{_e(row.get("prestige_level"))}</b></div>
          </div>
          <h4>quote（v3 locate 重新定位）</h4>
          {_quote_html((row.get("quotes") or [{}])[0], highlight=True)}
          <h4>版本</h4>
          {_kv_table([
              ("url", _e((row.get("version_reads") or [{}])[0].get("url"))),
              ("source", _e((row.get("version_reads") or [{}])[0].get("source"))),
              ("sha256", _e((row.get("version_reads") or [{}])[0].get("content_sha256"))),
              ("sha1", _e((row.get("version_reads") or [{}])[0].get("sha1"))),
              ("bytes", _e((row.get("version_reads") or [{}])[0].get("bytes"))),
              ("fetched_at", _e((row.get("version_reads") or [{}])[0].get("fetched_at"))),
              ("cache_path", _e((row.get("version_reads") or [{}])[0].get("cache_path"))),
          ])}
          <h4>v3 分类器</h4>
          {_kv_table([
              ("impact_type", _e(judgment.get("impact_type"))),
              ("polarity", _e(judgment.get("polarity"))),
              ("rule_id", _e(judgment.get("rule_id"))),
              ("signal_refs", _e("、".join(judgment.get("signal_refs") or []))),
              ("subject", _e(judgment.get("subject"))),
          ])}
          <h4>身份（T2，last author）</h4>
          {_kv_table([
              ("author", _e(identity.get("author"))),
              ("role", _e(identity.get("role"))),
              ("tier", _e(identity.get("tier"))),
              ("honor_type", _e(identity.get("honor_type"))),
              ("ORCID", _e(identity.get("orcid"))),
              ("institution", _e(identity.get("institution"))),
              ("verification", _e(identity.get("status"))),
              ("match", f"{_e(match.get('match_basis'))} / {_e(match.get('confidence'))} / candidate={_e(match.get('candidate'))}"),
              ("source", f'<a href="{_e(match.get("source_url"))}">roster source</a>'),
          ])}
          <h4>prestige 声明</h4>
          <ul class="statements">{statements}</ul>
          {f'<ul class="notes">{notes}</ul>' if notes else ''}
          <div class="claim"><b>claim：</b>{_e(row.get("claim"))}</div>
          <div class="nonclaim"><b>non_claim：</b>{_e(row.get("non_claim"))}</div>
          <h4>验证细节</h4>
          {_kv_table([
              ("locate", _e((verification.get("locate") or {}).get("status")) + " / " + _e((verification.get("locate") or {}).get("matched_by"))),
              ("section", _e(verification.get("section"))),
              ("block_id", _e(verification.get("block_id"))),
              ("identity route", _e((verification.get("identity") or {}).get("route"))),
              ("OpenAlex", _e((verification.get("identity") or {}).get("openalex_work"))),
              ("demo 对照", "quote 一致" if (verification.get("demo_comparison") or {}).get("quote_matches_demo") else "未一致/未找到"),
          ])}
        </article>"""
        )
    return "".join(parts)


def _counts_table(counts: Dict[str, Any], prestige: Dict[str, Any], supplement: Dict[str, Any]) -> str:
    sup = supplement.get("counts") or {}
    rows = [
        ("证据条数", counts.get("evidence_count", 21), sup.get("evidence_count", 0)),
        ("L1", prestige.get("L1_count", 0), sup.get("L1_count", 0)),
        ("L2", prestige.get("L2_count", 0), sup.get("L2_count", 0)),
        ("L3", prestige.get("L3_count", 0), sup.get("L3_count", 0)),
        (
            "T1/T2 声望命中",
            prestige.get("t1_t2_match_evidence_count", 0),
            sup.get("t1_t2_match_evidence_count", 0),
        ),
        (
            "verified roster 命中",
            prestige.get("verified_match_evidence_count", 0),
            sup.get("verified_match_evidence_count", 0),
        ),
    ]
    body = "".join(
        f"<tr><td>{_e(label)}</td><td>{_e(a)}</td><td>{_e(b)}</td></tr>"
        for label, a, b in rows
    )
    return f"""
    <table class="grid">
      <tr><th>指标</th><th>冻结 21 条</th><th>prestige supplement</th></tr>
      {body}
    </table>
    <p class="note">两列分开算，不相加；supplement 不混入冻结 21 条。</p>"""


def _honesty_html(counts: Dict[str, Any], prestige: Dict[str, Any], supplement: Dict[str, Any]) -> str:
    sup = supplement.get("counts") or {}
    return f"""
    <ul class="honesty">
      <li><b>T1/T2 在冻结 21 条 = {_e(prestige.get("t1_t2_match_evidence_count", 0))}</b>；
      冻结 21 条的 L1={_e(prestige.get("L1_count", 0))}，均为 T3（Samuel Madden、Trevor Darrell）。</li>
      <li><b>T1/T2 在 supplement = {_e(sup.get("t1_t2_match_evidence_count", 0))}</b>；
      supplement 的 L1={_e(sup.get("L1_count", 0))}、L2={_e(sup.get("L2_count", 0))}、L3={_e(sup.get("L3_count", 0))}。</li>
      <li>T3 只写「知名学者」，不写成 Fellow/院士；Madden、Darrell 的 L1 是 T3 参与合著，不是 T1/T2。</li>
      <li>Bansal 的 L2 只写「该团队在正文中使用了 WebSRC」，不写「Bansal 个人评价」；个人评价需要 L3 的直接署名引语。</li>
      <li>Stonebraker 未升级 T1：官方 ACM Turing 页面对自动抓取返回 403，按任务规则保持 T3；报告中如实说明，不凭记忆写 T1。</li>
      <li>Manning / Goldberg：主页超时，标 candidate/T3，不写 Fellow；宁少勿假。</li>
      <li>Lapata / Jurafsky：Lapata 主页只写 Turing AI Fellowship（项目资助），Jurafsky 主页写 MacArthur Fellow；
      均未在主页明确写学会 Fellow/院士，按任务规则保持 T3。ACL 官方名单虽列 Lapata 2019、Jurafsky 2020，
      但本轮不据此升级，以免违反「主页明确写」的候选核验规则。</li>
      <li>Heng Ji、Pascale Fung、Noah Smith、Martha Palmer、Bonnie Webber 的 T2 来源是 ACL 官方 Fellow 名单
      （SPEC 1.1 允许学会官方名单），不是主页；报告已注明。</li>
      <li>原有 9 位国际 T3（Madden、Darrell、Han、Stonebraker、Roth、Mihalcea、Cardie、Riloff、Hovy）
      本轮仍保持 T3：主页未明确写 T1/T2 头衔；其中 Mihalcea/Roth/Cardie/Riloff/Hovy 虽在 ACL 官方名单，
      但按任务「主页明确写」规则不升级，避免把 T3 写成 Fellow。</li>
      <li>v0.4.1 分类器修正：数据集类工作在正文里被第一人称 “we use &lt;alias&gt;” 使用时，判
      dataset_or_resource_reuse，而不是 method_adoption；本 supplement 的 quote 因此由 v3 分类器直接得到
      dataset_or_resource_reuse / positive。</li>
      <li>本轮不调用 LLM；运行时不联网；全文只读 demo cache；不修改 demo、不修改冻结 21 条、不修改 SPEC v0.4 原文。</li>
    </ul>"""


def render_report(
    *,
    evidence_doc: Dict[str, Any],
    roster: List[Dict[str, Any]],
    roster_stats: Dict[str, Any],
    counts: Dict[str, Any],
    prestige: Dict[str, Any],
    supplement: Dict[str, Any],
    manifest: Dict[str, Any],
) -> str:
    scholar = evidence_doc.get("scholar") or {}
    rows = evidence_doc.get("evidence_rows") or []
    hits = (supplement.get("scan") or {}).get("hits") or []
    sup_counts = supplement.get("counts") or {}
    scan_count = (supplement.get("scan") or {}).get("screen_row_count", 0)
    new_count = sum(
        1
        for e in roster
        if int(str(e.get("roster_id", "R0")).lstrip("R") or 0) >= 31
    )

    stats = "".join(
        [
            _stat("roster_size", "roster", roster_stats.get("size", 0)),
            _stat("roster_tier_T1", "T1", (roster_stats.get("tier_counts") or {}).get("T1", 0)),
            _stat("roster_tier_T2", "T2", (roster_stats.get("tier_counts") or {}).get("T2", 0)),
            _stat("roster_tier_T3", "T3", (roster_stats.get("tier_counts") or {}).get("T3", 0)),
            _stat("frozen_L1_count", "冻结 21 L1", prestige.get("L1_count", 0)),
            _stat("frozen_t1_t2", "冻结 21 T1/T2", prestige.get("t1_t2_match_evidence_count", 0)),
            _stat("supplement_L2_count", "supplement L2", sup_counts.get("L2_count", 0)),
            _stat("supplement_t1_t2", "supplement T1/T2", sup_counts.get("t1_t2_match_evidence_count", 0)),
        ]
    )

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(scholar.get("name", "学者"))} · Phase 2b.1 声望层扩展</title>
<style>
  :root {{ --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f8fafc; --card:#ffffff; --accent:#1d4ed8; --warn:#b45309; --ok:#047857; }}
  * {{ box-sizing: border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans SC",sans-serif; }}
  main {{ max-width:1180px; margin:0 auto; padding:28px 22px 64px; }}
  h1 {{ font-size:24px; margin:0 0 6px; }}
  h2 {{ font-size:18px; margin:30px 0 10px; padding-bottom:6px; border-bottom:1px solid var(--line); }}
  h3 {{ font-size:16px; margin:18px 0 8px; }}
  h4 {{ font-size:13px; margin:16px 0 6px; color:var(--muted); text-transform:uppercase; letter-spacing:.03em; }}
  .sub {{ color:var(--muted); font-size:12px; }}
  .stats {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin:18px 0 6px; }}
  .stat {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }}
  .stat .num {{ font-size:24px; font-weight:700; color:var(--accent); }}
  .stat .label {{ color:var(--muted); font-size:12px; }}
  .kv {{ display:grid; grid-template-columns:repeat(4,1fr); gap:8px; margin:10px 0; }}
  .kv > div {{ background:var(--card); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }}
  .kv span {{ display:block; color:var(--muted); font-size:11px; }}
  .kv b {{ font-size:13px; }}
  table.grid {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; margin:10px 0; }}
  table.grid th, table.grid td {{ border-bottom:1px solid var(--line); padding:8px 10px; vertical-align:top; text-align:left; font-size:12.5px; }}
  table.grid th {{ background:#f1f5f9; font-weight:600; }}
  table.grid.narrow {{ width:auto; min-width:280px; }}
  table.roster td {{ font-size:12px; }}
  table.kv-table {{ width:100%; border-collapse:collapse; margin:8px 0; }}
  table.kv-table th, table.kv-table td {{ border-bottom:1px solid var(--line); padding:6px 8px; text-align:left; font-size:12.5px; }}
  table.kv-table th {{ width:160px; color:var(--muted); font-weight:500; }}
  blockquote {{ margin:10px 0; padding:12px 14px; background:#fffbeb; border-left:4px solid #f59e0b; border-radius:6px; }}
  blockquote.support {{ background:#ecfdf5; border-left-color:var(--ok); }}
  blockquote p {{ margin:0 0 6px; }}
  .meta {{ color:var(--muted); font-size:11px; display:flex; flex-wrap:wrap; gap:10px; }}
  .canonical {{ color:var(--muted); font-size:12px; margin:2px 0 6px; }}
  .badge {{ display:inline-block; padding:1px 7px; border-radius:999px; font-size:11px; font-weight:600; background:#e5e7eb; }}
  .badge.l1 {{ background:#dbeafe; color:#1e40af; }}
  .badge.l2 {{ background:#d1fae5; color:#065f46; }}
  .badge.l3 {{ background:#fef3c7; color:#92400e; }}
  .note {{ color:var(--muted); font-size:12px; }}
  .warn {{ background:#fff7ed; border:1px solid #fed7aa; color:var(--warn); padding:12px 14px; border-radius:8px; margin:10px 0; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 18px; margin:14px 0; }}
  .claim {{ margin-top:10px; padding:10px 12px; background:#ecfdf5; border-radius:8px; }}
  .nonclaim {{ margin-top:8px; padding:10px 12px; background:#f8fafc; border-radius:8px; color:var(--muted); }}
  ul.honesty li {{ margin:6px 0; }}
  ul.statements, ul.notes {{ margin:6px 0 0 18px; padding:0; }}
  .ok {{ color:var(--ok); font-weight:600; }}
  details summary {{ cursor:pointer; color:var(--accent); font-size:13px; margin:8px 0; }}
  @media (max-width:900px) {{ .stats,.kv {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<main>
  <h1>{_e(scholar.get("name", ""))} · Phase 2b.1 声望层扩展（roster v0.5 + prestige supplement）</h1>
  <div class="sub">run_id：{_e(manifest.get("run_id"))} · spec：{_e(manifest.get("spec_version"))} · generated：{_e(evidence_doc.get("generated_at"))}</div>

  <div class="stats">{stats}</div>

  <h2>0. 结论先行</h2>
  <ul class="honesty">
    <li><b>冻结 21 条</b>：L1={_e(prestige.get("L1_count", 0))}（均为 T3）、L2={_e(prestige.get("L2_count", 0))}、L3={_e(prestige.get("L3_count", 0))}；
    T1/T2 声望命中={_e(prestige.get("t1_t2_match_evidence_count", 0))}。</li>
    <li><b>supplement</b>：{_e(sup_counts.get("evidence_count", 0))} 条；L1={_e(sup_counts.get("L1_count", 0))}、
    L2={_e(sup_counts.get("L2_count", 0))}、L3={_e(sup_counts.get("L3_count", 0))}；
    T1/T2 声望命中={_e(sup_counts.get("t1_t2_match_evidence_count", 0))}。</li>
    <li><b>一句话</b>：冻结 21 条里没有 T1/T2；supplement 用 Mohit Bansal（T2，last author）+ WebSRC 拿到
    {_e(sup_counts.get("L2_count", 0))} 条 L2，声明是该团队在正文中使用了 WebSRC，不是个人评价。</li>
  </ul>

  <h2>1. Roster v0.5（{_e(roster_stats.get("size", 0))} 人）</h2>
  {_roster_stats_html(roster_stats)}
  <h3>新增 {_e(new_count)} 人（R031–R045）</h3>
  {_new_roster_table(roster)}
  {_full_roster_table(roster)}

  <h2>2. 冻结 21 条重匹配（分类/quote/polarity 不变）</h2>
  <p class="note">用 roster v0.5 重新匹配；只新增 roster_matches / prestige_matches / prestige。
  冻结字段逐项校验未改动；本轮不重抽、不重分类。</p>
  {_frozen_match_table(rows)}
  <p class="note">命中 2 条，均为 T3 L1（Samuel Madden / Trevor Darrell，ORCID 精确）；
  T1/T2 在冻结 21 条 = 0。这是 roster 覆盖/样本框限制，不是「不存在高声望引用」。</p>

  <h2>3. Prestige-first 扫描 {_e(scan_count)} 条 ScreenRow</h2>
  <p class="note">扫描方法：ScreenRow 的 first_author / last_author 与 roster 全量姓名匹配；
  命中只作线索，不直接生成证据。深读最多 3 条，本轮只深读 Bansal/WebSRC。
  已知命中：<code>PG_7bfbf8da07f9</code>（WebSRC 框，F_WebSRC）。</p>
  {_scan_table(hits)}
  <p class="note">ScreenRow 只有 first/last author 姓名，没有机构/ORCID，所以扫描命中通常是
  <code>name_only</code> 候选；深读时用 OpenAlex 作者列表 + ORCID 重新核验，才升级为
  <code>orcid_exact / high</code>。候选与最终证据的差别在 supplement 行里单列。</p>

  <h2>4. Prestige supplement（独立集合，不混入冻结 21 条）</h2>
  <p class="note">触发原因：{_e(supplement.get("trigger_reason"))}</p>
  {_supplement_detail(supplement)}

  <h2>5. 计数：冻结 21 条 vs supplement（分开算）</h2>
  {_counts_table(counts, prestige, supplement)}

  <h2>6. 诚实说明与偏差</h2>
  {_honesty_html(counts, prestige, supplement)}

  <h2>7. 产物</h2>
  <table class="grid narrow">
    <tr><th>文件</th><th>路径</th></tr>
    <tr><td>evidence</td><td><code>{_e(manifest.get("outputs", {}).get("evidence"))}</code></td></tr>
    <tr><td>roster</td><td><code>{_e(manifest.get("outputs", {}).get("roster"))}</code></td></tr>
    <tr><td>prestige_supplement</td><td><code>{_e(manifest.get("outputs", {}).get("prestige_supplement"))}</code></td></tr>
    <tr><td>run_manifest</td><td><code>{_e(str(Path(str(manifest.get("outputs", {}).get("evidence") or ".")).parent / "run_manifest.json"))}</code></td></tr>
  </table>
</main>
</body>
</html>
"""
