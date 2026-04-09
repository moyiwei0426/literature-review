from __future__ import annotations

import re
from typing import Any

from services.review.study_identity import build_canonical_paper_id_map, canonicalize_paper_ids


_STRUCTURE_AXIS = {
    "scoping_review_theme": "task",
    "method_taxonomy": "method",
    "task_taxonomy": "task",
    "factor_taxonomy": "factor",
    "application_scenario": "application",
}

_THEME_PREFIXES = (
    "Research Theme:",
    "Method Focus:",
    "Task Focus:",
    "Factor Focus:",
    "Scenario Focus:",
)

_META_THEME_PHRASES = {
    "data charting",
    "literature review",
    "pipeline",
    "llm-assisted-charting",
    "llm assisted charting",
    "stub charting response",
    "structured paper profile",
    "downstream gap analysis",
}

_GENERIC_SECTION_TOKENS = {
    "research",
    "review",
    "theme",
    "themes",
    "section",
    "evidence",
    "studies",
    "study",
    "factors",
    "factor",
    "introduction",
    "method",
    "methods",
    "analysis",
    "comparison",
    "comparative",
    "framework",
    "issues",
    "opportunities",
    "limitations",
}


def build_section_plans(
    outline: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    synthesis_map = synthesis_map or {}
    organization = organization or {}
    canonical_map = build_canonical_paper_id_map(matrix)

    plans: list[dict[str, Any]] = []
    for item in outline:
        if not isinstance(item, dict):
            continue
        plans.append(
            _build_section_plan(
                item,
                matrix,
                verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
                canonical_map=canonical_map,
            )
        )
    return plans


def _build_section_plan(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any],
    organization: dict[str, Any],
    canonical_map: dict[str, str],
) -> dict[str, Any]:
    structure = _recommended_structure(organization)
    axis = _structure_axis(structure, organization, synthesis_map)
    section_role = _section_role(item)
    theme_refs = _theme_refs_for_section(item, synthesis_map, axis)
    gap_refs = _gap_refs_for_section(item, verified_gaps, theme_refs)
    matched_rows = _rows_for_section(item, matrix, theme_refs, canonical_map)
    matrix_signals = _matrix_signals(matched_rows, canonical_map)

    return {
        "section_id": item.get("section_id", ""),
        "title": item.get("title", ""),
        "objective": item.get("objective", ""),
        "section_role": section_role,
        "section_goal": _section_goal(item, theme_refs, gap_refs, matrix_signals),
        "structure": structure,
        "dominant_axis": axis or str((synthesis_map.get("overview") or {}).get("dominant_axis") or ""),
        "theme_refs": theme_refs,
        "gap_refs": gap_refs,
        "matrix_signals": matrix_signals,
        "argument_moves": _argument_moves(item, theme_refs, gap_refs, matched_rows, matrix_signals, canonical_map),
    }


def _section_role(item: dict[str, Any]) -> str:
    lowered = str(item.get("title", "")).lower()
    if any(prefix.lower() in lowered for prefix in ("research theme", "method focus", "task focus", "factor focus", "scenario focus")):
        return "body"
    if any(token in lowered for token in ("intro", "background", "scope", "context")):
        return "introduction"
    if "taxonomy" in lowered or "analytical framework" in lowered or "review method" in lowered:
        return "taxonomy"
    if any(token in lowered for token in ("comparative", "comparison", "tradeoff", "difference", "inconsistenc")):
        return "comparison"
    if any(token in lowered for token in ("conclusion", "discussion", "future")):
        return "conclusion"
    if any(token in lowered for token in ("gap", "opportun", "limitation", "open problem")):
        return "gap"
    return "body"


def _recommended_structure(organization: dict[str, Any] | None) -> str | None:
    if isinstance(organization, dict):
        value = organization.get("recommended_structure")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _structure_axis(
    structure: str | None,
    organization: dict[str, Any],
    synthesis_map: dict[str, Any],
) -> str | None:
    if structure == "scoping_review_theme":
        primary_axis = str(organization.get("primary_axis") or "").strip()
        if primary_axis in {"task", "factor", "application", "method"}:
            return primary_axis
    axis = _STRUCTURE_AXIS.get(structure or "")
    if axis:
        return axis
    overview = synthesis_map.get("overview", {}) if isinstance(synthesis_map, dict) else {}
    dominant_axis = str(overview.get("dominant_axis") or "").strip()
    return dominant_axis or None


def _token_set(value: Any) -> set[str]:
    text = str(value or "").lower().replace("e_hmi", "ehmi")
    words = re.findall(r"[a-z][a-z0-9_+-]{1,}", text)
    tokens = set(words)
    for index in range(len(words) - 1):
        tokens.add(f"{words[index]} {words[index + 1]}")
    for index in range(len(words) - 2):
        tokens.add(f"{words[index]} {words[index + 1]} {words[index + 2]}")
    return tokens


def _content_tokens(value: Any) -> set[str]:
    return {
        token
        for token in _token_set(value)
        if token
        and token not in _GENERIC_SECTION_TOKENS
        and not all(part in _GENERIC_SECTION_TOKENS for part in token.split())
    }


def _humanize(value: str) -> str:
    text = str(value or "").replace("_", " ").replace("-", " ").strip()
    text = re.sub(r"\s+", " ", text)
    text = text.title()
    return text.replace("Ehmi", "eHMI").replace("Av", "AV")


def _dedupe_dicts(items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for item in items:
        value = str(item.get(key) or "")
        if value and value not in seen:
            seen.add(value)
            out.append(item)
    return out


def _theme_refs_for_section(
    item: dict[str, Any],
    synthesis_map: dict[str, Any],
    axis: str | None,
) -> list[dict[str, Any]]:
    if not isinstance(synthesis_map, dict):
        return []

    title = str(item.get("title", ""))
    title_tokens = _token_set(f"{title} {item.get('objective', '')}")
    theme_axes = synthesis_map.get("theme_axes", {})
    top_themes = synthesis_map.get("top_themes", [])
    pool: list[dict[str, Any]] = []
    if isinstance(theme_axes, dict) and axis and isinstance(theme_axes.get(axis), list):
        pool.extend(theme for theme in theme_axes[axis] if isinstance(theme, dict) and not _is_meta_theme(theme))
    if isinstance(top_themes, list):
        pool.extend(theme for theme in top_themes if isinstance(theme, dict) and not _is_meta_theme(theme))

    label = title.split(":", 1)[1].strip() if any(title.startswith(prefix) for prefix in _THEME_PREFIXES) else ""
    if label:
        exact = [theme for theme in pool if str(theme.get("label") or "").lower() == label.lower()]
        if exact:
            return [_theme_ref(theme) for theme in exact[:2]]

    scored: list[tuple[float, dict[str, Any]]] = []
    for theme in pool:
        theme_tokens = _token_set(theme.get("label") or theme.get("theme_id") or "")
        if not theme_tokens:
            continue
        overlap = len(title_tokens & theme_tokens)
        priority = float(theme.get("priority_score", 0.0) or 0.0)
        score = overlap * 10 + priority
        if score > 0:
            scored.append((score, theme))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    theme_refs = [_theme_ref(theme) for _, theme in scored[:3]]
    if theme_refs:
        return _dedupe_dicts(theme_refs, "theme_id")

    fallback = []
    if isinstance(top_themes, list):
        fallback = [_theme_ref(theme) for theme in top_themes[:2] if isinstance(theme, dict)]
    return _dedupe_dicts(fallback, "theme_id")


def _theme_ref(theme: dict[str, Any]) -> dict[str, Any]:
    return {
        "theme_id": str(theme.get("theme_id") or ""),
        "label": _humanize(str(theme.get("label") or theme.get("theme_id") or "Theme")),
        "theme_type": str(theme.get("theme_type") or ""),
        "evidence_count": int(theme.get("evidence_count", 0) or 0),
        "gap_count": int(theme.get("gap_count", 0) or 0),
        "contradiction_count": int(theme.get("contradiction_count", 0) or 0),
        "priority_score": float(theme.get("priority_score", 0.0) or 0.0),
        "synthesis_note": str(theme.get("synthesis_note") or "").strip(),
    }


def _is_meta_theme(theme: dict[str, Any]) -> bool:
    label = str(theme.get("label") or theme.get("theme_id") or "").strip().lower().replace("_", " ")
    if not label:
        return True
    return any(phrase in label for phrase in _META_THEME_PHRASES)


def _gap_refs_for_section(
    item: dict[str, Any],
    verified_gaps: list[dict[str, Any]],
    theme_refs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    by_id = {str(gap.get("gap_id") or ""): gap for gap in verified_gaps if gap.get("gap_id")}
    gap_refs: list[dict[str, Any]] = []

    for gap_id in item.get("gap_inputs", []) or []:
        gap = by_id.get(str(gap_id))
        if gap:
            gap_refs.append(_gap_ref(gap))

    section_tokens = _token_set(f"{item.get('title', '')} {item.get('objective', '')}")
    theme_tokens = set().union(*(_token_set(theme.get("label", "")) for theme in theme_refs)) if theme_refs else set()
    target_tokens = section_tokens | theme_tokens
    for gap in verified_gaps:
        gap_id = str(gap.get("gap_id") or "")
        if not gap_id or gap_id in {ref["gap_id"] for ref in gap_refs}:
            continue
        gap_text = " ".join(
            [
                str(gap.get("gap_statement", "")),
                str(gap.get("why_insufficient", "")),
                str(gap.get("research_need", "")),
                str(gap.get("practical_consequence", "")),
            ]
        )
        if target_tokens and target_tokens & _token_set(gap_text):
            gap_refs.append(_gap_ref(gap))

    return _dedupe_dicts(gap_refs[:3], "gap_id")


def _gap_ref(gap: dict[str, Any]) -> dict[str, Any]:
    return {
        "gap_id": str(gap.get("gap_id") or ""),
        "gap_statement": str(gap.get("gap_statement") or "").strip(),
        "gap_type": str(gap.get("gap_type") or "").strip(),
        "severity": str(gap.get("severity") or gap.get("status") or "medium"),
        "research_need": str(gap.get("research_need") or "").strip(),
    }


def _rows_for_section(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    theme_refs: list[dict[str, Any]],
    canonical_map: dict[str, str],
) -> list[dict[str, Any]]:
    cues = _content_tokens(f"{item.get('title', '')} {item.get('objective', '')}")
    for theme in theme_refs:
        cues |= _content_tokens(theme.get("label"))

    cue_phrases = [
        str(item.get("title") or "").strip().lower(),
        *[str(theme.get("label") or "").strip().lower() for theme in theme_refs],
    ]
    cue_phrases = [phrase for phrase in cue_phrases if phrase and len(phrase.split()) >= 2]

    scored_by_paper: dict[str, tuple[float, dict[str, Any]]] = {}
    for row in matrix:
        hay = " ".join(
            [
                str(row.get("title", "")),
                str(row.get("claim_text", "")),
                str(row.get("research_problem", "")),
                str(row.get("method_family", "")),
                str(row.get("tasks", "")),
                str(row.get("datasets", "")),
                str(row.get("metrics", "")),
                str(row.get("limitations", "")),
                str(row.get("notes", "")),
            ]
        )
        row_tokens = _token_set(hay)
        overlap = len(cues & row_tokens)
        phrase_bonus = sum(4 for phrase in cue_phrases if phrase in hay.lower())
        specific_overlap = len({token for token in cues if " " in token or token not in _GENERIC_SECTION_TOKENS} & row_tokens)
        score = overlap + phrase_bonus + specific_overlap * 1.5
        if score <= 0:
            continue
        paper_id = str(row.get("paper_id") or "").strip()
        canonical_id = canonical_map.get(paper_id, paper_id)
        previous = scored_by_paper.get(canonical_id)
        if previous is None or score > previous[0]:
            scored_by_paper[canonical_id] = (score, row)
    if not scored_by_paper:
        return matrix[: min(6, len(matrix))]
    scored = sorted(scored_by_paper.values(), key=lambda pair: pair[0], reverse=True)
    return [row for _, row in scored[: min(6, len(scored))]]


def _matrix_signals(rows: list[dict[str, Any]], canonical_map: dict[str, str]) -> dict[str, Any]:
    paper_ids = canonicalize_paper_ids([str(row.get("paper_id") or "") for row in rows if row.get("paper_id")], canonical_map)
    method_families = _dedupe([_humanize(str(row.get("method_family") or "")) for row in rows if row.get("method_family")])
    tasks = _split_field(rows, "tasks")
    datasets = _split_field(rows, "datasets")
    metrics = _split_field(rows, "metrics")
    return {
        "row_count": len(rows),
        "paper_count": len(paper_ids),
        "paper_ids": paper_ids,
        "method_families": method_families[:4],
        "tasks": tasks[:4],
        "datasets": datasets[:4],
        "metrics": metrics[:4],
        "claim_count": sum(1 for row in rows if row.get("claim_text")),
    }


def _split_field(rows: list[dict[str, Any]], field: str) -> list[str]:
    values: list[str] = []
    for row in rows:
        for part in str(row.get(field, "")).split(";"):
            cleaned = part.strip()
            if cleaned and cleaned.lower() not in {"none", "n/a"}:
                values.append(_humanize(cleaned))
    return _dedupe(values)


def _dedupe(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.lower().strip()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


def _section_goal(
    item: dict[str, Any],
    theme_refs: list[dict[str, Any]],
    gap_refs: list[dict[str, Any]],
    matrix_signals: dict[str, Any],
) -> str:
    theme_phrase = ", ".join(theme["label"] for theme in theme_refs[:2]) or "the dominant evidence clusters"
    gap_phrase = f" while keeping {len(gap_refs)} linked gap signal{'s' if len(gap_refs) != 1 else ''} visible" if gap_refs else ""
    study_count = matrix_signals["paper_count"]
    finding_count = matrix_signals["claim_count"]
    return (
        f"{str(item.get('objective') or '').strip() or 'Structure the section around the strongest available evidence.'} "
        f"Use {theme_phrase} as the organizing lens across {study_count} included stud{'ies' if study_count != 1 else 'y'} "
        f"and {finding_count} charted finding{'s' if finding_count != 1 else ''}{gap_phrase}."
    ).strip()


def _argument_moves(
    item: dict[str, Any],
    theme_refs: list[dict[str, Any]],
    gap_refs: list[dict[str, Any]],
    rows: list[dict[str, Any]],
    matrix_signals: dict[str, Any],
    canonical_map: dict[str, str],
) -> list[dict[str, Any]]:
    lowered = str(item.get("title", "")).lower()
    move_specs: list[tuple[str, str | None]] = [("framing", None), ("evidence", None), ("synthesis", None)]
    if any(token in lowered for token in ("comparative", "comparison", "difference", "inconsistenc", "tradeoff")):
        move_specs = [("framing", None), ("comparison", None), ("evidence", None), ("synthesis", None)]
    elif "research theme" in lowered:
        move_specs = [
            ("framing", "core_question"),
            ("evidence", "convergence"),
            ("comparison", "method_lens"),
            ("comparison", "conflict_sources"),
            ("synthesis", "field_takeaway"),
        ]
    elif any(prefix.lower() in lowered for prefix in ("method focus", "task focus", "factor focus", "scenario focus")):
        move_specs = [("framing", None), ("evidence", None), ("synthesis", None)]
    elif "taxonomy" in lowered or "analytical framework" in lowered or "review method" in lowered:
        move_specs = [("framing", None), ("evidence", None), ("comparison", None), ("synthesis", None)]
    elif any(token in lowered for token in ("gap", "opportun", "limitation")):
        move_specs = [("framing", None), ("gap", "research_need"), ("synthesis", None)]
    elif any(token in lowered for token in ("conclusion", "discussion", "future")):
        move_specs = [("synthesis", None), ("comparison", None)]

    if gap_refs and "gap" not in {move_type for move_type, _ in move_specs}:
        move_specs.append(("gap", "research_need" if "research theme" in lowered else None))

    paper_ids = canonicalize_paper_ids(matrix_signals.get("paper_ids", []), canonical_map)
    moves: list[dict[str, Any]] = []
    for idx, (move_type, critical_focus) in enumerate(move_specs, start=1):
        moves.append(
            {
                "move_id": f"{item.get('section_id', 'sec')}-{move_type}-{idx}",
                "move_type": move_type,
                "critical_focus": critical_focus or _default_critical_focus(move_type),
                "comparison_dimensions": _comparison_dimensions(critical_focus, matrix_signals, gap_refs),
                "purpose": _move_purpose(move_type, critical_focus, item, theme_refs, gap_refs, matrix_signals),
                "theme_refs": theme_refs[:2],
                "gap_refs": gap_refs[:2],
                "citation_targets": paper_ids[: (3 if move_type in {"comparison", "evidence"} else 2)],
                "supporting_points": _supporting_points(move_type, critical_focus, item, rows, theme_refs, gap_refs, matrix_signals),
            }
        )
    return moves


def _move_purpose(
    move_type: str,
    critical_focus: str | None,
    item: dict[str, Any],
    theme_refs: list[dict[str, Any]],
    gap_refs: list[dict[str, Any]],
    matrix_signals: dict[str, Any],
) -> str:
    theme_phrase = ", ".join(theme["label"] for theme in theme_refs[:2]) or "the dominant themes"
    if move_type == "framing" and critical_focus == "core_question":
        return f"Introduce the core research question within {item.get('title', 'this theme')} and define why {theme_phrase} matters for the review."
    if move_type == "framing":
        return f"Frame {item.get('title', 'this section')} around {theme_phrase} and clarify why this evidence cluster matters."
    if move_type == "evidence" and critical_focus == "convergence":
        return "Identify the strongest area of convergence before turning to methodological or contextual differences."
    if move_type == "evidence":
        return f"Anchor the section in {matrix_signals.get('claim_count', 0)} charted finding(s) and the most relevant included studies."
    if move_type == "comparison" and critical_focus == "method_lens":
        return f"Compare how studies addressing {theme_phrase} differ in design, measurement strategy, dataset choice, or observation setting."
    if move_type == "comparison" and critical_focus == "conflict_sources":
        return "Explain whether disagreement is driven by context, sample, metric definition, or methodological assumptions."
    if move_type == "comparison":
        return f"Compare how {theme_phrase} diverge in methods, contexts, outcome definitions, or reporting conventions."
    if move_type == "synthesis" and critical_focus == "field_takeaway":
        return "State the bounded field-level takeaway, making both the main implication and its boundary conditions explicit."
    if move_type == "synthesis":
        return "Close the section by stating the field-level takeaway rather than repeating paper-by-paper details."
    if move_type == "gap" and critical_focus == "research_need":
        return f"Translate {len(gap_refs)} linked gap signal(s) into a concrete research need grounded in the reviewed evidence."
    if move_type == "gap":
        return f"Surface {len(gap_refs)} linked gap signal(s) and explain what remains unresolved."
    return "Advance the section argument."


def _supporting_points(
    move_type: str,
    critical_focus: str | None,
    item: dict[str, Any],
    rows: list[dict[str, Any]],
    theme_refs: list[dict[str, Any]],
    gap_refs: list[dict[str, Any]],
    matrix_signals: dict[str, Any],
) -> list[str]:
    if move_type == "gap":
        points = []
        for gap in gap_refs:
            statement = str(gap.get("gap_statement") or "").strip()
            need = str(gap.get("research_need") or "").strip()
            if statement:
                points.append(statement)
            if critical_focus == "research_need" and need:
                points.append(f"Research therefore needs {need}.")
        return points[:2]
    if critical_focus == "core_question":
        problem = str(rows[0].get("research_problem") or rows[0].get("claim_text") or "").strip() if rows else ""
        theme_phrase = ", ".join(theme.get("label", "") for theme in theme_refs[:2] if theme.get("label")) or str(item.get("title") or "the section")
        question = f"This theme asks how {theme_phrase.lower()} is defined, studied, and compared across the included literature."
        return [problem, question] if problem else [question]
    if critical_focus == "convergence":
        points = [str(row.get("claim_text") or "").strip() for row in rows if row.get("claim_text")]
        return points[:2]
    if critical_focus == "method_lens":
        method_phrase = _phrase_list(matrix_signals.get("method_families", []), "methods")
        dataset_phrase = _phrase_list(matrix_signals.get("datasets", []), "contexts")
        metric_phrase = _phrase_list(matrix_signals.get("metrics", []), "outcome measures")
        point = "The reviewed studies combine "
        detail_parts = [part for part in (method_phrase, dataset_phrase, metric_phrase) if part]
        if detail_parts:
            point += ", ".join(detail_parts) + "."
            return [point]
    if critical_focus == "conflict_sources":
        points: list[str] = []
        source_labels = _conflict_source_labels(rows, gap_refs, matrix_signals)
        if source_labels:
            points.append(
                "Differences across studies are most plausibly tied to "
                + ", ".join(source_labels[:-1] + [f"and {source_labels[-1]}"] if len(source_labels) > 1 else source_labels)
                + "."
            )
        for row in rows:
            for field in ("limitations", "notes"):
                text = str(row.get(field) or "").strip()
                if text:
                    points.append(text)
        return points[:2]
    if move_type == "comparison":
        points = [theme.get("synthesis_note", "") for theme in theme_refs if theme.get("synthesis_note")]
        return points[:2]
    if move_type == "evidence":
        points = [str(row.get("claim_text") or "").strip() for row in rows if row.get("claim_text")]
        return points[:2]
    if move_type == "synthesis":
        labels = [theme.get("label", "") for theme in theme_refs if theme.get("label")]
        if labels:
            return [f"The evidence clusters most clearly around {', '.join(labels[:2])}."]
    return [str(rows[0].get("research_problem") or rows[0].get("claim_text") or "").strip()] if rows else []


def _default_critical_focus(move_type: str) -> str | None:
    mapping = {
        "framing": "section_frame",
        "evidence": "grounded_findings",
        "comparison": "comparative_lens",
        "synthesis": "section_takeaway",
        "gap": "research_need",
    }
    return mapping.get(move_type)


def _comparison_dimensions(
    critical_focus: str | None,
    matrix_signals: dict[str, Any],
    gap_refs: list[dict[str, Any]],
) -> list[str]:
    if critical_focus == "method_lens":
        dimensions = []
        if matrix_signals.get("method_families"):
            dimensions.append("method")
        if matrix_signals.get("datasets"):
            dimensions.append("context")
        if matrix_signals.get("metrics"):
            dimensions.append("metric")
        return dimensions or ["method"]
    if critical_focus == "conflict_sources":
        labels = []
        gap_types = {str(gap.get("gap_type") or "").strip() for gap in gap_refs if gap.get("gap_type")}
        if any(token == "context_heterogeneity" for token in gap_types) or matrix_signals.get("datasets"):
            labels.append("context")
        if any(token == "metric_heterogeneity" for token in gap_types) or matrix_signals.get("metrics"):
            labels.append("metric")
        if any(token == "sample_heterogeneity" for token in gap_types):
            labels.append("sample")
        if any(token == "methodological_heterogeneity" for token in gap_types) or matrix_signals.get("method_families"):
            labels.append("method")
        return labels or ["context", "metric", "method"]
    return []


def _phrase_list(values: Any, label: str) -> str:
    items = [str(value).strip() for value in values if str(value).strip()] if isinstance(values, list) else []
    if not items:
        return ""
    if len(items) == 1:
        return f"{label} such as {items[0]}"
    return f"{label} such as {', '.join(items[:2])}"


def _conflict_source_labels(
    rows: list[dict[str, Any]],
    gap_refs: list[dict[str, Any]],
    matrix_signals: dict[str, Any],
) -> list[str]:
    labels: list[str] = []
    gap_types = {str(gap.get("gap_type") or "").strip() for gap in gap_refs if gap.get("gap_type")}
    if "context_heterogeneity" in gap_types or matrix_signals.get("datasets"):
        labels.append("study context")
    if "metric_heterogeneity" in gap_types or matrix_signals.get("metrics"):
        labels.append("outcome definition")
    if "sample_heterogeneity" in gap_types or any(_sample_hint(str(row.get("notes") or "") + " " + str(row.get("limitations") or "")) for row in rows):
        labels.append("sample composition")
    if "methodological_heterogeneity" in gap_types or matrix_signals.get("method_families"):
        labels.append("study design")
    return _dedupe(labels)


def _sample_hint(text: str) -> bool:
    lowered = str(text or "").lower()
    return any(token in lowered for token in ("older", "elderly", "young", "adult", "participant", "sample", "age", "gender"))
