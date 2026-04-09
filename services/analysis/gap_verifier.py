from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from services.llm.adapter import LLMAdapter
from .gap_normalizers import normalize_gap_list


_DEF_PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "gap" / "verifier_system.txt"
_WORD_RE = re.compile(r"[a-z][a-z0-9_+-]{1,}")
_CONTEXT_TERMS = {
    "signalized",
    "unsignalized",
    "intersection",
    "midblock",
    "crosswalk",
    "urban",
    "suburban",
    "vr",
    "virtual",
    "simulator",
    "field",
    "street",
    "roadside",
    "lab",
    "campus",
    "roundabout",
}
_SAMPLE_TERMS = {
    "older",
    "elderly",
    "younger",
    "young",
    "adult",
    "adults",
    "child",
    "children",
    "adolescent",
    "student",
    "students",
    "participant",
    "participants",
    "pedestrian",
    "pedestrians",
    "female",
    "male",
}


def verify_gaps(candidate_gaps: list[dict[str, Any]], coverage: dict[str, Any], matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Verify gaps conservatively with deterministic evidence checks."""
    return _verify_gaps_rule_based(candidate_gaps, coverage, matrix)


def _verify_gaps_llm(llm: LLMAdapter, candidate_gaps: list[dict[str, Any]], coverage: dict[str, Any], matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    system_prompt = _DEF_PROMPT_PATH.read_text(encoding="utf-8") + "\nReturn JSON with key verified_gaps as a list of structured gaps."
    user_prompt = (
        "Verify the following candidate literature-review gaps. Add counter evidence where needed and calibrate status.\n\n"
        f"Candidate gaps:\n{json.dumps(candidate_gaps, ensure_ascii=False)}\n\n"
        f"Coverage:\n{json.dumps(coverage, ensure_ascii=False)}\n\n"
        f"Matrix:\n{json.dumps(matrix, ensure_ascii=False)}"
    )
    response = llm.generate_json(system_prompt, user_prompt)
    payload = response.content
    items = payload.get("verified_gaps") if isinstance(payload, dict) else []
    normalized = normalize_gap_list(items, default_status="verified")
    return normalized or _verify_gaps_rule_based(candidate_gaps, coverage, matrix)


def _verify_gaps_rule_based(candidate_gaps: list[dict[str, Any]], coverage: dict[str, Any], matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    verified: list[dict[str, Any]] = []
    has_chinese = coverage.get("language_distribution", {}).get("chinese", 0) > 0 or coverage.get("chinese_coverage_count", 0) > 0
    metric_counter = _value_counter(matrix, "metrics")
    method_counter = _value_counter(matrix, "method_family")
    context_counter = _context_signal_counter(matrix)
    sample_counter = _sample_signal_counter(matrix)

    for gap in candidate_gaps:
        item = dict(gap)
        gap_type = str(item.get("gap_type") or "").lower()
        counter_evidence = list(item.get("counter_evidence", []))

        if gap_type == "language" and has_chinese:
            counter_evidence.append("Chinese-language or Chinese-context coverage exists in the current profile set.")
        elif gap_type == "metric_heterogeneity":
            if len(metric_counter) <= 1 and sum(metric_counter.values()) >= 2:
                counter_evidence.append("Metric reporting is already relatively consistent across the current evidence set.")
        elif gap_type == "methodological_heterogeneity":
            if len(method_counter) <= 1:
                counter_evidence.append("The current literature set is methodologically narrow rather than heterogeneous.")
        elif gap_type == "context_heterogeneity":
            if len(context_counter) <= 1:
                counter_evidence.append("The current literature set does not show enough context variation to verify a context heterogeneity gap.")
        elif gap_type == "sample_heterogeneity":
            if len(sample_counter) <= 1:
                counter_evidence.append("The current literature set does not expose enough sample variation to verify a sample heterogeneity gap.")
        elif gap_type == "comparison":
            supporting = " ".join(str(x) for x in item.get("supporting_evidence", []))
            if "contradiction_count=0" in supporting:
                counter_evidence.append("No cross-paper contradiction signal remained after normalization.")
        elif gap_type == "evaluation":
            metric_rows = sum(1 for row in matrix if row.get("metrics"))
            if metric_rows > 0:
                counter_evidence.append(f"Found {metric_rows} matrix rows with metric information.")

        item["counter_evidence"] = counter_evidence
        item["status"] = "verified" if not counter_evidence else "rejected"
        item.update(_structured_gap_fields(item, coverage, matrix))
        verified.append(item)

    return verified


def _structured_gap_fields(gap: dict[str, Any], coverage: dict[str, Any], matrix: list[dict[str, Any]]) -> dict[str, Any]:
    gap_type = str(gap.get("gap_type") or "coverage").lower()
    paper_ids = _select_partial_evidence_paper_ids(gap_type, matrix)
    paper_count = coverage.get("paper_count", len({row.get("paper_id") for row in matrix if row.get("paper_id")}))
    chinese_count = coverage.get("chinese_coverage_count", 0)
    metric_counter = _value_counter(matrix, "metrics")
    method_counter = _value_counter(matrix, "method_family")
    context_counter = _context_signal_counter(matrix)
    sample_counter = _sample_signal_counter(matrix)

    partial_summary = ""
    why_insufficient = ""
    practical_consequence = ""
    research_need = ""

    if gap_type == "language":
        partial_summary = (
            f"The current corpus covers {paper_count} papers, but only {chinese_count} Chinese-language or Chinese-context studies are explicitly represented."
        )
        why_insufficient = (
            "the available evidence is drawn from a narrow language and context distribution, so transferability to underrepresented settings cannot be checked"
        )
        practical_consequence = (
            "review conclusions may overfit the dominant publication languages and miss region-specific behavioral or deployment conditions"
        )
        research_need = (
            "targeted inclusion and comparative analysis of Chinese-language or Chinese-context studies with compatible reporting fields"
        )
    elif gap_type == "context_heterogeneity":
        contexts = ", ".join(label for label, _ in context_counter.most_common(4)) or "multiple road and study settings"
        partial_summary = (
            f"The included studies span contexts such as {contexts}, but the evidence remains distributed across non-equivalent settings."
        )
        why_insufficient = (
            "results from signalized and unsignalized sites, intersections and midblock crossings, and field versus simulated settings cannot yet be compared on a like-for-like basis"
        )
        practical_consequence = (
            "the review can identify recurring themes, but it cannot determine whether observed differences reflect real context effects or mismatched study settings"
        )
        research_need = (
            "comparative study designs and review charting conventions that align road context, setting type, and reporting windows across studies"
        )
    elif gap_type == "metric_heterogeneity":
        metrics = ", ".join(label for label, _ in metric_counter.most_common(4)) or "several non-equivalent outcome variables"
        partial_summary = (
            f"Outcome reporting currently relies on metrics such as {metrics}, but they are not described with a common comparison standard."
        )
        why_insufficient = (
            "studies report different dependent variables and operational definitions, which limits any direct synthesis of effect size or performance patterns"
        )
        practical_consequence = (
            "review conclusions must stay qualitative because apparently related findings cannot yet be normalized across incompatible metric definitions"
        )
        research_need = (
            "aligned outcome definitions and clearer metric reporting conventions that support stronger cross-study comparison"
        )
    elif gap_type == "sample_heterogeneity":
        samples = ", ".join(label for label, _ in sample_counter.most_common(5)) or "mixed pedestrian populations"
        partial_summary = (
            f"The literature mixes sample descriptors such as {samples}, but the participant groups are not described consistently enough for direct transfer across studies."
        )
        why_insufficient = (
            "sample composition varies across age groups, participant pools, and study populations, making it hard to know whether reported effects reflect true behavioral differences or population mismatch"
        )
        practical_consequence = (
            "field-level conclusions may overgeneralize findings that are actually tied to a narrow participant group or recruitment context"
        )
        research_need = (
            "more explicit reporting of participant characteristics and more systematic comparison across population groups"
        )
    elif gap_type == "methodological_heterogeneity":
        methods = ", ".join(label for label, _ in method_counter.most_common(5)) or "mixed study designs"
        partial_summary = (
            f"The evidence base combines methods such as {methods}, but these approaches operate with different evidence boundaries and inferential strengths."
        )
        why_insufficient = (
            "observational, experimental, simulation, eye-tracking, and modeling studies cannot be treated as interchangeable evidence sources without stronger justification"
        )
        practical_consequence = (
            "apparent agreement across papers may reflect method-specific framing rather than a stable substantive consensus"
        )
        research_need = (
            "clearer method-specific interpretation boundaries and review syntheses that compare findings only where study designs are genuinely commensurable"
        )
    elif gap_type == "comparison":
        partial_summary = (
            f"The matrix retains {len(matrix)} charted findings, indicating partially overlapping evidence but unresolved cross-paper differences."
        )
        why_insufficient = (
            "studies that appear comparable still use different task definitions, context windows, or comparison criteria, which weakens direct alignment"
        )
        practical_consequence = (
            "reviewers cannot distinguish true substantive disagreement from artifacts introduced by inconsistent comparison setup"
        )
        research_need = (
            "head-to-head study designs or review matrices that standardize task grouping, claim framing, and contradiction checks across papers"
        )
    elif gap_type == "evaluation":
        metric_rows = sum(1 for row in matrix if row.get("metrics"))
        partial_summary = (
            f"The corpus contains {len(matrix)} charted findings, but only {metric_rows} rows expose reusable outcome information for cross-study evaluation."
        )
        why_insufficient = (
            "too few studies report outcome metrics in a consistent, reusable form for rigorous comparison or downstream benchmarking"
        )
        practical_consequence = (
            "section-level synthesis must stay narrative because cross-paper performance claims cannot be normalized with confidence"
        )
        research_need = (
            "common evaluation protocols and explicit metric reporting conventions that let future reviews compare outcomes on the same scale"
        )
    else:
        partial_summary = (
            f"The current evidence base includes {paper_count} papers and {len(matrix)} charted findings that partially touch this topic, but the support remains fragmented."
        )
        why_insufficient = (
            "the available studies do not yet cover the gap with enough breadth, alignment, or reporting detail to support a strong synthesis"
        )
        practical_consequence = (
            "the review can identify the direction of the problem, but it cannot yet generalize a stable field-level conclusion"
        )
        research_need = (
            "additional studies that extend coverage while using directly comparable task, method, and reporting definitions"
        )

    return {
        "partial_evidence_paper_ids": paper_ids,
        "partial_evidence_summary": partial_summary,
        "why_insufficient": why_insufficient,
        "practical_consequence": practical_consequence,
        "research_need": research_need,
        "resolution_needed": research_need,
        "partial_evidence": gap.get("partial_evidence") or partial_summary,
        "insufficiency_reason": gap.get("insufficiency_reason") or why_insufficient,
        "consequence": gap.get("consequence") or practical_consequence,
    }


def _select_partial_evidence_paper_ids(gap_type: str, matrix: list[dict[str, Any]]) -> list[str]:
    if not matrix:
        return []

    def row_score(row: dict[str, Any]) -> int:
        score = 0
        if row.get("paper_id"):
            score += 1
        if gap_type == "metric_heterogeneity" and row.get("metrics"):
            score += 3
        if gap_type == "methodological_heterogeneity" and row.get("method_family"):
            score += 3
        if gap_type == "context_heterogeneity" and (_split_values(row.get("datasets")) or _context_signal_counter([row])):
            score += 3
        if gap_type == "sample_heterogeneity" and _sample_signal_counter([row]):
            score += 3
        if gap_type == "language" and (row.get("title") or row.get("research_problem") or row.get("datasets")):
            score += 2
        if row.get("limitations"):
            score += 1
        if row.get("notes"):
            score += 1
        return score

    ranked = sorted(matrix, key=row_score, reverse=True)
    picked: list[str] = []
    for row in ranked:
        paper_id = row.get("paper_id")
        if paper_id and paper_id not in picked:
            picked.append(paper_id)
        if len(picked) >= 3:
            break
    return picked


def _value_counter(matrix: list[dict[str, Any]], field: str) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        counter.update(_split_values(row.get(field)))
    return counter


def _context_signal_counter(matrix: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        tokens = _tokenize(
            " ".join(
                [
                    str(row.get("datasets") or ""),
                    str(row.get("title") or ""),
                    str(row.get("research_problem") or ""),
                    str(row.get("claim_text") or ""),
                    str(row.get("limitations") or ""),
                    str(row.get("notes") or ""),
                ]
            )
        )
        for term in _CONTEXT_TERMS:
            if term in tokens:
                counter[term.replace("_", " ")] += 1
    return counter


def _sample_signal_counter(matrix: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for row in matrix:
        tokens = _tokenize(
            " ".join(
                [
                    str(row.get("datasets") or ""),
                    str(row.get("title") or ""),
                    str(row.get("research_problem") or ""),
                    str(row.get("claim_text") or ""),
                    str(row.get("limitations") or ""),
                    str(row.get("notes") or ""),
                ]
            )
        )
        for term in _SAMPLE_TERMS:
            if term in tokens:
                counter[term.replace("_", " ")] += 1
    return counter


def _split_values(value: Any) -> list[str]:
    if value is None:
        return []
    raw = value if isinstance(value, list) else str(value).split(";")
    values: list[str] = []
    for item in raw:
        cleaned = str(item).strip()
        if cleaned and cleaned.lower() not in {"none", "n/a"}:
            values.append(cleaned)
    return values


def _tokenize(value: Any) -> set[str]:
    text = str(value or "").lower().replace("e_hmi", "ehmi")
    return set(_WORD_RE.findall(text))
