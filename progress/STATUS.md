# ARIS-Lit Project Status

Updated: 2026-04-05 CST

## Current Phase

Phase: `Architecture 2.0 baseline validated`

Status: `STABLE`

Meaning:

1. the project now runs on the `Scoping Review`-oriented 2.0 architecture
2. the default validated runtime path is `MiniMax-only`
3. the full local-review pipeline has been validated on a real 23-PDF corpus
4. current work can move from architecture hardening toward content-quality iteration and user guidance

## Current Default Entry Points

1. stable local review entry: `scripts/run_local_review.py`
2. stable CLI review entry: `scripts/cli.py run-local-review`
3. workflow API entry:
   - `POST /workflow/writing/run`
   - `POST /workflow/review/local/run`
4. architecture reference:
   - `docs/ARCHITECTURE_2.0.md`
5. user guide:
   - `docs/USER_GUIDE_2.0.md`

## Current Default Strategy

### Retrieval / Parsing / Charting / Analysis / Gap

1. Retrieval: available
2. Parsing: PyMuPDF fallback remains the stable path
3. Charting: real model path available and now the preferred external term
4. Analysis: stable
5. Gap generation and verification: stable

### Writing / Review

Writing now defaults to the Shadow Workflow:

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

Key safeguards now active:

1. role-based LLM routing
2. section and paragraph level debate
3. evidence lock after paragraph-plan acceptance
4. style-only polishing constraints
5. auditor-only final adjudication
6. selector guardrails for `safe`, `polished`, and `audited`
7. canonical study identity control before final included-study counting
8. explicit eligibility filtering and theme sanitization
9. bibliography governance with quality, queue, autofix, and applied-autofix artifacts

## Validated Default Model Topology

Current validated default role map:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

Provider layout:

1. MiniMax via `https://api.minimax.io/v1`
2. mixed-vendor routing is preserved as an alternate config, not the default baseline

## Current Validation State

### Real full-corpus validation

Validated artifact directory:

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

Latest verified result:

1. `parsed = 23`
2. `charted = 23`
3. one out-of-scope paper excluded by eligibility filtering
4. final manuscript synthesized around `19` canonical included studies
5. `selected_track = audited`
6. `audit_status = accept`
7. `validation = pass`

### Test status

Current focused regression suite:

```text
51 passed in 0.83s
```

This includes:

1. charted-study deduplication
2. canonical citation grounding
3. abstract and conclusion count consistency
4. section writer gap deduplication and local subset counting
5. workflow and writing smoke coverage

## Current Strengths

1. scoping-review architecture is now explicit rather than implicit
2. full MiniMax local-review pipeline is working end-to-end
3. canonical study identity control prevents duplicate-study count drift
4. API, CLI, and script entrypoints are aligned with `charting` terminology
5. bibliography governance is no longer a post-processing afterthought
6. workflow artifacts are persisted with stable names and review-ready summaries

## Current Risks

1. final prose is now structurally sound, but still benefits from human line editing before formal submission
2. MiniMax-only is reliable but slower than an ideal mixed-vendor deployment
3. bibliography governance is strong, but a final manual spot-check is still recommended for submission
4. PyMuPDF fallback remains the practical parsing backbone; GROBID is not the stable default

## Recent Fixes

Recent stabilization work completed:

1. `Architecture 2.0` documentation established
2. scoping-review protocol and decision artifacts promoted to first-class outputs
3. eligibility filtering added to remove out-of-scope and polluted studies
4. theme sanitization blocks internal pipeline terms from leaking into manuscript headings
5. canonical study identity control added to reconcile duplicate paper ids
6. section-local study subset counting added to prevent global/local count contradictions
7. gap repetition and truncated paragraph cleanup added to the section writer
8. default runtime switched to `MiniMax-only` for stability

## Recommended File Reading Order

1. `data/generated/<run>/review.docx`
2. `data/generated/<run>/summary.json`
3. `data/generated/<run>/validation_report.json`
4. `data/generated/<run>/workflow/audit_report.json`
5. `data/generated/<run>/workflow/selection_report.json`
6. `docs/USER_GUIDE_2.0.md`
7. `progress/WORKLOG.md`

## Next Practical Steps

1. continue prompt tuning for section drafting and style polish on multi-paper corpora
2. keep tightening bibliography completion and manual-review ergonomics
3. add more user-facing operational guides if this is moving to broader team use
