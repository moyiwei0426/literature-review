# DB Schema Draft

Updated: 2026-04-03

## Proposed Core Tables

- `projects`
- `queries`
- `papers`
- `paper_sources`
- `paper_files`
- `paper_chunks`
- `paper_profiles`
- `claims`
- `claim_evidence_links`
- `gaps`
- `drafts`
- `references_bib`

## Key Relationships

- `queries.project_id -> projects.id`
- `paper_sources.paper_id -> papers.id`
- `paper_files.paper_id -> papers.id`
- `paper_chunks.paper_id -> papers.id`
- `paper_profiles.paper_id -> papers.id`
- `claims.paper_id -> papers.id`
- `claim_evidence_links.claim_id -> claims.id`
- `claim_evidence_links.chunk_id -> paper_chunks.id`
- `gaps.project_id -> projects.id`
- `drafts.project_id -> projects.id`

## Embedding Candidates

These fields are the most likely future `pgvector` targets:

- `paper_chunks.embedding`
- `claims.embedding`
- `gaps.embedding`

## Current Note

This is still a draft. It will be refined after retrieval, parsing, and charting stabilize enough to justify a formal migration script.
