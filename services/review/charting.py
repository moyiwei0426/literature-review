from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from services.review.study_identity import build_canonical_paper_id_map


CHARTING_FIELDS = [
    "paper_id",
    "title",
    "authors",
    "year",
    "venue",
    "country_or_region",
    "population_or_sample",
    "concept_or_theme",
    "study_context",
    "method_family",
    "tasks",
    "datasets",
    "metrics",
    "main_claims",
    "limitations",
    "gap_themes",
]

_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")


def build_charting_schema() -> list[dict[str, str]]:
    return [{"field": field, "description": _field_description(field)} for field in CHARTING_FIELDS]


def build_charting_process(protocol: dict[str, Any] | None = None) -> dict[str, Any]:
    protocol = protocol or {}
    process = protocol.get("charting_process") if isinstance(protocol.get("charting_process"), dict) else {}
    return {
        "mode": process.get("mode") or "single_reviewer_with_model_assist",
        "description": process.get("description") or "Parsed PDFs are converted into structured study-characteristics and claim fields before synthesis.",
        "calibration": process.get("calibration") or "The charting schema is refined iteratively through workflow validation and review-level checks.",
        "charting_form": protocol.get("charting_form") or "Structured study charting from parsed PDF content.",
        "charting_reviewers": protocol.get("charting_reviewers") or "Single analyst workflow with model-assisted charting and rule-based validation.",
        "pilot_charting": protocol.get("pilot_charting") or "Schema checks are performed through repeated workflow validation.",
        "data_items": list(protocol.get("data_items") or CHARTING_FIELDS),
    }


def build_charted_studies(
    matrix: list[dict[str, Any]],
    *,
    profiles: list[Any] | None = None,
    verified_gaps: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    profiles = profiles or []
    verified_gaps = verified_gaps or []
    canonical_map = build_canonical_paper_id_map(matrix)
    grouped_rows = _group_matrix_rows(matrix, canonical_map)
    charted = [_build_charted_row(paper_id, rows, profiles, verified_gaps) for paper_id, rows in grouped_rows.items()]
    charted.sort(key=lambda row: (row.get("year") is None, -(row.get("year") or 0), row.get("paper_id") or ""))
    return charted


def flatten_charted_studies(charted_studies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    flattened: list[dict[str, Any]] = []
    for row in charted_studies:
        flattened.append(
            {
                "paper_id": row.get("paper_id", ""),
                "title": row.get("title", ""),
                "authors": "; ".join(row.get("authors", []) if isinstance(row.get("authors"), list) else []),
                "year": row.get("year", ""),
                "venue": row.get("venue", ""),
                "country_or_region": row.get("country_or_region", ""),
                "population_or_sample": row.get("population_or_sample", ""),
                "concept_or_theme": "; ".join(row.get("concept_or_theme", []) if isinstance(row.get("concept_or_theme"), list) else []),
                "study_context": "; ".join(row.get("study_context", []) if isinstance(row.get("study_context"), list) else []),
                "method_family": "; ".join(row.get("method_family", []) if isinstance(row.get("method_family"), list) else []),
                "tasks": "; ".join(row.get("tasks", []) if isinstance(row.get("tasks"), list) else []),
                "datasets": "; ".join(row.get("datasets", []) if isinstance(row.get("datasets"), list) else []),
                "metrics": "; ".join(row.get("metrics", []) if isinstance(row.get("metrics"), list) else []),
                "main_claims": " || ".join(row.get("main_claims", []) if isinstance(row.get("main_claims"), list) else []),
                "limitations": " || ".join(row.get("limitations", []) if isinstance(row.get("limitations"), list) else []),
                "gap_themes": "; ".join(row.get("gap_themes", []) if isinstance(row.get("gap_themes"), list) else []),
            }
        )
    return flattened


def _build_charted_row(
    paper_id: str,
    rows: list[dict[str, Any]],
    profiles: list[Any],
    verified_gaps: list[dict[str, Any]],
) -> dict[str, Any]:
    profile = _find_profile(paper_id, profiles)
    titles = _unique(str(row.get("title") or _profile_value(profile, "title", "") or "").strip() for row in rows)
    year = _first_non_null(row.get("year") for row in rows) or _profile_value(profile, "year")
    venue = _first_non_null(row.get("venue") for row in rows) or _profile_value(profile, "venue")
    authors = _first_non_empty([_normalize_authors(row.get("authors")) for row in rows]) or _normalize_authors(_profile_value(profile, "authors", []))
    method_family = _unique(_split_values(row.get("method_family")) for row in rows)
    tasks = _unique(_split_values(row.get("tasks")) for row in rows)
    datasets = _unique(_split_values(row.get("datasets")) for row in rows)
    metrics = _unique(_split_values(row.get("metrics")) for row in rows)
    main_claims = _unique(str(row.get("claim_text") or "").strip() for row in rows if row.get("claim_text"))
    limitations = _unique(
        str(value).strip()
        for row in rows
        for value in (row.get("limitations"), row.get("notes"))
        if str(value or "").strip()
    )
    country_or_region = _first_non_null(row.get("country") for row in rows) or _profile_value(profile, "country", "")
    population_or_sample = _first_non_null(row.get("population") for row in rows) or _infer_population(rows, profile)
    study_context = datasets or _infer_context(rows)
    concept_or_theme = tasks or _infer_concepts(rows)
    gap_themes = _matching_gap_themes(rows, verified_gaps)

    return {
        "paper_id": paper_id,
        "title": titles[0] if titles else paper_id,
        "authors": authors,
        "year": year,
        "venue": venue,
        "country_or_region": _normalize(country_or_region),
        "population_or_sample": _normalize(population_or_sample),
        "concept_or_theme": concept_or_theme,
        "study_context": study_context,
        "method_family": method_family,
        "tasks": tasks,
        "datasets": datasets,
        "metrics": metrics,
        "main_claims": main_claims[:3],
        "limitations": limitations[:3],
        "gap_themes": gap_themes,
        "methods": method_family,
        "topics": concept_or_theme,
        "contexts": study_context,
        "outcomes": metrics,
        "key_findings": main_claims[:3],
    }


def _matching_gap_themes(rows: list[dict[str, Any]], verified_gaps: list[dict[str, Any]]) -> list[str]:
    row_tokens = _matrix_tokens_from_rows(rows)
    matched: list[str] = []
    for gap in verified_gaps:
        statement = str(gap.get("gap_statement") or "").strip()
        if not statement:
            continue
        if row_tokens & _tokenize(statement):
            gap_type = _gap_type(gap)
            if gap_type not in matched:
                matched.append(gap_type)
    return matched[:4]


def _group_matrix_rows(matrix: list[dict[str, Any]], canonical_map: dict[str, str] | None = None) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in matrix:
        raw_id = str(row.get("paper_id") or "").strip()
        paper_id = (canonical_map or {}).get(raw_id, raw_id)
        if paper_id:
            grouped[paper_id].append(row)
    return dict(grouped)


def _infer_population(rows: list[dict[str, Any]], profile: Any | None) -> str:
    if profile is not None:
        for key in ("population", "sample", "population_or_sample"):
            value = _profile_value(profile, key)
            if str(value or "").strip():
                return str(value).strip()
    corpus = " ".join(str(row.get("notes") or "") + " " + str(row.get("limitations") or "") for row in rows).lower()
    if "older" in corpus or "elderly" in corpus:
        return "older adults or elderly participants"
    if "young" in corpus:
        return "younger participants"
    if "participant" in corpus:
        return "study participants"
    return ""


def _infer_context(rows: list[dict[str, Any]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        for field in ("datasets", "notes", "research_problem"):
            values.extend(_split_values(row.get(field)))
    return _unique(values)[:4]


def _infer_concepts(rows: list[dict[str, Any]]) -> list[str]:
    values: list[str] = []
    for row in rows:
        for field in ("tasks", "research_problem", "claim_text"):
            values.extend(_split_values(row.get(field)))
    return _unique(values)[:4]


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


def _field_description(field: str) -> str:
    descriptions = {
        "paper_id": "Internal study key used to keep charted evidence traceable to the source PDF.",
        "title": "Study title or nearest recoverable title string.",
        "authors": "Author list as recovered from the source or metadata.",
        "year": "Publication year when available.",
        "venue": "Journal, conference, report series, or other outlet.",
        "country_or_region": "Country or regional cue when recoverable from the source.",
        "population_or_sample": "Participant or observational sample described in the source.",
        "concept_or_theme": "Primary concept or review theme charted for synthesis.",
        "study_context": "Context, scenario, environment, or setting studied.",
        "method_family": "Primary study design or analytical method family.",
        "tasks": "Task, behavior, or interaction focus.",
        "datasets": "Dataset, corpus, or observation setting used in the study.",
        "metrics": "Outcome measures, indicators, or dependent variables.",
        "main_claims": "Charted findings or analytically relevant claims grounded in the source text.",
        "limitations": "Limitations or comparability constraints reported by the source or inferred from charting.",
        "gap_themes": "Gap themes most directly linked to the charted source.",
    }
    return descriptions.get(field, "Charted variable used in the scoping review workflow.")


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


def _normalize_authors(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        parts = re.split(r";|\band\b", text)
        return [part.strip() for part in parts if part.strip()]
    return []


def _tokenize(value: Any) -> set[str]:
    normalized = str(value or "").lower().replace("e_hmi", "ehmi").replace("_", " ")
    return set(_WORD_RE.findall(normalized))


def _matrix_tokens_from_rows(rows: list[dict[str, Any]]) -> set[str]:
    tokens: set[str] = set()
    for row in rows:
        for field in ("title", "claim_text", "research_problem", "method_family", "tasks", "datasets", "metrics", "limitations", "notes"):
            tokens |= _tokenize(row.get(field))
    return tokens


def _find_profile(paper_id: str, profiles: list[Any]) -> Any | None:
    for profile in profiles:
        if isinstance(profile, dict):
            if str(profile.get("paper_id") or "").strip() == paper_id:
                return profile
        elif getattr(profile, "paper_id", None) == paper_id:
            return profile
    return None


def _profile_value(profile: Any | None, key: str, default: Any = None) -> Any:
    if isinstance(profile, dict):
        return profile.get(key, default)
    if profile is None:
        return default
    return getattr(profile, key, default)


def _first_non_null(values: Any) -> Any:
    for value in values:
        if value not in (None, "", []):
            return value
    return None


def _first_non_empty(values: list[Any]) -> list[str]:
    for value in values:
        if value:
            return value
    return []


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
