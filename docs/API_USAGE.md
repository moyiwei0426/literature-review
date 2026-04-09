# API Usage

## Overview

This project now exposes two layers of API:

1. Low-level pipeline endpoints for retrieval, parsing, charting, analysis, gap generation, and legacy writing.
2. Workflow endpoints for the upgraded Shadow Workflow writing/review chain.

The recommended top-level route is the workflow API because it runs the staged multi-model process:

1. `global_plan`
2. `section_plan`
3. `paragraph_plan`
4. `section_draft`
5. `style_polish`
6. `final_audit`
7. `version_select`

## Low-Level Endpoints

These endpoints remain available as building blocks and are not silently repurposed:

- `POST /retrieval/run`
- `POST /parsing/run`
- `POST /charting/run`
- `POST /extraction/run` (legacy alias)
- `POST /analysis/run`
- `POST /gap/run`
- `POST /writing/run`

Use them when you need stage-by-stage control, debugging, or custom orchestration outside the default workflow.

## Workflow Endpoints

### `POST /workflow/writing/run`

Run the Shadow Workflow directly from existing gap and matrix artifacts.

#### Request body

```json
{
  "title": "Gateway Smoke Review",
  "verified_gaps": [
    {
      "gap_id": "gap-1",
      "gap_statement": "Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies.",
      "review_worthiness": 0.92
    }
  ],
  "matrix": [
    {
      "paper_id": "demo-paper-1",
      "claim_text": "Pedestrian crossing decisions vary with traffic context and perceived gap safety.",
      "method_family": "observational"
    }
  ],
  "synthesis_map": {},
  "organization": {},
  "output_dir": "data/generated/api_workflow_review"
}
```

#### Success response

```json
{
  "status": "success",
  "workflow": {
    "run_id": "output-name",
    "artifact_dir": "data/generated/api_workflow_review/workflow",
    "role_model_map": {
      "executor": "claude-sonnet-4-6",
      "critic": "gpt-4o",
      "stylist": "gpt-4o",
      "auditor": "MiniMax-M2.7"
    },
    "debate_summary": {
      "global_rounds": 1,
      "section_rounds": 6,
      "paragraph_rounds": 6,
      "section_count": 6
    },
    "selected_track": "audited",
    "audit_status": "accept"
  },
  "validation": {
    "overall_status": "pass"
  },
  "bib_quality": {
    "total_entries": 23,
    "used_entry_count": 18,
    "citation_ready_count": 17,
    "needs_manual_review_count": 6,
    "priority_review_count": 8,
    "priority_level_counts": {
      "high": 3,
      "medium": 4,
      "low": 1
    },
    "top_priority_entries": [
      {
        "paper_id": "paper-7",
        "priority_level": "high",
        "priority_score": 145
      }
    ],
    "recommended_action_counts": {
      "ready": 15,
      "complete_metadata": 2,
      "manual_review": 6
    }
  },
  "bib_autofix": {
    "candidate_count": 8,
    "safe_apply_count": 3,
    "review_then_apply_count": 4,
    "manual_only_count": 1,
    "review_gate_status_counts": {
      "approved": 2,
      "partial": 1,
      "blocked": 1
    },
    "applied_count": 3,
    "applied_safe_count": 2,
    "applied_review_gate_count": 1,
    "applied_field_counts": {
      "doi": 2,
      "venue": 1
    },
    "review_gate_applied_field_counts": {
      "doi": 1
    },
    "top_autofix_candidates": [
      {
        "paper_id": "paper-7",
        "autofix_status": "review_then_apply",
        "priority_level": "high",
        "priority_score": 145,
        "proposed_update_fields": ["doi"],
        "manual_follow_up_fields": ["authors"],
        "review_gate_status": "approved",
        "review_gate_approved_fields": ["doi"],
        "review_gate_blocked_fields": []
      }
    ]
  },
  "review_decisions": {
    "decision_count": 8,
    "confirmed_count": 8,
    "pending_count": 0,
    "next_confirmation_targets": [],
    "top_decisions": [
      {
        "decision_id": "review_question_scope",
        "label": "Review Question and Scope",
        "status": "project_default"
      }
    ]
  },
  "artifact_dir": "data/generated/api_workflow_review/workflow"
}
```

#### Behavior notes

- `status` becomes `error` only when the workflow itself fails.
- Detailed debate traces are written to disk rather than returned inline.
- `selected_track` may be `safe`, `polished`, or `audited`.
- `audit_status` reflects the auditor decision, not just the selector output.
- `bib_quality` is a compact API summary; the full bibliographic review remains in `bib_quality_report.json`.
- `bib_review_queue.json` stores the full priority-sorted manual review queue plus checklist groups organized by missing field type, each with recommended cleanup steps.
- `bib_autofix` summarizes which entries are ready for safe apply versus review-then-apply metadata patching, and exposes `review_gate_status_counts` for gated low-risk updates.
- `bib_autofix_applied.json` records the updates that were actually written back into the final bibliography artifact, including `applied_review_gate_count` for gated review-level repairs.
- `review_decisions` surfaces the eight high-value project decisions that are now adopted as the system default profile for this scoping-review workflow.

### `POST /workflow/review/local/run`

Run the full local review flow from a PDF directory. This route covers parsing, charting, analysis, gap generation, and workflow writing.

#### Request body

```json
{
  "pdf_dir": "data/manual_uploads",
  "title": "Local Literature Review",
  "output_dir": "data/generated/local_review_manual",
  "no_compile": false,
  "max_papers": 10,
  "timeout_seconds": 600
}
```

#### Success response

```json
{
  "status": "success",
  "output_dir": "data/generated/local_review_manual",
  "charted": 10,
  "charting": {
    "study_count": 10,
    "data_items": ["paper_id", "title", "authors"],
    "mode": "single_reviewer_with_model_assist"
  },
  "charting_strategy": {
    "mode": "live",
    "study_count": 10,
    "fallback_study_count": 0
  },
  "workflow": {
    "run_id": "local_review_manual",
    "artifact_dir": "data/generated/local_review_manual/workflow",
    "role_model_map": {
      "executor": "claude-sonnet-4-6",
      "critic": "gpt-4o",
      "stylist": "gpt-4o",
      "auditor": "MiniMax-M2.7"
    },
    "debate_summary": {
      "global_rounds": 1,
      "section_rounds": 6,
      "paragraph_rounds": 6,
      "section_count": 6
    },
    "selected_track": "audited",
    "audit_status": "accept"
  },
  "validation": {
    "overall_status": "pass"
  },
  "bib_quality": {
    "total_entries": 23,
    "used_entry_count": 18,
    "citation_ready_count": 17,
    "needs_manual_review_count": 6,
    "priority_review_count": 8,
    "priority_level_counts": {
      "high": 3,
      "medium": 4,
      "low": 1
    },
    "top_priority_entries": [
      {
        "paper_id": "paper-7",
        "priority_level": "high",
        "priority_score": 145
      }
    ],
    "recommended_action_counts": {
      "ready": 15,
      "complete_metadata": 2,
      "manual_review": 6
    }
  },
  "artifacts": {
    "summary.json": {
      "exists": true
    }
  }
}
```

The local workflow route mirrors both the preferred `charting_*` summary fields and the legacy `extraction_*` aliases during migration.
It also returns a compact `bib_quality` summary so callers can quickly gauge metadata cleanup work without opening the artifact directory first.

## Workflow Artifacts

Workflow outputs are stored under:

```text
data/generated/<run>/workflow/
```

Stable artifact names:

- `global_plan.json`
- `section_plans.json`
- `paragraph_plans.json`
- `locked_evidence.json`
- `revision_trace.json`
- `audit_report.json`
- `bib_quality_report.json`
- `bib_review_queue.json`
- `bib_autofix_report.json`
- `bib_autofix_applied.json`
- `selection_report.json`
- `role_map.json`
- `review_decisions.json`
- `debates/*.json`

`bib_review_queue.json` now includes both the raw priority queue and grouped checklist sections such as `authors`, `venue`, and `doi`, so manual cleanup can be batched by metadata type. Each checklist group also carries a `completion_goal` and `recommended_steps` field to guide manual correction.

These files are intended for debugging, auditability, and prompt iteration. API responses stay intentionally compact.

## Role Model Map

The currently validated mixed-provider topology is:

1. `executor = Claude Sonnet 4.6`
2. `critic = GPT-4o`
3. `stylist = GPT-4o`
4. `auditor = MiniMax M2.7`

The exact provider wiring is documented in `docs/ENVIRONMENT.md`.

## CLI And Script Defaults

The top-level scripts now default to the workflow implementation:

- `python scripts/run_local_review.py`
- `python scripts/run_review.py`
- `python scripts/cli.py run-local-review`

There is also a workflow-only CLI command for artifact-driven writing:

```bash
python scripts/cli.py run-workflow-writing \
  --gaps data/generated/.../verified_gaps.json \
  --matrix data/generated/.../matrix.json \
  --title "Workflow Check"
```

## Validation And Diagnostics

Before calling the workflow with real providers, validate role routing first:

```bash
python scripts/cli.py check-llm-router
```

Expected outcome:

1. all four roles report `status: ok`
2. the configured models match the intended role split
3. no role reports a missing key or missing base URL

## Verified Smoke Run

The mixed-provider workflow has been validated with a real smoke run. Example artifact directory:

```text
data/generated/gateway_smoke/output-minimax-openai-style-compact-audit-v2/workflow
```

Observed summary:

- `selected_track: audited`
- `audit_status: accept`

## Practical Guidance

1. Use `/workflow/writing/run` when you already have `verified_gaps` and `matrix`.
2. Use `/workflow/review/local/run` when starting from a local PDF folder.
3. Keep `/writing/run` and `/extraction/run` for low-level or compatibility use cases only.
