from __future__ import annotations

from datetime import datetime
from pathlib import Path


def build_search_metadata(
    *,
    title: str,
    pdf_dir: str | Path,
    pdf_paths: list[str | Path],
) -> dict[str, object]:
    pdf_dir_path = Path(pdf_dir)
    run_date = datetime.now().date().isoformat()
    sources = build_information_sources(pdf_dir=pdf_dir_path, pdf_paths=pdf_paths, run_date=run_date)
    search_strategy = (
        f"Manual local corpus mode: all PDF files placed in {str(pdf_dir_path)} were treated as candidate full-text sources "
        f"for the scoping review titled '{title}'. No external database query string was captured in this run."
    )
    return {
        "source_mode": "manual_local_pdf_collection",
        "information_sources": sources,
        "sources": sources,
        "last_search_date": run_date,
        "search_date": run_date,
        "search_strategy": search_strategy,
        "full_search_string": search_strategy,
        "queries": [f"MANUAL_LOCAL_CORPUS::{str(pdf_dir_path)}"],
        "search_limitations": [
            "This run used a manually assembled local corpus rather than a database-mediated search.",
            "Search reproducibility is therefore limited to the supplied PDF directory and its contents at runtime.",
        ],
    }


def build_information_sources(
    *,
    pdf_dir: str | Path,
    pdf_paths: list[str | Path],
    run_date: str | None = None,
) -> list[dict[str, object]]:
    pdf_dir_path = Path(pdf_dir)
    source_date = run_date or datetime.now().date().isoformat()
    return [
        {
            "source_name": f"Local PDF directory: {pdf_dir_path.name}",
            "source_type": "manual_local_pdf_collection",
            "path": str(pdf_dir_path),
            "record_count": len(pdf_paths),
            "last_search_date": source_date,
            "description": "Manually assembled full-text PDF corpus supplied directly to the workflow.",
        }
    ]
