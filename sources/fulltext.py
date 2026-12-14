"""全文获取：arXiv HTML → ar5iv → arXiv PDF → 出版社 OA PDF。

落原始文件与 meta 到 v3 cache；能命中 demo cache 就直接用。
解析成 blocks：section / page / location_type / text。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from sources.cache import CacheStore, is_paywalled_url, sha256_bytes
from sources import openalex as oa_mod
from sources import s2 as s2_mod
from sources import arxiv as arxiv_mod
from sources import crossref as crossref_mod
from sources import europepmc as epmc_mod
from sources import iop as iop_mod
from sources import unpaywall as unpaywall_mod


try:
    from bs4 import BeautifulSoup
except Exception:  # pragma: no cover
    BeautifulSoup = None

try:
    import pymupdf
except Exception:  # pragma: no cover
    pymupdf = None


def clean(text: str) -> str:
    text = (text or "").replace("­", "").replace("ﬁ", "fi").replace("ﬂ", "fl")
    text = re.sub(r"-\s*\n\s*", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


@dataclass
class FulltextResult:
    ok: bool = False
    url: str = ""
    format: str = ""
    source: str = ""
    blocks: List[Dict[str, Any]] = field(default_factory=list)
    meta: Dict[str, Any] = field(default_factory=dict)
    cache_ref: str = ""
    errors: List[str] = field(default_factory=list)
    external_ids: Dict[str, str] = field(default_factory=dict)


def classify_fulltext_source(url: str) -> str:
    """把全文 URL 归到 Phase C 报告口径。"""
    text = str(url or "").lower()
    if not text:
        return "none"
    if "bcmi.sjtu.edu.cn" in text:
        return "BCMI"
    if "arxiv.org" in text or "ar5iv" in text:
        return "arXiv"
    if "iopscience.iop.org" in text:
        return "IOP"
    if "europepmc.org" in text or "ncbi.nlm.nih.gov" in text:
        return "EuropePMC"
    if "semanticscholar.org" in text:
        return "S2"
    if is_paywalled_url(text):
        return "paywalled"
    return "OA"


def candidates(
    work: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
) -> List[Dict[str, str]]:
    # 只能用施引论文自己的 arXiv/OA 位置；绝不能回退到代表作自己的全文。
    arxiv = s2_mod.arxiv_id(citing) or oa_mod.arxiv_id(oa_work)
    pdf = s2_mod.oa_pdf(citing) or oa_mod.best_pdf_url(oa_work)
    out: List[Dict[str, str]] = []
    if arxiv:
        out.append({"url": f"https://arxiv.org/html/{arxiv}", "kind": "html"})
        out.append({"url": f"https://ar5iv.labs.arxiv.org/html/{arxiv}", "kind": "html"})
        out.append({"url": f"https://arxiv.org/pdf/{arxiv}", "kind": "pdf"})
    if pdf and not any(pdf == item["url"] for item in out):
        kind = "pdf" if (".pdf" in pdf.lower() or "/pdf/" in pdf.lower()) else "pdf"
        out.append({"url": pdf, "kind": kind})
    # 去重 + 拒绝付费墙；保留顺序。
    seen = set()
    unique = []
    for item in out:
        if item["url"] in seen:
            continue
        if is_paywalled_url(item["url"]):
            continue
        seen.add(item["url"])
        item["source"] = classify_fulltext_source(item["url"])
        unique.append(item)
    return unique


def _location_type_for(tag, section: str) -> str:
    name = getattr(tag, "name", "")
    classes = " ".join(getattr(tag, "get", lambda *_: [])("class") or [])
    if name == "td" or "table" in classes.lower():
        return "table"
    if name == "caption":
        return "caption"
    if "abstract" in section.lower() or "abstract" in classes.lower():
        return "abstract"
    return "body"


def parse_html_blocks(raw: bytes) -> List[Dict[str, Any]]:
    if BeautifulSoup is None:
        return []
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header"]):
        tag.decompose()
    blocks: List[Dict[str, Any]] = []
    section = ""
    for el in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "blockquote", "td", "caption"]):
        text = clean(el.get_text(" ", strip=True))
        if not text:
            continue
        if el.name in ("h1", "h2", "h3", "h4"):
            if len(text) <= 140:
                section = text
            continue
        if len(text) < 12:
            continue
        blocks.append(
            {
                "section": section or ("Abstract" if _location_type_for(el, section) == "abstract" else "（未识别章节）"),
                "text": text,
                "page": None,
                "location_type": _location_type_for(el, section),
            }
        )
    return blocks


def parse_pdf_blocks(raw: bytes) -> List[Dict[str, Any]]:
    if pymupdf is None:
        return []
    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")
    except Exception:
        return []
    all_lines: List[Dict[str, Any]] = []
    for pno, page in enumerate(doc):
        try:
            data = page.get_text("dict")
        except Exception:
            continue
        for block in data.get("blocks", []):
            if block.get("type") != 0:
                continue
            for line in block.get("lines", []):
                text = clean("".join(span.get("text", "") for span in line.get("spans", [])))
                if not text:
                    continue
                sizes = [span.get("size", 0) for span in line.get("spans", [])]
                size = max(sizes) if sizes else 0
                bold = any("Bold" in (span.get("font") or "") for span in line.get("spans", []))
                all_lines.append({"text": text, "size": size, "bold": bold, "page": pno + 1})
    if not all_lines:
        return []
    sizes = sorted(line["size"] for line in all_lines if line["size"])
    body_size = sizes[len(sizes) // 2] if sizes else 10
    blocks: List[Dict[str, Any]] = []
    section = ""
    buffer: List[str] = []
    page_no: Optional[int] = None

    def flush() -> None:
        nonlocal buffer, page_no
        if buffer:
            blocks.append(
                {
                    "section": section or "（未识别章节）",
                    "text": clean(" ".join(buffer)),
                    "page": page_no,
                    "location_type": "body",
                }
            )
            buffer = []

    for line in all_lines:
        text = line["text"]
        heading = (
            len(text) <= 110
            and not re.match(r"^[\d\W]+$", text)
            and (
                (
                    line["size"] >= body_size + 0.9
                    and (line["bold"] or re.match(r"^\d+(\.\d+)*\.?\s+[A-Z]", text))
                )
                or re.match(r"^\d+(\.\d+)*\.?\s+[A-Z][A-Za-z].{2,80}$", text)
            )
        )
        if heading:
            flush()
            section = text
            page_no = line["page"]
            continue
        if page_no is None:
            page_no = line["page"]
        buffer.append(text)
    flush()
    return blocks


def external_candidates(
    store: CacheStore,
    *,
    doi: str = "",
    title: str = "",
    source_status: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, str]]:
    """初始候选失败后，按 SOURCE_ACCESS 的 P0/P1 顺序补合法 OA。

    顺序：Crossref 元数据（只收非付费墙 PDF）→ Unpaywall → arXiv →
    Europe PMC → IOP。全部失败时在 ``source_status`` 里记录原因。
    """
    status = source_status if source_status is not None else {}
    out: List[Dict[str, str]] = []

    def add(url: str, source: str) -> None:
        text = str(url or "").strip()
        if not text or is_paywalled_url(text):
            return
        if any(item["url"] == text for item in out):
            return
        out.append({"url": text, "kind": "pdf", "source": source})

    crossref_message = None
    if doi:
        try:
            crossref_message, meta, _ref = crossref_mod.get_work(store, doi)
            status["crossref"] = {
                "status": meta.get("status"),
                "has_metadata": bool(crossref_message),
            }
            normalized = crossref_mod.normalize_work(crossref_message or {})
            for url in normalized.get("pdf_links") or []:
                add(url, "Crossref")
            if not normalized.get("pdf_links"):
                status["crossref"]["pdf_links"] = 0
        except Exception as exc:  # noqa: BLE001
            status["crossref"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

        try:
            up_doc, up_status = unpaywall_mod.get(store, doi)
            status["unpaywall"] = up_status
            for url in unpaywall_mod.oa_pdf_urls(up_doc):
                add(url, "Unpaywall")
        except Exception as exc:  # noqa: BLE001
            status["unpaywall"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

    if title:
        try:
            matches = arxiv_mod.search_by_title(title)
            target_tokens = set(re.findall(r"[a-z0-9]+", title.lower()))
            kept = 0
            for item in matches:
                got = set(re.findall(r"[a-z0-9]+", str(item.get("title") or "").lower()))
                union = target_tokens | got
                similarity = len(target_tokens & got) / len(union) if union else 0.0
                if similarity < 0.75:
                    continue
                add(item.get("pdf_url", ""), "arXiv")
                kept += 1
                if kept >= 2:
                    break
            status["arxiv"] = {"status": "ok", "matches": len(matches), "title_confirmed": kept}
        except Exception as exc:  # noqa: BLE001
            status["arxiv"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}

    # 已知付费墙 DOI（IEEE/ACM/CNKI）不再试 Europe PMC：本组命中 0 篇全文，
    # 单次却要 43-60 s，会把整轮拖慢；只在非付费墙 DOI 上试。
    paywalled_doi = any(
        doi.lower().startswith(prefix) for prefix in ("10.1109/", "10.1145/", "10.3969/")
    )
    if doi and not paywalled_doi:
        try:
            record, info, _ref = epmc_mod.search_by_doi(store, doi, timeout=60)
            status["europepmc"] = {**info, "available": bool(record)}
            for url in epmc_mod.pdf_candidates(record):
                add(url, "EuropePMC")
        except Exception as exc:  # noqa: BLE001
            status["europepmc"] = {"status": "error", "error": f"{type(exc).__name__}: {exc}"}
    elif paywalled_doi:
        status["europepmc"] = {"status": "skipped_paywalled_doi"}

    if doi:
        if doi.lower().startswith("10.1088/"):
            for url in iop_mod.pdf_candidates(doi):
                add(url, "IOP")
                status.setdefault("iop", {"status": "candidate"})
    return out


def _try_candidates(
    store: CacheStore,
    items: List[Dict[str, str]],
    result: FulltextResult,
    *,
    log: Optional[Any] = None,
) -> bool:
    for item in items:
        raw, meta, ref, _ = store.get_raw(item["url"], item["kind"])
        if not raw:
            result.errors.append(
                f"{item['url']} -> {meta.get('status') or meta.get('error')}"
            )
            continue
        blocks = (
            parse_html_blocks(raw) if item["kind"] == "html" else parse_pdf_blocks(raw)
        )
        if not blocks:
            result.errors.append(f"{item['url']} -> parse empty")
            continue
        result.ok = True
        result.url = item["url"]
        result.format = item["kind"]
        result.source = item.get("source") or classify_fulltext_source(item["url"])
        result.blocks = blocks
        result.meta = dict(meta or {})
        result.meta.setdefault("sha256", sha256_bytes(raw))
        result.meta["fulltext_source"] = result.source
        result.cache_ref = ref
        if log:
            log(
                "fulltext_parsed",
                url=item["url"],
                format=item["kind"],
                source=result.source,
                blocks=len(blocks),
                status=meta.get("status"),
            )
        return True
    return False


def fetch_fulltext(
    store: CacheStore,
    work: Dict[str, Any],
    oa_work: Optional[Dict[str, Any]],
    citing: Dict[str, Any],
    *,
    log: Optional[Any] = None,
    doi: str = "",
    title: str = "",
) -> FulltextResult:
    result = FulltextResult()
    result.external_ids = {
        "doi": s2_mod.doi(citing) or doi,
        "arxiv": s2_mod.arxiv_id(citing) or oa_mod.arxiv_id(oa_work),
        "s2": s2_mod.s2_paper_id(citing),
        "openalex": (oa_work or {}).get("id", ""),
    }
    primary = candidates(work, oa_work, citing)
    if _try_candidates(store, primary, result, log=log):
        return result

    source_status: Dict[str, Any] = {"primary_candidates": len(primary)}
    external = external_candidates(
        store,
        doi=result.external_ids.get("doi") or "",
        title=title or str((citing.get("citingPaper") or {}).get("title") or ""),
        source_status=source_status,
    )
    if external and _try_candidates(store, external, result, log=log):
        return result

    # 如实记录失败口径：Crossref 有元数据但无合法 PDF -> crossref_only；
    # DOI 指向 IEEE/ACM/CNKI -> paywalled；其余 fulltext_unavailable。
    url_text = " ".join(
        [str(result.external_ids.get("doi") or ""), str(title or "")]
    ).lower()
    if any(host in url_text for host in ("10.1109", "10.1145", "10.3969")):
        source_status["classification"] = "paywalled_or_crossref_only"
    result.meta["source_status"] = source_status
    if log:
        log(
            "fulltext_unavailable",
            errors=result.errors[:3],
            source_status=source_status,
        )
    return result
