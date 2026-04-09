# Logging

## Goal
Keep run-level logs and summary artifacts aligned with the current scoping-review workflow.

## Current Run Artifacts
Each `scripts/run_local_review.py` run writes:

- `run.log`
- `summary.json`
- `artifacts.json`
- `validation_report.json`

These files together describe one complete local review run.

The workflow local API endpoint now mirrors the same `charting_*` summary fields so HTTP callers and file-based debugging stay aligned.

## Summary Fields
`summary.json` now exposes both the new charting-facing fields and the legacy extraction aliases:

- `run_log`
- `charting_strategy`
- `charting_reports`
- `charted`
- `extraction_strategy`
- `extraction_reports`
- `extracted`
- `writing_strategy`
- `validation`

## Compatibility Rule
The preferred terminology is now `charting`, because the pipeline is being aligned to scoping-review reporting.

Legacy `extraction_*` fields are still emitted as compatibility aliases so older tooling and tests continue to work during migration.

## Recommended Debug Order
1. `summary.json`
2. `run.log`
3. `validation_report.json`
4. Other artifacts such as `review.md`, `charted_studies.json`, `workflow/prisma_scr_compliance.json`

## Notes
- `charting_strategy` is the canonical run summary for study-level structuring.
- `extraction_strategy` mirrors the same run state using the older field names.
- Workflow-level review and audit details still live under the `workflow/` subdirectory.
