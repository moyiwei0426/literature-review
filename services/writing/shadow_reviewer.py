from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from core.models import DebateDecision, DebateIssue
from services.llm.router import LLMRouter


@dataclass
class CritiqueFinding:
    section_id: str
    section_title: str
    severity: str
    location: str
    claim: str
    evidence: str
    fix_guidance: str
    paper_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "section_title": self.section_title,
            "severity": self.severity,
            "location": self.location,
            "claim": self.claim,
            "evidence": self.evidence,
            "fix_guidance": self.fix_guidance,
            "paper_refs": self.paper_refs,
        }


@dataclass
class CritiqueRound:
    round: int
    findings: list[CritiqueFinding]
    critique_text: str
    has_critical_flaws: bool
    decision: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "round": self.round,
            "has_critical_flaws": self.has_critical_flaws,
            "findings": [finding.to_dict() for finding in self.findings],
            "critique_text": self.critique_text,
            "decision": self.decision,
        }


@dataclass
class ShadowReport:
    section_count: int
    rounds: list[CritiqueRound]
    final_sections: list[dict[str, Any]]
    adopted_fixes: list[str]
    overall_stable: bool
    target_level: str = "draft_text"

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_count": self.section_count,
            "rounds": [item.to_dict() for item in self.rounds],
            "final_sections": self.final_sections,
            "adopted_fixes": self.adopted_fixes,
            "overall_stable": self.overall_stable,
            "target_level": self.target_level,
        }

    def summary(self) -> str:
        critical = sum(1 for round_item in self.rounds for finding in round_item.findings if finding.severity == "CRITICAL_FLAW")
        return f"ShadowReviewer: {len(self.rounds)} rounds, {critical} CRITICAL_FLAW, stable={self.overall_stable}"


class ShadowReviewer:
    def __init__(
        self,
        shadow_model: str = "gpt-4o",
        executor_model: Optional[str] = None,
        max_rounds: int = 3,
        strict: bool = False,
        adjudicator_role: str = "auditor",
    ) -> None:
        self.shadow_model = shadow_model
        self.executor_model = executor_model or shadow_model
        self.max_rounds = max_rounds
        self.strict = strict
        self.adjudicator_role = adjudicator_role
        self.router = LLMRouter()

    def critique(
        self,
        *,
        target_level: str,
        target_ids: list[str],
        payload: dict[str, Any],
        adjudicator_role: str | None = None,
    ) -> DebateDecision:
        critic_payload = self._build_critic_payload(target_level, target_ids, payload)
        try:
            response = self.router.call_json(
                "critic",
                system_prompt=_section_critic_prompt(target_level),
                user_prompt=json.dumps(critic_payload, ensure_ascii=False),
            )
            content = response.content if isinstance(response.content, dict) else {}
            if response.provider == "stub" or "status" not in content:
                decision = self._fallback_decision(target_level, target_ids, payload)
            else:
                decision = _coerce_decision(content)
        except Exception:
            decision = self._fallback_decision(target_level, target_ids, payload)

        if adjudicator_role:
            return self._adjudicate(adjudicator_role, target_level, target_ids, payload, decision)
        return decision

    def review(
        self,
        sections: list[dict[str, Any]],
        matrix: list[dict[str, Any]],
        outline: Optional[list[dict[str, Any]]] = None,
    ) -> ShadowReport:
        current_sections = json.loads(json.dumps(sections))
        rounds: list[CritiqueRound] = []
        adopted_fixes: list[str] = []
        overall_stable = False

        for round_num in range(1, self.max_rounds + 1):
            payload = {"sections": current_sections, "matrix": matrix[:50], "outline": outline or []}
            decision = self.critique(
                target_level="draft_text",
                target_ids=[section.get("section_id", "") for section in current_sections if section.get("section_id")],
                payload=payload,
                adjudicator_role=self.adjudicator_role,
            )
            findings = _decision_to_findings(decision, current_sections)
            has_critical = any(finding.severity == "CRITICAL_FLAW" for finding in findings)
            rounds.append(
                CritiqueRound(
                    round=round_num,
                    findings=findings,
                    critique_text=json.dumps(decision.model_dump(), ensure_ascii=False),
                    has_critical_flaws=has_critical,
                    decision=decision.model_dump(),
                )
            )
            if not has_critical:
                overall_stable = True
                if self.strict:
                    break
                continue
            if round_num >= self.max_rounds:
                break
            current_sections, fix_log = self._repair_sections(current_sections, findings)
            adopted_fixes.extend(fix_log)

        return ShadowReport(
            section_count=len(current_sections),
            rounds=rounds,
            final_sections=current_sections,
            adopted_fixes=adopted_fixes,
            overall_stable=overall_stable,
            target_level="draft_text",
        )

    def _adjudicate(
        self,
        adjudicator_role: str,
        target_level: str,
        target_ids: list[str],
        payload: dict[str, Any],
        critic_decision: DebateDecision,
    ) -> DebateDecision:
        audit_payload = {
            "target_level": target_level,
            "target_ids": target_ids,
            "payload": payload,
            "critic_decision": critic_decision.model_dump(),
        }
        try:
            response = self.router.call_json(
                adjudicator_role,
                system_prompt=_audit_prompt(),
                user_prompt=json.dumps(audit_payload, ensure_ascii=False),
            )
            return _coerce_decision(response.content, fallback=critic_decision)
        except Exception:
            return critic_decision

    def _build_critic_payload(self, target_level: str, target_ids: list[str], payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "target_level": target_level,
            "target_ids": target_ids,
            "payload": payload,
        }

    def _fallback_decision(self, target_level: str, target_ids: list[str], payload: dict[str, Any]) -> DebateDecision:
        issues: list[DebateIssue] = []
        if target_level == "global_plan":
            global_plan = payload.get("global_plan", {}) if isinstance(payload.get("global_plan"), dict) else {}
            if not global_plan.get("thesis"):
                issues.append(
                    DebateIssue(
                        issue_type="missing_thesis",
                        message="Global plan is missing a thesis.",
                        severity="critical",
                        must_fix=True,
                        affected_ids=target_ids,
                    )
                )
            if not global_plan.get("section_order"):
                issues.append(
                    DebateIssue(
                        issue_type="missing_section_order",
                        message="Global plan does not define a section order.",
                        severity="critical",
                        must_fix=True,
                        affected_ids=target_ids,
                    )
                )
        elif target_level == "section_plan":
            section_plan = payload.get("section_plan", {}) if isinstance(payload.get("section_plan"), dict) else {}
            if not section_plan.get("argument_moves"):
                issues.append(
                    DebateIssue(
                        issue_type="missing_argument_moves",
                        message="Section plan is missing argument moves.",
                        severity="critical",
                        must_fix=True,
                        affected_ids=target_ids,
                    )
                )
        elif target_level == "paragraph_plan":
            paragraph_plan = payload.get("paragraph_plan", {}) if isinstance(payload.get("paragraph_plan"), dict) else {}
            blocks = paragraph_plan.get("blocks", []) if isinstance(paragraph_plan.get("blocks"), list) else []
            if not blocks:
                issues.append(
                    DebateIssue(
                        issue_type="missing_blocks",
                        message="Paragraph plan contains no blocks.",
                        severity="critical",
                        must_fix=True,
                        affected_ids=target_ids,
                    )
                )
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if not block.get("claim_boundary"):
                    issues.append(
                        DebateIssue(
                            issue_type="missing_claim_boundary",
                            message="Paragraph block is missing a claim boundary.",
                            severity="critical",
                            must_fix=True,
                            affected_ids=[str(block.get("block_id") or "")],
                        )
                    )
                    break
        elif target_level == "draft_text":
            sections = payload.get("sections", []) if isinstance(payload.get("sections"), list) else []
            for section in sections:
                paragraphs = section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
                missing = [idx + 1 for idx, paragraph in enumerate(paragraphs) if not paragraph.get("citation_keys") and str(paragraph.get("move_type") or "") in {"evidence", "comparison", "gap"}]
                if missing:
                    issues.append(
                        DebateIssue(
                            issue_type="missing_citations",
                            message=f"Section {section.get('section_id', '')} has unsupported evidence-bearing paragraphs.",
                            severity="critical",
                            must_fix=True,
                            affected_ids=[section.get("section_id", "")],
                        )
                    )
        return DebateDecision(
            status="revise" if issues else "accept",
            severity="critical" if issues else "info",
            confidence=0.6 if issues else 0.5,
            revision_scope=target_level if issues and target_level in {"global_plan", "section_plan", "paragraph_plan", "draft_text"} else "none",
            affected_ids=target_ids if issues else [],
            issues=issues,
            accepted_points=[] if issues else ["rule_based_accept"],
            rejected_points=[],
            reason="rule_based_shadow_review",
        )

    def _repair_sections(self, sections: list[dict[str, Any]], findings: list[CritiqueFinding]) -> tuple[list[dict[str, Any]], list[str]]:
        critical_by_section = {}
        for finding in findings:
            if finding.severity != "CRITICAL_FLAW":
                continue
            critical_by_section.setdefault(finding.section_id, []).append(finding)

        repaired = json.loads(json.dumps(sections))
        fix_log: list[str] = []
        for section in repaired:
            section_id = section.get("section_id", "")
            if section_id not in critical_by_section:
                continue
            paragraphs = section.get("paragraphs", []) if isinstance(section.get("paragraphs"), list) else []
            for paragraph in paragraphs:
                citations = paragraph.get("citation_keys")
                allowed = []
                bundle = paragraph.get("evidence_bundle")
                if isinstance(bundle, dict):
                    allowed = bundle.get("allowed_citation_keys", []) if isinstance(bundle.get("allowed_citation_keys"), list) else []
                if not citations and allowed:
                    paragraph["citation_keys"] = allowed[: max(1, min(len(allowed), 2))]
                    paragraph["text"] = str(paragraph.get("text") or "").rstrip(". ") + " " + " ".join(f"[{key}]" for key in paragraph["citation_keys"])
                    fix_log.append(f"restored citations for {section_id}")
            if paragraphs:
                section["text"] = "\n\n".join(str(paragraph.get("text") or "").strip() for paragraph in paragraphs if str(paragraph.get("text") or "").strip())
        return repaired, fix_log


def run_shadow_review(
    sections_path: str | Path,
    matrix_path: str | Path,
    output_path: Optional[str | Path] = None,
    **kwargs,
) -> ShadowReport:
    sections = json.loads(Path(sections_path).read_text(encoding="utf-8"))
    matrix = json.loads(Path(matrix_path).read_text(encoding="utf-8"))
    reviewer = ShadowReviewer(**kwargs)
    report = reviewer.review(sections, matrix)
    if output_path:
        Path(output_path).write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _coerce_decision(content: Any, fallback: DebateDecision | None = None) -> DebateDecision:
    if isinstance(content, DebateDecision):
        return content
    payload = content if isinstance(content, dict) else {}
    issues = []
    for issue in payload.get("issues", []) if isinstance(payload.get("issues"), list) else []:
        if isinstance(issue, dict):
            issues.append(DebateIssue.model_validate(issue))
    try:
        return DebateDecision(
            status=str(payload.get("status") or (fallback.status if fallback else "accept")),
            severity=str(payload.get("severity") or (fallback.severity if fallback else "info")),
            confidence=float(payload.get("confidence") or (fallback.confidence if fallback else 0.0)),
            revision_scope=str(payload.get("revision_scope") or (fallback.revision_scope if fallback else "none")),
            affected_ids=[str(item) for item in payload.get("affected_ids", [])] if isinstance(payload.get("affected_ids"), list) else (fallback.affected_ids if fallback else []),
            issues=issues or (fallback.issues if fallback else []),
            accepted_points=[str(item) for item in payload.get("accepted_points", [])] if isinstance(payload.get("accepted_points"), list) else (fallback.accepted_points if fallback else []),
            rejected_points=[str(item) for item in payload.get("rejected_points", [])] if isinstance(payload.get("rejected_points"), list) else (fallback.rejected_points if fallback else []),
            reason=str(payload.get("reason") or (fallback.reason if fallback else "")),
        )
    except Exception:
        return fallback or DebateDecision()


def _decision_to_findings(decision: DebateDecision, sections: list[dict[str, Any]]) -> list[CritiqueFinding]:
    title_map = {str(section.get("section_id") or ""): str(section.get("title") or "") for section in sections}
    findings = []
    for issue in decision.issues:
        finding = CritiqueFinding(
            section_id=issue.affected_ids[0] if issue.affected_ids else "",
            section_title=title_map.get(issue.affected_ids[0], "") if issue.affected_ids else "",
            severity="CRITICAL_FLAW" if issue.must_fix or issue.severity.lower() == "critical" else "WARNING",
            location="general",
            claim=issue.message,
            evidence=", ".join(issue.evidence_refs),
            fix_guidance=decision.reason or "repair required",
            paper_refs=issue.evidence_refs,
        )
        findings.append(finding)
    return findings


def _section_critic_prompt(target_level: str) -> str:
    return (
        "You are the SHADOW CRITIC for a literature review workflow. "
        f"Review the payload for target level {target_level}. "
        "Return only valid JSON with fields status, severity, confidence, revision_scope, affected_ids, issues, accepted_points, rejected_points, reason. "
        "Do not rewrite text."
    )


def _audit_prompt() -> str:
    return (
        "You are the FINAL AUDITOR for a literature review workflow. "
        "Adjudicate the critic output and return only valid JSON with fields status, severity, confidence, revision_scope, affected_ids, issues, accepted_points, rejected_points, reason."
    )


def _parse_critique(raw: str, sections: list[dict[str, Any]]) -> tuple[list[CritiqueFinding], bool]:
    try:
        cleaned = str(raw or "").strip()
        fenced = re.findall(r"```json\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
        if fenced:
            cleaned = fenced[-1].strip()
        payload = json.loads(cleaned)
    except Exception:
        return [], False

    findings_payload = payload.get("findings", []) if isinstance(payload, dict) else []
    title_map = {str(section.get("section_id") or ""): str(section.get("title") or "") for section in sections}
    findings: list[CritiqueFinding] = []
    for item in findings_payload if isinstance(findings_payload, list) else []:
        if not isinstance(item, dict):
            continue
        section_id = str(item.get("section_id") or "")
        findings.append(
            CritiqueFinding(
                section_id=section_id,
                section_title=title_map.get(section_id, ""),
                severity=str(item.get("severity") or "WARNING"),
                location=str(item.get("location") or "general"),
                claim=str(item.get("claim") or ""),
                evidence=str(item.get("evidence") or ""),
                fix_guidance=str(item.get("fix_guidance") or ""),
                paper_refs=[str(ref) for ref in item.get("paper_refs", [])] if isinstance(item.get("paper_refs"), list) else [],
            )
        )
    return findings, True


def _diff_sections(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
    before_map = {str(section.get("section_id") or ""): section for section in before if isinstance(section, dict)}
    changes: list[str] = []
    for section in after:
        if not isinstance(section, dict):
            continue
        section_id = str(section.get("section_id") or "")
        fix_log = section.get("_shadow_fixes", [])
        if isinstance(fix_log, list):
            changes.extend(str(item) for item in fix_log if str(item).strip())
        prior = before_map.get(section_id, {})
        if prior.get("text") != section.get("text") and not fix_log:
            changes.append(f"updated {section_id}")
    return changes
