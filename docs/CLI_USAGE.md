# CLI Usage

## Available Commands

### 1. Show current status

```bash
python scripts/cli.py show-status
```

### 2. Run retrieval

```bash
python scripts/cli.py run-retrieval --query "large language model literature review automation" --max-results 6
```

### 3. Run deduplication

```bash
python scripts/cli.py run-dedup --input data/generated/candidates/<file>.json
```

### 4. Run parsing demo

```bash
python scripts/cli.py run-parsing-demo \
  --paper-id demo-paper \
  --pdf-url https://arxiv.org/pdf/2411.18583v1 \
  --title "Demo Paper"
```

### 5. Run charting demo

```bash
python scripts/cli.py run-charting-demo --input data/generated/chunks/<paper_id>.json --paper-id <paper_id>
```

### 6. Legacy extraction alias

```bash
python scripts/cli.py run-extraction-demo --input data/generated/chunks/<paper_id>.json --paper-id <paper_id>
```

`run-extraction-demo` is still available as a compatibility alias, but `run-charting-demo` is now the preferred command name.

### 7. Run analysis demo

```bash
python scripts/cli.py run-analysis-demo --input data/generated/profiles/<paper_id>.json
```

### 8. Run gap demo

```bash
python scripts/cli.py run-gap-demo \
  --coverage data/generated/analysis_cli/coverage.json \
  --matrix data/generated/analysis_cli/matrix.json \
  --contradiction data/generated/analysis_cli/contradiction.json
```

### 9. Run writing demo

```bash
python scripts/cli.py run-writing-demo \
  --gaps data/generated/gap_cli/verified_gaps.json \
  --matrix data/generated/analysis_cli/matrix.json \
  --title "Demo Review"
```

### 10. Run local review

```bash
python scripts/cli.py run-local-review \
  --pdf-dir data/manual_uploads \
  --title "Local Literature Review"
```

This command now follows the primary pipeline wording:

`parse -> chart -> analysis -> gaps -> workflow writing`

### 11. Run workflow writing from existing artifacts

```bash
python scripts/cli.py run-workflow-writing \
  --gaps data/generated/.../verified_gaps.json \
  --matrix data/generated/.../matrix.json \
  --title "Workflow Review"
```

This command now prints a compact workflow summary that includes:

- `workflow`
- `validation`
- `bib_quality`
- `bib_autofix`
- `review_decisions`
- `artifact_dir`

`bib_quality.top_priority_entries` highlights the papers that should be manually checked first.
`bib_autofix.review_gate_status_counts` shows how many review-level fixes were auto-approved, partially approved, or blocked.

## Notes

- Retrieval, deduplication, parsing, charting, analysis, gap generation, and writing all have CLI entry points.
- `run-gap-demo` currently expects `matrix` as JSON.
- `run-analysis-demo` exports `coverage.json`, `matrix.json`, `matrix.csv`, `matrix.md`, and `contradiction.json`.
- `run-local-review` writes both `charting_*` fields and legacy `extraction_*` aliases into `summary.json` during the migration period.
- `run-local-review` and `run_local_review.py` now log a compact bib-quality summary near the end of each run.
- The output directory now also includes `bib_review_queue.json`, which combines the priority-sorted review queue with grouped checklist sections by missing metadata type and recommended cleanup steps.
- The output directory now also includes `bib_autofix_report.json`, which separates safe autofix candidates from review-then-apply candidates and records the review gate decision for each candidate.
- The output directory now also includes `bib_autofix_applied.json`, which records both safe fixes and gated low-risk fixes that were actually written into the exported bibliography.
- The output directory now also includes `review_decisions.json`, which captures the eight high-value review decisions now adopted as the default project profile.
