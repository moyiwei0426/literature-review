# ARIS-Lit Architecture

Updated: 2026-04-03

## Core Principle

Tool-first, model-augmented, artifact-auditable literature review generation.

The project now treats `charting` as the preferred external term for the study-level structuring stage. Legacy `extraction` names remain available as compatibility aliases where needed.

## Primary Pipeline

1. Retrieval
2. Deduplication
3. Parsing
4. Charting
5. Analysis
6. Gap identification
7. Workflow writing and audit

## Stage Responsibilities

### 1. Retrieval

- Aggregate candidate records from search sources or local PDF collections.
- Normalize query plans and source metadata.

### 2. Deduplication

- Resolve duplicate candidate records into canonical paper entities.

### 3. Parsing

- Fetch or load PDFs.
- Extract text from the document.
- Split content into sections and chunks.

### 4. Charting

- Build study-level structured profiles from parsed chunks.
- Preserve claims, methods, contexts, measures, samples, and limitations.
- Export charting artifacts such as `charting_schema.json`, `charting_process.json`, and `charted_studies.json`.

### 5. Analysis

- Build claims-evidence matrices.
- Analyze coverage, contradictions, and synthesis signals.

### 6. Gap Identification

- Generate candidate gaps.
- Verify and score them.
- Prefer explicit scoping-review gap types such as context, metric, sample, and methodological heterogeneity.

### 7. Workflow Writing And Audit

- Build a global plan.
- Debate section and paragraph plans.
- Draft sections.
- Run style polish.
- Run final audit.
- Select the final safe, polished, or audited track.

## Scoping Review Orientation

The current architecture is being aligned to a `PRISMA-ScR`-style scoping review workflow:

1. Question framing
2. Protocol metadata
3. Search and source audit
4. Screening metadata and flow
5. Data charting
6. Evidence mapping and synthesis
7. Manuscript generation
8. PRISMA-ScR compliance validation

## Major Artifact Families

- `summary.json`
- `protocol.json`
- `review_decisions.json`
- `information_sources.json`
- `search_metadata.json`
- `screening_metadata.json`
- `prisma_flow.json`
- `charting_schema.json`
- `charting_process.json`
- `charted_studies.json`
- `matrix.json`
- `verified_gaps.json`
- `workflow/*`

## Workflow Layers

The Shadow Workflow writing chain runs:

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

## Current Naming Rule

- Prefer `charting` in user-facing docs, summaries, and APIs.
- Preserve `extraction` as a compatibility alias in legacy code paths, APIs, and exported summary fields until downstream tooling has fully migrated.
