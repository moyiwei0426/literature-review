from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

import httpx

from core.models import (
    DebateDecision,
    DebateIssue,
    DebateRound,
    Draft,
    DraftTrack,
    GlobalPlan,
    WorkflowAuditReport,
    WorkflowRunSummary,
)
from services.llm.router import LLMRouter
from services.bib.bib_manager import apply_bib_autofix, build_bib_autofix_report, build_bib_quality_report, build_bib_review_queue_artifact
from services.review.prisma_scr_validator import validate_prisma_scr
from services.writing.debate_artifacts import DebateArtifacts
from services.writing.shadow_reviewer import ShadowReviewer
from services.writing.version_selector import select_best_version


PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPTS_DIR = PROJECT_ROOT / "prompts" / "workflow"


class WorkflowStageError(RuntimeError):
    def __init__(self, stage: str, message: str, *, payload: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.stage = stage
        self.payload = payload or {}


class ShadowWorkflow:
    def __init__(
        self,
        *,
        output_dir: Path,
        hooks: dict[str, Callable[..., Any]],
        router: LLMRouter | None = None,
        max_rounds: int = 3,
    ) -> None:
        self.output_dir = output_dir
        self.workflow_dir = output_dir / "workflow"
        self.workflow_dir.mkdir(parents=True, exist_ok=True)
        self.artifacts = DebateArtifacts(self.workflow_dir)
        self.hooks = hooks
        self.router = router or LLMRouter()
        self.max_rounds = max_rounds
        self.degraded_stages: list[dict[str, Any]] = []
        reviewer_cls = self.hooks.get("shadow_reviewer") or ShadowReviewer
        self.shadow = reviewer_cls(max_rounds=max_rounds, strict=False)

    def run(
        self,
        *,
        title: str,
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        profiles: list[Any] | None = None,
        synthesis_map: dict[str, Any] | None = None,
        organization: dict[str, Any] | None = None,
        protocol: dict[str, Any] | None = None,
        search_metadata: dict[str, Any] | None = None,
        screening_metadata: dict[str, Any] | None = None,
        funding: dict[str, Any] | None = None,
        critical_appraisal: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        profiles = profiles or []
        synthesis_map = synthesis_map or {}
        organization = organization or {}
        protocol = protocol or {}
        search_metadata = search_metadata or {}
        screening_metadata = screening_metadata or {}
        funding = funding or {}
        critical_appraisal = critical_appraisal or {}
        self.degraded_stages = []
        role_model_map = self.router.role_model_map()
        self.artifacts.write_json("role_map.json", role_model_map)

        try:
            outline = self._build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
            global_plan, global_rounds, outline = self._run_global_plan_debate(
                title=title,
                outline=outline,
                matrix=matrix,
                verified_gaps=verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
            )
            self.artifacts.write_json("global_plan.json", global_plan.model_dump())

            section_plans, section_rounds = self._run_section_plan_debates(
                outline=outline,
                matrix=matrix,
                verified_gaps=verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
            )
            self.artifacts.write_json("section_plans.json", section_plans)

            paragraph_plans, paragraph_rounds = self._run_paragraph_plan_debates(
                section_plans=section_plans,
                matrix=matrix,
                verified_gaps=verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
            )
            self.artifacts.write_json("paragraph_plans.json", paragraph_plans)

            locked_evidence = self._lock_evidence(paragraph_plans)
            self.artifacts.write_json("locked_evidence.json", locked_evidence)

            sections = self._run_section_drafting(
                outline=outline,
                section_plans=section_plans,
                paragraph_plans=paragraph_plans,
                matrix=matrix,
                verified_gaps=verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
            )
            reviewed_sections, shadow_report = self._run_section_review(
                sections=sections,
                outline=outline,
                matrix=matrix,
            )
            safe_sections = self.hooks["ground_citations"](reviewed_sections, matrix)
            safe_sections = self._enforce_locked_evidence(safe_sections, locked_evidence)
            safe_paragraph_validation = self.hooks["validate_paragraphs"](safe_sections, strict=False)
            safe_section_validation = self.hooks["validate_section_tracks"](
                outline,
                section_plans,
                paragraph_plans,
                safe_sections,
                strict=False,
                track="safe",
            )

            polished_sections = self._run_style_polish(safe_sections, locked_evidence)
            polished_paragraph_validation = self.hooks["validate_paragraphs"](polished_sections, strict=True)
            polished_section_validation = self.hooks["validate_section_tracks"](
                outline,
                section_plans,
                paragraph_plans,
                polished_sections,
                strict=True,
                track="polished",
            )

            safe_metrics = self._quality_metrics(safe_sections)
            polished_metrics = self._quality_metrics(polished_sections)
            audit_report = self._run_final_audit(
                title=title,
                outline=outline,
                safe_sections=safe_sections,
                polished_sections=polished_sections,
                matrix=matrix,
                verified_gaps=verified_gaps,
            )
            self.artifacts.write_json("audit_report.json", audit_report.model_dump())

            audited_track = {
                "name": "audited",
                "sections": polished_sections if audit_report.recommended_track in {"polished", "audited"} else safe_sections,
                "paragraph_validation": polished_paragraph_validation if audit_report.recommended_track in {"polished", "audited"} else safe_paragraph_validation,
                "section_validation": polished_section_validation if audit_report.recommended_track in {"polished", "audited"} else safe_section_validation,
                "metrics": polished_metrics if audit_report.recommended_track in {"polished", "audited"} else safe_metrics,
                "audit_report": audit_report.model_dump(),
            }
            selection = select_best_version(
                {"name": "safe", "sections": safe_sections, "paragraph_validation": safe_paragraph_validation, "section_validation": safe_section_validation, "metrics": safe_metrics},
                {"name": "polished", "sections": polished_sections, "paragraph_validation": polished_paragraph_validation, "section_validation": polished_section_validation, "metrics": polished_metrics},
                audited_track,
            )
            self.artifacts.write_json("selection_report.json", selection.get("selection_report", {}))
            final_sections = selection["selected_sections"]

            validation_report = self.hooks["validate_review_writing"](
                outline=outline,
                section_plans=section_plans,
                paragraph_plans=paragraph_plans,
                drafted_sections=reviewed_sections,
                grounded_sections=safe_sections,
                rewritten_sections=final_sections,
                verified_gaps=verified_gaps,
            )
            output_payload = self._build_output_payload(
                title=title,
                matrix=matrix,
                profiles=profiles,
                verified_gaps=verified_gaps,
                synthesis_map=synthesis_map,
                organization=organization,
                outline=outline,
                section_plans=section_plans,
                paragraph_plans=paragraph_plans,
                reviewed_sections=reviewed_sections,
                safe_sections=safe_sections,
                polished_sections=polished_sections,
                final_sections=final_sections,
                validation_report=validation_report,
                selection=selection,
                audit_report=audit_report,
                role_model_map=role_model_map,
                locked_evidence=locked_evidence,
                global_rounds=global_rounds,
                section_rounds=section_rounds,
                paragraph_rounds=paragraph_rounds,
                shadow_report=shadow_report,
                safe_metrics=safe_metrics,
                polished_metrics=polished_metrics,
                protocol=protocol,
                search_metadata=search_metadata,
                screening_metadata=screening_metadata,
                funding=funding,
                critical_appraisal=critical_appraisal,
            )
            return output_payload
        except WorkflowStageError as exc:
            error_payload = {
                "status": "error",
                "stage": exc.stage,
                "message": str(exc),
                "payload": exc.payload,
                "degraded_stages": list(self.degraded_stages),
            }
            self.artifacts.write_json("workflow_error.json", error_payload)
            return error_payload

    def _build_outline(
        self,
        verified_gaps: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        *,
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> list[dict[str, Any]]:
        return self.hooks["build_outline"](verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)

    def _run_global_plan_debate(
        self,
        *,
        title: str,
        outline: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> tuple[GlobalPlan, list[DebateRound], list[dict[str, Any]]]:
        payload = {
            "title": title,
            "outline": outline,
            "matrix_sample": matrix[:15],
            "verified_gaps": verified_gaps[:10],
            "synthesis_map": synthesis_map,
            "organization": organization,
        }
        prompt = PROMPTS_DIR.joinpath("global_plan_system.txt").read_text(encoding="utf-8")
        response, _ = self._call_role_json_with_fallback(
            stage="global_plan",
            primary_role="executor",
            fallback_roles=("critic", "stylist"),
            prompt=prompt,
            payload=payload,
        )
        try:
            content = response.content if isinstance(getattr(response, "content", None), dict) else {}
            global_plan = self._fallback_global_plan(outline, verified_gaps, title)
            for key in ("thesis", "research_questions", "section_order", "logic_chain", "global_risks", "must_cover_gaps", "forbidden_claims"):
                if key in content:
                    setattr(global_plan, key, content[key])
            global_plan = self._normalize_global_plan(global_plan, outline, verified_gaps, title)
        except Exception as exc:
            if response is not None and not self._allow_stub_fallback() and not self._is_degradable_llm_failure(exc):
                raise WorkflowStageError("global_plan", str(exc), payload=payload)
            global_plan = self._fallback_global_plan(outline, verified_gaps, title)
        decision = self.shadow.critique(
            target_level="global_plan",
            target_ids=[item.get("section_id", "") for item in outline if item.get("section_id")],
            payload={"global_plan": global_plan.model_dump(), **payload},
            adjudicator_role="auditor",
        )
        if decision.revision_scope == "global_plan":
            global_plan = self._repair_global_plan(global_plan, outline, verified_gaps, title)
        round_item = DebateRound(
            round_id="global-plan-1",
            stage="global_plan",
            target_level="global_plan",
            target_ids=[item.get("section_id", "") for item in outline if item.get("section_id")],
            executor_output=global_plan.model_dump(),
            critic_output=payload,
            auditor_output=decision,
        )
        self.artifacts.write_debate_round("global_round_1.json", round_item.model_dump())
        return global_plan, [round_item], self._apply_global_plan_to_outline(outline, global_plan)

    def _run_section_plan_debates(
        self,
        *,
        outline: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[DebateRound]]:
        section_plans = self.hooks["build_section_plans"](
            outline,
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
        rounds: list[DebateRound] = []
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(section_plans)))) as pool:
            futures = [pool.submit(self._debate_section_plan, section_plan, matrix, verified_gaps) for section_plan in section_plans]
            results = [future.result() for future in futures]
        plan_map = {result[0]["section_id"]: result[0] for result in results}
        for _, round_item in results:
            rounds.append(round_item)
            self.artifacts.write_debate_round(f"section_{round_item.target_ids[0]}_round_1.json", round_item.model_dump())
        ordered = [plan_map.get(section_plan.get("section_id", ""), section_plan) for section_plan in section_plans]
        return ordered, rounds

    def _run_paragraph_plan_debates(
        self,
        *,
        section_plans: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> tuple[list[dict[str, Any]], list[DebateRound]]:
        paragraph_plans = self.hooks["build_paragraph_plans"](
            section_plans,
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
        rounds: list[DebateRound] = []
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(paragraph_plans)))) as pool:
            futures = [pool.submit(self._debate_paragraph_plan, paragraph_plan, matrix, verified_gaps) for paragraph_plan in paragraph_plans]
            results = [future.result() for future in futures]
        plan_map = {result[0]["section_id"]: result[0] for result in results}
        for _, round_item in results:
            rounds.append(round_item)
            self.artifacts.write_debate_round(f"paragraph_{round_item.target_ids[0]}_round_1.json", round_item.model_dump())
        ordered = [plan_map.get(plan.get("section_id", ""), plan) for plan in paragraph_plans]
        return ordered, rounds

    def _run_section_drafting(
        self,
        *,
        outline: list[dict[str, Any]],
        section_plans: list[dict[str, Any]],
        paragraph_plans: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> list[dict[str, Any]]:
        section_plan_map = {item.get("section_id", ""): item for item in section_plans}
        paragraph_plan_map = {item.get("section_id", ""): item for item in paragraph_plans}
        with ThreadPoolExecutor(max_workers=max(1, min(8, len(outline)))) as pool:
            futures = [
                pool.submit(
                    self._draft_single_section,
                    item,
                    section_plan_map.get(item.get("section_id", "")),
                    paragraph_plan_map.get(item.get("section_id", "")),
                    matrix,
                    verified_gaps,
                    synthesis_map,
                    organization,
                )
                for item in outline
            ]
            sections = [future.result() for future in futures]
        return sections

    def _run_section_review(
        self,
        *,
        sections: list[dict[str, Any]],
        outline: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], Any]:
        report = self.shadow.review(sections, matrix, outline=outline)
        return report.final_sections if report.final_sections else sections, report

    def _run_style_polish(self, safe_sections: list[dict[str, Any]], locked_evidence: dict[str, Any]) -> list[dict[str, Any]]:
        stylist_llm = None
        try:
            stylist_llm = self.router.build_adapter("stylist")
        except Exception as exc:
            if self._allow_stub_fallback() or self._is_degradable_llm_failure(exc):
                self._record_stage_degradation(
                    stage="style_polish",
                    degradation_mode="rule_based_fallback",
                    attempted_roles=["stylist"],
                    failed_role="stylist",
                    applied_role=None,
                    error=exc,
                    failures=[{"role": "stylist", "error_type": type(exc).__name__, "message": self._exception_message(exc)}],
                )
            else:
                raise WorkflowStageError("style_polish", self._exception_message(exc), payload={"section_count": len(safe_sections)}) from exc
        polished = self.hooks["rewrite_style"](safe_sections, track="polished", llm=stylist_llm)
        return self._enforce_locked_evidence(polished, locked_evidence)

    def _run_final_audit(
        self,
        *,
        title: str,
        outline: list[dict[str, Any]],
        safe_sections: list[dict[str, Any]],
        polished_sections: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
    ) -> WorkflowAuditReport:
        payload = {
            "title": title,
            "outline": [
                {
                    "section_id": item.get("section_id", ""),
                    "title": item.get("title", ""),
                    "objective": item.get("objective", ""),
                }
                for item in outline
            ],
            "safe_sections": self._compact_audit_sections(safe_sections),
            "polished_sections": self._compact_audit_sections(polished_sections),
            "matrix_sample": matrix[:15],
            "verified_gaps": verified_gaps[:10],
        }
        prompt = PROMPTS_DIR.joinpath("audit_system.txt").read_text(encoding="utf-8")
        response, _ = self._call_role_json_with_fallback(
            stage="final_audit",
            primary_role="auditor",
            fallback_roles=("critic", "stylist", "executor"),
            prompt=prompt,
            payload=payload,
        )
        try:
            data = response.content if isinstance(getattr(response, "content", None), dict) else {}
            if data:
                return self._coerce_audit_report(data)
        except Exception as exc:
            if response is not None and not self._allow_stub_fallback() and not self._is_degradable_llm_failure(exc):
                raise WorkflowStageError("final_audit", str(exc), payload=payload)
        return WorkflowAuditReport(
            status="accept",
            severity="info",
            confidence=0.5,
            revision_scope="none",
            accepted_points=["rule_based_audit_accept"],
            rejected_points=[],
            reason="rule_based_audit",
            hard_blocks=[],
            acceptable_risks=[],
            recommended_track="polished",
        )

    def _coerce_audit_report(self, data: dict[str, Any]) -> WorkflowAuditReport:
        payload = data if isinstance(data, dict) else {}
        status = self._normalize_status(payload.get("status"), allowed={"accept", "reject"}, default="accept")
        hard_blocks = self._string_list(payload.get("hard_blocks"))
        issues = self._coerce_issues(payload.get("issues"))
        severity = self._normalize_severity(payload.get("severity"))
        if hard_blocks and severity != "critical":
            severity = "critical"
        if hard_blocks and status != "reject":
            status = "reject"

        recommended_track = self._normalize_track(payload.get("recommended_track"))
        if status == "reject" and recommended_track == "audited":
            recommended_track = "safe"

        affected_ids = self._string_list(payload.get("affected_ids"))
        for issue in issues:
            for item in issue.affected_ids:
                if item not in affected_ids:
                    affected_ids.append(item)

        return WorkflowAuditReport(
            status=status,
            severity=severity,
            confidence=self._safe_confidence(payload.get("confidence")),
            revision_scope=self._normalize_revision_scope(payload.get("revision_scope")),
            affected_ids=affected_ids,
            issues=issues,
            accepted_points=self._string_list(payload.get("accepted_points")),
            rejected_points=self._string_list(payload.get("rejected_points")),
            reason=str(payload.get("reason") or "auditor_response"),
            hard_blocks=hard_blocks,
            acceptable_risks=self._string_list(payload.get("acceptable_risks")),
            recommended_track=recommended_track,
        )

    def _compact_audit_sections(self, sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
        compacted: list[dict[str, Any]] = []
        for section in sections:
            if not isinstance(section, dict):
                continue
            paragraphs = []
            for paragraph in section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []:
                if not isinstance(paragraph, dict):
                    continue
                paragraphs.append(
                    {
                        "move_type": paragraph.get("move_type", ""),
                        "text_excerpt": str(paragraph.get("text") or "")[:600],
                        "citation_keys": paragraph.get("citation_keys", []),
                        "gap_refs": paragraph.get("gap_refs", []),
                        "track": paragraph.get("track", ""),
                    }
                )
            compacted.append(
                {
                    "section_id": section.get("section_id", ""),
                    "title": section.get("title", ""),
                    "text_excerpt": str(section.get("text") or "")[:1200],
                    "citation_keys": section.get("citation_keys", []),
                    "paragraphs": paragraphs,
                }
            )
        return compacted

    def _debate_section_plan(
        self,
        section_plan: dict[str, Any],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], DebateRound]:
        payload = {"section_plan": section_plan, "matrix_sample": matrix[:10], "verified_gaps": verified_gaps[:5]}
        cache_key = self.artifacts.prompt_cache_key("section_plan", payload)
        cached = self.artifacts.read_cache(cache_key)
        if cached:
            decision = DebateDecision.model_validate(cached)
            return section_plan, DebateRound(
                round_id=f"section-{section_plan.get('section_id', '')}-1",
                stage="section_plan",
                target_level="section_plan",
                target_ids=[section_plan.get("section_id", "")],
                executor_output=section_plan,
                critic_output={},
                auditor_output=decision,
                cache_key=cache_key,
                used_cache=True,
            )
        decision = self.shadow.critique(
            target_level="section_plan",
            target_ids=[section_plan.get("section_id", "")],
            payload=payload,
            adjudicator_role="auditor",
        )
        if decision.revision_scope == "section_plan":
            section_plan = self._repair_section_plan(section_plan)
        self.artifacts.write_cache(cache_key, decision.model_dump())
        return section_plan, DebateRound(
            round_id=f"section-{section_plan.get('section_id', '')}-1",
            stage="section_plan",
            target_level="section_plan",
            target_ids=[section_plan.get("section_id", "")],
            executor_output=section_plan,
            critic_output=payload,
            auditor_output=decision,
            cache_key=cache_key,
            used_cache=False,
        )

    def _debate_paragraph_plan(
        self,
        paragraph_plan: dict[str, Any],
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
    ) -> tuple[dict[str, Any], DebateRound]:
        payload = {"paragraph_plan": paragraph_plan, "matrix_sample": matrix[:10], "verified_gaps": verified_gaps[:5]}
        cache_key = self.artifacts.prompt_cache_key("paragraph_plan", payload)
        cached = self.artifacts.read_cache(cache_key)
        if cached:
            decision = DebateDecision.model_validate(cached)
            return paragraph_plan, DebateRound(
                round_id=f"paragraph-{paragraph_plan.get('section_id', '')}-1",
                stage="paragraph_plan",
                target_level="paragraph_plan",
                target_ids=[paragraph_plan.get("section_id", "")],
                executor_output=paragraph_plan,
                critic_output={},
                auditor_output=decision,
                cache_key=cache_key,
                used_cache=True,
            )
        decision = self.shadow.critique(
            target_level="paragraph_plan",
            target_ids=[paragraph_plan.get("section_id", "")],
            payload=payload,
            adjudicator_role="auditor",
        )
        self.artifacts.write_cache(cache_key, decision.model_dump())
        if decision.revision_scope == "paragraph_plan":
            paragraph_plan = self._repair_paragraph_plan(paragraph_plan)
        return paragraph_plan, DebateRound(
            round_id=f"paragraph-{paragraph_plan.get('section_id', '')}-1",
            stage="paragraph_plan",
            target_level="paragraph_plan",
            target_ids=[paragraph_plan.get("section_id", "")],
            executor_output=paragraph_plan,
            critic_output=payload,
            auditor_output=decision,
            cache_key=cache_key,
            used_cache=False,
        )

    def _draft_single_section(
        self,
        outline_item: dict[str, Any],
        section_plan: dict[str, Any] | None,
        paragraph_plan: dict[str, Any] | None,
        matrix: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
    ) -> dict[str, Any]:
        results = self.hooks["write_sections"](
            [outline_item],
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
            section_plans=[section_plan] if section_plan else None,
            paragraph_plans=[paragraph_plan] if paragraph_plan else None,
        )
        if isinstance(results, list) and results:
            return results[0]
        return {"section_id": outline_item.get("section_id", ""), "title": outline_item.get("title", ""), "text": "", "paragraphs": []}

    def _lock_evidence(self, paragraph_plans: list[dict[str, Any]]) -> dict[str, Any]:
        locked = {}
        for plan in paragraph_plans:
            section_id = str(plan.get("section_id") or "")
            section_blocks = {}
            for block in plan.get("blocks", []) if isinstance(plan.get("blocks"), list) else []:
                if not isinstance(block, dict):
                    continue
                section_blocks[str(block.get("block_id") or "")] = {
                    "allowed_citation_keys": list(block.get("allowed_citation_keys", [])),
                    "citation_targets": list(block.get("citation_targets", [])),
                    "supporting_citations": list(block.get("supporting_citations", [])),
                    "gap_refs": list(block.get("gap_refs", [])),
                    "supporting_points": list(block.get("supporting_points", [])),
                    "claim_boundary": list(block.get("claim_boundary", [])),
                    "must_not_say": list(block.get("must_not_say", [])),
                }
            locked[section_id] = section_blocks
        return locked

    def _enforce_locked_evidence(self, sections: list[dict[str, Any]], locked_evidence: dict[str, Any]) -> list[dict[str, Any]]:
        normalized = json.loads(json.dumps(sections))
        for section in normalized:
            section_id = str(section.get("section_id") or "")
            locks = locked_evidence.get(section_id, {})
            paragraphs = section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
            for idx, paragraph in enumerate(paragraphs, start=1):
                block_id = str(paragraph.get("block_id") or f"{section_id}-block-{idx}")
                lock = locks.get(block_id)
                if not lock:
                    continue
                paragraph["allowed_citation_keys"] = lock["allowed_citation_keys"]
                paragraph["citation_targets"] = lock["citation_targets"]
                paragraph["supporting_citations"] = lock["supporting_citations"]
                paragraph["gap_refs"] = lock["gap_refs"]
                paragraph["supporting_points"] = lock["supporting_points"]
                paragraph["claim_boundary"] = lock["claim_boundary"]
                paragraph["must_not_say"] = lock["must_not_say"]
                citations = paragraph.get("citation_keys", [])
                if isinstance(citations, list) and lock["allowed_citation_keys"]:
                    paragraph["citation_keys"] = [key for key in citations if key in set(lock["allowed_citation_keys"])] or list(lock["citation_targets"][: max(1, min(len(lock["citation_targets"]), 2))])
            if paragraphs:
                section["text"] = "\n\n".join(str(paragraph.get("text") or "").strip() for paragraph in paragraphs if str(paragraph.get("text") or "").strip())
        return normalized

    def _quality_metrics(self, sections: list[dict[str, Any]]) -> dict[str, Any]:
        quality_notes = 0
        citation_retention_penalty = 0
        unsupported_assertion_penalty = 0
        role_drift_penalty = 0
        overstatement_penalty = 0
        for section in sections:
            for paragraph in section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []:
                if not isinstance(paragraph, dict):
                    continue
                notes = paragraph.get("quality_notes", []) if isinstance(paragraph.get("quality_notes"), list) else []
                quality_notes += len(notes)
                if paragraph.get("citation_targets") and not paragraph.get("citation_keys"):
                    citation_retention_penalty += 1
                if any(token in str(paragraph.get("text") or "").lower() for token in ("prove", "definitive", "undeniably")):
                    overstatement_penalty += 1
                if paragraph.get("claim_boundary") and not str(paragraph.get("text") or "").strip():
                    unsupported_assertion_penalty += 1
                if paragraph.get("move_type") in {"comparison", "gap", "synthesis"} and paragraph.get("track") == "safe":
                    role_drift_penalty += 0
        return {
            "quality_notes": quality_notes,
            "citation_retention_penalty": citation_retention_penalty,
            "unsupported_assertion_penalty": unsupported_assertion_penalty,
            "role_drift_penalty": role_drift_penalty,
            "overstatement_penalty": overstatement_penalty,
        }

    def _repair_paragraph_plan(self, paragraph_plan: dict[str, Any]) -> dict[str, Any]:
        repaired = json.loads(json.dumps(paragraph_plan))
        for block in repaired.get("blocks", []) if isinstance(repaired.get("blocks"), list) else []:
            if not isinstance(block, dict):
                continue
            if not block.get("claim_boundary"):
                block["claim_boundary"] = list(block.get("supporting_points", []))[:2] or [str(block.get("purpose") or "")]
            if not block.get("must_not_say"):
                block["must_not_say"] = ["unsupported generalization", "invented citation", "claim beyond allowed evidence"]
        return repaired

    def _repair_section_plan(self, section_plan: dict[str, Any]) -> dict[str, Any]:
        repaired = json.loads(json.dumps(section_plan))
        repaired.setdefault("section_goal", str(repaired.get("objective") or repaired.get("title") or ""))
        repaired.setdefault("required_moves", [])
        repaired.setdefault("evidence_requirements", [])
        repaired.setdefault("transition_in", "")
        repaired.setdefault("transition_out", "")
        repaired.setdefault("no_go_claims", ["unsupported generalization", "invented citation"])
        argument_moves = repaired.get("argument_moves", [])
        if not isinstance(argument_moves, list) or not argument_moves:
            repaired["argument_moves"] = [
                {
                    "move_id": f"{repaired.get('section_id', 'section')}-move-1",
                    "move_type": "synthesis",
                    "purpose": repaired["section_goal"] or "Synthesize the evidence for this section.",
                }
            ]
        return repaired

    def _repair_global_plan(
        self,
        global_plan: GlobalPlan,
        outline: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        title: str,
    ) -> GlobalPlan:
        repaired = global_plan.model_copy(deep=True)
        if not repaired.thesis:
            repaired.thesis = f"{title} synthesizes the available evidence into a structured review."
        if not repaired.research_questions:
            repaired.research_questions = [item.get("objective", "") for item in outline if item.get("objective")]
        if not repaired.section_order:
            repaired.section_order = [{"section_id": item.get("section_id", ""), "title": item.get("title", "")} for item in outline]
        if not repaired.logic_chain:
            repaired.logic_chain = [item.get("title", "") for item in outline if item.get("title")]
        if not repaired.must_cover_gaps:
            repaired.must_cover_gaps = [str(item.get("gap_statement") or "") for item in verified_gaps[:5] if item.get("gap_statement")]
        if not repaired.forbidden_claims:
            repaired.forbidden_claims = ["unsupported generalization", "invented citation"]
        return repaired

    def _normalize_global_plan(
        self,
        global_plan: GlobalPlan,
        outline: list[dict[str, Any]],
        verified_gaps: list[dict[str, Any]],
        title: str,
    ) -> GlobalPlan:
        normalized = global_plan.model_copy(deep=True)
        if isinstance(normalized.section_order, list):
            normalized.section_order = [
                {"section_id": item, "title": next((section.get("title", "") for section in outline if section.get("section_id") == item), "")}
                if isinstance(item, str)
                else item
                for item in normalized.section_order
            ]
        if isinstance(normalized.logic_chain, str):
            normalized.logic_chain = [segment.strip() for segment in normalized.logic_chain.split("->") if segment.strip()]
        normalized = self._repair_global_plan(normalized, outline, verified_gaps, title)
        return normalized

    def _normalize_revision_scope(self, value: Any) -> str:
        allowed = {"global_plan", "section_plan", "paragraph_plan", "draft_text", "style_only", "none"}
        if isinstance(value, str):
            candidate = value.strip()
            if candidate in allowed:
                return candidate
            lowered = candidate.lower()
            if "global" in lowered:
                return "global_plan"
            if "section" in lowered:
                return "section_plan"
            if "paragraph" in lowered:
                return "paragraph_plan"
            if "style" in lowered:
                return "style_only"
            if "draft" in lowered or "text" in lowered:
                return "draft_text"
            return "none"
        if isinstance(value, dict):
            for key in ("scope", "revision_scope", "level", "target_level"):
                if key in value:
                    return self._normalize_revision_scope(value.get(key))
        return "none"

    def _normalize_status(self, value: Any, *, allowed: set[str], default: str) -> str:
        if isinstance(value, str):
            candidate = value.strip().lower()
            if candidate in allowed:
                return candidate
        return default

    def _normalize_severity(self, value: Any) -> str:
        allowed = {"info", "warning", "critical"}
        if isinstance(value, str):
            candidate = value.strip().lower()
            if candidate in allowed:
                return candidate
            if "crit" in candidate:
                return "critical"
            if "warn" in candidate:
                return "warning"
        return "info"

    def _normalize_track(self, value: Any) -> str:
        if isinstance(value, str):
            candidate = value.strip().lower()
            if candidate in {"safe", "polished", "audited"}:
                return candidate
        return "safe"

    def _string_list(self, value: Any) -> list[str]:
        if isinstance(value, list):
            return [str(item) for item in value if str(item).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    def _safe_confidence(self, value: Any) -> float:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            return 0.5
        if numeric < 0:
            return 0.0
        if numeric > 1:
            return 1.0
        return numeric

    def _coerce_issues(self, value: Any) -> list[DebateIssue]:
        if not isinstance(value, list):
            return []
        issues: list[DebateIssue] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            issues.append(
                DebateIssue(
                    issue_type=str(item.get("issue_type") or ""),
                    message=str(item.get("message") or ""),
                    severity=self._normalize_severity(item.get("severity")),
                    evidence_refs=self._string_list(item.get("evidence_refs")),
                    must_fix=bool(item.get("must_fix")),
                    affected_ids=self._string_list(item.get("affected_ids")),
                )
            )
        return issues

    def _fallback_global_plan(self, outline: list[dict[str, Any]], verified_gaps: list[dict[str, Any]], title: str) -> GlobalPlan:
        return GlobalPlan(
            thesis=f"{title} synthesizes the available evidence into a structured review.",
            research_questions=[item.get("objective", "") for item in outline if item.get("objective")],
            section_order=[{"section_id": item.get("section_id", ""), "title": item.get("title", "")} for item in outline],
            logic_chain=[item.get("title", "") for item in outline if item.get("title")],
            global_risks=["evidence heterogeneity", "citation drift"],
            must_cover_gaps=[str(item.get("gap_statement") or "") for item in verified_gaps[:5] if item.get("gap_statement")],
            forbidden_claims=["unsupported generalization", "invented citation"],
        )

    def _apply_global_plan_to_outline(self, outline: list[dict[str, Any]], global_plan: GlobalPlan) -> list[dict[str, Any]]:
        if not global_plan.section_order:
            return outline
        outline_map = {str(item.get("section_id") or ""): item for item in outline}
        ordered = []
        seen = set()
        for item in global_plan.section_order:
            if not isinstance(item, dict):
                continue
            section_id = str(item.get("section_id") or "")
            if section_id and section_id in outline_map:
                base = dict(outline_map[section_id])
                if item.get("title"):
                    base["title"] = item["title"]
                ordered.append(base)
                seen.add(section_id)
        for item in outline:
            section_id = str(item.get("section_id") or "")
            if section_id not in seen:
                ordered.append(item)
        return ordered or outline

    def _allow_stub_fallback(self) -> bool:
        return bool(os.environ.get("ARIS_LIT_FORCE_STUB") or os.environ.get("PYTEST_CURRENT_TEST"))

    def _call_role_json_with_fallback(
        self,
        *,
        stage: str,
        primary_role: str,
        fallback_roles: tuple[str, ...],
        prompt: str,
        payload: dict[str, Any],
    ) -> tuple[Any | None, str | None]:
        attempted_roles = [primary_role, *fallback_roles]
        last_error: Exception | None = None
        failures: list[dict[str, Any]] = []
        user_prompt = json.dumps(payload, ensure_ascii=False)
        for index, role in enumerate(attempted_roles):
            try:
                response = self.router.call_json(role, prompt, user_prompt)
                if index > 0:
                    self._record_stage_degradation(
                        stage=stage,
                        degradation_mode="fallback_role",
                        attempted_roles=attempted_roles[: index + 1],
                        failed_role=primary_role,
                        applied_role=role,
                        error=last_error,
                        failures=failures,
                    )
                return response, role
            except Exception as exc:
                last_error = exc
                failures.append(
                    {
                        "role": role,
                        "error_type": type(exc).__name__,
                        "message": self._exception_message(exc),
                    }
                )
                if index < len(attempted_roles) - 1:
                    continue
        if last_error is not None and (self._allow_stub_fallback() or self._is_degradable_llm_failure(last_error)):
            self._record_stage_degradation(
                stage=stage,
                degradation_mode="rule_based_fallback",
                attempted_roles=attempted_roles,
                failed_role=primary_role,
                applied_role=None,
                error=last_error,
                failures=failures,
            )
            return None, None
        if last_error is not None:
            raise WorkflowStageError(stage, self._exception_message(last_error), payload=payload) from last_error
        raise WorkflowStageError(stage, f"No roles were available for {stage}", payload=payload)

    def _record_stage_degradation(
        self,
        *,
        stage: str,
        degradation_mode: str,
        attempted_roles: list[str],
        failed_role: str,
        applied_role: str | None,
        error: Exception | None,
        failures: list[dict[str, Any]] | None = None,
    ) -> None:
        self.degraded_stages.append(
            {
                "stage": stage,
                "degradation_mode": degradation_mode,
                "failed_role": failed_role,
                "applied_role": applied_role,
                "attempted_roles": attempted_roles,
                "reason": self._exception_message(error) if error else "",
                "failures": failures or [],
            }
        )

    def _is_degradable_llm_failure(self, exc: Exception) -> bool:
        if isinstance(exc, httpx.TimeoutException | httpx.NetworkError):
            return True
        if isinstance(exc, httpx.HTTPStatusError):
            status_code = exc.response.status_code if exc.response is not None else 0
            return status_code in {400, 401, 403, 408, 409, 422, 429, 500, 502, 503, 504, 520, 521, 522, 524}
        message = self._exception_message(exc).lower()
        return any(
            token in message
            for token in (
                "unauthorized",
                "forbidden",
                "timed out",
                "timeout",
                "rate limit",
                "invalid api key",
                "connection",
                "json",
                "provider",
            )
        )

    def _exception_message(self, exc: Exception | None) -> str:
        if exc is None:
            return ""
        if isinstance(exc, httpx.HTTPStatusError):
            status_code = exc.response.status_code if exc.response is not None else "unknown"
            url = str(exc.request.url) if exc.request is not None else ""
            return f"HTTP {status_code} from {url}".strip()
        return str(exc)

    def _manuscript_title(self, title: str, protocol: dict[str, Any]) -> str:
        if str(protocol.get("review_type") or "").strip().lower() != "scoping_review":
            return title
        raw = str(title or "").strip()
        lowered = raw.lower()
        if "scoping review" in lowered:
            return raw
        if "review" in lowered:
            return f"{raw} (Scoping Review)"
        return f"{raw}: A Scoping Review"

    def _build_output_payload(
        self,
        *,
        title: str,
        matrix: list[dict[str, Any]],
        profiles: list[Any],
        verified_gaps: list[dict[str, Any]],
        synthesis_map: dict[str, Any],
        organization: dict[str, Any],
        outline: list[dict[str, Any]],
        section_plans: list[dict[str, Any]],
        paragraph_plans: list[dict[str, Any]],
        reviewed_sections: list[dict[str, Any]],
        safe_sections: list[dict[str, Any]],
        polished_sections: list[dict[str, Any]],
        final_sections: list[dict[str, Any]],
        validation_report: dict[str, Any],
        selection: dict[str, Any],
        audit_report: WorkflowAuditReport,
        role_model_map: dict[str, str],
        locked_evidence: dict[str, Any],
        global_rounds: list[DebateRound],
        section_rounds: list[DebateRound],
        paragraph_rounds: list[DebateRound],
        shadow_report: Any,
        safe_metrics: dict[str, Any],
        polished_metrics: dict[str, Any],
        protocol: dict[str, Any],
        search_metadata: dict[str, Any],
        screening_metadata: dict[str, Any],
        funding: dict[str, Any],
        critical_appraisal: dict[str, Any],
    ) -> dict[str, Any]:
        manuscript_title = self._manuscript_title(title, protocol)
        debate_rounds = [round_item.model_dump() for round_item in global_rounds + section_rounds + paragraph_rounds]
        self.artifacts.write_json("revision_trace.json", debate_rounds)
        self.artifacts.write_json("workflow_degradations.json", self.degraded_stages)
        review_decisions = dict(protocol.get("review_decisions", {})) if isinstance(protocol, dict) else {}
        if review_decisions:
            self.artifacts.write_json("review_decisions.json", review_decisions)
        bib_entries = self.hooks["build_bib_entries"](matrix, profiles=profiles)
        used_keys = []
        for section in safe_sections:
            used_keys.extend(section.get("citation_keys", []))
            for paragraph in section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []:
                if isinstance(paragraph, dict):
                    used_keys.extend(paragraph.get("citation_keys", []))
        used_keys = [str(key) for key in used_keys if str(key).strip()]
        pruned_bib = self.hooks["prune_bib_entries"](bib_entries, used_keys)
        bib_quality_report = self.hooks.get("build_bib_quality_report", build_bib_quality_report)(bib_entries, used_keys)
        bib_review_queue = build_bib_review_queue_artifact(bib_quality_report)
        bib_autofix_report = build_bib_autofix_report(bib_entries, bib_quality_report)
        resolved_bib_entries, bib_autofix_applied = apply_bib_autofix(
            pruned_bib,
            bib_autofix_report,
            allow_review_then_apply=True,
        )
        self.artifacts.write_json("bib_quality_report.json", bib_quality_report)
        self.artifacts.write_json("bib_review_queue.json", bib_review_queue)
        self.artifacts.write_json("bib_autofix_report.json", bib_autofix_report)
        self.artifacts.write_json("bib_autofix_applied.json", bib_autofix_applied)
        appendix = self.hooks["build_appendix_artifact"](
            matrix,
            profiles=profiles,
            verified_gaps=verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
        conclusion = self.hooks["build_conclusion_artifact"](
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
        abstract = self.hooks["build_review_abstract"](
            manuscript_title,
            matrix,
            synthesis_map=synthesis_map,
            organization=organization,
            verified_gaps=verified_gaps,
            conclusion=conclusion,
            appendix=appendix,
        )
        keywords = self.hooks["build_review_keywords"](
            matrix,
            synthesis_map=synthesis_map,
            organization=organization,
            appendix=appendix,
            abstract=abstract,
        )
        prisma_scr = self.hooks.get("validate_prisma_scr", validate_prisma_scr)(
            title=manuscript_title,
            abstract=abstract,
            outline=outline,
            final_sections=final_sections,
            appendix=appendix,
            matrix=matrix,
            verified_gaps=verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
            protocol=protocol,
            search_metadata=search_metadata,
            screening_metadata=screening_metadata,
            funding=funding,
            critical_appraisal=critical_appraisal,
        )
        self.artifacts.write_json("prisma_scr_compliance.json", prisma_scr)
        tex = self.hooks["compose_latex"](manuscript_title, final_sections, resolved_bib_entries, appendix=appendix, abstract=abstract, keywords=keywords)
        markdown = self.hooks["compose_review_markdown"](
            manuscript_title,
            final_sections,
            abstract=abstract,
            keywords=keywords,
            appendix=appendix,
            citation_metadata=matrix,
            citation_style="apa",
        )
        draft = Draft(
            draft_id=f"workflow_draft_{self.output_dir.name}",
            project_id=manuscript_title,
            version=1,
            outline=outline,
            status="generated",
            tracks=[
                DraftTrack(name="safe", sections=safe_sections, paragraph_validation=self.hooks["validate_paragraphs"](safe_sections, strict=False), section_validation=self.hooks["validate_section_tracks"](outline, section_plans, paragraph_plans, safe_sections, strict=False, track="safe"), metrics=safe_metrics),
                DraftTrack(name="polished", sections=polished_sections, paragraph_validation=self.hooks["validate_paragraphs"](polished_sections, strict=True), section_validation=self.hooks["validate_section_tracks"](outline, section_plans, paragraph_plans, polished_sections, strict=True, track="polished"), metrics=polished_metrics),
            ],
            selected_track=selection["selected_track"],
            selected_sections=final_sections,
            selection_report=selection.get("selection_report", {}),
            dual_track_metrics={
                "safe": {"quality_metrics": safe_metrics},
                "polished": {"quality_metrics": polished_metrics},
                "selected_track": selection["selected_track"],
                "selection_report": selection.get("selection_report", {}),
            },
            workflow_artifacts={"workflow_dir": str(self.workflow_dir)},
            debate_rounds=debate_rounds,
            locked_evidence=locked_evidence,
            audit_report=audit_report.model_dump(),
            role_model_map=role_model_map,
        )
        debate_summary = {
            "global_rounds": len(global_rounds),
            "section_rounds": len(section_rounds),
            "paragraph_rounds": len(paragraph_rounds),
            "section_count": len(section_plans),
        }
        workflow_summary = WorkflowRunSummary(
            run_id=self.output_dir.name,
            artifact_dir=str(self.workflow_dir),
            role_model_map=role_model_map,
            debate_summary=debate_summary,
            selected_track=selection["selected_track"],
            audit_status=audit_report.status,
        )
        workflow_payload = workflow_summary.model_dump()
        workflow_payload["manuscript_title"] = manuscript_title
        workflow_payload["degraded_stages"] = list(self.degraded_stages)
        return {
            "manuscript_title": manuscript_title,
            "outline": outline,
            "section_plans": section_plans,
            "paragraph_plans": paragraph_plans,
            "sections": final_sections,
            "safe_sections": safe_sections,
            "polished_sections": polished_sections,
            "shadow_report": shadow_report.to_dict() if shadow_report else None,
            "validation_report": validation_report,
            "selection": selection,
            "audit_report": audit_report.model_dump(),
            "workflow": workflow_payload,
            "draft": draft,
            "dual_track": draft.dual_track_metrics,
            "markdown": markdown,
            "tex": tex,
            "bib_entries": resolved_bib_entries,
            "bib_quality_report": bib_quality_report,
            "bib_autofix_report": bib_autofix_report,
            "bib_autofix_applied": bib_autofix_applied,
            "abstract": abstract,
            "keywords": keywords,
            "appendix": appendix,
            "prisma_scr": prisma_scr,
            "review_decisions": review_decisions,
        }
