# Scholar Citation Agent

Evidence-first citation impact analysis. Give it a scholar's name, institution and a scope; it finds representative works, reads the **full text of citing papers**, locates the citation context, classifies how the work is used, verifies the citing authors' identities, and writes a report with a JSON evidence table.

It does **not** count citations, compute a composite score, or reproduce experiments. Every claim points back to a quote, a location, and a citing paper.

> Course project, not a production system. See "Limitations" before using it for anything real.

---

## Current final path (2026-12-15)

The final system runs the **LLM evidence classifier** (`run_llm_system.py`) over the system's located evidence set, not the older rule-only path. A runnable UI and a local live service are included:

```bash
pip install -r requirements.txt
PYTHONUTF8=1 python ui_demo/live_server.py
# open http://127.0.0.1:8765/
```

Get:

- `cache/llm_evidence_final/` — LLM response cache (delete to force fresh calls)
- `out/phaseF_final/` — located evidence, configs, coauthor review used by the live runner
- `out/phaseG_llm/` — final reports, evidence tables, manifests (134 positive / 129 high-confidence on the three teachers)

The offline replay is `ui_demo/standalone.html`. See `README_RUN.md` for the package layout, environment variables (or the UI fields on the start page), and the live-server workflow.



---

## Quick start

Requirements: Python 3.11+.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt

python run_input_only.py --input configs/input_example.json --out-dir out/example
```

The first run needs network access: OpenAlex / Semantic Scholar / Crossref / arXiv / author homepages. Live APIs mean citation counts and citing sets can differ from any earlier run.

Re-render the report from existing outputs (no network):

```bash
python run_input_only.py --out-dir out/example --render-only
```

Smoke test (no network):

```bash
python smoke_test.py
```

---

## Input

```json
{
  "scholar": {
    "name": "Lu Chen",
    "name_en": "Lu Chen",
    "institution": "Shanghai Jiao Tong University",
    "orcid": "",
    "author_ids": ["A5100605093"]
  },
  "scope": {
    "year_from": 2015,
    "year_to": 2026,
    "sources": ["openalex", "semantic_scholar"],
    "max_works": 3,
    "max_citing_per_work": 12,
    "budget": {
      "max_requests_per_source": 80,
      "max_fulltext_downloads": 100,
      "max_minutes": 60
    }
  }
}
```

| Field | Meaning |
|---|---|
| `scholar.name` / `name_en` | Display name and search name |
| `scholar.institution` | Disambiguation signal |
| `scholar.orcid` | Optional; used for identity verification |
| `scholar.author_ids` | Optional OpenAlex author IDs; reduces same-name errors |
| `scope.year_from/to` | Year range for citing papers |
| `scope.sources` | `openalex`, `semantic_scholar` |
| `scope.max_works` | Number of representative works |
| `scope.max_citing_per_work` | Kept for compatibility; current selection reads all cue-positive candidates up to 200 |
| `scope.budget` | Request/download/minute caps |

---

## What it does

1. **Identity gate.** Check name, institution, ORCID and topic; reject same-name authors before selecting works.
2. **Representative works.** Rank the author's works by citations, take the top `max_works × 3` as a pool, then apply soft diversity: at most one dataset/benchmark, at least one method/model, replacement only when the alternative has ≥ 0.75× citations.
3. **Citation frame.** Fetch citing papers from OpenAlex / Semantic Scholar; retry 429 and fall back to the other source.
4. **Selection.** Read all cue-positive candidates (cap 200); fill to 8 per work with coverage samples; no arbitrary top-up.
5. **Full text.** arXiv / author homepage / OA / publisher; paywalls are recorded, not bypassed.
6. **Marker-first location.** Parse the citing paper's reference list, match the target entry, then find `[n]` or author-year markers in the body. Alias matching is only a fallback. Out-of-range or concatenated references are rejected.
7. **Classification.** Rule-based (method adoption / extension / dataset reuse / positive evaluation / baseline / background / negative / off-topic). Optional LLM rubric is off by default.
8. **Identity verification.** Last author's name + institution + ORCID; `partial` is never written as `verified`.
9. **Report.** A standard 0–9 section report; all numbers are computed from evidence and fulltext-source files.

---

## Output

`out/<run>/` contains:

| File | Content |
|---|---|
| `report.md` / `report.html` | Chinese report |
| `evidence_finding.json` | Discovery layer: quote, section, span, marker, classification, identity |
| `evidence_estimation.json` | Coverage layer: used for coverage only, not mixed into positive findings |
| `fulltext_sources.json` | One row per selected citing paper: source, format, status |
| `run_manifest.json` | Run metadata and counts |
| `run_log.jsonl` | Fetch, cache, marker, rate-limit and failure events |
| `config_auto.json` | The resolved internal config |

Every evidence row has an ID (`F001`, `C001`) that can be traced back to the quote and location.

---

## Design choices

- **Evidence, not metrics.** A citation count cannot distinguish method adoption from a background mention.
- **Marker-first.** A sentence may mention a dataset and cite another paper; only the reference marker tells you what it supports.
- **Cue-first selection.** Spending the same budget on works with no positive cues wastes full-text downloads.
- **Failure states are first-class.** `not_cited`, `context_only`, `reference_only`, `paywalled`, `crossref_only`, `needs_review` are outputs, not zeros.
- **Deterministic main path.** Rules first; LLM only as an ablation. This keeps runs reproducible.

---

## Limitations

- Only the selected citing papers are checked; rates are within-sample, not population rates.
- Publisher paywalls (IEEE / ACM / T&F) are not bypassed; coverage differs by field.
- Rule-based classification is not human gold. Reports keep candidate positives, audit status and downgrade reasons separate.
- Representative-work selection uses citation counts and a title/abstract type heuristic; it is a transparent rule, not a field consensus.
- Common-author prestige is not personal endorsement; a famous co-author only means the team paper used or reused the work.

---

## Data sources

OpenAlex, Semantic Scholar, Crossref, arXiv, ORCID, Unpaywall. See `NOTICE` for terms. No publisher PDFs or full-text caches are redistributed.

---

## License

MIT for the code. Data and third-party content remain under their original terms.
