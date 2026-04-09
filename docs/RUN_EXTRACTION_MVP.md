# Run Charting MVP

This document keeps the legacy filename for compatibility, but the preferred workflow term is now `charting`.

## Minimal Flow

1. prepare a `PaperChunk` list
2. call `PaperExtractor().extract(paper_id, chunks)` to build a `PaperProfile`
3. call `build_claim_evidence_links(profile)` to generate claim-evidence links
4. use `ExtractionStorage` to save the profile, claims, links, and report

## Current Status

- stub and live adapters exist
- charting prompts exist under the current extraction module
- extractor, validator, claim linker, and storage already work as the low-level charting engine
- the remaining migration work is mostly terminology, compatibility aliases, and downstream reporting polish
