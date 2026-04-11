# ARIS-Lit Architecture 2.0

Updated: 2026-04-09

## Executive Summary

Architecture 2.0 is the current system baseline for ARIS-Lit.

It moves the project away from a generic extraction-oriented review generator and toward a `scoping-review-oriented`, `artifact-auditable`, and `study-identity-aware` literature synthesis system.

In practical terms, this means:

1. local PDFs are parsed and charted into study-level artifacts
2. included studies are filtered and normalized before synthesis
3. a staged Shadow Workflow turns evidence structures into a manuscript
4. PRISMA-ScR and bibliography governance are treated as architecture, not as late documentation cleanup

## System Diagram

```mermaid
flowchart TD
    A["Sources: local PDFs / retrieval outputs"] --> B["Parsing"]
    B --> C["Charting"]
    C --> D["Eligibility Filtering"]
    D --> E["Canonical Study Identity"]
    E --> F["Analysis + Evidence Matrix"]
    F --> G["Gap Identification"]
    G --> H["Organization Selection"]
    H --> I["Shadow Workflow Writing"]
    I --> J["Validation + PRISMA-ScR Compliance"]
    J --> K["Review Outputs"]
    I --> L["Workflow Artifacts"]
    C --> M["Charting Artifacts"]
    K --> N["Bibliography Governance"]
```

## Overview

Architecture 2.0 treats a review as a governed workflow with:

- explicit review decisions
- scoping-review method artifacts
- study-level charting
- canonical study identity control
- theme-led synthesis
- layered workflow drafting and audit
- bibliography quality governance

The goal is to produce a manuscript that reads like a `Scoping Review` while keeping the evidence trail inspectable all the way back to the charted studies and matrix artifacts.

## Design Goals

Architecture 2.0 is optimized around six goals:

1. `Scoping Review first`
   External outputs should follow scoping-review logic rather than internal matrix-report language.

2. `Artifact auditable`
   Every major stage should leave inspectable JSON, CSV, or text artifacts.

3. `Study-level consistency`
   Repeated or duplicated paper identifiers should be reconciled into canonical study identities before final counting and synthesis.

4. `Theme-led synthesis`
   Reviews should be organized by major research themes, with methods, settings, samples, and metrics treated as comparison dimensions rather than competing top-level structures.

5. `Bounded automation`
   Models are used heavily, but evidence ownership, citation grounding, gap framing, and bibliography updates are constrained by explicit rules.

6. `Graceful degradation`
   The pipeline should fail transparently, degrade safely, and keep useful artifacts even when some model calls or providers are unstable.

## 2.0 Pipeline

The primary pipeline is now:

1. Retrieval
2. Deduplication
3. Parsing
4. Charting
5. Eligibility filtering
6. Canonical study identity
7. Analysis
8. Gap identification
9. Organization selection
10. Workflow writing and audit
11. Scoping-review compliance and bibliography governance

## Repository Architecture Map

For contributors browsing the GitHub repository, these directories matter most:

1. `api/`
   FastAPI application entrypoints and route contracts.

2. `core/models/`
   Paper, profile, draft, gap, and workflow data models.

3. `services/analysis/`
   Matrix construction, contradiction analysis, synthesis mapping, and gap logic.

4. `services/review/`
   Protocol, decisions, screening, eligibility, PRISMA flow, charting support, and study identity logic.

5. `services/writing/`
   Outline planning, paragraph planning, drafting, review, style polish, final audit, and version selection.

6. `services/bib/`
   Bibliography quality checks, review queues, autofix proposals, and applied-autofix tracking.

7. `scripts/`
   CLI commands and top-level local review runners.

8. `docs/`
   User guides, architecture references, and operational documentation.

## Scoping Review Operating Model

Architecture 2.0 aligns the project with a `PRISMA-ScR` style operating model.

### 1. Review Question And Scope

- Define the review problem and scope explicitly as a scoping review.
- Capture project defaults through `review_decisions.json`.
- Keep review framing explicit rather than buried inside prompts.

### 2. Protocol Layer

- Produce a working protocol even when no external registration exists.
- Record eligibility logic, charting fields, synthesis logic, and governance defaults.

Primary artifact:

- `protocol.json`

### 3. Search And Source Audit Layer

- Record source mode and search metadata.
- Preserve enough provenance to support a scoping-review-style methods section.

Primary artifacts:

- `information_sources.json`
- `search_metadata.json`
- `search_strategy.txt`

### 4. Screening And Eligibility Layer

- Separate corpus inclusion from downstream writing.
- Exclude out-of-scope or clearly polluted entries before synthesis.
- Keep explicit reasons for exclusion.

Primary artifacts:

- `eligibility_report.json`
- `screening_metadata.json`
- `screening_log.csv`
- `exclusion_reasons.csv`
- `prisma_flow.json`

### 5. Charting Layer

`Charting` is now the preferred external term for the study-structuring stage.

This layer:

- builds study-level structured profiles from parsed PDFs
- captures methods, contexts, samples, metrics, tasks, claims, and limitations
- exports charting tables that can be inspected independently from the manuscript

Primary artifacts:

- `charting_schema.json`
- `charting_process.json`
- `charted_studies.json`
- `charted_studies.csv`
- `charted_studies.md`

Compatibility rule:

- legacy `extraction` names remain available as aliases in selected code paths, APIs, and summaries
- `charting` is the preferred public-facing name in 2.0

### 6. Study Identity Control

This is one of the most important 2.0 additions.

The system reconciles duplicate or drifting paper identifiers into canonical study identities before final synthesis.

Why it matters:

- raw `paper_id` counts can overstate how many unique studies are truly included
- duplicated title/year records can cause citation drift, section mismatch, and inconsistent study counts

Architecture 2.0 therefore separates:

- `raw paper_id coverage`
- `canonical included study count`

The manuscript uses canonical study identity when reporting final included-study counts.

Core module:

- `services/review/study_identity.py`

### 7. Analysis Layer

The analysis stage still builds the structured evidence backbone, but it is now interpreted through a scoping-review lens.

Outputs include:

- coverage
- matrix
- contradiction signals
- synthesis signals

Primary artifacts:

- `coverage.json`
- `matrix.json`
- `matrix.csv`
- `matrix.md`
- `contradiction.json`
- `synthesis_map.json`

### 8. Gap Layer

Gap generation is no longer driven by a single vague `claim differences` statement.

Architecture 2.0 prefers explicit gap families such as:

- context heterogeneity
- metric heterogeneity
- sample heterogeneity
- methodological heterogeneity

Each gap is expected to carry:

- partial evidence summary
- why current evidence is insufficient
- practical consequence
- research need

Primary artifacts:

- `candidate_gaps.json`
- `verified_gaps.json`
- `scored_gaps.json`

### 9. Organization Layer

The default top-level structure is now `scoping_review_theme`.

This means:

- major research themes are the primary organizing axis
- methods, contexts, metrics, and samples act as comparison dimensions
- task, factor, and method are no longer allowed to compete equally as independent first-level structures

Primary artifact:

- `organization.json`

### 10. Theme Sanitization

Architecture 2.0 includes explicit theme sanitization to prevent internal pipeline language from leaking into manuscript structure.

Examples of blocked pseudo-themes:

- `data charting`
- `literature review`
- `pipeline`
- `stub charting response`
- `structured paper profile`

This prevents section titles such as:

- `Research Theme: Data Charting`
- `Research Theme: Literature Review`

## Workflow Writing Stack

The writing system remains a staged Shadow Workflow, but 2.0 applies it to a scoping-review structure rather than a generic extraction report.

### Writing Stages

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

### Key Writing Constraints

- paragraph plans carry local citation bundles
- evidence ownership is locked after planning
- style polish is constrained and cannot freely rewrite evidence-bearing content
- final audit is adjudication-oriented, not open-ended rewriting

### Critical 2.0 Writing Fixes

Architecture 2.0 includes several writing-specific safeguards:

1. `section-local study subset counts`
   A section can synthesize a subset of studies without contradicting the global included-study count.

2. `citation grounding canonicalization`
   Citation targets are normalized to canonical study identifiers.

3. `gap repetition suppression`
   Repeated gap sentences are filtered before final paragraph composition.

4. `template sentence suppression`
   High-frequency circular phrases and obvious generation skeletons are removed or replaced.

5. `critical synthesis moves`
   Theme sections are expected to answer:
   - the core question
   - where studies converge
   - how methods shape interpretation
   - where conflicts come from
   - what bounded takeaway remains
   - what research need follows

Primary workflow artifacts:

- `workflow/global_plan.json`
- `workflow/section_plans.json`
- `workflow/paragraph_plans.json`
- `workflow/revision_trace.json`
- `workflow/audit_report.json`
- `workflow/selection_report.json`

## LLM Routing In 2.0

The router remains role-based:

- `executor`
- `critic`
- `stylist`
- `auditor`

However, the verified 2.0 baseline now defaults to `MiniMax-only` routing because the prior mixed-vendor route was unstable under the current third-party gateway.

Default operational profile:

- `executor = MiniMax-M2.7`
- `critic = MiniMax-M2.7`
- `stylist = MiniMax-M2.7`
- `auditor = MiniMax-M2.7`

This is the current reliability-first runtime profile, not a permanent conceptual limitation of the architecture.

Relevant config files:

- `config/llm_router.json`
- `config/llm_router.mixed_vendor.json`

## PRISMA-ScR Compliance Layer

Architecture 2.0 includes an explicit `PRISMA-ScR` compliance validator.

The validator checks:

- 20 core items
- 2 optional items

and records:

- pass
- warn
- missing
- recommendation

Primary artifacts:

- `prisma_scr_compliance.json`
- `workflow/prisma_scr_compliance.json`

This compliance layer is part of the architecture, not just documentation.

## Bibliography Governance Layer

Bibliography handling is now a governed subsystem rather than a final formatting afterthought.

### Capabilities

1. `quality assessment`
   Which entries are citation-ready and which require attention.

2. `review queue`
   Which entries should be checked first.

3. `grouped checklist`
   What kind of metadata is missing or suspicious.

4. `autofix proposals`
   What can be safely or partially repaired automatically.

5. `applied autofix tracking`
   Which updates were actually written back into bibliography outputs.

### Bibliography Artifacts

- `bib_quality_report.json`
- `bib_review_queue.json`
- `bib_autofix_report.json`
- `bib_autofix_applied.json`
- `bib.tex`

### Governance Rule

Lower-risk fields may be auto-applied:

- doi
- venue
- volume
- issue
- pages

Higher-identity fields remain more constrained:

- authors
- title
- year

## Decision Layer

Architecture 2.0 introduces a dedicated decision layer so that high-value review choices are not buried in prompts.

Project-default decisions are stored and exported in:

- `review_decisions.json`

Core decision domains include:

1. review question scope
2. eligibility boundaries
3. source type policy
4. time and language limits
5. primary structure axis
6. gap priority scheme
7. bibliography governance
8. target output mode

This gives the system a stable review profile rather than a one-off run profile.

## Canonical 2.0 Output Families

Architecture 2.0 expects the following output families from a successful end-to-end run:

### Review Method And Governance

- `protocol.json`
- `review_decisions.json`
- `prisma_scr_compliance.json`
- `funding_statement.json`

### Source And Screening

- `information_sources.json`
- `search_metadata.json`
- `search_strategy.txt`
- `screening_metadata.json`
- `screening_log.csv`
- `exclusion_reasons.csv`
- `eligibility_report.json`
- `prisma_flow.json`

### Evidence Base

- `charting_schema.json`
- `charting_process.json`
- `charted_studies.json`
- `matrix.json`
- `coverage.json`
- `contradiction.json`
- `verified_gaps.json`
- `organization.json`

### Workflow And Manuscript

- `workflow/*`
- `sections.json`
- `safe_sections.json`
- `polished_sections.json`
- `draft.json`
- `review.md`
- `review.tex`
- `review.docx`

### Bibliography Governance

- `bib_quality_report.json`
- `bib_review_queue.json`
- `bib_autofix_report.json`
- `bib_autofix_applied.json`

## Verified 2.0 Baseline

The current validated 2.0 baseline is the full MiniMax run:

- output directory:
  - `data/generated/local_review_0402_minimax_finalfix_20260405`

Baseline outcome:

- `23` PDFs parsed and charted
- `1` out-of-scope paper excluded by eligibility filtering
- manuscript-level synthesis finalized around `19` canonical included studies
- `8` outline sections
- validation `pass`
- workflow final track `audited`
- final audit `accept`

This is the reference run that demonstrates the 2.0 architecture working end-to-end.

## Companion Documents

To understand the project from different angles:

1. `README.md`
   GitHub-facing overview, quick start, and repository map.

2. `docs/ARCHITECTURE.md`
   Short architecture landing page.

3. `docs/USER_GUIDE_2.0.md`
   End-user operating guide.

4. `progress/STATUS.md`
   Current project state.

5. `progress/WORKLOG.md`
   Change history and implementation record.

## Known Boundaries

Architecture 2.0 is materially stronger than the pre-2.0 pipeline, but a few practical boundaries remain:

1. Mixed-vendor routing is still less stable than the MiniMax-only profile under the current gateway setup.
2. Bibliography quality is governed, but still benefits from human spot-checking before submission.
3. Scoping-review compliance is strong, but external registration remains a process decision rather than a guaranteed system property.
4. Final prose is substantially improved, but still benefits from manual academic line editing when preparing a submission-ready manuscript.

## 2.0 Summary

Architecture 2.0 should be understood as:

- `charting-first`
- `scoping-review-oriented`
- `study-identity-aware`
- `theme-led`
- `audit-traceable`
- `bibliography-governed`

This version is the first architecture in the project that can credibly move from internal evidence processing to a deliverable scoping-review manuscript without collapsing the evidence trail behind it.
