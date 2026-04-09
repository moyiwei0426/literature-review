from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


RevisionScope = Literal["global_plan", "section_plan", "paragraph_plan", "draft_text", "style_only", "none"]


class DebateIssue(BaseModel):
    issue_type: str = ""
    message: str = ""
    severity: str = "warning"
    evidence_refs: list[str] = Field(default_factory=list)
    must_fix: bool = False
    affected_ids: list[str] = Field(default_factory=list)


class DebateDecision(BaseModel):
    status: str = "accept"
    severity: str = "info"
    confidence: float = 0.0
    revision_scope: RevisionScope = "none"
    affected_ids: list[str] = Field(default_factory=list)
    issues: list[DebateIssue] = Field(default_factory=list)
    accepted_points: list[str] = Field(default_factory=list)
    rejected_points: list[str] = Field(default_factory=list)
    reason: str = ""


class DebateRound(BaseModel):
    round_id: str
    stage: str
    target_level: str
    target_ids: list[str] = Field(default_factory=list)
    executor_output: dict[str, Any] = Field(default_factory=dict)
    critic_output: dict[str, Any] = Field(default_factory=dict)
    auditor_output: DebateDecision = Field(default_factory=DebateDecision)
    cache_key: str | None = None
    used_cache: bool = False


class GlobalPlan(BaseModel):
    thesis: str = ""
    research_questions: list[str] = Field(default_factory=list)
    section_order: list[dict[str, Any]] = Field(default_factory=list)
    logic_chain: list[str] = Field(default_factory=list)
    global_risks: list[str] = Field(default_factory=list)
    must_cover_gaps: list[str] = Field(default_factory=list)
    forbidden_claims: list[str] = Field(default_factory=list)


class SectionPlanDecision(BaseModel):
    section_id: str
    decision: DebateDecision = Field(default_factory=DebateDecision)
    section_plan: dict[str, Any] = Field(default_factory=dict)


class ParagraphPlanDecision(BaseModel):
    section_id: str
    paragraph_plan: dict[str, Any] = Field(default_factory=dict)
    decision: DebateDecision = Field(default_factory=DebateDecision)


class WorkflowAuditReport(BaseModel):
    status: str = "accept"
    severity: str = "info"
    confidence: float = 0.0
    revision_scope: RevisionScope = "none"
    affected_ids: list[str] = Field(default_factory=list)
    issues: list[DebateIssue] = Field(default_factory=list)
    accepted_points: list[str] = Field(default_factory=list)
    rejected_points: list[str] = Field(default_factory=list)
    reason: str = ""
    hard_blocks: list[str] = Field(default_factory=list)
    acceptable_risks: list[str] = Field(default_factory=list)
    recommended_track: str = "safe"


class WorkflowRunSummary(BaseModel):
    run_id: str
    artifact_dir: str
    role_model_map: dict[str, str] = Field(default_factory=dict)
    debate_summary: dict[str, Any] = Field(default_factory=dict)
    selected_track: str = "safe"
    audit_status: str = "accept"
