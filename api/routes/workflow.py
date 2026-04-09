from __future__ import annotations
from pathlib import Path
from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from scripts.run_local_review import run_local_review, _workflow_hooks
from services.writing.shadow_workflow import ShadowWorkflow

router = APIRouter(prefix="/workflow", tags=["workflow"])


def _merge_bib_autofix_payload(report: dict | None, applied: dict | None) -> dict:
    merged = dict(report or {})
    merged.update(applied or {})
    if report and "top_autofix_candidates" not in merged:
        merged["top_autofix_candidates"] = report.get("top_autofix_candidates", [])
    return merged


def _compact_priority_entries(entries: list[dict] | None) -> list[dict]:
    output = []
    for item in entries or []:
        output.append(
            {
                "paper_id": item.get("paper_id"),
                "priority_level": item.get("priority_level"),
                "priority_score": item.get("priority_score"),
                "recommended_action": item.get("recommended_action"),
                "used_in_review": item.get("used_in_review"),
                "missing_fields": item.get("missing_fields", []),
            }
        )
    return output


def _compact_checklist_groups(groups: list[dict] | None) -> list[dict]:
    output = []
    for item in groups or []:
        output.append(
            {
                "group_key": item.get("group_key"),
                "label": item.get("label"),
                "entry_count": item.get("entry_count", 0),
                "review_focus": item.get("review_focus"),
                "completion_goal": item.get("completion_goal"),
                "recommended_steps": item.get("recommended_steps", []),
            }
        )
    return output


def _bib_quality_summary(payload: dict | None) -> dict:
    payload = payload or {}
    return {
        "total_entries": payload.get("total_entries", 0),
        "used_entry_count": payload.get("used_entry_count"),
        "citation_ready_count": payload.get("citation_ready_count", 0),
        "needs_manual_review_count": payload.get("needs_manual_review_count", 0),
        "recommended_action_counts": payload.get("recommended_action_counts", {}),
        "priority_review_count": payload.get("priority_review_count", 0),
        "priority_level_counts": payload.get("priority_level_counts", {}),
        "review_checklist_counts": payload.get("review_checklist_counts", {}),
        "top_checklist_groups": _compact_checklist_groups(payload.get("top_checklist_groups", [])),
        "top_priority_entries": _compact_priority_entries(payload.get("top_priority_entries", [])),
    }


def _compact_autofix_candidates(entries: list[dict] | None) -> list[dict]:
    output = []
    for item in entries or []:
        output.append(
            {
                "paper_id": item.get("paper_id"),
                "autofix_status": item.get("autofix_status"),
                "priority_level": item.get("priority_level"),
                "priority_score": item.get("priority_score"),
                "proposed_update_fields": item.get("proposed_update_fields", []),
                "manual_follow_up_fields": item.get("manual_follow_up_fields", []),
                "review_gate_status": item.get("review_gate_status"),
                "review_gate_approved_fields": item.get("review_gate_approved_fields", []),
                "review_gate_blocked_fields": item.get("review_gate_blocked_fields", []),
            }
        )
    return output


def _bib_autofix_summary(payload: dict | None) -> dict:
    payload = payload or {}
    return {
        "candidate_count": payload.get("candidate_count", 0),
        "safe_apply_count": payload.get("safe_apply_count", 0),
        "review_then_apply_count": payload.get("review_then_apply_count", 0),
        "manual_only_count": payload.get("manual_only_count", 0),
        "review_gate_status_counts": payload.get("review_gate_status_counts", {}),
        "applied_count": payload.get("applied_count", 0),
        "applied_safe_count": payload.get("applied_safe_count", 0),
        "applied_review_gate_count": payload.get("applied_review_gate_count", 0),
        "applied_field_counts": payload.get("applied_field_counts", {}),
        "review_gate_applied_field_counts": payload.get("review_gate_applied_field_counts", {}),
        "top_autofix_candidates": _compact_autofix_candidates(payload.get("top_autofix_candidates", [])),
    }


def _review_decisions_summary(payload: dict | None) -> dict:
    payload = payload or {}
    items = payload.get("items", []) or []
    return {
        "decision_count": payload.get("decision_count", len(items)),
        "confirmed_count": payload.get("confirmed_count", 0),
        "pending_count": payload.get("pending_count", 0),
        "next_confirmation_targets": payload.get("next_confirmation_targets", []),
        "top_decisions": [
            {
                "decision_id": item.get("decision_id"),
                "label": item.get("label"),
                "status": item.get("status"),
            }
            for item in items[:3]
        ],
    }


class WorkflowWritingRequest(BaseModel):
    title: str = "ARIS-Lit Workflow Review"
    verified_gaps: list[dict]
    matrix: list[dict]
    synthesis_map: dict = Field(default_factory=dict)
    organization: dict = Field(default_factory=dict)
    output_dir: Optional[str] = None


class LocalWorkflowReviewRequest(BaseModel):
    pdf_dir: str
    title: str = "Local Literature Review"
    output_dir: Optional[str] = None
    no_compile: bool = False
    max_papers: Optional[int] = None
    timeout_seconds: int = 600


@router.post("/writing/run")
def run_workflow_writing(request: WorkflowWritingRequest) -> dict:
    output_dir = Path(request.output_dir) if request.output_dir else Path("data/generated/api_workflow_review")
    output_dir.mkdir(parents=True, exist_ok=True)
    workflow = ShadowWorkflow(output_dir=output_dir, hooks=_workflow_hooks())
    result = workflow.run(
        title=request.title,
        matrix=request.matrix,
        verified_gaps=request.verified_gaps,
        profiles=[],
        synthesis_map=request.synthesis_map,
        organization=request.organization,
    )
    return {
        "status": "error" if result.get("status") == "error" else "success",
        "workflow": result.get("workflow", {}),
        "validation": (result.get("validation_report") or {}).get("summary", {}),
        "bib_quality": _bib_quality_summary(result.get("bib_quality_report")),
        "bib_autofix": _bib_autofix_summary(
            _merge_bib_autofix_payload(
                result.get("bib_autofix_report"),
                result.get("bib_autofix_applied"),
            )
        ),
        "review_decisions": _review_decisions_summary(result.get("review_decisions")),
        "artifact_dir": str(output_dir / "workflow"),
    }


@router.post("/review/local/run")
def run_local_workflow_review(request: LocalWorkflowReviewRequest) -> dict:
    result = run_local_review(
        pdf_dir=Path(request.pdf_dir),
        title=request.title,
        output_dir=Path(request.output_dir) if request.output_dir else None,
        skip_compile=request.no_compile,
        max_papers=request.max_papers,
        timeout_seconds=request.timeout_seconds,
    )
    return {
        "status": result.get("status", "error"),
        "output_dir": result.get("output_dir"),
        "charted": result.get("charted", 0),
        "charting": result.get("charting", {}),
        "charting_strategy": result.get("charting_strategy", {}),
        "charting_reports": result.get("charting_reports", []),
        "extracted": result.get("extracted", 0),
        "extraction_strategy": result.get("extraction_strategy", {}),
        "extraction_reports": result.get("extraction_reports", []),
        "workflow": result.get("workflow", {}),
        "validation": result.get("validation", {}),
        "bib_quality": result.get("bib_quality", _bib_quality_summary(result.get("bib_quality_report"))),
        "bib_autofix": result.get("bib_autofix", _bib_autofix_summary(result.get("bib_autofix_report"))),
        "review_decisions": result.get("review_decisions", _review_decisions_summary((result.get("protocol") or {}).get("review_decisions"))),
        "prisma_scr": result.get("prisma_scr", {}),
        "artifacts": result.get("artifacts", {}),
    }
