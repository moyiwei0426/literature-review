from __future__ import annotations

import re
from collections import Counter
from typing import Any

from services.review.charting import build_charted_studies

_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")


def build_appendix_artifact(
    matrix: list[dict[str, Any]],
    profiles: list[Any] | None = None,
    verified_gaps: list[dict[str, Any]] | None = None,
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
) -> dict[str, Any]:
    profiles = profiles or []
    verified_gaps = verified_gaps or []
    evidence_table = build_charted_studies(matrix, profiles=profiles, verified_gaps=verified_gaps)
    evidence_table.sort(key=lambda row: (row.get("year") is None, -(row.get("year") or 0), row.get("paper_id") or ""))

    return {
        "title": "Appendix",
        "summary": _build_summary(matrix, evidence_table, verified_gaps, synthesis_map, organization),
        "evidence_table": evidence_table,
        "charted_studies": evidence_table,
        "gap_index": _build_gap_index(verified_gaps, matrix),
    }


def _build_summary(
    matrix: list[dict[str, Any]],
    evidence_table: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> dict[str, Any]:
    paper_count = len(evidence_table)
    row_count = len(matrix)
    top_methods = _top_values(matrix, "method_family")
    top_tasks = _top_values(matrix, "tasks")
    top_datasets = _top_values(matrix, "datasets")
    top_metrics = _top_values(matrix, "metrics")
    return {
        "paper_count": paper_count,
        "row_count": row_count,
        "verified_gap_count": len(verified_gaps),
        "dominant_axis": _dominant_axis(synthesis_map, organization),
        "top_methods": top_methods[:3],
        "top_tasks": top_tasks[:3],
        "top_datasets": top_datasets[:3],
        "top_metrics": top_metrics[:3],
        "narrative": _summary_narrative(paper_count, top_methods, top_tasks, top_datasets, top_metrics, verified_gaps),
    }


def _summary_narrative(
    paper_count: int,
    top_methods: list[str],
    top_tasks: list[str],
    top_datasets: list[str],
    top_metrics: list[str],
    verified_gaps: list[dict[str, Any]],
) -> list[str]:
    method_phrase = ", ".join(top_methods[:3]) or "mixed empirical and analytical approaches"
    topic_phrase = ", ".join(top_tasks[:3]) or "pedestrian crossing behavior and interaction problems"
    context_phrase = ", ".join(top_datasets[:3]) or "a range of study settings"
    metric_phrase = ", ".join(top_metrics[:3]) or "several outcome measures"

    narrative = [
        f"The appendix summarizes the {paper_count} included stud{'ies' if paper_count != 1 else 'y'} and records their main designs, focal problems, study contexts, and reported outcome variables.",
        f"Across the included literature, the most visible methodological approaches are {method_phrase}, while recurring topics concern {topic_phrase}.",
        f"Study settings are concentrated in {context_phrase}, and the most frequently reported outcomes include {metric_phrase}.",
    ]
    if verified_gaps:
        narrative.append("The final appendix subsection groups the unresolved issues into gap themes so readers can trace where comparability and interpretation remain limited.")
    return narrative


def _build_gap_index(
    verified_gaps: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    gap_index: list[dict[str, Any]] = []
    for gap in verified_gaps:
        statement = str(gap.get("gap_statement") or "").strip()
        if not statement:
            continue
        gap_type = _gap_type(gap)
        supporting_rows = _supporting_paper_ids(statement, matrix)
        gap_index.append(
            {
                "gap_theme": gap_type,
                "description": statement,
                "supporting_studies": supporting_rows,
                "research_need": str(gap.get("research_need") or gap.get("resolution_needed") or "").strip(),
            }
        )
    return gap_index

def _supporting_paper_ids(statement: str, matrix: list[dict[str, Any]]) -> list[str]:
    tokens = _tokenize(statement)
    supporting: list[str] = []
    for row in matrix:
        paper_id = str(row.get("paper_id") or "").strip()
        if paper_id and tokens & _matrix_tokens_from_rows([row]) and paper_id not in supporting:
            supporting.append(paper_id)
    return supporting[:6]


def _matrix_tokens_from_rows(rows: list[dict[str, Any]]) -> set[str]:
    tokens: set[str] = set()
    for row in rows:
        for field in ("title", "claim_text", "research_problem", "method_family", "tasks", "datasets", "metrics", "limitations", "notes"):
            tokens |= _tokenize(row.get(field))
    return tokens


def _gap_type(gap: dict[str, Any]) -> str:
    explicit = str(gap.get("gap_type") or "").strip().lower()
    explicit_map = {
        "context_heterogeneity": "Context heterogeneity",
        "metric_heterogeneity": "Metric heterogeneity",
        "sample_heterogeneity": "Sample heterogeneity",
        "methodological_heterogeneity": "Methodological heterogeneity",
        "comparison": "Comparability gap",
        "evaluation": "Metric heterogeneity",
        "methodology": "Methodological heterogeneity",
        "language": "Language and coverage gap",
    }
    if explicit in explicit_map:
        return explicit_map[explicit]
    text = " ".join(
        [
            str(gap.get("gap_statement", "")),
            str(gap.get("research_need", "")),
            str(gap.get("why_insufficient", "")),
            str(gap.get("practical_consequence", "")),
        ]
    ).lower()
    if any(token in text for token in ("signalized", "unsignalized", "intersection", "midblock", "vr", "real street", "context", "transfer")):
        return "Context heterogeneity"
    if any(token in text for token in ("metric", "outcome", "measurement", "reporting", "criterion", "criteria")):
        return "Metric heterogeneity"
    if any(token in text for token in ("elderly", "older", "young", "adult", "participant", "sample", "population")):
        return "Sample heterogeneity"
    if any(token in text for token in ("eye-tracking", "survey", "observational", "simulation", "model", "vr")):
        return "Methodological heterogeneity"
    return "Comparability gap"

def _dominant_axis(synthesis_map: dict[str, Any] | None, organization: dict[str, Any] | None) -> str:
    if isinstance(organization, dict):
        structure = str(organization.get("recommended_structure") or "").strip()
        mapping = {
            "scoping_review_theme": "major research themes",
            "method_taxonomy": "methodological comparison",
            "task_taxonomy": "major research themes",
            "factor_taxonomy": "contextual and behavioral factors",
            "application_scenario": "application settings",
        }
        if structure in mapping:
            return mapping[structure]
    if isinstance(synthesis_map, dict):
        overview = synthesis_map.get("overview", {})
        if isinstance(overview, dict):
            axis = str(overview.get("dominant_axis") or "").strip()
            if axis:
                return axis.replace("_", " ")
    return "major research themes"


def _top_values(matrix: list[dict[str, Any]], field: str) -> list[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        for value in _split_values(row.get(field)):
            counter[value] += 1
    return [item for item, _ in counter.most_common()]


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

def _tokenize(value: Any) -> set[str]:
    normalized = str(value or "").lower().replace("e_hmi", "ehmi").replace("_", " ")
    return set(_WORD_RE.findall(normalized))

def _normalize(value: Any) -> str:
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "n/a"}:
        return ""
    text = " ".join(text.replace("e_hmi", "eHMI").replace("ehmi", "eHMI").split("_"))
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _unique(values: Any) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        if isinstance(value, list):
            items = value
        else:
            items = _split_values(value) if isinstance(value, str) and ";" in value else [value]
        for item in items:
            text = _normalize(item)
            if text and text.lower() not in seen:
                seen.add(text.lower())
                out.append(text)
    return out
