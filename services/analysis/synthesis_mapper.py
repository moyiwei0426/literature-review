from __future__ import annotations

import re
from collections import Counter
from typing import Any


_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")

_FACTOR_GROUPS = {
    "demographic_factors": {"gender", "female", "male", "age", "elderly", "older", "young", "child", "adult"},
    "temporal_factors": {"time", "timing", "delay", "waiting", "duration", "green", "red", "phase"},
    "traffic_factors": {"traffic", "vehicle", "vehicles", "volume", "speed", "flow", "lane", "lanes"},
    "behavioral_factors": {"risk", "violation", "violations", "hurry", "attention", "distraction", "group", "companion"},
    "design_factors": {"signal", "signals", "crosswalk", "facility", "infrastructure", "median", "marking", "ehmi", "av"},
    "environmental_factors": {"weather", "lighting", "night", "day", "visibility", "environment"},
}

_EXCLUDED_THEME_PHRASES = {
    "data charting",
    "literature review",
    "llm-assisted-charting",
    "llm assisted charting",
    "stub charting response",
    "local development",
    "structured paper profile",
    "downstream gap analysis",
    "parsed paper chunks",
    "structured literature review signals",
    "automatically chart structured literature review signals from academic papers",
}

_OFF_TOPIC_THEME_PHRASES = {
    "safety climate",
    "occupational injuries",
    "workplace injuries",
}

_CANONICAL_THEME_RULES: list[tuple[set[str], str]] = [
    ({"gaze", "eye", "fixation", "visual", "attention"}, "Gaze, Attention, and Visual Search"),
    ({"red", "light", "violation", "compliance"}, "Signal Compliance and Red-Light Violations"),
    ({"gap", "acceptance", "yield", "yielding", "midblock"}, "Gap Acceptance and Pedestrian-Vehicle Negotiation"),
    ({"autonomous", "automated", "fav", "av", "ehmi", "interface"}, "Automated Vehicle Interfaces and Interaction"),
    ({"risk", "averse", "taking", "risk-taking"}, "Crossing Risk and Behavioral Heterogeneity"),
    ({"decision", "willingness", "crossing"}, "Crossing Decisions and Street-Crossing Behavior"),
    ({"simulation", "simulating", "traffic", "flow", "agent", "force", "microscopic"}, "Behavioral and Simulation Models"),
]

_DOMAIN_TOKENS = {
    "pedestrian",
    "pedestrians",
    "crossing",
    "crosswalk",
    "gap",
    "gaze",
    "signalized",
    "signalised",
    "intersection",
    "intersections",
    "vehicle",
    "vehicles",
    "yield",
    "red",
    "light",
}


def _tokenize(value: Any) -> set[str]:
    text = str(value or "").lower().replace("e_hmi", "ehmi")
    return set(_WORD_RE.findall(text))


def _split_values(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        raw = value
    else:
        raw = str(value).split(";")
    values = []
    for item in raw:
        cleaned = str(item).strip()
        if cleaned and cleaned.lower() not in {"none", "n/a"}:
            values.append(cleaned)
    return values


def _count_axis(matrix: list[dict[str, Any]], field: str) -> Counter:
    counter: Counter[str] = Counter()
    for row in matrix:
        counter.update(_split_values(row.get(field)))
    return counter


def _count_factor_signals(matrix: list[dict[str, Any]]) -> Counter:
    counter: Counter[str] = Counter()
    for row in matrix:
        tokens = _tokenize(" ".join([
            str(row.get("claim_text", "")),
            str(row.get("research_problem", "")),
            str(row.get("limitations", "")),
            str(row.get("notes", "")),
        ]))
        for label, keywords in _FACTOR_GROUPS.items():
            if tokens & keywords:
                counter[label] += 1
    return counter


def _theme_gap_count(label: str, gap_pool: list[dict[str, Any]]) -> int:
    label_tokens = _tokenize(label)
    if not label_tokens:
        return 0
    matches = 0
    for gap in gap_pool:
        gap_text = " ".join(
            [str(gap.get("gap_statement", ""))]
            + [str(item) for item in gap.get("supporting_evidence", [])]
            + [str(item) for item in gap.get("counter_evidence", [])]
        )
        if label_tokens & _tokenize(gap_text):
            matches += 1
    return matches


def _theme_contradiction_count(theme_type: str, label: str, contradiction: dict[str, Any]) -> int:
    contradictions = contradiction.get("contradictions", []) if isinstance(contradiction, dict) else []
    if theme_type != "task":
        return contradiction.get("contradiction_count", 0) if contradictions else 0
    label_tokens = _tokenize(label)
    count = 0
    for item in contradictions:
        tokens = _tokenize(" ".join([str(item.get("task", ""))] + [str(x) for x in item.get("related_tasks", [])]))
        if label_tokens & tokens:
            count += 1
    return count


def _build_theme_entries(
    theme_type: str,
    counts: Counter,
    contradiction: dict[str, Any],
    gap_pool: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for label, count in counts.items():
        if _exclude_theme_label(theme_type, label):
            continue
        canonical_label = _canonical_theme_label(theme_type, label)
        gap_count = _theme_gap_count(canonical_label, gap_pool)
        contradiction_count = _theme_contradiction_count(theme_type, canonical_label, contradiction)
        payload = merged.setdefault(
            canonical_label,
            {
                "theme_id": f"{theme_type}:{canonical_label.lower().replace(' ', '_').replace(',', '').replace('-', '_')}",
                "theme_type": theme_type,
                "label": canonical_label,
                "evidence_count": 0,
                "gap_count": 0,
                "contradiction_count": 0,
            },
        )
        payload["evidence_count"] += count
        payload["gap_count"] = max(int(payload["gap_count"]), gap_count)
        payload["contradiction_count"] = max(int(payload["contradiction_count"]), contradiction_count)

    entries: list[dict[str, Any]] = []
    for payload in merged.values():
        payload["priority_score"] = round(
            float(payload["evidence_count"]) + float(payload["gap_count"]) * 1.5 + float(payload["contradiction_count"]) * 1.2,
            3,
        )
        payload["synthesis_note"] = _theme_synthesis_note(
            theme_type,
            str(payload["label"]),
            int(payload["evidence_count"]),
            int(payload["gap_count"]),
            int(payload["contradiction_count"]),
        )
        entries.append(payload)
    entries.sort(key=lambda item: (-item["priority_score"], -item["evidence_count"], item["label"].lower()))
    return entries


def _canonical_theme_label(theme_type: str, label: str) -> str:
    cleaned = _pretty_label(label)
    lowered = cleaned.lower()
    tokens = _tokenize(lowered)
    if theme_type in {"task", "application"}:
        if {"gap", "acceptance"} <= tokens and not (tokens & {"yield", "yielding", "vehicle", "midblock", "vy", "pga"}):
            return "Gap Acceptance"
        if {"gaze", "behavior"} <= tokens:
            return "Gaze, Attention, and Visual Search"
        best_overlap = 0
        best_label = ""
        for keywords, canonical_label in _CANONICAL_THEME_RULES:
            overlap = len(tokens & keywords)
            if overlap > best_overlap:
                best_overlap = overlap
                best_label = canonical_label
        if best_label and best_overlap >= 2:
            return best_label
        if len(cleaned.split()) > 8:
            return _compress_theme_label(cleaned)
    return cleaned


def _compress_theme_label(label: str) -> str:
    cleaned = re.sub(r"^(characterizing|examining|investigating|modeling|modelling|simulating|understanding|analyzing|analysing)\s+", "", label, flags=re.IGNORECASE)
    cleaned = re.sub(r"^(the|a|an)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,.")
    words = cleaned.split()
    if len(words) > 6:
        cleaned = " ".join(words[:6])
    return _pretty_label(cleaned)


def _pretty_label(value: str) -> str:
    text = str(value or "").replace("_", " ").replace("-", " ").strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return "Theme"
    words: list[str] = []
    for raw in text.split():
        lowered = raw.lower()
        if lowered in {"av", "fav", "ehmi", "vr", "vy", "pga"}:
            words.append(raw.upper() if lowered != "ehmi" else "eHMI")
        else:
            words.append(lowered.capitalize())
    pretty = " ".join(words)
    pretty = pretty.replace(" Averse", " Averse")
    return pretty


def _theme_synthesis_note(
    theme_type: str,
    label: str,
    evidence_count: int,
    gap_count: int,
    contradiction_count: int,
) -> str:
    base_map = {
        "task": f"{label} is one of the main substantive themes in the included studies",
        "application": f"{label} represents a recurring applied context in the included studies",
        "method": f"{label} appears as a recurrent methodological lens in the included studies",
        "factor": f"{label} functions as a recurrent comparative dimension across the included studies",
    }
    base = base_map.get(theme_type, f"{label} recurs across the included studies")
    details: list[str] = [f"with {evidence_count} charted finding(s)"]
    if gap_count:
        details.append(f"{gap_count} linked gap signal(s)")
    if contradiction_count:
        details.append(f"{contradiction_count} contradiction signal(s)")
    return f"{base}, " + ", ".join(details) + "."


def _exclude_theme_label(theme_type: str, label: str) -> bool:
    normalized = str(label or "").strip().lower().replace("_", " ")
    if not normalized or normalized in {"none", "n/a"}:
        return True
    if normalized == "pipeline":
        return True
    if any(phrase in normalized for phrase in _EXCLUDED_THEME_PHRASES):
        return True
    if theme_type in {"task", "application", "method"} and any(phrase in normalized for phrase in _OFF_TOPIC_THEME_PHRASES):
        label_tokens = _tokenize(normalized)
        if not (label_tokens & _DOMAIN_TOKENS):
            return True
    return False


def build_synthesis_map(
    matrix: list[dict[str, Any]],
    coverage: dict[str, Any],
    contradiction: dict[str, Any],
    verified_gaps: list[dict[str, Any]] | None = None,
    scored_gaps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    verified_gaps = verified_gaps or []
    scored_gaps = scored_gaps or []
    gap_pool = list(verified_gaps) + list(scored_gaps)

    method_counts = _count_axis(matrix, "method_family")
    task_counts = _count_axis(matrix, "tasks")
    factor_counts = _count_factor_signals(matrix)
    dataset_counts = _count_axis(matrix, "datasets")

    method_themes = _build_theme_entries("method", method_counts, contradiction, gap_pool)
    task_themes = _build_theme_entries("task", task_counts, contradiction, gap_pool)
    factor_themes = _build_theme_entries("factor", factor_counts, contradiction, gap_pool)
    application_themes = _build_theme_entries("application", dataset_counts, contradiction, gap_pool)

    axis_sizes = {
        "method": len(method_themes),
        "task": len(task_themes),
        "factor": len(factor_themes),
        "application": len(application_themes),
    }
    dominant_axis = max(axis_sizes, key=lambda key: (axis_sizes[key], sum(t["evidence_count"] for t in {
        "method": method_themes,
        "task": task_themes,
        "factor": factor_themes,
        "application": application_themes,
    }[key])))

    contradiction_count = contradiction.get("contradiction_count", 0) if isinstance(contradiction, dict) else 0
    average_gap_score = 0.0
    if scored_gaps:
        average_gap_score = round(
            sum(float(gap.get("review_worthiness", 0.0) or 0.0) for gap in scored_gaps) / len(scored_gaps),
            3,
        )

    top_themes = sorted(
        method_themes[:3] + task_themes[:3] + factor_themes[:3] + application_themes[:3],
        key=lambda item: (-item["priority_score"], item["theme_type"], item["label"].lower()),
    )[:8]

    return {
        "overview": {
            "paper_count": coverage.get("paper_count", 0),
            "matrix_row_count": len(matrix),
            "verified_gap_count": len(verified_gaps),
            "scored_gap_count": len(scored_gaps),
            "rejected_gap_count": sum(1 for gap in verified_gaps if gap.get("status") == "rejected"),
            "contradiction_count": contradiction_count,
            "dominant_axis": dominant_axis,
            "average_gap_score": average_gap_score,
            "theme_counts": axis_sizes,
            "coverage_themes": list(coverage.get("themes", [])),
        },
        "theme_axes": {
            "method": method_themes,
            "task": task_themes,
            "factor": factor_themes,
            "application": application_themes,
        },
        "top_themes": top_themes,
    }
