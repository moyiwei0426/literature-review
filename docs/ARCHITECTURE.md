# ARIS-Lit Architecture

Updated: 2026-04-09

## Purpose

This document is the short architectural entry point for the repository.

If you want the full system description, read:

1. `docs/ARCHITECTURE_2.0.md`

If you want the operator guide, read:

1. `docs/USER_GUIDE_2.0.md`

## One-Sentence Summary

ARIS-Lit is a scoping-review-oriented literature review pipeline that turns local PDFs into charted studies, evidence synthesis artifacts, and an audited manuscript package.

## System Shape

The repository now follows this top-level shape:

1. `input layer`
   Retrieval sources or local PDF folders.

2. `evidence preparation layer`
   Parsing, charting, study identity normalization, and eligibility filtering.

3. `synthesis layer`
   Evidence matrix construction, contradiction analysis, synthesis mapping, and gap generation.

4. `manuscript layer`
   Theme-led outline generation, Shadow Workflow drafting, style polish, final audit, and version selection.

5. `governance layer`
   PRISMA-ScR compliance checks, review decisions, bibliography governance, and artifact auditability.

## Core Pipeline

The default pipeline is:

1. Retrieval
2. Deduplication
3. Parsing
4. Charting
5. Eligibility filtering
6. Analysis
7. Gap identification
8. Organization selection
9. Workflow writing and audit
10. Compliance and bibliography governance

## Architectural Priorities In 2.0

The current baseline is built around:

1. `Scoping Review orientation`
   Manuscripts should read like review papers, not internal matrix reports.

2. `Charting-first public language`
   The project now uses `charting` as the preferred user-facing term.

3. `Canonical included-study counting`
   Final study counts are based on reconciled study identities rather than raw row counts.

4. `Theme-led organization`
   Themes are the main organizing axis; methods, contexts, samples, and metrics are comparison dimensions.

5. `Layered Shadow Workflow`
   Writing is staged and auditable instead of being generated in one pass.

6. `Governed bibliography updates`
   Bibliography quality, review queues, and autofix traces are part of the architecture.

## Repository Modules

The most important code areas are:

1. `api/`
   FastAPI entrypoints.

2. `core/models/`
   Domain and workflow models.

3. `services/analysis/`
   Matrix, contradiction, synthesis, and gap logic.

4. `services/review/`
   Protocol, screening, PRISMA flow, decisions, eligibility, charting support, and study identity.

5. `services/writing/`
   Planning, drafting, validation, review, audit, and final version selection.

6. `services/bib/`
   Bibliography governance, quality checks, review queues, and autofix handling.

7. `scripts/`
   CLI and top-level local review runners.

## Main Artifact Families

Key outputs include:

1. `summary.json`
2. `protocol.json`
3. `review_decisions.json`
4. `charted_studies.json`
5. `matrix.json`
6. `verified_gaps.json`
7. `workflow/*`
8. `prisma_scr_compliance.json`
9. `review.md`, `review.tex`, `review.docx`
10. `bib_quality_report.json`, `bib_review_queue.json`, `bib_autofix_report.json`

## Shadow Workflow

The manuscript workflow runs in these stages:

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

## Runtime Default

The currently validated default route is `MiniMax-only`:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

## Where To Read Next

1. `docs/ARCHITECTURE_2.0.md` for the full 2.0 design
2. `docs/QUICK_START_2.0.md` for the fastest usage path
3. `docs/USER_GUIDE_2.0.md` for complete operating instructions
4. `progress/STATUS.md` for the current project status
