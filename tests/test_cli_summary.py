from __future__ import annotations

import argparse
import json
from pathlib import Path

import scripts.cli as cli


def test_cmd_run_workflow_writing_prints_bib_quality_summary(tmp_path, monkeypatch, capsys) -> None:
    gaps_path = tmp_path / "gaps.json"
    matrix_path = tmp_path / "matrix.json"
    output_dir = tmp_path / "workflow_cli"
    gaps_path.write_text(json.dumps([{"gap_id": "g1"}]), encoding="utf-8")
    matrix_path.write_text(json.dumps([{"paper_id": "p1"}]), encoding="utf-8")

    class FakeWorkflow:
        def __init__(self, output_dir, hooks):
            self.output_dir = output_dir
            self.hooks = hooks

        def run(self, **kwargs):
            return {
                "workflow": {
                    "run_id": "cli-run",
                    "artifact_dir": str(self.output_dir / "workflow"),
                    "selected_track": "audited",
                    "audit_status": "accept",
                },
                "validation_report": {"summary": {"overall_status": "pass"}},
                "bib_quality_report": {
                    "total_entries": 6,
                    "used_entry_count": 4,
                    "citation_ready_count": 5,
                    "needs_manual_review_count": 1,
                    "priority_review_count": 2,
                    "priority_level_counts": {"high": 1, "medium": 1, "low": 0},
                    "review_checklist_counts": {"authors": 1, "venue": 1},
                    "top_checklist_groups": [{"group_key": "authors", "entry_count": 1, "label": "Author Metadata", "review_focus": "Verify author names.", "completion_goal": "Restore a complete and citable author list.", "recommended_steps": ["Open the source PDF."]}],
                    "top_priority_entries": [{"paper_id": "p2", "priority_level": "high", "priority_score": 145}],
                    "recommended_action_counts": {
                        "ready": 4,
                        "manual_review": 1,
                        "complete_metadata": 1,
                    },
                },
                "bib_autofix_report": {
                    "candidate_count": 2,
                    "safe_apply_count": 1,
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

    monkeypatch.setattr(cli, "ShadowWorkflow", FakeWorkflow)

    args = argparse.Namespace(
        gaps=str(gaps_path),
        matrix=str(matrix_path),
        title="CLI Workflow Review",
        synthesis_map=None,
        organization=None,
        output_dir=str(output_dir),
    )

    cli.cmd_run_workflow_writing(args)
    payload = json.loads(capsys.readouterr().out)

    assert payload["workflow"]["selected_track"] == "audited"
    assert payload["validation"]["overall_status"] == "pass"
    assert payload["bib_quality"]["total_entries"] == 6
    assert payload["bib_quality"]["needs_manual_review_count"] == 1
    assert payload["bib_quality"]["review_checklist_counts"]["authors"] == 1
    assert payload["bib_quality"]["top_checklist_groups"][0]["group_key"] == "authors"
    assert payload["bib_quality"]["top_checklist_groups"][0]["recommended_steps"] == ["Open the source PDF."]
    assert payload["bib_autofix"]["candidate_count"] == 2
    assert payload["bib_autofix"]["applied_count"] == 1
    assert payload["bib_autofix"]["applied_review_gate_count"] == 1
    assert payload["bib_autofix"]["applied_field_counts"]["doi"] == 1
    assert payload["bib_autofix"]["review_gate_status_counts"]["approved"] == 1
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["paper_id"] == "p2"
    assert payload["bib_autofix"]["top_autofix_candidates"][0]["review_gate_status"] == "approved"
    assert payload["review_decisions"]["decision_count"] == 8
    assert payload["review_decisions"]["top_decisions"][0]["decision_id"] == "review_question_scope"
    assert payload["bib_quality"]["top_priority_entries"][0]["paper_id"] == "p2"
    assert payload["artifact_dir"].endswith("workflow")
