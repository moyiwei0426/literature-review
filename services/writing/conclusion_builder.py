from __future__ import annotations

import re
from typing import Any

from services.review.study_identity import build_canonical_paper_id_map, canonical_paper_count


def build_conclusion_artifact(
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
) -> dict[str, Any]:
    canonical_map = build_canonical_paper_id_map(matrix)
    paper_count = canonical_paper_count(matrix, canonical_map)
    signals = _collect_signals(matrix, verified_gaps, synthesis_map, organization)
    stable_conclusions = _stable_conclusions(signals, paper_count)
    unresolved_tensions = _unresolved_tensions(signals, verified_gaps)
    research_priorities = _research_priorities(signals, verified_gaps)
    contribution = _contribution_paragraph(signals, paper_count, stable_conclusions)
    limits = _limits_paragraph(signals, unresolved_tensions)
    future = _future_paragraph(research_priorities)

    text = " ".join(_trim_sentence(part) for part in (contribution, limits, future) if str(part).strip())
    return {
        "section_id": "sec-conclusion",
        "title": "Future Research Directions and Conclusion",
        "paper_count": paper_count,
        "signals": signals,
        "stable_conclusions": stable_conclusions,
        "unresolved_tensions": unresolved_tensions,
        "research_priorities": research_priorities,
        "text": text,
    }


def build_conclusion_text(
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
) -> str:
    return build_conclusion_artifact(
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )["text"]


def _collect_signals(
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> dict[str, Any]:
    canonical_map = build_canonical_paper_id_map(matrix)
    overview = synthesis_map.get("overview", {}) if isinstance(synthesis_map, dict) else {}
    top_themes = synthesis_map.get("top_themes", []) if isinstance(synthesis_map, dict) else []
    top_theme_labels = _top_theme_labels(top_themes, _organizational_frame(organization, overview))
    method_families, tasks, datasets, metrics = _matrix_axes(matrix)
    gap_statements = [str(gap.get("gap_statement") or "").strip() for gap in verified_gaps if str(gap.get("gap_statement") or "").strip()]
    research_needs = [
        str(gap.get("research_need") or gap.get("resolution_needed") or "").strip()
        for gap in verified_gaps
        if str(gap.get("research_need") or gap.get("resolution_needed") or "").strip()
    ]
    gap_types = _gap_type_labels(verified_gaps)
    return {
        "paper_count": canonical_paper_count(matrix, canonical_map),
        "organizational_frame": _organizational_frame(organization, overview),
        "top_themes": top_theme_labels,
        "method_families": method_families,
        "tasks": tasks,
        "datasets": datasets,
        "metrics": metrics,
        "gap_statements": gap_statements,
        "research_needs": research_needs,
        "gap_types": gap_types,
        "verified_gap_count": len(verified_gaps),
    }


def _stable_conclusions(signals: dict[str, Any], paper_count: int) -> list[str]:
    frame = signals.get("organizational_frame") or "major research themes"
    themes = signals.get("top_themes") or []
    methods = signals.get("method_families") or []
    metrics = signals.get("metrics") or []
    tasks = signals.get("tasks") or []
    gap_types = signals.get("gap_types") or []

    conclusion_1 = (
        f"Taken as a scoping review, the literature becomes most interpretable when it is organized around {frame}, "
        f"especially in relation to {', '.join(themes[:3]) or 'the most frequently studied themes'}."
    )
    conclusion_2 = (
        f"Across {paper_count} included stud{'ies' if paper_count != 1 else 'y'}, the evidence base combines approaches such as {', '.join(methods[:3]) or 'mixed study designs'}, "
        "but similar research questions are still examined under uneven operational definitions."
    )
    conclusion_3 = (
        f"Comparability remains limited because studies on {', '.join(tasks[:2]) or 'pedestrian behavior'} do not report tasks, contexts, and outcomes such as {', '.join(metrics[:3]) or 'the main outcome measures'} with the same level of detail."
    )
    if gap_types:
        conclusion_3 += f" The main unresolved sources of non-comparability concern {', '.join(gap_types[:3])}."
    return [conclusion_1, conclusion_2, conclusion_3]


def _unresolved_tensions(signals: dict[str, Any], verified_gaps: list[dict[str, Any]]) -> list[str]:
    gaps = signals.get("gap_statements") or []
    needs = signals.get("research_needs") or []
    gap_types = signals.get("gap_types") or []
    tensions: list[str] = []

    if "context heterogeneity" in gap_types:
        tensions.append("A central limitation is that findings are reported across non-equivalent contexts, including signalized and unsignalized crossings, intersections and midblock sites, and field versus simulated settings.")
    elif gaps:
        tensions.append(f"A central limitation is that {gaps[0]}.")
    else:
        tensions.append("A central limitation is that closely related studies are often reported with non-equivalent contexts, tasks, and outcome definitions.")
    if "metric heterogeneity" in gap_types:
        tensions.append("A further limitation is that outcome measures are not standardized across studies, with gaze indicators, waiting time, compliance, and willingness-to-cross measures often reported under different definitions.")
    elif len(gaps) > 1:
        tensions.append(f"A further limitation is that {gaps[1]}.")
    elif needs:
        tensions.append(f"A further limitation is the continuing need for {needs[0]}.")
    else:
        tensions.append("A further limitation is that methodological diversity is not matched by equally consistent reporting standards.")
    if len(verified_gaps) > 2:
        tensions.append("Taken together, the remaining research gaps indicate that the field still lacks a stable basis for broad comparative claims.")
    return tensions[:3]


def _research_priorities(signals: dict[str, Any], verified_gaps: list[dict[str, Any]]) -> list[str]:
    priorities: list[str] = []
    for item in signals.get("research_needs") or []:
        priorities.append(f"Future studies should prioritize {item}.")
        if len(priorities) >= 3:
            break
    gap_type_priorities = {
        "context_heterogeneity": "comparative study designs that align road setting, signal condition, and observation environment across studies",
        "metric_heterogeneity": "aligned outcome definitions and reporting conventions that support stronger cross-study comparison",
        "sample_heterogeneity": "more explicit reporting of participant characteristics and more systematic comparison across population groups",
        "methodological_heterogeneity": "clearer method-specific interpretation boundaries when synthesizing observational, experimental, simulation, and modeling evidence",
    }
    for gap in verified_gaps:
        if len(priorities) >= 3:
            break
        gap_type = str(gap.get("gap_type") or "").strip()
        if gap_type in gap_type_priorities:
            candidate = f"Future studies should prioritize {gap_type_priorities[gap_type]}."
            if candidate not in priorities:
                priorities.append(candidate)
    while len(priorities) < 3:
        fillers = [
            "Future studies should align contexts, participant groups, and outcome definitions to improve cross-study comparability.",
            "Future studies should report methods and outcome measures in ways that permit stronger comparison across settings.",
            "Future studies should test whether current findings remain stable across different road environments and study populations.",
        ]
        candidate = fillers[len(priorities)]
        if candidate not in priorities:
            priorities.append(candidate)
    return priorities[:3]


def _contribution_paragraph(signals: dict[str, Any], paper_count: int, stable_conclusions: list[str]) -> str:
    return (
        f"This review contributes by mapping {paper_count} included stud{'ies' if paper_count != 1 else 'y'} into a scoping synthesis of pedestrian crossing and interaction research, "
        f"showing how prior work clusters around {signals.get('organizational_frame') or 'major research themes'} rather than around isolated single-study findings. "
        "Individual sections synthesize the subset of studies most directly relevant to each theme, rather than reproducing the entire corpus in every section. "
        f"{stable_conclusions[0] if stable_conclusions else ''}"
    ).strip()


def _limits_paragraph(signals: dict[str, Any], unresolved_tensions: list[str]) -> str:
    return (
        "However, the current evidence base still has clear interpretive limits. "
        + " ".join(unresolved_tensions[:2])
    ).strip()


def _future_paragraph(research_priorities: list[str]) -> str:
    return (
        "Future studies should move beyond repeating similar comparisons and instead build more comparable evidence bases across settings, samples, and measures. "
        + " ".join(research_priorities[:3])
    ).strip()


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


def _organizational_frame(organization: dict[str, Any] | None, overview: dict[str, Any] | None) -> str:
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
    if isinstance(overview, dict):
        axis = str(overview.get("dominant_axis") or "").strip()
        if axis:
            return axis.replace("_", " ")
    return "major research themes"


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
    return labels[:3]


def _matrix_axes(matrix: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str], list[str]]:
    methods = _dedupe(_split_values(row.get("method_family")) for row in matrix)
    tasks = _dedupe(_split_values(row.get("tasks")) for row in matrix)
    datasets = _dedupe(_split_values(row.get("datasets")) for row in matrix)
    metrics = _dedupe(_split_values(row.get("metrics")) for row in matrix)
    return methods, tasks, datasets, metrics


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


def _dedupe(seqs: list[list[str]]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for seq in seqs:
        for item in seq:
            key = item.lower()
            if key and key not in seen:
                seen.add(key)
                out.append(item)
    return out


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
    return sentence.rstrip(".") + "."
