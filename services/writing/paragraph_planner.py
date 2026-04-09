from __future__ import annotations

from typing import Any


_MOVE_SENTENCE_BLUEPRINTS: dict[str, dict[str, str]] = {
    "framing": {"topic_role": "Introduce the subsection focus and explain why this evidence cluster matters for the review argument.", "evidence_role": "Anchor the framing in the strongest relevant evidence, themes, or matrix signals rather than generic setup.", "closing_role": "Close with a sentence that narrows toward the next evidence-bearing claim."},
    "evidence": {"topic_role": "Open with the main analytical claim for the paragraph instead of a paper-by-paper recap.", "evidence_role": "State the strongest evidence-bearing observation drawn from the planner targets and supporting points.", "closing_role": "End by interpreting what the evidence means for the section argument or the next paragraph."},
    "comparison": {"topic_role": "Set up the comparison dimension and clarify what is being contrasted.", "evidence_role": "Use the most relevant matched evidence to explain where studies converge or diverge.", "closing_role": "Close by stating the comparative takeaway and transition into the remaining limitation or implication."},
    "gap": {"topic_role": "Name the unresolved issue directly and frame it as a review-relevant limitation in the evidence base.", "evidence_role": "Point to the partial evidence or reporting pattern that makes the gap visible.", "closing_role": "End with the implication of leaving this gap unresolved and a transition toward synthesis or future work."},
    "synthesis": {"topic_role": "Open with the field-level takeaway that follows from the preceding evidence.", "evidence_role": "Briefly restate the strongest supporting pattern or tension that justifies the synthesis.", "closing_role": "Conclude with a transition that either closes the section or opens the next analytical move."},
}

_CRITICAL_FOCUS_BLUEPRINTS: dict[str, dict[str, str]] = {
    "core_question": {
        "topic_role": "State the core research question of the theme and explain why it matters for the overall scoping review.",
        "evidence_role": "Identify the shared analytical problem, population, or setting that keeps the reviewed studies comparable enough to discuss together.",
        "closing_role": "Close by pointing toward the first area of convergence in the reviewed literature.",
    },
    "convergence": {
        "topic_role": "Open with the strongest area of agreement rather than a descriptive list of studies.",
        "evidence_role": "Use the most grounded findings to show what prior research consistently reports within this theme.",
        "closing_role": "End by marking the boundary of that agreement before the section turns to methodological or contextual variation.",
    },
    "method_lens": {
        "topic_role": "Clarify which methodological, contextual, or measurement differences matter most for interpreting this theme.",
        "evidence_role": "Describe the main study designs, contexts, datasets, or outcome measures used across the reviewed studies.",
        "closing_role": "Close by explaining how those design choices shape what can and cannot be compared directly.",
    },
    "conflict_sources": {
        "topic_role": "Name where the literature diverges and identify the most plausible sources of disagreement.",
        "evidence_role": "Use grounded examples to show whether disagreement comes from context, sample, metric definitions, or study design.",
        "closing_role": "End by translating that divergence into a bounded interpretive claim rather than a vague gap statement.",
    },
    "field_takeaway": {
        "topic_role": "State the theme-level takeaway that remains after accounting for the main convergences and divergences.",
        "evidence_role": "Restate only the strongest supporting pattern or tension needed to justify that takeaway.",
        "closing_role": "Close with the key boundary conditions that keep the synthesis appropriately cautious.",
    },
    "research_need": {
        "topic_role": "Name the unresolved issue as a concrete research need rather than a generic lack-of-work statement.",
        "evidence_role": "Show which partial reporting pattern or comparison limit makes this unresolved issue visible.",
        "closing_role": "End with the implication of leaving this issue unresolved for future scoping or comparative work.",
    },
}


def build_paragraph_plans(section_plans: list[dict[str, Any]], matrix: list[dict[str, Any]], verified_gaps: list[dict[str, Any]], synthesis_map: dict[str, Any] | None = None, organization: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return [build_paragraph_plan(section_plan, matrix, verified_gaps, synthesis_map=synthesis_map, organization=organization) for section_plan in section_plans if isinstance(section_plan, dict)]


def build_paragraph_plan(section_plan: dict[str, Any], matrix: list[dict[str, Any]], verified_gaps: list[dict[str, Any]], synthesis_map: dict[str, Any] | None = None, organization: dict[str, Any] | None = None) -> dict[str, Any]:
    del synthesis_map, organization
    known_ids=[str(row.get('paper_id') or '').strip() for row in matrix if str(row.get('paper_id') or '').strip()]
    blocks=[]
    for idx, move in enumerate(section_plan.get('argument_moves', []), start=1):
        if not isinstance(move, dict):
            continue
        move_type=str(move.get('move_type') or 'synthesis')
        critical_focus = str(move.get('critical_focus') or '').strip()
        blueprint=_sentence_blueprint(move_type, critical_focus)
        citation_targets=_string_list(move.get('citation_targets'))
        supporting_citations=_string_list(move.get('supporting_citations')) or citation_targets
        gap_refs=move.get('gap_refs', []) if isinstance(move.get('gap_refs'), list) else []
        comparison_dimensions=_string_list(move.get('comparison_dimensions'))
        supporting_points=_dedupe([str(point).strip() for point in move.get('supporting_points', []) if str(point).strip()])
        if move_type == 'gap' and not supporting_points:
            supporting_points=_dedupe([str(item.get('gap_statement') or '').strip() for item in gap_refs or verified_gaps[:1] if str(item.get('gap_statement') or '').strip()])
        allowed=_dedupe([key for key in citation_targets + supporting_citations if key in known_ids] or citation_targets + supporting_citations)
        blocks.append({
            'block_id': f"{section_plan.get('section_id', 'sec')}-block-{idx}",
            'move_id': move.get('move_id', ''),
            'move_type': move_type,
            'critical_focus': critical_focus,
            'comparison_dimensions': comparison_dimensions,
            'purpose': move.get('purpose', ''),
            'intended_purpose': move.get('purpose', ''),
            'theme_refs': move.get('theme_refs', []),
            'gap_refs': gap_refs,
            'citation_targets': citation_targets,
            'supporting_citations': supporting_citations,
            'supporting_points': supporting_points,
            'local_study_count': len(allowed or citation_targets or supporting_citations),
            'rhetorical_role': move_type,
            'required_evidence_count': 1 if move_type in {'evidence','comparison','gap'} else 0,
            'max_citations': min(3, max(1, len(allowed))) if allowed else 0,
            'allowed_citation_keys': allowed,
            'coverage_policy': 'grounded_only' if move_type in {'evidence','comparison','gap'} else 'optional',
            'must_include_gap_statement': move_type == 'gap',
            'claim_boundary': supporting_points[:2] or [move.get('purpose', '')],
            'must_not_say': ['unsupported generalization', 'invented citation', 'claim beyond allowed evidence'],
            'forbidden_patterns': ['paper-by-paper recap', 'uncited claim'] if move_type in {'evidence','comparison','gap'} else ['generic filler'],
            'evidence_bundle_id': f"{section_plan.get('section_id', 'sec')}-block-{idx}-evidence",
            'polish_eligible': move_type in {'synthesis','comparison','contradiction','gap'},
            'sentence_plan': [
                {'role': 'topic', 'directive': blueprint['topic_role']},
                {'role': 'evidence', 'directive': blueprint['evidence_role']},
                {'role': 'closing', 'directive': blueprint['closing_role']},
            ],
        })
    return {
        'section_id': section_plan.get('section_id', ''),
        'title': section_plan.get('title', ''),
        'section_role': section_plan.get('section_role', section_plan.get('role', 'body')),
        'section_goal': section_plan.get('section_goal', ''),
        'blocks': blocks,
    }

def _sentence_blueprint(move_type: str, critical_focus: str | None = None) -> dict[str, str]:
    focus = str(critical_focus or '').strip()
    if focus and focus in _CRITICAL_FOCUS_BLUEPRINTS:
        return _CRITICAL_FOCUS_BLUEPRINTS[focus]
    return _MOVE_SENTENCE_BLUEPRINTS.get(move_type, _MOVE_SENTENCE_BLUEPRINTS['synthesis'])


def _string_list(value: Any) -> list[str]:
    if value is None: return []
    if isinstance(value, str): return [value.strip()] if value.strip() else []
    if isinstance(value, (list, tuple, set)): return [str(item).strip() for item in value if str(item).strip()]
    text = str(value).strip()
    return [text] if text else []


def _dedupe(items: list[str]) -> list[str]:
    seen=set(); out=[]
    for item in items:
        if item not in seen:
            seen.add(item); out.append(item)
    return out
