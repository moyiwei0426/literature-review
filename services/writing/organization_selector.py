from __future__ import annotations

from typing import Any


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def select_organization(synthesis_map: dict[str, Any], matrix: list[dict[str, Any]]) -> dict[str, Any]:
    overview = synthesis_map.get("overview", {}) if isinstance(synthesis_map, dict) else {}
    theme_axes = synthesis_map.get("theme_axes", {}) if isinstance(synthesis_map, dict) else {}

    method_count = len(theme_axes.get("method", []))
    task_count = len(theme_axes.get("task", []))
    factor_count = len(theme_axes.get("factor", []))
    application_count = len(theme_axes.get("application", []))
    contradiction_count = int(overview.get("contradiction_count", 0) or 0)
    average_gap_score = float(overview.get("average_gap_score", 0.0) or 0.0)
    matrix_rows = max(1, len(matrix))
    dominant_axis = str(overview.get("dominant_axis") or "")
    contradiction_pressure = _safe_div(contradiction_count, matrix_rows)

    axis_scores = {
        "task": round(
            task_count * 2.0
            + _safe_div(sum(item.get("evidence_count", 0) for item in theme_axes.get("task", [])), matrix_rows) * 2.2
            + average_gap_score * 0.6
            + contradiction_pressure * 1.0
            + (0.8 if dominant_axis == "task" else 0.0),
            3,
        ),
        "factor": round(
            factor_count * 1.8
            + _safe_div(sum(item.get("evidence_count", 0) for item in theme_axes.get("factor", [])), matrix_rows) * 1.9
            + average_gap_score * 0.5
            + contradiction_pressure * 0.8
            + (0.8 if dominant_axis == "factor" else 0.0),
            3,
        ),
        "application": round(
            application_count * 1.4
            + _safe_div(sum(item.get("evidence_count", 0) for item in theme_axes.get("application", [])), matrix_rows) * 1.6
            + _safe_div(overview.get("paper_count", 0), max(1, application_count)) * 0.5
            + (0.6 if dominant_axis == "application" else 0.0),
            3,
        ),
        "method": round(
            method_count * 1.2
            + _safe_div(sum(item.get("evidence_count", 0) for item in theme_axes.get("method", [])), matrix_rows) * 1.3
            + contradiction_pressure * 4.0
            + (0.5 if dominant_axis == "method" else 0.0),
            3,
        ),
    }

    theme_axes_only = {key: axis_scores[key] for key in ("task", "factor", "application")}
    primary_axis = max(theme_axes_only, key=lambda key: (theme_axes_only[key], key))
    if theme_axes_only[primary_axis] <= 0 and axis_scores["method"] > 0:
        primary_axis = "method"

    comparison_axes = sorted(
        (axis for axis in axis_scores if axis != primary_axis),
        key=lambda key: (axis_scores[key], key == "method", key),
        reverse=True,
    )

    theme_led_score = round(
        axis_scores[primary_axis]
        + average_gap_score
        + contradiction_pressure * 1.5
        + (0.7 if method_count else 0.0),
        3,
    )
    scores = {
        "scoping_review_theme": theme_led_score,
        "method_taxonomy": axis_scores["method"],
        "task_taxonomy": axis_scores["task"],
        "factor_taxonomy": axis_scores["factor"],
        "application_scenario": axis_scores["application"],
    }

    axis_rationale = {
        "task": "The corpus spans enough substantive research topics that a theme-led synthesis will read more like a formal scoping review than a task-by-task extraction report.",
        "factor": "Cross-paper factor signals are strong enough that the review should be organized around thematic variables, with methods and settings treated as secondary comparison dimensions.",
        "application": "Application settings cluster strongly enough to anchor the scoping review around scenario themes, while methods and metrics remain comparison layers.",
        "method": "The available topical signals are too thin to anchor a thematic narrative, so methodological groupings should serve as the provisional organizing lens.",
    }

    return {
        "recommended_structure": "scoping_review_theme",
        "primary_axis": primary_axis,
        "comparison_axes": comparison_axes,
        "scores": scores,
        "axis_scores": axis_scores,
        "rationale": axis_rationale[primary_axis],
        "signals": {
            "method_theme_count": method_count,
            "task_theme_count": task_count,
            "factor_theme_count": factor_count,
            "application_theme_count": application_count,
            "contradiction_count": contradiction_count,
            "average_gap_score": average_gap_score,
            "dominant_axis": dominant_axis,
        },
    }
