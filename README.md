# ARIS-Lit

A tool-first, model-augmented literature review pipeline with a staged Shadow Workflow for writing and review.

## Quick Start

If you want the fastest path to a full review run:

1. set `MINIMAX_API_KEY` in `.env`
2. place your PDFs in a single folder such as `data/my_review_pdfs`
3. run:

```bash
python scripts/cli.py check-llm-router
python scripts/run_local_review.py --pdf-dir data/my_review_pdfs --title "My Scoping Review" --no-compile
```

4. open:
   - `data/generated/<run>/review.docx`
   - `data/generated/<run>/summary.json`
   - `data/generated/<run>/workflow/audit_report.json`

Quick-start docs:

1. `docs/QUICK_START_2.0.md`
2. `docs/QUICK_START_2.0.docx`

## Architecture 2.0

The project now runs on the `Architecture 2.0` baseline.

This version is centered on:

1. `Scoping Review`-oriented manuscript generation
2. `charting` as the preferred external term for study structuring
3. canonical study identity control before final included-study counting
4. explicit eligibility filtering and theme sanitization
5. layered Shadow Workflow drafting and audit
6. bibliography quality governance with review queues and autofix artifacts

Recommended reading:

1. `docs/ARCHITECTURE_2.0.md`
2. `docs/USER_GUIDE_2.0.md`
3. `progress/STATUS.md`
4. `progress/WORKLOG.md`

## Current Default

The project now defaults to the upgraded writing chain:

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

This workflow is the recommended top-level path for local review runs, CLI review commands, and the workflow API routes.

## Current Default Model Topology

The current validated runtime default is:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

Default provider wiring:

1. MiniMax via `https://api.minimax.io/v1`

The previous mixed-vendor configuration is still preserved as an alternate config:

1. `config/llm_router.mixed_vendor.json`

## Current Status

1. Architecture 2.0 baseline: implemented
2. Scoping-review artifact layer: available
3. CLI and top-level scripts: switched to workflow by default
4. Default MiniMax-only real run: passed
5. Current focused regression suite: `51 passed`

Current validated full-review artifact directory:

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

Latest observed workflow summary:

1. `selected_track = audited`
2. `audit_status = accept`
3. `validation = pass`
4. `included_studies = 19`

## What The Pipeline Covers

The full system supports:

1. literature retrieval
2. PDF parsing
3. structured charting
4. claims-evidence matrix generation
5. synthesis and gap analysis
6. scoping-review drafting with Markdown and LaTeX
7. multi-stage review, polishing, audit, and version selection
8. bibliography quality governance and autofix reporting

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

### Full user guide

For a step-by-step guide covering configuration, PDF preparation, commands, outputs, and troubleshooting:

1. `docs/USER_GUIDE_2.0.md`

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

More details:

1. `docs/API_USAGE.md`
2. `docs/ENVIRONMENT.md`
3. `docs/SHADOW_WORKFLOW_MODEL_SETUP.md`
4. `docs/ARCHITECTURE_2.0.md`
5. `docs/USER_GUIDE_2.0.md`

## Operating Rule

Before continuing implementation, read:

1. `progress/STATUS.md`
2. `progress/WORKLOG.md`
3. `docs/ARCHITECTURE_2.0.md`
4. `docs/USER_GUIDE_2.0.md`

## Canonical Status Files

1. source of truth: `progress/STATUS.md`
2. work history: `progress/WORKLOG.md`
3. architecture baseline: `docs/ARCHITECTURE_2.0.md`
4. user operations guide: `docs/USER_GUIDE_2.0.md`
