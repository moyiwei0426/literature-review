from __future__ import annotations

import json

import httpx

from core.models import WorkflowAuditReport
from services.writing.shadow_workflow import ShadowWorkflow


def test_shadow_workflow_writes_artifacts_and_returns_workflow_summary(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ARIS_LIT_FORCE_STUB", "1")

    def build_outline(*args, **kwargs):
        return [{"section_id": "sec-1", "title": "Introduction", "objective": "Frame the evidence."}]

    def build_section_plans(outline, *args, **kwargs):
        return [{"section_id": outline[0]["section_id"], "title": outline[0]["title"], "section_goal": "Frame the evidence.", "argument_moves": [{"move_id": "m1", "move_type": "evidence", "purpose": "Present evidence."}]}]

    def build_paragraph_plans(section_plans, *args, **kwargs):
        return [{
            "section_id": section_plans[0]["section_id"],
            "blocks": [{
                "block_id": "b1",
                "move_type": "evidence",
                "purpose": "Present evidence.",
                "citation_targets": ["p1"],
                "supporting_citations": ["p1"],
                "allowed_citation_keys": ["p1"],
                "supporting_points": ["The strongest evidence supports the review claim."],
                "gap_refs": [],
                "claim_boundary": ["The strongest evidence supports the review claim."],
                "must_not_say": ["invented citation"],
            }],
        }]

    def write_sections(outline, *args, **kwargs):
        return [{
            "section_id": outline[0]["section_id"],
            "title": outline[0]["title"],
            "text": "Evidence paragraph.",
            "paragraphs": [{
                "block_id": "b1",
                "text": "Evidence paragraph.",
                "move_type": "evidence",
                "citation_targets": ["p1"],
                "citation_keys": ["p1"],
                "evidence_bundle": {"allowed_citation_keys": ["p1"], "required_citation_count": 1},
            }],
        }]

    hooks = {
        "build_outline": build_outline,
        "build_section_plans": build_section_plans,
        "build_paragraph_plans": build_paragraph_plans,
        "write_sections": write_sections,
        "ground_citations": lambda sections, matrix: sections,
        "rewrite_style": lambda sections, **kwargs: sections,
        "validate_review_writing": lambda **kwargs: {"summary": {"overall_status": "pass", "weak_section_count": 0, "finding_count": 0}},
        "validate_paragraphs": lambda sections, strict=False: {"status": "pass", "summary": {"finding_count": 0}},
        "validate_section_tracks": lambda *args, **kwargs: {"status": "pass", "summary": {"finding_count": 0}},
        "build_bib_entries": lambda matrix, **kwargs: [{"paper_id": "p1", "key": "p1", "entry": "@article{p1,title={Demo}}", "citation_ready": True, "needs_manual_review": False, "source_validation": {"recommended_action": "ready"}}],
        "build_bib_quality_report": lambda entries, used_keys=None: {"total_entries": len(entries), "used_entry_count": len(used_keys or []), "manual_review_entries": []},
        "prune_bib_entries": lambda entries, used_keys: entries,
        "build_appendix_artifact": lambda *args, **kwargs: {"evidence_table": [{"paper_id": "p1"}]},
        "build_conclusion_artifact": lambda *args, **kwargs: {"text": "Conclusion"},
        "build_review_abstract": lambda *args, **kwargs: {"text": "Abstract"},
        "build_review_keywords": lambda *args, **kwargs: {"keywords": ["workflow"]},
        "compose_latex": lambda *args, **kwargs: "\\section{Introduction}",
        "compose_review_markdown": lambda *args, **kwargs: "# Review",
        "shadow_reviewer": None,
    }

    workflow = ShadowWorkflow(output_dir=tmp_path / "out", hooks=hooks)
    result = workflow.run(
        title="Workflow Review",
        matrix=[{"paper_id": "p1", "claim_text": "Claim"}],
        verified_gaps=[{"gap_id": "g1", "gap_statement": "Need broader validation."}],
        profiles=[],
        synthesis_map={},
        organization={"recommended_structure": "method_taxonomy"},
    )

    assert result["workflow"]["selected_track"] in {"safe", "polished", "audited"}
    assert result["prisma_scr"]["core_items"]["total"] == 20
    assert result["bib_autofix_applied"]["allow_review_then_apply"] is True
    assert result["review_decisions"] == {}
    assert (tmp_path / "out" / "workflow" / "global_plan.json").exists()
    assert (tmp_path / "out" / "workflow" / "section_plans.json").exists()
    assert (tmp_path / "out" / "workflow" / "paragraph_plans.json").exists()
    assert (tmp_path / "out" / "workflow" / "audit_report.json").exists()
    assert (tmp_path / "out" / "workflow" / "bib_quality_report.json").exists()
    assert (tmp_path / "out" / "workflow" / "bib_review_queue.json").exists()
    assert (tmp_path / "out" / "workflow" / "bib_autofix_report.json").exists()
    assert (tmp_path / "out" / "workflow" / "bib_autofix_applied.json").exists()
    assert (tmp_path / "out" / "workflow" / "prisma_scr_compliance.json").exists()


def test_shadow_workflow_coerces_audit_report_and_rejects_invalid_audited_track(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ARIS_LIT_FORCE_STUB", "1")

    hooks = {
        "build_outline": lambda *args, **kwargs: [{"section_id": "sec-1", "title": "Introduction", "objective": "Frame the evidence."}],
        "build_section_plans": lambda outline, *args, **kwargs: [{"section_id": outline[0]["section_id"], "title": outline[0]["title"], "section_goal": "Frame the evidence.", "argument_moves": [{"move_id": "m1", "move_type": "evidence", "purpose": "Present evidence."}]}],
        "build_paragraph_plans": lambda section_plans, *args, **kwargs: [{
            "section_id": section_plans[0]["section_id"],
            "blocks": [{
                "block_id": "b1",
                "move_type": "evidence",
                "purpose": "Present evidence.",
                "citation_targets": ["p1"],
                "supporting_citations": ["p1"],
                "allowed_citation_keys": ["p1"],
                "supporting_points": ["The strongest evidence supports the review claim."],
                "gap_refs": [],
                "claim_boundary": ["The strongest evidence supports the review claim."],
                "must_not_say": ["invented citation"],
            }],
        }],
        "write_sections": lambda outline, *args, **kwargs: [{
            "section_id": outline[0]["section_id"],
            "title": outline[0]["title"],
            "text": "Evidence paragraph.",
            "paragraphs": [{
                "block_id": "b1",
                "text": "Evidence paragraph.",
                "move_type": "evidence",
                "citation_targets": ["p1"],
                "citation_keys": ["p1"],
                "evidence_bundle": {"allowed_citation_keys": ["p1"], "required_citation_count": 1},
            }],
        }],
        "ground_citations": lambda sections, matrix: sections,
        "rewrite_style": lambda sections, **kwargs: sections,
        "validate_review_writing": lambda **kwargs: {"summary": {"overall_status": "pass", "weak_section_count": 0, "finding_count": 0}},
        "validate_paragraphs": lambda sections, strict=False: {"status": "pass", "summary": {"finding_count": 0}, "findings": []},
        "validate_section_tracks": lambda *args, **kwargs: {"status": "pass", "summary": {"finding_count": 0}, "extended_findings": []},
        "build_bib_entries": lambda matrix, **kwargs: [{"paper_id": "p1", "key": "p1", "entry": "@article{p1,title={Demo}}", "citation_ready": True, "needs_manual_review": False, "source_validation": {"recommended_action": "ready"}}],
        "build_bib_quality_report": lambda entries, used_keys=None: {"total_entries": len(entries), "used_entry_count": len(used_keys or []), "manual_review_entries": []},
        "prune_bib_entries": lambda entries, used_keys: entries,
        "build_appendix_artifact": lambda *args, **kwargs: {"evidence_table": [{"paper_id": "p1"}]},
        "build_conclusion_artifact": lambda *args, **kwargs: {"text": "Conclusion"},
        "build_review_abstract": lambda *args, **kwargs: {"text": "Abstract"},
        "build_review_keywords": lambda *args, **kwargs: {"keywords": ["workflow"]},
        "compose_latex": lambda *args, **kwargs: "\\section{Introduction}",
        "compose_review_markdown": lambda *args, **kwargs: "# Review",
        "shadow_reviewer": None,
    }

    workflow = ShadowWorkflow(output_dir=tmp_path / "out2", hooks=hooks)
    coerced = workflow._coerce_audit_report(
        {
            "status": "accept",
            "severity": "warning",
            "confidence": 1.2,
            "revision_scope": {"scope": "section"},
            "affected_ids": "sec-1",
            "issues": [{"issue_type": "global_inconsistency", "message": "Mismatch", "severity": "critical", "must_fix": True, "affected_ids": ["sec-1"]}],
            "hard_blocks": ["stop ship"],
            "recommended_track": "audited",
        }
    )

    assert isinstance(coerced, WorkflowAuditReport)
    assert coerced.status == "reject"
    assert coerced.severity == "critical"
    assert coerced.confidence == 1.0
    assert coerced.revision_scope == "section_plan"
    assert coerced.recommended_track == "safe"
    assert coerced.affected_ids == ["sec-1"]


def test_shadow_workflow_degrades_global_plan_and_audit_on_role_failure(tmp_path) -> None:
    class FailingRouter:
        def role_model_map(self):
            return {
                "executor": "claude-sonnet-4-6",
                "critic": "gpt-4o",
                "stylist": "gpt-4o",
                "auditor": "MiniMax-M2.7",
            }

        def build_adapter(self, role):
            del role
            return object()

        def call_json(self, role, system_prompt, user_prompt, metadata=None):
            del role, system_prompt, user_prompt, metadata
            request = httpx.Request("POST", "https://api.gptsapi.net/v1/messages")
            response = httpx.Response(401, request=request)
            raise httpx.HTTPStatusError("401 Unauthorized", request=request, response=response)

    hooks = {
        "build_outline": lambda *args, **kwargs: [{"section_id": "sec-1", "title": "Introduction", "objective": "Frame the evidence."}],
        "build_section_plans": lambda outline, *args, **kwargs: [{"section_id": outline[0]["section_id"], "title": outline[0]["title"], "section_goal": "Frame the evidence.", "argument_moves": [{"move_id": "m1", "move_type": "evidence", "purpose": "Present evidence."}]}],
        "build_paragraph_plans": lambda section_plans, *args, **kwargs: [{
            "section_id": section_plans[0]["section_id"],
            "blocks": [{
                "block_id": "b1",
                "move_type": "evidence",
                "purpose": "Present evidence.",
                "citation_targets": ["p1"],
                "supporting_citations": ["p1"],
                "allowed_citation_keys": ["p1"],
                "supporting_points": ["The strongest evidence supports the review claim."],
                "gap_refs": [],
                "claim_boundary": ["The strongest evidence supports the review claim."],
                "must_not_say": ["invented citation"],
            }],
        }],
        "write_sections": lambda outline, *args, **kwargs: [{
            "section_id": outline[0]["section_id"],
            "title": outline[0]["title"],
            "text": "Evidence paragraph.",
            "paragraphs": [{
                "block_id": "b1",
                "text": "Evidence paragraph.",
                "move_type": "evidence",
                "citation_targets": ["p1"],
                "citation_keys": ["p1"],
                "evidence_bundle": {"allowed_citation_keys": ["p1"], "required_citation_count": 1},
            }],
        }],
        "ground_citations": lambda sections, matrix: sections,
        "rewrite_style": lambda sections, **kwargs: sections,
        "validate_review_writing": lambda **kwargs: {"summary": {"overall_status": "pass", "weak_section_count": 0, "finding_count": 0}},
        "validate_paragraphs": lambda sections, strict=False: {"status": "pass", "summary": {"finding_count": 0}},
        "validate_section_tracks": lambda *args, **kwargs: {"status": "pass", "summary": {"finding_count": 0}},
        "build_bib_entries": lambda matrix, **kwargs: [{"paper_id": "p1", "key": "p1", "entry": "@article{p1,title={Demo}}", "citation_ready": True, "needs_manual_review": False, "source_validation": {"recommended_action": "ready"}}],
        "build_bib_quality_report": lambda entries, used_keys=None: {"total_entries": len(entries), "used_entry_count": len(used_keys or []), "manual_review_entries": []},
        "prune_bib_entries": lambda entries, used_keys: entries,
        "build_appendix_artifact": lambda *args, **kwargs: {"evidence_table": [{"paper_id": "p1"}]},
        "build_conclusion_artifact": lambda *args, **kwargs: {"text": "Conclusion"},
        "build_review_abstract": lambda *args, **kwargs: {"text": "Abstract"},
        "build_review_keywords": lambda *args, **kwargs: {"keywords": ["workflow"]},
        "compose_latex": lambda *args, **kwargs: "\\section{Introduction}",
        "compose_review_markdown": lambda *args, **kwargs: "# Review",
        "shadow_reviewer": None,
    }

    workflow = ShadowWorkflow(output_dir=tmp_path / "out3", hooks=hooks, router=FailingRouter())
    result = workflow.run(
        title="Workflow Review",
        matrix=[{"paper_id": "p1", "claim_text": "Claim"}],
        verified_gaps=[{"gap_id": "g1", "gap_statement": "Need broader validation."}],
        profiles=[],
        synthesis_map={},
        organization={"recommended_structure": "scoping_review_theme"},
        protocol={"review_type": "scoping_review", "registered": False, "protocol_status": "working_protocol", "protocol_location": "protocol.json"},
    )

    assert result.get("status") != "error"
    assert result["manuscript_title"].endswith("(Scoping Review)")
    assert len(result["workflow"]["degraded_stages"]) == 2
    assert result["workflow"]["degraded_stages"][0]["stage"] == "global_plan"
    assert result["workflow"]["degraded_stages"][1]["stage"] == "final_audit"
