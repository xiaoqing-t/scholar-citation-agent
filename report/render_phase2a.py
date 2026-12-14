"""Phase 2a HTML 报告：四层抽样 + ORCID 身份核验 + coverage 正式层。

所有数字都由 evidence_rows / screen_rows / work_reports 现算；
`phase1_comparison` 由 run_phase2 读冻结的 out/phase1/evidence.json 生成。
"""

from __future__ import annotations

import html
from collections import Counter
from typing import Any, Dict, List, Optional

from core.schema import EvidenceRow, Polarity, TextStatus, evidence_counts


STRATA = ["prestige", "cue_context", "coverage", "random"]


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
    evidence = getattr(identity, "identity_evidence", None) or {}
    steps = evidence.get("steps") or []
    steps_html = "".join(f"<li>{_e(step)}</li>" for step in steps) or "<li>无</li>"
    name_match = evidence.get("name_match")
    inst_match = evidence.get("institution_match")
    return f"""
    <div class="kv">
      <div><span>作者</span><b>{_e(identity.author)}</b></div>
      <div><span>角色</span><b>{_e(identity.role)}</b></div>
      <div><span>身份状态</span><b>{_e(_val(identity.status))}</b></div>
      <div><span>ORCID</span><b>{_e(identity.orcid or "—")}</b></div>
      <div><span>机构</span><b>{_e(identity.institution or "—")}</b></div>
      <div><span>身份置信度</span><b>{_e(_val(identity_confidence))}</b></div>
      <div><span>姓名核验</span><b>{_e("pass" if name_match else "fail" if name_match is False else "—")}</b></div>
      <div><span>机构核验</span><b>{_e("pass" if inst_match else "fail" if inst_match is False else "—")}</b></div>
      <div><span>核验路径</span><b>{_e(evidence.get("reason", "—"))}</b></div>
    </div>
    <p class="note">核验依据：{_e(identity.evidence or "—")}</p>
    <ul class="steps">{steps_html}</ul>"""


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
          {_badge(_val(row.primary_identity.status) if row.primary_identity else "none", "identity")}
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

      <h4>引用者身份（ORCID API）</h4>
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
        r for r in rows if _val(r.text_status) == TextStatus.fulltext_located.value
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
        "citation_only": sum(
            1 for r in rows if _val(r.record_kind) == "citation_only"
        ),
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


def _layer_table_html(stratum_stats: Dict[str, Dict[str, int]]) -> str:
    head = "<tr><th>层</th><th>N_h</th><th>n_h</th><th>positive</th><th>unknown</th></tr>"
    body = ""
    for stratum in STRATA:
        item = (stratum_stats or {}).get(stratum) or {}
        body += (
            f"<tr><td>{_e(stratum)}</td><td>{_e(item.get('N_h', 0))}</td>"
            f"<td>{_e(item.get('n_h', 0))}</td>"
            f"<td>{_e(item.get('positive', 0))}</td>"
            f"<td>{_e(item.get('unknown', 0))}</td></tr>"
        )
    return f'<table class="layer">{head}{body}</table>'


def _random_proof_html(
    sampling: Dict[str, Any], screen_rows: List[Dict[str, Any]], frame_id: str
) -> str:
    pool = sampling.get("random_pool") or []
    draw = sampling.get("random_draw") or []
    selected = set(sampling.get("random_selected") or [])
    by_pgid = {
        r.get("paper_group_id"): r
        for r in screen_rows
        if r.get("frame_id") == frame_id
    }
    if not pool:
        return (
            '<p class="note">random 层本次为空（剩余池没有候选）；'
            "配额按 Decision 重分配，不硬造随机对照。</p>"
        )
    rows_html = ""
    for pgid in draw:
        row = by_pgid.get(pgid) or {}
        rows_html += (
            f"<tr><td><code>{_e(pgid)}</code></td>"
            f"<td>{_e(row.get('oa_status', '—'))}</td>"
            f"<td>{_e('yes' if row.get('arxiv') else 'no')}</td>"
            f"<td>{_e('●' if pgid in selected else '')}</td></tr>"
        )
    selected_rows = [by_pgid.get(pgid) or {} for pgid in selected]
    oa_selected = sum(1 for r in selected_rows if r.get("oa_status") == "oa")
    return f"""
    <div class="kv">
      <div><span>random_seed</span><b>{_e(sampling.get("random_seed", "—"))}</b></div>
      <div><span>pool_size</span><b>{_e(len(pool))}</b></div>
      <div><span>抽出</span><b>{_e(len(selected))}</b></div>
      <div><span>抽中项 OA 占比</span><b>{_e(f"{oa_selected}/{len(selected_rows)}")}</b></div>
    </div>
    <p class="note">下表按 <code>random.Random(seed|work_key|random).sample</code>
    的抽样顺序列出（不是按 OA/全文/年份排序）。seed 与 pool_size 已写入
    frames.json，可用于复算；抽中项用 ● 标记。</p>
    <table class="layer">
      <tr><th>paper_group_id（RNG 顺序）</th><th>oa_status</th><th>arXiv</th><th>抽中</th></tr>
      {rows_html}
    </table>"""


def _sampling_html(sampling: Dict[str, Any]) -> str:
    if not sampling:
        return '<p class="note">本次没有抽样记录。</p>'
    pool = sampling.get("pool_sizes") or {}
    requested = sampling.get("requested") or {}
    selected = sampling.get("selected_by_pool") or {}
    empty = sampling.get("empty_stratum") or []
    reallocated = sampling.get("reallocated") or []
    return f"""
    <div class="kv">
      <div><span>random_seed</span><b>{_e(sampling.get("random_seed", "—"))}</b></div>
      <div><span>N_h（可抽池）</span><b>{_e(sampling.get("N_h", pool))}</b></div>
      <div><span>n_h（实际选中）</span><b>{_e(sampling.get("n_h", selected))}</b></div>
      <div><span>requested</span><b>{_e(requested)}</b></div>
      <div><span>empty_stratum</span><b>{_e(empty or "—")}</b></div>
    </div>
    <p class="note">排序规则：{_e(sampling.get("ordering_rule", "—"))}；
    复现规则：<code>{_e(sampling.get("reproducible", "—"))}</code>。
    重分配：{_e(reallocated or "无")}。coverage 是正式抽样层，不再寄居在 random 里。</p>"""


def _comparison_html(
    comparison: Optional[Dict[str, Any]], phase_label: str = "Phase 2a"
) -> str:
    if not comparison or not comparison.get("phase1"):
        return '<p class="note">没有找到 Phase 1 冻结输出，无法对比。</p>'
    p1 = comparison["phase1"]
    p2 = comparison.get("phase2a") or {}
    labels = [
        ("evidence", "证据行"),
        ("positive", "positive"),
        ("background", "background"),
        ("off_topic", "off_topic"),
        ("mixed", "mixed"),
        ("fulltext_located", "fulltext_located"),
        ("citation_only", "citation_only"),
        ("verified", "verified"),
        ("partial", "partial"),
        ("unverified", "unverified"),
    ]
    body = "".join(
        f"<tr><th>{_e(label)}</th><td>{_e(p1.get(key, 0))}</td>"
        f"<td>{_e(p2.get(key, 0))}</td></tr>"
        for key, label in labels
    )
    return f"""
    <table class="compare">
      <tr><th>指标</th><th>Phase 1</th><th>{_e(phase_label)}</th></tr>
      {body}
    </table>
    <p class="note">Phase 1 的 <code>verified</code> 只来自 OpenAlex ORCID+机构；
    {_e(phase_label)} 要求 ORCID API 姓名 + 机构，verified 数量下降是预期结果。</p>"""


def _audit_compare_html(audit: Optional[Dict[str, Any]]) -> str:
    if not audit:
        return '<p class="note">没有配置 Phase 2a 冻结输出，无法做 2a vs 2a.1 对比。</p>'
    before = audit.get("counts_before") or {}
    after = audit.get("counts_after") or {}
    labels = [
        ("evidence", "证据行"),
        ("positive", "positive"),
        ("background", "background"),
        ("off_topic", "off_topic"),
        ("unclear", "unclear"),
        ("needs_review", "needs_review"),
        ("fulltext_located", "fulltext_located"),
        ("verified", "verified"),
        ("partial", "partial"),
    ]
    body = "".join(
        f"<tr><th>{_e(label)}</th><td>{_e(before.get(key, 0))}</td>"
        f"<td>{_e(after.get(key, 0))}</td></tr>"
        for key, label in labels
    )
    return f"""
    <table class="compare">
      <tr><th>指标</th><th>Phase 2a</th><th>Phase 2a.1</th></tr>
      {body}
    </table>
    <p class="note">样本冻结：{_e(audit.get("all_compared", 0))} 条按
    <code>work_id + paper_group_id</code> 对齐。只改分类与 cue 规则，不重抽。</p>"""


def _audit_changes_html(audit: Optional[Dict[str, Any]]) -> str:
    if not audit:
        return '<p class="note">没有审计数据。</p>'
    changes = audit.get("changes") or []
    if not changes:
        return '<p class="note">本次没有 evidence 级判定变化。</p>'
    rows = ""
    for item in changes:
        before = item.get("before") or {}
        after = item.get("after") or {}
        rows += (
            f"<tr><td><b>{_e(item.get('evidence_id'))}</b></td>"
            f"<td>{_e(item.get('title'))}</td>"
            f"<td>{_e(before.get('impact_type'))} / {_e(before.get('polarity'))}</td>"
            f"<td>→ <b>{_e(after.get('impact_type'))} / {_e(after.get('polarity'))}</b></td>"
            f"<td>{_e(item.get('change'))}</td></tr>"
            f"<tr><td></td><td colspan=\"4\" class=\"note\">理由：{_e(item.get('reason'))}"
            f"<br>quote：{_e((item.get('quote') or '')[:360])}</td></tr>"
        )
    return f"""
    <table class="compare">
      <tr><th>evidence</th><th>施引论文</th><th>Phase 2a</th><th>Phase 2a.1</th><th>方向</th></tr>
      {rows}
    </table>
    <p class="note">降级：E003 由 positive_evaluation 改为 baseline_comparison；
    E010 由 dataset_or_resource_reuse/positive 改为 off_topic_citation/unclear。
    升级：E009/E015/E017 由 background 改为 dataset_or_resource_reuse/positive。</p>"""


def _audit_positive_html(audit: Optional[Dict[str, Any]]) -> str:
    if not audit:
        return '<p class="note">没有审计数据。</p>'
    positives = audit.get("positives") or []
    if not positives:
        return '<p class="note">本次没有 positive。</p>'
    items = ""
    for item in positives:
        after = item.get("after") or {}
        items += (
            f"<article class=\"card\"><h3>{_e(item.get('evidence_id'))} · "
            f"{_e(item.get('title'))}</h3>"
            f"<p class=\"sub\">{_e(after.get('impact_type'))} / "
            f"{_e(after.get('polarity'))} · paper_group_id "
            f"<code>{_e(item.get('paper_group_id'))}</code></p>"
            f"<blockquote><p>{_e(item.get('quote'))}</p></blockquote>"
            f"<p class=\"note\"><b>判断理由：</b>{_e(item.get('reason'))}</p></article>"
        )
    return items


def _audit_off_topic_html(audit: Optional[Dict[str, Any]]) -> str:
    if not audit:
        return '<p class="note">没有审计数据。</p>'
    rows = audit.get("off_topic") or []
    if not rows:
        return '<p class="note">本次没有领域不相关引用。</p>'
    body = "".join(
        f"<tr><td><b>{_e(item.get('evidence_id'))}</b></td>"
        f"<td>{_e(item.get('title'))}</td>"
        f"<td>{_e((item.get('reason') or '')[:240])}</td></tr>"
        for item in rows
    )
    return f"""
    <table class="compare">
      <tr><th>evidence</th><th>施引论文</th><th>未计入正向的理由</th></tr>
      {body}
    </table>
    <p class="note">这些行保留在 evidence.json 中，<b>不计入正向</b>；
    judgment 为 <code>needs_review</code>，留待人工复核。</p>"""


def _filter_trace(rows: List[EvidenceRow]) -> str:
    if not rows:
        return '<p class="note">没有证据行。</p>'
    items = []
    for row in rows:
        keep = (
            _val(row.polarity) in ("positive", "mixed")
            and _val(row.text_status) == TextStatus.fulltext_located.value
        )
        if _val(row.primary_impact_type) == "off_topic_citation":
            reason = "领域不相关，未计入正向；转人工复核"
        elif keep:
            reason = "进入正向/混合结论"
        elif _val(row.text_status) != TextStatus.fulltext_located.value:
            reason = "仅 S2 context / 未定位全文"
        else:
            reason = f"未计入正向：polarity={_val(row.polarity)}"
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
    phase1_comparison: Optional[Dict[str, Any]] = None,
    phase_label: str = "Phase 2a",
    audit: Optional[Dict[str, Any]] = None,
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
    identity_counter = Counter(
        _val(r.primary_identity.status) if r.primary_identity else "none"
        for r in evidence_rows
    )
    verified_count = identity_counter.get("verified", 0) + identity_counter.get(
        "verified_manual", 0
    )
    partial_count = identity_counter.get("partial", 0)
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
            _stat("verified_count", "verified", verified_count),
            _stat("partial_count", "partial", partial_count),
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
        stratum_stats = wr.get("stratum_stats") or (
            wr.get("sampling") or {}
        ).get("stratum_stats") or {}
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

          <h3>各抽样层 N_h / n_h</h3>
          {_layer_table_html(stratum_stats)}
          <p class="note">N_h = 该层在框内的可抽候选数；n_h = 本次实际选中数。
          prestige 在 Phase 2a 恒为空；coverage 是正式层，单独记 N_h/n_h。</p>

          <h3>抽样依据</h3>
          {_sampling_html(wr.get("sampling") or {})}

          <h3>random 层真随机证明</h3>
          {_random_proof_html(wr.get("sampling") or {}, screen_rows, frame_id)}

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
<title>引用影响力报告 · {_e(scholar.get("name", ""))} · {_e(phase_label)}</title>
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
  .badge.identity {{ background:#f3eefb; border-color:#cbb9e8; }}
  .kv {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); gap:4px 16px; margin:10px 0; }}
  .kv span {{ color:var(--muted); font-size:12px; margin-right:6px; }}
  table.funnel, table.layer, table.compare {{ border-collapse:collapse; margin:6px 0 12px; width:min(760px,100%); }}
  table.funnel th, table.funnel td, table.layer th, table.layer td,
  table.compare th, table.compare td {{ border-bottom:1px solid var(--line); padding:4px 8px; text-align:left; font-size:13px; }}
  table.funnel th, table.layer th, table.compare th {{ color:var(--muted); font-weight:500; }}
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
  ul.judgments, ul.trace, ul.steps {{ margin:4px 0; padding-left:20px; }}
  .conclusion {{ background:#f3f8f3; border:1px solid #cfe2cf; border-radius:8px; padding:10px 14px; }}
  .boundary {{ background:#fff8e6; border:1px solid #ecd9a6; border-radius:8px; padding:10px 14px; font-size:13px; }}
  footer {{ border-top:1px solid var(--line); padding:18px 32px 36px; color:var(--muted); font-size:12px; background:#fff; }}
  footer code {{ word-break:break-all; }}
  @media (max-width:820px) {{ .stats {{ grid-template-columns:repeat(2,1fr); }} }}
</style>
</head>
<body>
<header>
  <h1>{_e(scholar.get("name", ""))} · 引用影响力证据链 · {_e(phase_label)}</h1>
  <p>{_e(scholar.get("institution", ""))} · 3 篇代表作 · 每篇 7 条施引论文</p>
  <p>Spec {_e(manifest.get("spec_version", "0.3"))} · run_id <code>{_e(manifest.get("run_id", ""))}</code> · exit_status <b>{_e(manifest.get("exit_status", ""))}</b></p>
</header>
<main>
  <p class="boundary"><b>{_e(phase_label)} 边界：</b>真实数据源（S2 主抓被引/contexts，OpenAlex 主抓作者/机构，
  ORCID API 主抓姓名/机构），cache-first；四层抽样 prestige / cue_context / coverage / random，
  prestige 为空；random 层真随机，不按 OA/全文排序；不接 roster/声望；不调用 LLM；
  分类是确定性规则；未做 G1/G2/G3 评测。结论只代表 S2/OpenAlex 框内抽样。</p>

  <section class="stats">{stats_html}</section>

  <p class="note">缓存命中 {_e(cache_hits)} 次；网络请求 {_e(cache_stats.get("network_requests", 0))} 次；
  重试 {_e(cache_stats.get("retries", 0))} 次；429 {_e(rate_limited)} 次；全文下载 {_e(cache_stats.get("fulltext_downloads", 0))} 次。
  分源统计：<code>{_e(by_source)}</code>。</p>

  <section class="work">
    <h2>Phase 2a vs {_e(phase_label)}</h2>
    {_audit_compare_html(audit)}
  </section>

  <section class="work">
    <h2>本次修正影响</h2>
    {_audit_changes_html(audit)}
  </section>

  <section class="work">
    <h2>每条 positive 的 quote 与判断理由</h2>
    {_audit_positive_html(audit)}
  </section>

  <section class="work">
    <h2>领域不相关，未计入正向</h2>
    {_audit_off_topic_html(audit)}
  </section>

  <section class="work">
    <h2>Phase 1 vs {_e(phase_label)}</h2>
    {_comparison_html(phase1_comparison, phase_label)}
  </section>

  {''.join(sections)}

  <section class="work">
    <h2>降级与决策记录</h2>
    <p class="note">包括 S2 路由降级（DOI → arXiv → title）、fulltext 不可得、OpenAlex/ORCID 降级、
    空层重分配与 random 层均匀随机。完整记录见 evidence.json / frames.json / run_log.jsonl。</p>
    {_decisions_html(decisions or [])}
  </section>
</main>
<footer>
  <p>计数：{_e(", ".join(f"{k}={v}" for k, v in counts.items()))}</p>
  <p>identity：{_e(dict(identity_counter))}</p>
  <p>started_at：{_e(manifest.get("started_at", ""))} · ended_at：{_e(manifest.get("ended_at", ""))}</p>
  <p>input_hash：<code>{_e(manifest.get("input_hash", ""))}</code></p>
  <p>code_sha：<code>{_e(manifest.get("code_sha", ""))}</code></p>
  <p>notes：{_e(manifest.get("notes", ""))}</p>
</footer>
</body>
</html>
"""
