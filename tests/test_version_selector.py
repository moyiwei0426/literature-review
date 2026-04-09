from __future__ import annotations

from services.writing.version_selector import select_best_version


def _track(name: str, *, sections: list[dict] | None = None, audit_report: dict | None = None) -> dict:
    return {
        "name": name,
        "sections": sections or [{"section_id": "sec-1", "paragraphs": []}],
        "paragraph_validation": {"status": "pass", "summary": {"finding_count": 0}, "findings": []},
        "section_validation": {"status": "pass", "summary": {"finding_count": 0}, "extended_findings": []},
        "metrics": {
            "citation_retention_penalty": 0,
            "unsupported_assertion_penalty": 0,
            "role_drift_penalty": 0,
            "overstatement_penalty": 0,
        },
        "audit_report": audit_report or {},
    }


def test_selector_does_not_pick_audited_when_audit_rejects() -> None:
    safe = _track("safe")
    polished = _track("polished")
    audited = _track(
        "audited",
        audit_report={
            "status": "reject",
            "hard_blocks": ["global inconsistency"],
            "recommended_track": "safe",
        },
    )

    result = select_best_version(safe, polished, audited)

    assert result["selected_track"] != "audited"
    assert result["selection_report"]["reason"] != "audited_quality_gain_within_risk_budget"


def test_selector_can_pick_audited_when_audit_accepts() -> None:
    safe = _track("safe")
    polished = _track("polished")
    audited = _track(
        "audited",
        audit_report={
            "status": "accept",
            "hard_blocks": [],
            "recommended_track": "audited",
        },
    )

    result = select_best_version(safe, polished, audited)

    assert result["selected_track"] == "audited"


def test_selector_respects_auditor_recommended_polished_even_when_audit_accepts() -> None:
    safe = _track("safe")
    polished = _track("polished")
    audited = _track(
        "audited",
        audit_report={
            "status": "accept",
            "hard_blocks": [],
            "recommended_track": "polished",
        },
    )

    result = select_best_version(safe, polished, audited)

    assert result["selected_track"] == "polished"
    assert result["selection_report"]["reason"] == "auditor_recommended_polished"
