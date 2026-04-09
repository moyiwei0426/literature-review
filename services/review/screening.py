from __future__ import annotations

from pathlib import Path
from typing import Any


def build_screening_metadata(
    *,
    pdf_paths: list[str | Path],
    included_paper_ids: list[str],
    processing_errors: list[dict[str, Any]] | None = None,
    eligibility_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    processing_errors = processing_errors or []
    eligibility_report = eligibility_report or {}
    included_set = {str(item).strip() for item in included_paper_ids if str(item).strip()}
    eligibility_decisions = {
        str(item.get("paper_id") or "").strip(): item
        for item in eligibility_report.get("decisions", [])
        if isinstance(item, dict) and str(item.get("paper_id") or "").strip()
    }

    screened_records = []
    excluded_with_reasons = []
    for pdf in pdf_paths:
        path = Path(pdf)
        paper_id = path.stem
        base_row = {
            "paper_id": paper_id,
            "file_name": path.name,
            "source_path": str(path),
        }
        eligibility_decision = eligibility_decisions.get(paper_id, {})
        if paper_id in included_set:
            screened_records.append(
                {
                    **base_row,
                    "decision": "included",
                    "reason": str(
                        eligibility_decision.get("reason")
                        or "met local corpus inclusion requirements"
                    ).strip(),
                }
            )
        else:
            reason = str(eligibility_decision.get("reason") or _error_reason(paper_id, processing_errors)).strip()
            record = {**base_row, "decision": "excluded", "reason": reason}
            screened_records.append(record)
            excluded_with_reasons.append(record)

    return {
        "selection_process": "All supplied PDFs were treated as full-text candidate sources and screened directly within the local scoping-review workflow.",
        "screening_steps": [
            "Identify PDF files from the supplied local directory.",
            "Screen each PDF as a full-text candidate source.",
            "Exclude files that fail parsing or charting requirements or do not align with the review scope.",
            "Carry included sources into charting, synthesis, and writing.",
        ],
        "records_identified": len(pdf_paths),
        "records_screened": len(pdf_paths),
        "full_text_reviewed": len(pdf_paths),
        "sources_included": len(included_set),
        "screened_records": screened_records,
        "excluded_with_reasons": excluded_with_reasons,
    }


def screening_log_rows(screening_metadata: dict[str, Any]) -> list[dict[str, Any]]:
    records = screening_metadata.get("screened_records", [])
    return [dict(record) for record in records if isinstance(record, dict)]


def exclusion_rows(screening_metadata: dict[str, Any]) -> list[dict[str, Any]]:
    records = screening_metadata.get("excluded_with_reasons", [])
    return [dict(record) for record in records if isinstance(record, dict)]


def _error_reason(paper_id: str, processing_errors: list[dict[str, Any]]) -> str:
    for item in processing_errors:
        if str(item.get("paper_id") or "").strip() == paper_id:
            return str(item.get("error") or "failed parsing or charting").strip()
    return "did not meet parsing or charting requirements"
