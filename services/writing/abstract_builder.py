from __future__ import annotations

import re
from collections import Counter
from typing import Any

from services.review.study_identity import build_canonical_paper_id_map, canonical_paper_count


def build_review_abstract(
    title: str,
    matrix: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
    verified_gaps: list[dict[str, Any]] | None = None,
    conclusion: dict[str, Any] | None = None,
    appendix: dict[str, Any] | None = None,
) -> dict[str, Any]:
    del title
    verified_gaps = verified_gaps or []
    synthesis_map = synthesis_map or {}
    organization = organization or {}
    conclusion = conclusion or {}
    appendix = appendix or {}

    canonical_map = build_canonical_paper_id_map(matrix)
    paper_count = canonical_paper_count(matrix, canonical_map)
    row_count = len(matrix)
    organizational_frame = _organizational_frame(synthesis_map, organization)
    top_methods = _top_values(matrix, "method_family")
    top_tasks = _top_values(matrix, "tasks")
    top_themes = _top_theme_labels(synthesis_map.get("top_themes", []), organizational_frame)
    gap_statements = [str(gap.get("gap_statement") or "").strip() for gap in verified_gaps if str(gap.get("gap_statement") or "").strip()]

    stable = conclusion.get("stable_conclusions") if isinstance(conclusion, dict) else []
    tensions = conclusion.get("unresolved_tensions") if isinstance(conclusion, dict) else []
    appendix_summary = appendix.get("summary", {}) if isinstance(appendix, dict) else {}
    appendix_papers = appendix_summary.get("paper_count") if isinstance(appendix_summary, dict) else None
    gap_types = _gap_type_labels(verified_gaps)

    effective_paper_count = paper_count or appendix_papers or 0
    theme_phrase = _phrase_list(top_themes[:3], "the main thematic patterns in the reviewed studies")
    method_phrase = _phrase_list(top_methods[:3], "mixed empirical and analytical approaches")
    task_phrase = _phrase_list(top_tasks[:3], "pedestrian crossing behavior and pedestrian-vehicle interaction")

    background = (
        "Research on pedestrian crossing behavior and pedestrian-vehicle interaction has expanded across multiple study designs, "
        "but the literature remains fragmented in how it defines comparable problems, reports outcomes, and links findings across settings."
    )
    purpose = (
        f"This scoping review maps {effective_paper_count} included stud{'ies' if effective_paper_count != 1 else 'y'} "
        f"to clarify how prior research on {task_phrase} can be organized into a coherent analytical framework."
    )
    method = (
        f"Included studies were charted and synthesized thematically, with the review organized primarily around {organizational_frame} "
        f"and interpreted comparatively through study designs such as {method_phrase}."
    )
    findings = (
        f"Across the included studies, the evidence clusters most clearly around {theme_phrase}. "
        f"Convergent patterns are visible, but comparison remains constrained by uneven reporting, heterogeneous settings, and inconsistent outcome definitions."
    )
    if gap_types:
        implication = (
            f"The main unresolved issues concern {', '.join(gap_types[:3])}. "
            "Future scoping reviews and empirical studies therefore need clearer comparison criteria, more consistent outcome reporting, and better alignment across study contexts."
        )
    elif gap_statements:
        implication = (
            f"A major implication is that {_lowercase_first(_trim_sentence(gap_statements[0]))} "
            "Future reviews and empirical studies therefore need clearer comparison criteria, more consistent outcome reporting, and better alignment across contexts."
        )
    else:
        implication = _first_non_empty_sentence(tensions) or (
            "Taken together, the evidence points to the need for stronger cross-study comparability and more explicit treatment of context-specific boundary conditions."
        )

    text = " ".join(
        sentence
        for sentence in (
            _trim_sentence(background),
            _trim_sentence(purpose),
            _trim_sentence(method),
            _trim_sentence(findings),
            _trim_sentence(implication),
        )
        if sentence
    ).strip()

    return {
        "paper_count": paper_count,
        "matrix_row_count": row_count,
        "dominant_axis": organizational_frame,
        "top_themes": top_themes[:3],
        "top_methods": top_methods[:3],
        "top_tasks": top_tasks[:3],
        "verified_gap_count": len(verified_gaps),
        "text": text,
    }


def _organizational_frame(synthesis_map: dict[str, Any], organization: dict[str, Any]) -> str:
    structure = str(organization.get("recommended_structure") or "").strip()
    mapping = {
        "scoping_review_theme": "major research themes",
        "method_taxonomy": "methodological groupings",
        "task_taxonomy": "major research themes",
        "factor_taxonomy": "major contextual and behavioral factors",
        "application_scenario": "application contexts",
    }
    if structure in mapping:
        return mapping[structure]
    overview = synthesis_map.get("overview", {}) if isinstance(synthesis_map, dict) else {}
    axis = str(overview.get("dominant_axis") or "").strip() if isinstance(overview, dict) else ""
    return axis.replace("_", " ") if axis else "major research themes"


def _top_theme_labels(top_themes: list[dict[str, Any]], organizational_frame: str) -> list[str]:
    labels: list[str] = []
    for theme in top_themes:
        if not isinstance(theme, dict):
            continue
        label = str(theme.get("label") or theme.get("theme_id") or "").strip()
        if label:
            labels.append(label.replace("_", " "))
    if not labels and organizational_frame:
        labels.append(organizational_frame)
    return labels


def _top_values(matrix: list[dict[str, Any]], field: str) -> list[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        for value in _split_values(row.get(field)):
            counter[value] += 1
    return [item for item, _ in counter.most_common()]


def _gap_type_labels(verified_gaps: list[dict[str, Any]]) -> list[str]:
    mapping = {
        "context_heterogeneity": "context heterogeneity",
        "metric_heterogeneity": "metric heterogeneity",
        "sample_heterogeneity": "sample heterogeneity",
        "methodological_heterogeneity": "methodological heterogeneity",
    }
    labels: list[str] = []
    for gap in verified_gaps:
        key = str(gap.get("gap_type") or "").strip()
        if key in mapping and mapping[key] not in labels:
            labels.append(mapping[key])
    return labels


def _phrase_list(values: list[str], fallback: str) -> str:
    cleaned = [str(item).strip() for item in values if str(item).strip()]
    if not cleaned:
        return fallback
    if len(cleaned) == 1:
        return cleaned[0]
    if len(cleaned) == 2:
        return f"{cleaned[0]} and {cleaned[1]}"
    return f"{', '.join(cleaned[:-1])}, and {cleaned[-1]}"


def _split_values(value: Any) -> list[str]:
    if value is None:
        return []
    raw = value if isinstance(value, list) else str(value).split(";")
    values: list[str] = []
    for item in raw:
        cleaned = _normalize(str(item).strip())
        if cleaned:
            values.append(cleaned)
    return values


def _normalize(text: str) -> str:
    if not text or text.lower() in {"none", "n/a"}:
        return ""
    text = text.replace("e_hmi", "eHMI").replace("ehmi", "eHMI")
    text = " ".join(text.split("_"))
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _trim_sentence(text: str) -> str:
    sentence = " ".join(str(text or "").split()).strip()
    if not sentence:
        return ""
    sentence = sentence.rstrip(".")
    return sentence + "."


def _first_non_empty_sentence(items: Any) -> str:
    if not isinstance(items, list):
        return ""
    for item in items:
        sentence = _trim_sentence(str(item or ""))
        if sentence:
            return sentence
    return ""


def _lowercase_first(text: str) -> str:
    sentence = str(text or "").strip()
    if not sentence:
        return ""
    return sentence[:1].lower() + sentence[1:]
