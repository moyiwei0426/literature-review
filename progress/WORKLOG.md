# ARIS-Lit Worklog

## 2026-04-05

### Architecture 2.0 baseline documented, stabilized, and validated

Scope completed in this cycle:

1. promoted the project from a workflow-only upgrade into a full `Architecture 2.0` baseline
2. aligned the pipeline explicitly to a `Scoping Review` operating model
3. switched the validated default runtime from the unstable mixed-vendor path to a `MiniMax-only` profile
4. completed a real 23-PDF local review run on the new architecture and achieved `audited / accept`
5. added end-user guidance so the program can be run without relying on thread history

Major implementation highlights:

1. added `docs/ARCHITECTURE_2.0.md` as the primary architecture reference
2. added `docs/USER_GUIDE_2.0.md` as the practical usage guide
3. introduced canonical study identity control to reconcile duplicate paper ids before final included-study counting
4. promoted `charting` as the preferred public-facing term across docs, API summaries, CLI summaries, and outputs
5. added eligibility filtering to exclude out-of-scope and polluted studies before final synthesis
6. added theme sanitization so internal pipeline labels do not leak into manuscript headings
7. hardened section planning, paragraph planning, and section writing to reduce:
   - circular synthesis language
   - citation mismatch
   - gap repetition
   - global versus section-level study count inconsistency
8. strengthened bibliography governance with:
   - quality reports
   - review queue
   - grouped checklist
   - autofix proposals
   - applied autofix tracking

Validated default runtime profile:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

Validated full-review artifact directory:

```text
data/generated/local_review_0402_minimax_finalfix_20260405
```

Observed end-to-end result:

1. `parsed = 23`
2. `charted = 23`
3. one paper excluded by eligibility filtering
4. manuscript synthesized around `19` canonical included studies
5. `selected_track = audited`
6. `audit_status = accept`
7. `validation = pass`

Primary files touched in this cycle:

1. `services/review/study_identity.py`
2. `services/review/charting.py`
3. `services/review/eligibility.py`
4. `services/review/prisma_scr_validator.py`
5. `services/review/decision_builder.py`
6. `services/writing/section_planner.py`
7. `services/writing/paragraph_planner.py`
8. `services/writing/citation_grounder.py`
9. `services/writing/section_writer.py`
10. `services/writing/abstract_builder.py`
11. `services/writing/conclusion_builder.py`
12. `services/writing/shadow_workflow.py`
13. `services/bib/bib_manager.py`
14. `scripts/run_local_review.py`
15. `scripts/run_local_pdfs.py`
16. `scripts/run_review.py`
17. `scripts/cli.py`
18. `config/llm_router.json`
19. `config/llm_router.mixed_vendor.json`
20. `README.md`
21. `progress/STATUS.md`
22. `docs/ARCHITECTURE_2.0.md`
23. `docs/USER_GUIDE_2.0.md`

## 2026-04-01

### Shadow Workflow upgrade finalized and stabilized

Scope completed in this cycle:

1. replaced the old top-level writing path with the staged Shadow Workflow
2. wired real mixed-provider routing for Claude, GPT, and MiniMax
3. validated workflow API, CLI, and script entrypoints against the new chain
4. hardened the audited-track decision logic and repaired real smoke defects

Major implementation highlights:

1. added role-based LLM routing and config precedence
2. introduced workflow models, workflow artifacts, and debate trace persistence
3. added `services/writing/shadow_workflow.py` as the main staged orchestrator
4. added workflow API routes:
   - `POST /workflow/writing/run`
   - `POST /workflow/review/local/run`
5. switched `run_local_review.py`, `run_review.py`, and CLI review entrypoints to workflow by default

Real provider topology validated:

1. `executor = claude-sonnet-4-6`
2. `critic = gpt-4o`
3. `stylist = gpt-4o`
4. `auditor = MiniMax-M2.7`

Provider layout validated:

1. Claude + GPT via `https://api.gptsapi.net/v1`
2. MiniMax via `https://api.minimax.io/v1`

Workflow quality hardening completed:

1. audit prompt and schema constraints tightened
2. selector guardrails updated so `audited` cannot win after audit rejection
3. single-paper template artifacts removed from legacy section writing
4. `Discussion` and `Conclusion` behavior separated
5. style rewriter now preserves protected gap language on both rule-based and LLM polish paths
6. legacy method-summary sentence fragment fixed

Real smoke result after fixes:

Artifact directory:

```text
data/generated/gateway_smoke/output-minimax-openai-style-compact-audit-v2/workflow
```

Observed summary:

1. `selected_track = audited`
2. `audit_status = accept`

Regression status at handoff:

```text
55 passed in 0.87s
```

## 2026-03-26

### Retrieval query exclusions, APA references, and DOCX export

Completed:

1. added explicit `AND NOT` handling to retrieval query building
2. improved Markdown output with APA-style `References`
3. added `review.docx` export to top-level review outputs

## 2026-03-25

### Dual-track writing quality upgrade

Completed:

1. expanded safe / polished track behavior
2. introduced quality and risk scorecards into version selection
3. added dual-track quality signals to local review summaries

## 2026-03-24

### Stable local review fallback path documented

Completed:

1. formalized `run_local_review.py` as the stable local review entrypoint
2. documented the then-current fallback strategy
3. added `run.log` and more explicit summary fields for execution tracing

## 2026-03-19

### End-to-end review command introduced

Completed:

1. added `scripts/run_review.py`
2. added CLI support for end-to-end review execution
3. connected retrieval through writing in a single runnable command

## 2026-03-18

### Project initialization

Completed:

1. created project structure
2. added core planning and status files
3. established the operating rule of reading project status and task files before continuing implementation
