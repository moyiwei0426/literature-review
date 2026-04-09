from __future__ import annotations

import re
from pathlib import Path
from typing import Any


_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")

_DOMAIN_GROUPS: dict[str, set[str]] = {
    "pedestrian_core": {
        "pedestrian",
        "pedestrians",
        "walker",
        "walkers",
        "walking",
        "footpath",
        "walkway",
    },
    "crossing_behavior": {
        "crossing",
        "crosswalk",
        "crosswalks",
        "jaywalking",
        "gap",
        "yield",
        "yielding",
        "compliance",
        "noncompliance",
        "violation",
        "violations",
    },
    "road_context": {
        "traffic",
        "vehicle",
        "vehicles",
        "intersection",
        "intersections",
        "midblock",
        "road",
        "roads",
        "street",
        "streets",
        "signalized",
        "signalised",
        "unsignalized",
        "unsignalised",
    },
    "attention_and_interaction": {
        "gaze",
        "attention",
        "eye",
        "tracking",
        "eyetracking",
        "driver",
        "drivers",
        "autonomous",
        "fav",
        "av",
        "ehmi",
        "interface",
    },
}

_POSITIVE_PHRASES = {
    "pedestrian crossing",
    "pedestrian-vehicle",
    "pedestrian vehicle",
    "street crossing",
    "gap acceptance",
    "red light",
    "eye tracking",
    "signalized intersection",
    "signalised intersection",
    "crossing behavior",
    "crossing behaviour",
}

_OFF_TOPIC_GROUPS: dict[str, set[str]] = {
    "occupational_safety": {
        "occupational",
        "workplace",
        "worker",
        "workers",
        "employee",
        "employees",
        "organization",
        "organizations",
        "industrial",
        "administrative",
        "injury",
        "injuries",
        "safety",
        "climate",
    }
}

_OFF_TOPIC_PHRASES = {
    "safety climate",
    "occupational injuries",
    "workplace injuries",
    "industrial organizations",
}

_WORKFLOW_ARTIFACT_PHRASES = {
    "stub charting response",
    "local development",
    "parsed paper chunks",
    "structured paper profile",
    "downstream gap analysis",
    "llm-assisted-charting",
}


def build_eligibility_report(
    *,
    title: str,
    pdf_paths: list[str | Path],
    profiles: list[Any],
) -> dict[str, Any]:
    pdf_map = {Path(path).stem: Path(path) for path in pdf_paths}
    decisions = [
        assess_profile_eligibility(
            profile,
            review_title=title,
            source_path=pdf_map.get(str(getattr(profile, "paper_id", "") or "").strip()),
        )
        for profile in profiles
    ]
    included = [item for item in decisions if item["decision"] == "included"]
    excluded = [item for item in decisions if item["decision"] == "excluded"]
    return {
        "review_title": title,
        "screening_basis": "topic_relevance_and_scope_alignment",
        "included_count": len(included),
        "excluded_count": len(excluded),
        "included_paper_ids": [item["paper_id"] for item in included],
        "excluded_paper_ids": [item["paper_id"] for item in excluded],
        "decisions": decisions,
        "excluded_records": excluded,
    }


def assess_profile_eligibility(
    profile: Any,
    *,
    review_title: str,
    source_path: str | Path | None = None,
) -> dict[str, Any]:
    paper_id = str(_profile_value(profile, "paper_id", "") or "").strip()
    profile_text = _profile_text(profile)
    text_lower = profile_text.lower()
    title_tokens = _tokenize(review_title)
    domain_hits = {name: sorted(tokens & _tokenize(profile_text)) for name, tokens in _DOMAIN_GROUPS.items()}
    off_topic_hits = {name: sorted(tokens & _tokenize(profile_text)) for name, tokens in _OFF_TOPIC_GROUPS.items()}
    positive_phrases = sorted(phrase for phrase in _POSITIVE_PHRASES if phrase in text_lower)
    off_topic_phrases = sorted(phrase for phrase in _OFF_TOPIC_PHRASES if phrase in text_lower)
    workflow_artifact_phrases = sorted(phrase for phrase in _WORKFLOW_ARTIFACT_PHRASES if phrase in text_lower)

    domain_group_count = sum(1 for hits in domain_hits.values() if hits)
    domain_term_count = sum(len(hits) for hits in domain_hits.values()) + len(positive_phrases)
    off_topic_term_count = sum(len(hits) for hits in off_topic_hits.values()) + len(off_topic_phrases)
    title_overlap = sorted(title_tokens & _tokenize(profile_text))

    include = _is_in_scope(
        domain_group_count=domain_group_count,
        domain_term_count=domain_term_count,
        off_topic_term_count=off_topic_term_count,
        positive_phrases=positive_phrases,
        workflow_artifact_phrases=workflow_artifact_phrases,
    )

    reason = (
        "Aligned with pedestrian crossing and pedestrian-vehicle interaction review scope."
        if include
        else "Excluded as out of scope because pedestrian crossing relevance is too weak relative to off-topic signals."
    )
    rationale = []
    if domain_group_count:
        rationale.append(f"matched domain groups: {', '.join(name for name, hits in domain_hits.items() if hits)}")
    if positive_phrases:
        rationale.append(f"matched phrases: {', '.join(positive_phrases[:4])}")
    if title_overlap:
        rationale.append(f"title overlap: {', '.join(title_overlap[:6])}")
    if off_topic_phrases:
        rationale.append(f"off-topic phrases: {', '.join(off_topic_phrases[:4])}")
    if workflow_artifact_phrases:
        rationale.append(f"workflow artifact phrases: {', '.join(workflow_artifact_phrases[:4])}")
    if any(off_topic_hits.values()):
        rationale.append(
            "off-topic groups: "
            + ", ".join(name for name, hits in off_topic_hits.items() if hits)
        )

    confidence = round(
        min(
            0.98,
            0.55
            + domain_group_count * 0.08
            + min(domain_term_count, 8) * 0.03
            - min(off_topic_term_count, 4) * 0.04,
        ),
        3,
    )

    return {
        "paper_id": paper_id,
        "title": str(_profile_value(profile, "title", "") or "").strip(),
        "decision": "included" if include else "excluded",
        "decision_basis": "topic_relevance",
        "reason": reason,
        "confidence": max(confidence, 0.05),
        "domain_group_count": domain_group_count,
        "domain_term_count": domain_term_count,
        "off_topic_term_count": off_topic_term_count,
        "matched_domain_terms": sorted({term for hits in domain_hits.values() for term in hits}),
        "matched_domain_groups": [name for name, hits in domain_hits.items() if hits],
        "matched_positive_phrases": positive_phrases,
        "matched_off_topic_terms": sorted({term for hits in off_topic_hits.values() for term in hits}),
        "matched_off_topic_phrases": off_topic_phrases,
        "matched_workflow_artifact_phrases": workflow_artifact_phrases,
        "rationale": rationale,
        "source_path": str(source_path) if source_path else "",
        "file_name": Path(source_path).name if source_path else f"{paper_id}.pdf",
    }


def _is_in_scope(
    *,
    domain_group_count: int,
    domain_term_count: int,
    off_topic_term_count: int,
    positive_phrases: list[str],
    workflow_artifact_phrases: list[str],
) -> bool:
    if workflow_artifact_phrases:
        return False
    if positive_phrases and domain_group_count >= 2:
        return True
    if domain_group_count >= 2 and domain_term_count >= 3:
        return True
    if domain_group_count >= 3:
        return True
    if domain_term_count >= 5 and off_topic_term_count == 0:
        return True
    return False


def _profile_text(profile: Any) -> str:
    parts: list[str] = [
        str(_profile_value(profile, "paper_id", "") or ""),
        str(_profile_value(profile, "title", "") or ""),
        str(_profile_value(profile, "research_problem", "") or ""),
        str(_profile_value(profile, "method_summary", "") or ""),
        str(_profile_value(profile, "notes", "") or ""),
    ]
    for field in ("tasks", "datasets", "metrics", "method_family"):
        parts.extend(_iterable_text(_profile_value(profile, field, [])))
    for claim in _profile_value(profile, "main_claims", []) or []:
        if isinstance(claim, dict):
            parts.append(str(claim.get("claim_text", "") or ""))
        else:
            parts.append(str(getattr(claim, "claim_text", "") or ""))
    return "\n".join(part for part in parts if part and part.strip())


def _iterable_text(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if value is None:
        return []
    return [str(value)]


def _profile_value(profile: Any, key: str, default: Any = None) -> Any:
    if isinstance(profile, dict):
        return profile.get(key, default)
    return getattr(profile, key, default)


def _tokenize(value: Any) -> set[str]:
    return set(_WORD_RE.findall(str(value or "").lower().replace("e_hmi", "ehmi")))
