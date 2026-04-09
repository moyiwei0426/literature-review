from __future__ import annotations

from fastapi.testclient import TestClient

import api.routes.workflow as workflow_route
from api.main import app


def test_workflow_writing_endpoint_returns_workflow_summary(tmp_path, monkeypatch) -> None:
    class FakeWorkflow:
        def __init__(self, output_dir, hooks):
            self.output_dir = output_dir
            self.hooks = hooks

        def run(self, **kwargs):
            return {
                "workflow": {
                    "run_id": "api-run",
                    "artifact_dir": str(self.output_dir / "workflow"),
                    "role_model_map": {"executor": "claude-3-5-sonnet"},
                    "debate_summary": {"section_count": 1},
                    "selected_track": "polished",
                    "audit_status": "accept",
                },
                "validation_report": {"summary": {"overall_status": "pass"}},
                "bib_quality_report": {
                    "total_entries": 3,
                    "used_entry_count": 2,
                    "citation_ready_count": 2,
                    "needs_manual_review_count": 1,
                    "priority_review_count": 1,
                    "priority_level_counts": {"high": 1, "medium": 0, "low": 0},
                    "review_checklist_counts": {"authors": 1},
                    "top_checklist_groups": [{"group_key": "authors", "entry_count": 1, "label": "Author Metadata", "review_focus": "Verify author names.", "completion_goal": "Restore a complete and citable author list.", "recommended_steps": ["Open the source PDF."]}],
                    "top_priority_entries": [{"paper_id": "p2", "priority_level": "high", "priority_score": 145}],
                    "recommended_action_counts": {"ready": 2, "manual_review": 1, "complete_metadata": 0},
                },
                "bib_autofix_report": {
                    "candidate_count": 1,
                    "safe_apply_count": 0,
                    "review_then_apply_count": 1,
                    "manual_only_count": 0,
                    "review_gate_status_counts": {"approved": 1, "partial": 0, "blocked": 0},
                    "top_autofix_candidates": [
                        {
                            "paper_id": "p2",
                            "autofix_status": "review_then_apply",
                            "priority_level": "high",
                            "priority_score": 145,
                            "proposed_update_fields": ["doi"],
                            "manual_follow_up_fields": ["authors"],
                            "review_gate_status": "approved",
                            "review_gate_approved_fields": ["doi"],
                            "review_gate_blocked_fields": [],
                        }
                    ],
                },
                "bib_autofix_applied": {
                    "applied_count": 1,
                    "applied_safe_count": 0,
                    "applied_review_gate_count": 1,
                    "applied_field_counts": {"doi": 1},
                    "review_gate_applied_field_counts": {"doi": 1},
                },
                "review_decisions": {
                    "decision_count": 8,
                    "confirmed_count": 8,
                    "pending_count": 0,
                    "next_confirmation_targets": [],
                    "items": [
                        {"decision_id": "review_question_scope", "label": "Review Question and Scope", "status": "project_default"},
                        {"decision_id": "eligibility_boundaries", "label": "Eligibility Boundaries", "status": "project_default"},
                        {"decision_id": "source_type_policy", "label": "Source Type Policy", "status": "project_default"},
                    ],
                },
            }

    monkeypatch.setattr(workflow_route, "ShadowWorkflow", FakeWorkflow)

    client = TestClient(app)
    response = client.post(
        "/workflow/writing/run",
        json={
            "title": "API Workflow Review",
            "verified_gaps": [{"gap_id": "g1"}],
            "matrix": [{"paper_id": "p1"}],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["workflow"]["selected_track"] == "polished"
    assert payload["validation"]["overall_status"] == "pass"
    assert payload["bib_quality"]["total_entries"] == 3
    assert payload["bib_quality"]["needs_manual_review_count"] == 1
    assert payload["bib_quality"]["review_checklist_counts"]["authors"] == 1
    assert payload["bib_quality"]["top_checklist_groups"][0]["group_key"] == "authors"
    assert payload["bib_quality"]["top_checklist_groups"][0]["recommended_steps"] == ["Open the source PDF."]
    assert payload["bib_autofix"]["candidate_count"] == 1
    assert payload["bib_autofix"]["review_gate_status_counts"]["approved"] == 1
    assert payload["bib_autofix"]["applied_count"] == 1
    assert payload["bib_autofix"]["applied_review_gate_count"] == 1
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["paper_id"] == "p2"
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["review_gate_status"] == "approved"
    assert payload["review_decisions"]["decision_count"] == 8
    assert payload["review_decisions"]["top_decisions"][0]["decision_id"] == "review_question_scope"
    assert payload["bib_quality"]["top_priority_entries"][0]["paper_id"] == "p2"


def test_local_workflow_review_endpoint_returns_local_review_summary(monkeypatch) -> None:
    monkeypatch.setattr(
        workflow_route,
        "run_local_review",
        lambda **kwargs: {
            "status": "success",
            "output_dir": "data/generated/local_review",
            "charted": 1,
            "charting": {"study_count": 1, "data_items": ["paper_id"], "mode": "single_reviewer_with_model_assist"},
            "charting_strategy": {"mode": "live", "study_count": 1, "fallback_study_count": 0},
            "charting_reports": [{"provider": "anthropic"}],
            "extracted": 1,
            "extraction_strategy": {"mode": "live", "paper_count": 1, "fallback_paper_count": 0},
            "extraction_reports": [{"provider": "anthropic"}],
            "workflow": {"selected_track": "safe", "audit_status": "accept"},
            "validation": {"overall_status": "pass"},
            "bib_quality": {
                "total_entries": 4,
                "used_entry_count": 3,
                "citation_ready_count": 3,
                "needs_manual_review_count": 1,
                "priority_review_count": 2,
                "priority_level_counts": {"high": 1, "medium": 1, "low": 0},
                "review_checklist_counts": {"authors": 1, "venue": 1},
                "top_checklist_groups": [{"group_key": "authors", "entry_count": 1, "label": "Author Metadata", "review_focus": "Verify author names.", "completion_goal": "Restore a complete and citable author list.", "recommended_steps": ["Open the source PDF."]}],
                "top_priority_entries": [{"paper_id": "p3", "priority_level": "high", "priority_score": 132}],
                "recommended_action_counts": {"ready": 2, "manual_review": 1, "complete_metadata": 1},
            },
            "bib_autofix": {
                "candidate_count": 2,
                "safe_apply_count": 1,
                "review_then_apply_count": 1,
                "manual_only_count": 0,
                "review_gate_status_counts": {"approved": 1, "partial": 0, "blocked": 0},
                "applied_count": 1,
                "applied_safe_count": 0,
                "applied_review_gate_count": 1,
                "applied_field_counts": {"doi": 1},
                "review_gate_applied_field_counts": {"doi": 1},
                "top_autofix_candidates": [
                    {
                        "paper_id": "p3",
                        "autofix_status": "review_then_apply",
                        "priority_level": "high",
                        "priority_score": 132,
                        "proposed_update_fields": ["doi"],
                        "manual_follow_up_fields": ["authors"],
                        "review_gate_status": "approved",
                        "review_gate_approved_fields": ["doi"],
                        "review_gate_blocked_fields": [],
                    }
                ],
            },
            "prisma_scr": {"core_items": {"total": 20}},
            "review_decisions": {
                "decision_count": 8,
                "confirmed_count": 8,
                "pending_count": 0,
                "next_confirmation_targets": [],
                "top_decisions": [{"decision_id": "review_question_scope", "label": "Review Question and Scope", "status": "project_default"}],
            },
            "artifacts": {"summary.json": {"exists": True}},
        },
    )

    client = TestClient(app)
    response = client.post(
        "/workflow/review/local/run",
        json={
            "pdf_dir": "data/manual_uploads",
            "title": "Local API Review",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "success"
    assert payload["charted"] == 1
    assert payload["charting"]["study_count"] == 1
    assert payload["charting_strategy"]["mode"] == "live"
    assert payload["extracted"] == 1
    assert payload["bib_quality"]["total_entries"] == 4
    assert payload["bib_quality"]["recommended_action_counts"]["manual_review"] == 1
    assert payload["bib_quality"]["review_checklist_counts"]["authors"] == 1
    assert payload["bib_quality"]["top_checklist_groups"][0]["group_key"] == "authors"
    assert payload["bib_quality"]["top_checklist_groups"][0]["recommended_steps"] == ["Open the source PDF."]
    assert payload["bib_autofix"]["candidate_count"] == 2
    assert payload["bib_autofix"]["applied_count"] == 1
    assert payload["bib_autofix"]["applied_review_gate_count"] == 1
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["paper_id"] == "p3"
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["review_gate_status"] == "approved"
    assert payload["review_decisions"]["decision_count"] == 8
    assert payload["bib_quality"]["top_priority_entries"][0]["paper_id"] == "p3"
    assert payload["prisma_scr"]["core_items"]["total"] == 20
    assert payload["workflow"]["selected_track"] == "safe"
    assert payload["artifacts"]["summary.json"]["exists"] is True
