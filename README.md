# ARIS-Lit

ARIS-Lit is a scoping-review-oriented literature review system that turns a folder of PDFs into an auditable review package with charted studies, synthesis artifacts, workflow traces, and manuscript outputs.

The current `Architecture 2.0` baseline is designed to make the generated manuscript read more like a real review paper and less like a raw extraction report.

## GitHub About Snippet

If you want a ready-to-paste repository description, short blurb, and suggested topics for the GitHub project page, use:

1. `docs/GITHUB_ABOUT_2.0.md`

## What The Project Does

Given a local PDF corpus, ARIS-Lit can:

1. parse documents into structured chunks
2. chart study-level information from the papers
3. build an evidence matrix and synthesis map
4. identify and verify review gaps
5. generate a scoping-review-style manuscript
6. run multi-stage writing review, style polish, and final audit
7. export a full artifact bundle for inspection and revision

## Why ARIS-Lit Stands Out

The biggest differentiator is that ARIS-Lit treats review generation as a `governed evidence workflow`, not as a one-shot text generation task.

In practice, that means:

1. `Scoping Review oriented by design`
   The system is built around charting, eligibility filtering, theme-led synthesis, and PRISMA-ScR-style reporting rather than raw extraction language.

2. `Traceable evidence chain`
   Final manuscripts are backed by charted studies, matrices, gap artifacts, workflow traces, and validation outputs, so the review can be audited instead of treated as a black box.

3. `Post-generation governance`
   ARIS-Lit does not stop at drafting. It also manages bibliography quality, review queues, autofix proposals, and final audit decisions so the manuscript can be revised systematically.

This makes the project closer to a `scoping-review production system` than a generic PDF-to-essay generator.

## Architecture At A Glance

```mermaid
flowchart LR
    A["PDF Corpus / Retrieval Sources"] --> B["Parsing"]
    B --> C["Charting"]
    C --> D["Eligibility Filtering"]
    D --> E["Analysis + Evidence Matrix"]
    E --> F["Gap Identification"]
    F --> G["Organization Selection"]
    G --> H["Shadow Workflow Writing"]
    H --> I["Validation + PRISMA-ScR Compliance"]
    I --> J["Markdown / LaTeX / DOCX Review Outputs"]
    H --> K["Workflow Artifacts"]
    C --> L["Charting Artifacts"]
    E --> M["Matrix / Coverage / Contradiction Artifacts"]
    J --> N["Bibliography Governance"]
```

## Architecture 2.0

`Architecture 2.0` is the current stable baseline.

Its main shifts are:

1. `Scoping Review first`
   External outputs are organized as review artifacts and manuscript sections rather than internal matrix-report language.

2. `Charting replaces extraction in public-facing language`
   The project still supports legacy extraction aliases internally, but `charting` is now the preferred term in docs, summaries, and APIs.

3. `Canonical study identity`
   Duplicate or drifting paper identifiers are reconciled before final included-study counts are reported.

4. `Eligibility filtering and theme sanitization`
   Out-of-scope studies and internal pipeline pseudo-themes are blocked before they pollute the manuscript.

5. `Layered Shadow Workflow`
   Writing is staged through `global_plan -> section_plan -> paragraph_plan -> section_draft -> style_polish -> final_audit -> version_select`.

6. `Bibliography governance`
   The system produces bibliography quality reports, review queues, autofix proposals, and applied-autofix traces instead of treating references as a final formatting afterthought.

## Quick Start

If you want the fastest path to a full local review run:

1. set `MINIMAX_API_KEY` in `.env`
2. place your PDFs in a single directory such as `data/my_review_pdfs`
3. run:

```bash
python scripts/cli.py check-llm-router
python scripts/run_local_review.py --pdf-dir data/my_review_pdfs --title "My Scoping Review" --no-compile
```

4. open the generated outputs:
   - `data/generated/<run>/review.docx`
   - `data/generated/<run>/summary.json`
   - `data/generated/<run>/workflow/audit_report.json`

Quick-start docs:

1. `docs/QUICK_START_2.0.md`
2. `docs/QUICK_START_2.0.docx`

## Repository Map

The most important directories are:

1. `api/`
   FastAPI app and route handlers.

2. `core/models/`
   Domain models for papers, profiles, drafts, gaps, and workflow objects.

3. `services/`
   The main system logic.

4. `services/review/`
   Scoping-review method artifacts such as protocol, screening, PRISMA flow, decisions, eligibility, and charting support.

5. `services/writing/`
   Shadow Workflow orchestration, planning, drafting, validation, style polishing, and final selection.

6. `services/analysis/`
   Evidence matrix construction, contradiction detection, synthesis mapping, and gap generation.

7. `scripts/`
   CLI and top-level operational scripts.

8. `docs/`
   User-facing and developer-facing documentation.

## Main Output Families

A successful end-to-end run typically produces:

1. `review.md`, `review.tex`, `review.docx`
2. `summary.json`
3. `protocol.json`
4. `review_decisions.json`
5. `charting_schema.json`, `charting_process.json`, `charted_studies.json`
6. `matrix.json`, `coverage.json`, `contradiction.json`, `synthesis_map.json`
7. `verified_gaps.json`, `scored_gaps.json`
8. `workflow/*`
9. `prisma_scr_compliance.json`
10. `bib_quality_report.json`, `bib_review_queue.json`, `bib_autofix_report.json`, `bib_autofix_applied.json`

## Current Default Runtime

The current validated default profile is `MiniMax-only`:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

Default provider wiring:

1. MiniMax via `https://api.minimax.io/v1`

An alternate mixed-vendor router is still preserved:

1. `config/llm_router.mixed_vendor.json`

## Verified Baseline

The current validated end-to-end baseline is:

1. output directory: `data/generated/local_review_0402_minimax_finalfix_20260405`
2. parsed PDFs: `23`
3. excluded as out-of-scope: `1`
4. canonical included studies in manuscript: `19`
5. workflow final track: `audited`
6. final audit: `accept`
7. manuscript validation: `pass`

## Recommended Entry Points

### Local review

```bash
python scripts/run_local_review.py --pdf-dir data/manual_uploads --title "Local Review" --no-compile
```

### Artifact-driven workflow writing

```bash
python scripts/cli.py run-workflow-writing \
  --gaps data/generated/.../verified_gaps.json \
  --matrix data/generated/.../matrix.json \
  --title "Workflow Review"
```

### Router diagnostics

```bash
python scripts/cli.py check-llm-router
```

## API Surface

Low-level endpoints remain available:

1. `/retrieval/run`
2. `/parsing/run`
3. `/charting/run`
4. `/extraction/run` (legacy alias)
5. `/analysis/run`
6. `/gap/run`
7. `/writing/run`

Workflow endpoints are the preferred top-level routes:

1. `POST /workflow/writing/run`
2. `POST /workflow/review/local/run`

## Documentation Guide

If you are new to the project, start here:

1. `docs/QUICK_START_2.0.md`
2. `docs/USER_GUIDE_2.0.md`
3. `docs/ARCHITECTURE.md`
4. `docs/ARCHITECTURE_2.0.md`

If you are maintaining the project, also read:

1. `progress/STATUS.md`
2. `progress/WORKLOG.md`

## Canonical Status Files

1. source of truth: `progress/STATUS.md`
2. work history: `progress/WORKLOG.md`
3. architecture baseline: `docs/ARCHITECTURE_2.0.md`
4. user operations guide: `docs/USER_GUIDE_2.0.md`
