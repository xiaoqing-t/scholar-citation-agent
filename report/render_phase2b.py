"""Phase 2b 报告：roster 表、匹配表、L1/L2/L3、positive 支撑 quote。

报告数字全部由 evidence_rows / roster / prestige 现算；不手写计数。
E021 展示 bug 的修复点：positive 行按 `nature_judgments[].quote_id` 取
支撑 quote，而不是 `quotes[0]`。
"""

from __future__ import annotations

import html
from collections import Counter
from typing import Any, Dict, List, Optional

from report.quote_select import positive_judgment, positive_quote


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
    return f"""
    <blockquote class="{cls}">
      <p>{_e(quote.get("text"))}</p>
      <div class="meta">
        <span>quote_id：<b>{_e(quote.get("quote_id"))}</b></span>
        <span>section：<b>{_e(quote.get("section") or "—")}</b></span>
        <span>page：<b>{_e(page)}</b></span>
        <span>location：<b>{_e(quote.get("location_status"))}</b></span>
        <span>type：<b>{_e(quote.get("location_type"))}</b></span>
      </div>
    </blockquote>"""


def _roster_table(roster: List[Dict[str, Any]]) -> str:
    rows = ""
    for entry in roster:
        rows += (
            f"<tr><td><code>{_e(entry.get('roster_id'))}</code></td>"
            f"<td><b>{_e(entry.get('name'))}</b><br><span class=\"note\">"
            f"{_e('、'.join(entry.get('aliases') or []) or '—')}</span></td>"
            f"<td>{_e(entry.get('tier'))}</td>"
            f"<td>{_e(entry.get('honor_type'))}</td>"
            f"<td>{_e(entry.get('institution'))}</td>"
            f"<td>{_e(entry.get('year') or '—')}</td>"
            f"<td>{_e(entry.get('verification_status'))}</td>"
            f"<td><a href=\"{_e(entry.get('source_url'))}\">source</a></td></tr>"
        )
    return f"""
    <table class="grid roster">
      <tr><th>roster_id</th><th>姓名 / 别名</th><th>tier</th><th>honor_type</th>
      <th>机构</th><th>年份</th><th>核验</th><th>来源</th></tr>
      {rows}
    </table>"""


def _roster_coverage(roster_stats: Dict[str, Any]) -> str:
    tiers = roster_stats.get("tier_counts") or {}
    status = roster_stats.get("status_counts") or {}
    domains = roster_stats.get("source_domains") or {}
    domain_rows = "".join(
        f"<tr><td>{_e(host)}</td><td>{_e(count)}</td></tr>"
        for host, count in sorted(domains.items(), key=lambda x: (-x[1], x[0]))
    )
    return f"""
    <div class="kv">
      <div><span>roster 规模</span><b>{_e(roster_stats.get("size", 0))}</b></div>
      <div><span>T1 / T2 / T3</span><b>{_e(tiers.get("T1", 0))} / {_e(tiers.get("T2", 0))} / {_e(tiers.get("T3", 0))}</b></div>
      <div><span>有 ORCID</span><b>{_e(roster_stats.get("with_orcid", 0))}</b></div>
      <div><span>核验状态</span><b>{_e(status)}</b></div>
    </div>
    <table class="grid narrow">
      <tr><th>来源域名</th><th>条数</th></tr>
      {domain_rows}
    </table>
    <p class="note">T1=院士（CAS/CAE 官方院士简介）；T2=学会 Fellow（大学主页明确写出）；
    T3=大学/机构主页可核验的知名学者，不写 Fellow/院士。T3 的 honor_type 只写“知名学者”。</p>"""


def _match_table(rows: List[Dict[str, Any]]) -> str:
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


def _positive_table(rows: List[Dict[str, Any]]) -> str:
    positives = [r for r in rows if r.get("polarity") == "positive"]
    if not positives:
        return '<p class="note">本次没有 positive。</p>'
    cards = ""
    for row in positives:
        judgment = positive_judgment(row) or {}
        support = positive_quote(row)
        cards += f"""
        <article class="card positive">
          <h3>{_e(row.get("evidence_id"))} · {_e((row.get("citing_ref") or {}).get("title"))}</h3>
          <p class="sub">{_e(row.get("primary_impact_type"))} / {_e(row.get("polarity"))}
          · paper_group_id <code>{_e((row.get("citing_ref") or {}).get("paper_group_id"))}</code>
          · 支撑 quote_id <code>{_e(judgment.get("quote_id"))}</code></p>
          <blockquote class="support"><p>{_e(support)}</p></blockquote>
          <p class="note"><b>判断理由：</b>{_e(judgment.get("rationale") or "—")}</p>
        </article>"""
    return cards


def _evidence_card(row: Dict[str, Any]) -> str:
    citing = row.get("citing_ref") or {}
    prestige = row.get("prestige") or {}
    matches = row.get("roster_matches") or []
    levels = prestige.get("levels") or []
    support_id = (positive_judgment(row) or {}).get("quote_id") if row.get("polarity") == "positive" else None
    quotes_html = "".join(
        _quote_html(q, highlight=bool(support_id and q.get("quote_id") == support_id))
        for q in (row.get("quotes") or [])
    )
    judgments_html = "".join(
        f"<li><b>{_e(j.get('impact_type'))}</b> / {_e(j.get('polarity'))}；"
        f"quote_id=<code>{_e(j.get('quote_id'))}</code>；"
        f"signals：{_e('、'.join(j.get('signal_refs') or []) or '—')}</li>"
        for j in (row.get("nature_judgments") or [])
    )
    if matches:
        match_html = "<ul>" + "".join(
            f"<li><b>{_e(m.get('name'))}</b> · {_e(m.get('tier'))} · {_e(m.get('honor_type'))}"
            f" · role={_e(m.get('role'))} · basis={_e(m.get('match_basis'))}"
            f" · confidence={_e(m.get('confidence'))}"
            f" · <a href=\"{_e(m.get('source_url'))}\">source</a></li>"
            for m in matches
        ) + "</ul>"
    else:
        match_html = '<p class="note">roster_matches：空（0 命中）。</p>'
    statements = "".join(f"<li>{_e(s)}</li>" for s in prestige.get("statements") or [])
    notes = "".join(f"<li>{_e(s)}</li>" for s in prestige.get("notes") or [])
    level_badges = " ".join(
        _badge(level, "l1" if level == "L1" else "l2" if level == "L2" else "l3")
        for level in levels
    ) or '<span class="badge">none</span>'
    return f"""
    <article class="card" id="{_e(row.get("evidence_id"))}">
      <div class="card-head">
        <div>
          <h3>{_e(row.get("evidence_id"))} · {_e(citing.get("title"))}</h3>
          <p class="sub">{_e(citing.get("year"))} · {_e(citing.get("venue") or "—")}
          · paper_group_id <code>{_e(citing.get("paper_group_id"))}</code></p>
        </div>
        <div class="badges">
          {_badge(str(row.get("primary_impact_type")), "impact")}
          {_badge(str(row.get("polarity")), "polarity")}
          {_badge(str(row.get("text_status")), "status")}
          {level_badges}
        </div>
      </div>
      <h4>原文 quote（positive 行高亮支撑句）</h4>
      {quotes_html or '<p class="note">没有可定位 quote。</p>'}
      <h4>规则判断</h4>
      <ul class="judgments">{judgments_html or "<li>citation_only：不判性质。</li>"}</ul>
      <h4>roster 匹配</h4>
      {match_html}
      <h4>声望声明（独立于 polarity）</h4>
      <ul class="statements">{statements or "<li>无 L1/L2/L3。</li>"}</ul>
      {f'<ul class="notes">{notes}</ul>' if notes else ''}
    </article>"""


def _supplement_html(supplement: Dict[str, Any]) -> str:
    if not supplement.get("triggered"):
        diagnostic = supplement.get("t1_t2_diagnostic") or {}
        diag_html = ""
        if diagnostic:
            diag_html = (
                f"<p class=\"note\">{_e(diagnostic.get('note'))}"
                f"结果：<b>{_e(diagnostic.get('result'))}</b>；"
                f"候选数：{_e(len(diagnostic.get('candidates') or []))}。</p>"
            )
        return f"""
        <p class="note">{_e(supplement.get("reason") or "未触发。")}</p>
        {diag_html}
        <p class="note">补查集合为空；冻结 21 条与 prestige supplement 不混在一起。</p>"""
    candidates = supplement.get("candidates") or []
    if not candidates:
        return f"""
        <p class="note">{_e(supplement.get("note") or "补查为 0。")}</p>
        <p class="note">结论：本次 roster 未命中；声望层需要扩大 roster/样本。</p>"""
    rows = "".join(
        f"<tr><td>{_e(c.get('paper_group_id'))}</td><td>{_e(c.get('title'))}</td>"
        f"<td>{_e(c.get('author'))}（{_e(c.get('author_slot'))}）</td>"
        f"<td>{_e(c.get('roster_name'))} / {_e(c.get('tier'))}</td>"
        f"<td>{_e(c.get('match_basis'))}</td><td>{_e(c.get('status'))}</td></tr>"
        for c in candidates
    )
    return f"""
    <p class="note">{_e(supplement.get("note") or "")}</p>
    <table class="grid">
      <tr><th>paper_group_id</th><th>施引论文</th><th>作者</th><th>roster</th>
      <th>匹配依据</th><th>状态</th></tr>
      {rows}
    </table>
    <p class="note">这些是独立候选，未深读、未生成证据，不混进冻结 21 条。</p>"""


def _honesty_html(counts: Dict[str, int], prestige: Dict[str, int]) -> str:
    l1 = prestige.get("L1_count", 0)
    l2 = prestige.get("L2_count", 0)
    l3 = prestige.get("L3_count", 0)
    t12 = prestige.get("t1_t2_match_evidence_count", 0)
    matches = prestige.get("roster_match_evidence_count", 0)
    if matches == 0:
        head = "本次 0 命中：冻结 21 条的作者名单没有匹配到 roster。"
        tail = (
            "这不是「不存在高声望引用」，而是 roster 覆盖/样本框限制。"
            "报告不硬凑；Phase 3 前应扩大 roster 或样本。"
        )
    else:
        head = f"非 0：{matches} 条证据命中 roster；其中 T1/T2 声望匹配 {t12} 条。"
        tail = (
            "若 T1/T2 为 0，则不能写「某 Fellow/院士参与合著」；"
            "T3 命中只能写「知名学者参与合著（无 T1/T2 头衔核验）」。"
        )
    return f"""
    <div class="boundary">
      <p><b>{_e(head)}</b></p>
      <p>L1={_e(l1)}，L2={_e(l2)}，L3={_e(l3)}。{_e(tail)}</p>
      <p>L3 找不到就写 0；本轮没有硬凑 L3。L1/L2/L3 是独立声明，不改变 polarity。</p>
    </div>"""


def render_report(
    *,
    evidence_doc: Dict[str, Any],
    roster: List[Dict[str, Any]],
    roster_stats: Dict[str, Any],
    counts: Dict[str, int],
    prestige: Dict[str, int],
    supplement: Dict[str, Any],
    manifest: Dict[str, Any],
) -> str:
    rows = list(evidence_doc.get("evidence_rows") or [])
    scholar = evidence_doc.get("scholar") or {}
    stats_html = "".join(
        [
            _stat("evidence_count", "冻结证据", counts.get("evidence_count", 0)),
            _stat("positive_count", "positive", counts.get("positive_count", 0)),
            _stat("roster_size", "roster", roster_stats.get("size", 0)),
            _stat("L1_count", "L1", prestige.get("L1_count", 0)),
            _stat("L2_count", "L2", prestige.get("L2_count", 0)),
            _stat("L3_count", "L3", prestige.get("L3_count", 0)),
            _stat("roster_match_evidence_count", "命中证据", prestige.get("roster_match_evidence_count", 0)),
        ]
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>声望层报告 · {_e(scholar.get("name", ""))} · Phase 2b</title>
<style>
  :root {{ --ink:#1f2328; --muted:#59636e; --line:#d8dee4; --paper:#fbfaf7;
          --accent:#7a4b2a; --good:#1f6f3f; --warn:#8a5a00; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--paper); color:var(--ink);
          font:15px/1.65 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  header {{ padding:28px 32px 18px; border-bottom:1px solid var(--line); background:#fff; }}
  header h1 {{ margin:0 0 6px; font-size:24px; }}
  header p {{ margin:2px 0; color:var(--muted); }}
  main {{ max-width:1180px; margin:0 auto; padding:24px 20px 48px; }}
  .stats {{ display:grid; grid-template-columns:repeat(7,1fr); gap:10px; margin:18px 0 24px; }}
  .stat {{ background:#fff; border:1px solid var(--line); border-radius:10px; padding:12px; text-align:center; }}
  .num {{ font-size:24px; font-weight:700; color:var(--accent); }}
  .label {{ color:var(--muted); font-size:12px; }}
  section {{ background:#fff; border:1px solid var(--line); border-radius:14px; padding:22px; margin:22px 0; }}
  h2 {{ margin:0 0 10px; font-size:20px; }}
  h3 {{ margin:0 0 4px; font-size:16px; }}
  h4 {{ margin:14px 0 6px; font-size:14px; }}
  .sub {{ margin:0; color:var(--muted); font-size:13px; }}
  .note {{ color:var(--muted); font-size:13px; }}
  .kv {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:4px 16px; margin:10px 0; }}
  .kv span {{ color:var(--muted); font-size:12px; margin-right:6px; }}
  table.grid {{ border-collapse:collapse; width:100%; margin:6px 0 12px; }}
  table.narrow {{ width:min(520px,100%); }}
  table.grid th, table.grid td {{ border-bottom:1px solid var(--line); padding:5px 8px;
          text-align:left; font-size:13px; vertical-align:top; }}
  table.grid th {{ color:var(--muted); font-weight:500; }}
  table.roster td {{ font-size:12px; }}
  .badges {{ display:flex; gap:6px; align-items:flex-start; flex-wrap:wrap; }}
  .badge {{ border-radius:999px; padding:2px 10px; font-size:12px; border:1px solid var(--line); background:#f6f8fa; }}
  .badge.l1 {{ background:#eef6ee; border-color:#b7d7b7; }}
  .badge.l2 {{ background:#fff4e5; border-color:#e8c9a0; }}
  .badge.l3 {{ background:#f3eefb; border-color:#cbb9e8; }}
  .badge.impact {{ background:#eef2fb; border-color:#b9c8e8; }}
  .badge.polarity {{ background:#fff4e5; border-color:#e8c9a0; }}
  .badge.status {{ background:#f6f8fa; }}
  .card {{ border:1px solid var(--line); border-radius:12px; padding:18px; margin:16px 0; background:#fdfdfc; }}
  .card.positive {{ border-left:5px solid var(--good); }}
  .card-head {{ display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap; }}
  blockquote {{ margin:8px 0; padding:12px 16px; background:#f6f8fa; border-left:4px solid var(--accent); border-radius:0 8px 8px 0; }}
  blockquote.support {{ background:#eef8ee; border-left-color:var(--good); }}
  blockquote p {{ margin:0 0 8px; font-family:Georgia,"Times New Roman",serif; font-size:15px; }}
  .meta {{ color:var(--muted); font-size:12px; display:flex; gap:14px; flex-wrap:wrap; }}
  .boundary {{ background:#fff8e6; border:1px solid #ecd9a6; border-radius:8px; padding:10px 14px; font-size:13px; }}
  ul.judgments, ul.statements, ul.notes {{ margin:4px 0; padding-left:20px; font-size:13px; }}
  footer {{ border-top:1px solid var(--line); padding:18px 32px 36px; color:var(--muted); font-size:12px; background:#fff; }}
  footer code {{ word-break:break-all; }}
  @media (max-width:820px) {{ .stats {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<header>
  <h1>{_e(scholar.get("name", ""))} · 声望层（roster + L1/L2/L3）· Phase 2b</h1>
  <p>{_e(scholar.get("institution", ""))} · 冻结 Phase 2a.1 的 21 条证据 · 不重抽</p>
  <p>Spec {_e(manifest.get("spec_version", "0.4"))} · run_id <code>{_e(manifest.get("run_id", ""))}</code>
  · exit_status <b>{_e(manifest.get("exit_status", ""))}</b></p>
</header>
<main>
  <p class="boundary"><b>Phase 2b 边界：</b>冻结 2a.1 的 21 条证据，不重新抽样；
  roster 是额外层/额外一遍，用于纵向对比；T1=院士、T2=学会 Fellow、T3=主页可核验知名学者；
  匹配顺序 ORCID 精确 &gt; 姓名+机构+领域 &gt; 仅姓名（candidate，不作 L2/L3）；
  不调用 LLM；不联网（只读缓存）；声望声明独立于 polarity。</p>

  <section class="stats">{stats_html}</section>

  <section>
    <h2>0. Phase 2a.1 vs 2b（纵向对比）</h2>
    <table class="grid narrow">
      <tr><th>指标</th><th>Phase 2a.1</th><th>Phase 2b</th></tr>
      <tr><td>证据行</td><td>21（冻结）</td><td>{_e(counts.get("evidence_count", 0))}</td></tr>
      <tr><td>positive</td><td>6</td><td>{_e(counts.get("positive_count", 0))}</td></tr>
      <tr><td>roster</td><td>0（未接）</td><td>{_e(roster_stats.get("size", 0))}</td></tr>
      <tr><td>L1 / L2 / L3</td><td>未计算</td>
          <td>{_e(prestige.get("L1_count", 0))} / {_e(prestige.get("L2_count", 0))} / {_e(prestige.get("L3_count", 0))}</td></tr>
      <tr><td>T1/T2 声望命中</td><td>未计算</td><td>{_e(prestige.get("t1_t2_match_evidence_count", 0))}</td></tr>
    </table>
    <p class="note">2a.1 的 21 条与分类不变；2b 只加声望层，用于纵向对比。</p>
  </section>

  <section>
    <h2>0b. 诚实说明</h2>
    {_honesty_html(counts, prestige)}
  </section>

  <section>
    <h2>1. Roster 规模、层级与来源</h2>
    {_roster_coverage(roster_stats)}
  </section>

  <section>
    <h2>2. Roster 明细（{_e(len(roster))} 人）</h2>
    {_roster_table(roster)}
  </section>

  <section>
    <h2>3. 冻结 21 条的 roster 匹配与 L1/L2/L3</h2>
    {_match_table(rows)}
    <p class="note">L1=作者名单有可核验匹配；L2=first/last/corresponding + 团队第一人称使用/肯定；
    L3=直接引语/明确署名评价 + 身份核验。L3 为 0 就写 0。</p>
  </section>

  <section>
    <h2>4. 每条 positive 的支撑 quote（修 E021 展示 bug）</h2>
    {_positive_table(rows)}
    <p class="note">这里按 <code>nature_judgments[].quote_id</code> 取支撑句；
    E021 应显示 Q3（“We investigate ... WebSRC ...”），不是 Q1 的背景定义句。</p>
  </section>

  <section>
    <h2>5. 冻结 21 条证据（含声望字段）</h2>
    {''.join(_evidence_card(r) for r in rows)}
  </section>

  <section>
    <h2>6. 冻结 21 条 vs prestige supplement（分开列）</h2>
    <p class="note"><b>冻结 21 条：</b>{_e(counts.get("evidence_count", 0))} 条，来自
    <code>out/phase2a1/evidence.json</code>，未重抽。</p>
    <p class="note"><b>prestige supplement：</b>独立集合，本轮
    {_e("未触发" if not supplement.get("triggered") else "触发")}。</p>
    {_supplement_html(supplement)}
  </section>

  <section>
    <h2>7. 决策与完整性</h2>
    <ul class="statements">
      <li>冻结来源 SHA256：<code>{_e((evidence_doc.get("frozen_integrity") or {}).get("source_sha256"))}</code></li>
      <li>冻结字段未改动：<b>{_e((evidence_doc.get("frozen_integrity") or {}).get("frozen_fields_unchanged"))}</b></li>
      <li>(work_id, paper_group_id) 唯一：<b>{_e((evidence_doc.get("frozen_integrity") or {}).get("work_paper_group_unique"))}</b></li>
      <li>新增字段：<code>{_e((evidence_doc.get("frozen_integrity") or {}).get("additive_fields"))}</code></li>
    </ul>
  </section>
</main>
<footer>
  <p>计数：{_e(", ".join(f"{k}={v}" for k, v in counts.items()))}</p>
  <p>prestige：{_e(dict(prestige))}</p>
  <p>started_at：{_e(manifest.get("started_at", ""))} · ended_at：{_e(manifest.get("ended_at", ""))}</p>
  <p>input_hash：<code>{_e(manifest.get("input_hash", ""))}</code></p>
  <p>code_sha：<code>{_e(manifest.get("code_sha", ""))}</code></p>
</footer>
</body>
</html>
"""
