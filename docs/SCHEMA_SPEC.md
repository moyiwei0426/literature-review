# Schema Spec

Updated: 2026-04-03

## Goal

Keep the core ARIS-Lit data objects aligned across retrieval, parsing, charting, analysis, and writing.

## Core Objects

### 1. `PaperCandidate`

Used during retrieval. Typically filled by source-aware tools and adapters with title, authors, year, abstract, PDF links, and retrieval metadata.

### 2. `PaperChunk`

Used during parsing. Represents a chunked unit of source text with section, page, character span, and ordering metadata.

### 3. `PaperProfile`

Used during charting. Represents a structured study-level profile including research problem, methods, tasks, datasets, metrics, claims, and limitations.

### 4. `Gap`

Used during analysis and synthesis. Represents a review-level unresolved issue or evidence gap derived from cross-paper comparison.

## Field Responsibility Rules

- Tool-first fields:
  - `source`
  - `source_id`
  - `year`
  - `pdf_url`
  - `page_start`
  - `page_end`
  - `order_index`
- Model-assisted fields:
  - `research_problem`
  - `method_summary`
  - `main_claims`
  - `limitations`
  - `gap_statement`
- Hybrid fields:
  - `confidence`
  - `retrieval_score`
  - `review_worthiness`

## Recently Expanded Objects

- `paper_master`
- `paper_file`
- `claim`
- `claim_evidence_link`
- `draft`

## Next Expansion Areas

- database table mappings
- enumerations and controlled vocabularies
- centralized schema constraints
