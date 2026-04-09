from __future__ import annotations

from pathlib import Path
from typing import Any

from .charting import CHARTING_FIELDS, build_charting_schema
from .decision_builder import build_review_decisions


def build_scoping_protocol(
    *,
    title: str,
    pdf_dir: str | Path,
    pdf_paths: list[str | Path],
    matrix: list[dict[str, Any]] | None = None,
    organization: dict[str, Any] | None = None,
) -> dict[str, Any]:
    matrix = matrix or []
    organization = organization or {}
    pdf_dir_path = Path(pdf_dir)
    file_count = len(pdf_paths)
    tasks = _split_field(matrix, "tasks")
    contexts = _split_field(matrix, "datasets")
    primary_axis = str(organization.get("primary_axis") or organization.get("recommended_structure") or "theme").replace("_", " ").strip()
    comparison_axes = [
        str(axis).replace("_", " ").strip()
        for axis in organization.get("comparison_axes", [])
        if str(axis).strip()
    ]

    concept = ", ".join(tasks[:3]) if tasks else "pedestrian interaction and crossing behavior"
    context = ", ".join(contexts[:3]) if contexts else f"the local PDF corpus stored in {pdf_dir_path.name}"
    objective = (
        f"Map how the included studies examine {concept}, chart their methodological and contextual differences, "
        f"and identify unresolved issues that matter for a scoping review synthesis."
    )
    review_decisions = build_review_decisions(
        title=title,
        pdf_dir=pdf_dir,
        pdf_paths=pdf_paths,
        matrix=matrix,
        organization=organization,
    )

    return {
        "review_type": "scoping_review",
        "protocol_status": "working_protocol",
        "registered": False,
        "registry": "",
        "identifier": "",
        "protocol_url": "",
        "access_url": "",
        "protocol_location": "protocol.json",
        "statement": "This run used a local working protocol for a scoping review over a manually assembled PDF corpus.",
        "registration_statement": "No external protocol registration was completed for this run. The working protocol is recorded in the generated protocol.json artifact.",
        "objective": objective,
        "review_question": f"What is currently known about {concept}, and how do study design, context, and measurement differences shape the resulting evidence map?",
        "pcc": {
            "population": "Pedestrians, road users, or participant groups represented in the included studies.",
            "concept": concept,
            "context": context,
        },
        "eligibility_criteria": {
            "include": [
                "Full-text PDF sources supplied for the current run.",
                "Sources relevant to the stated review topic or matched thematic cues in the charted evidence.",
                "Sources containing enough text for structured charting and synthesis.",
            ],
            "exclude": [
                "Placeholder demo PDFs explicitly excluded by filename policy.",
                "Files that cannot be parsed into usable text chunks.",
                "Sources that cannot be charted into minimally grounded study fields.",
            ],
        },
        "inclusion_criteria": [
            "Local PDF availability",
            "Topic relevance to the review title or derived themes",
            "Sufficient textual content for charting",
        ],
        "exclusion_criteria": [
            "Demo placeholders",
            "Unreadable or unparseable files",
            "Sources with no recoverable charting content",
        ],
        "date_limits": "No pre-specified publication-year filter was enforced in this local-corpus workflow.",
        "language_limits": "No automatic language filter was enforced beyond the supplied local PDF corpus.",
        "corpus_note": f"The current run screened {file_count} PDF file(s) from {str(pdf_dir_path)}.",
        "charting_process": {
            "mode": "single_reviewer_with_model_assist",
            "description": "Parsed PDFs are converted into structured evidence fields and then synthesized into review-level sections.",
            "calibration": "The charting schema is refined iteratively through workflow validation and section-level review checks.",
        },
        "charting_form": "Structured study-characteristics and claim charting from parsed PDF content.",
        "charting_reviewers": "Single analyst workflow with model-assisted charting and rule-based validation.",
        "pilot_charting": "Schema checks are performed through repeated workflow validation rather than a separate manual pilot round.",
        "data_items": list(CHARTING_FIELDS),
        "charting_schema": build_charting_schema(),
        "variables": list(CHARTING_FIELDS),
        "synthesis_method": {
            "primary_axis": primary_axis or "theme",
            "comparison_axes": comparison_axes,
            "approach": "theme-led scoping review synthesis with methods, contexts, samples, and metrics treated as comparison dimensions.",
        },
        "review_decisions": review_decisions,
    }


def _split_field(rows: list[dict[str, Any]], field: str) -> list[str]:
    values: list[str] = []
    for row in rows:
        for part in str(row.get(field, "")).split(";"):
            cleaned = part.strip().replace("_", " ")
            if cleaned and cleaned.lower() not in {"none", "n/a"}:
                values.append(cleaned)
    return _dedupe(values)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    output: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            output.append(item.strip())
    return output
