from __future__ import annotations

from typing import Any


def select_best_version(
    safe_track: dict[str, Any],
    polished_track: dict[str, Any] | None = None,
    audited_track: dict[str, Any] | None = None,
) -> dict[str, Any]:
    polished_track = polished_track or {}
    audited_track = audited_track or {}
    safe_scorecard = _build_scorecard(safe_track, name="safe")
    polished_scorecard = _build_scorecard(polished_track, name="polished")
    audited_scorecard = _build_scorecard(audited_track, name="audited")

    polished_available = bool(polished_track.get("sections"))
    audited_available = bool(audited_track.get("sections"))
    audited_recommended_track = _normalize_track_name(
        audited_track.get("audit_report", {}).get("recommended_track")
        if isinstance(audited_track.get("audit_report"), dict)
        else None
    )
    polished_guard_failed = polished_scorecard["hard_risk"] > 0
    audited_guard_failed = (
        audited_scorecard["hard_risk"] > 0
        or audited_scorecard["signals"].get("audit_reject", 0) > 0
        or audited_recommended_track in {"safe", "polished"}
    )
    quality_gain = polished_scorecard["quality_score"] - safe_scorecard["quality_score"]
    risk_delta = polished_scorecard["risk_score"] - safe_scorecard["risk_score"]
    audited_quality_gain = audited_scorecard["quality_score"] - safe_scorecard["quality_score"]
    audited_risk_delta = audited_scorecard["risk_score"] - safe_scorecard["risk_score"]

    selected = "safe"
    reason = "safe_default"
    if audited_available and audited_recommended_track == "audited" and not audited_guard_failed and audited_quality_gain >= 0 and audited_risk_delta <= 1:
        selected = "audited"
        reason = "audited_quality_gain_within_risk_budget"
    elif polished_available:
        if audited_recommended_track == "polished" and not polished_guard_failed:
            selected = "polished"
            reason = "auditor_recommended_polished"
        elif polished_guard_failed:
            selected = "safe"
            reason = "safe_due_to_hard_risk"
        elif quality_gain >= 0 and risk_delta <= 1:
            selected = "polished"
            reason = "polished_quality_gain_within_risk_budget"
        elif quality_gain >= 3 and risk_delta <= 3:
            selected = "polished"
            reason = "polished_quality_gain_offsets_minor_risk"
        else:
            selected = "safe"
            reason = "safe_more_reliable_after_quality_risk_tradeoff"

    if selected == "polished":
        chosen = polished_track
    elif selected == "audited":
        chosen = audited_track
    else:
        chosen = safe_track
    return {
        "selected_track": selected,
        "selected_sections": chosen.get("sections", []),
        "selection_report": {
            "safe_score": safe_scorecard["composite_score"],
            "polished_score": polished_scorecard["composite_score"],
            "quality_gain": quality_gain,
            "risk_delta": risk_delta,
            "audited_quality_gain": audited_quality_gain,
            "audited_risk_delta": audited_risk_delta,
            "reason": reason,
            "safe": safe_scorecard,
            "polished": polished_scorecard,
            "audited": audited_scorecard,
        },
    }


def _build_scorecard(track: dict[str, Any], *, name: str) -> dict[str, Any]:
    if not track:
        return {
            "name": name,
            "composite_score": -(10**6),
            "quality_score": -(10**6),
            "risk_score": 10**6,
            "hard_risk": 1,
            "signals": {},
        }

    section_report = track.get("section_validation", {}) if isinstance(track.get("section_validation"), dict) else {}
    para_report = track.get("paragraph_validation", {}) if isinstance(track.get("paragraph_validation"), dict) else {}
    metrics = track.get("metrics", {}) if isinstance(track.get("metrics"), dict) else {}
    sections = track.get("sections", []) if isinstance(track.get("sections"), list) else []
    audit_report = track.get("audit_report", {}) if isinstance(track.get("audit_report"), dict) else {}

    section_findings = int(section_report.get("summary", {}).get("finding_count", 0) or 0)
    paragraph_findings = int(para_report.get("summary", {}).get("finding_count", 0) or 0)
    section_status = str(section_report.get("status") or "")
    paragraph_status = str(para_report.get("status") or "")
    extended_findings = section_report.get("extended_findings", []) if isinstance(section_report.get("extended_findings"), list) else []
    para_findings = para_report.get("findings", []) if isinstance(para_report.get("findings"), list) else []
    audit_status = str(audit_report.get("status") or "")
    audit_hard_blocks = audit_report.get("hard_blocks", []) if isinstance(audit_report.get("hard_blocks"), list) else []
    audit_recommended_track = _normalize_track_name(audit_report.get("recommended_track"))

    signals = {
        "section_status_bonus": {"pass": 24, "warn": 12, "fail": 0}.get(section_status, 0),
        "paragraph_status_bonus": {"pass": 12, "warn": 6, "fail": 0}.get(paragraph_status, 0),
        "quality_notes": _count_quality_notes(sections),
        "high_value_polish": _count_high_value_polish(sections),
        "section_count": len(sections),
        "section_findings": section_findings,
        "paragraph_findings": paragraph_findings,
        "citation_outside_bundle": _count_findings(para_findings, "citation_outside_bundle"),
        "insufficient_citations": _count_findings(para_findings, "insufficient_citations"),
        "polish_guard_failed": _count_findings(para_findings, "polish_guard_failed"),
        "missing_structured_paragraphs": _count_findings(extended_findings, "missing_structured_paragraphs"),
        "citation_retention_penalty": int(metrics.get("citation_retention_penalty", 0) or 0),
        "unsupported_assertion_penalty": int(metrics.get("unsupported_assertion_penalty", 0) or 0),
        "role_drift_penalty": int(metrics.get("role_drift_penalty", 0) or 0),
        "overstatement_penalty": int(metrics.get("overstatement_penalty", 0) or 0),
        "audit_accept_bonus": 8 if audit_status == "accept" else 0,
        "audit_reject": 1 if audit_status == "reject" else 0,
        "audit_hard_blocks": len(audit_hard_blocks),
        "audit_track_mismatch": 1 if audit_recommended_track and audit_recommended_track != name else 0,
    }

    quality_score = (
        signals["section_status_bonus"]
        + signals["paragraph_status_bonus"]
        + signals["quality_notes"]
        + signals["high_value_polish"] * 2
        + min(len(sections), 8)
        + signals["audit_accept_bonus"]
        - section_findings
        - paragraph_findings
    )
    risk_score = (
        signals["citation_outside_bundle"] * 8
        + signals["insufficient_citations"] * 5
        + signals["polish_guard_failed"] * 4
        + signals["missing_structured_paragraphs"] * 6
        + signals["citation_retention_penalty"] * 8
        + signals["unsupported_assertion_penalty"] * 7
        + signals["role_drift_penalty"] * 5
        + signals["overstatement_penalty"] * 4
        + signals["audit_hard_blocks"] * 12
        + signals["audit_track_mismatch"] * 3
        + signals["audit_reject"] * 15
        + (12 if section_status == "fail" else 0)
        + (8 if paragraph_status == "fail" else 0)
    )
    hard_risk = (
        signals["citation_outside_bundle"]
        + signals["citation_retention_penalty"]
        + signals["unsupported_assertion_penalty"]
        + signals["role_drift_penalty"]
        + signals["audit_hard_blocks"]
        + signals["audit_reject"]
    )
    composite_score = quality_score - risk_score

    return {
        "name": name,
        "composite_score": composite_score,
        "quality_score": quality_score,
        "risk_score": risk_score,
        "hard_risk": hard_risk,
        "signals": signals,
    }


def _count_findings(findings: list[dict[str, Any]], code: str) -> int:
    return len([finding for finding in findings if str(finding.get("code") or "") == code])


def _count_quality_notes(sections: list[dict[str, Any]]) -> int:
    count = 0
    for section in sections:
        paragraphs = section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
        for paragraph in paragraphs:
            notes = paragraph.get("quality_notes", []) if isinstance(paragraph.get("quality_notes"), list) else []
            count += len(notes)
    return count


def _count_high_value_polish(sections: list[dict[str, Any]]) -> int:
    high_value_moves = {"synthesis", "comparison", "contradiction", "gap", "conclusion"}
    count = 0
    for section in sections:
        paragraphs = section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
        for paragraph in paragraphs:
            if paragraph.get("track") == "polished" and str(paragraph.get("move_type") or "").lower() in high_value_moves:
                count += 1
    return count


def _normalize_track_name(value: Any) -> str:
    if isinstance(value, str):
        candidate = value.strip().lower()
        if candidate in {"safe", "polished", "audited"}:
            return candidate
    return ""
