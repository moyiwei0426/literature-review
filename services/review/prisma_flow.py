from __future__ import annotations

from typing import Any


def build_prisma_flow(screening_metadata: dict[str, Any] | None) -> dict[str, int]:
    screening_metadata = screening_metadata or {}
    identified = int(screening_metadata.get("records_identified", 0) or 0)
    screened = int(screening_metadata.get("records_screened", identified) or identified)
    full_text = int(screening_metadata.get("full_text_reviewed", screened) or screened)
    included = int(screening_metadata.get("sources_included", 0) or 0)
    excluded = len(screening_metadata.get("excluded_with_reasons", []) or [])
    duplicates = int(screening_metadata.get("duplicates_removed", 0) or 0)
    return {
        "records_identified": identified,
        "duplicates_removed": duplicates,
        "records_screened": screened,
        "full_text_reviewed": full_text,
        "sources_included": included,
        "excluded_after_full_text": excluded,
    }
