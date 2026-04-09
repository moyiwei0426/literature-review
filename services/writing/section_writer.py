from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from services.review.study_identity import build_canonical_paper_id_map, canonical_paper_count
from services.llm.adapter import LLMAdapter
from .conclusion_builder import build_conclusion_artifact, build_conclusion_text
from .normalizers import normalize_sections
from .gap_section_builder import build_gap_section, has_structured_gap_data
from .section_planner import build_section_plans
from .paragraph_planner import build_paragraph_plans
from .evidence_bundle import build_evidence_bundle


PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "writing" / "section_system.txt"

_STRUCTURED_SECTION_PREFIXES = ("Research Theme:", "Method Focus:", "Task Focus:", "Factor Focus:", "Scenario Focus:")


def write_sections(
    outline: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
    section_plans: list[dict[str, Any]] | None = None,
    paragraph_plans: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    llm = LLMAdapter()
    if llm.provider != "stub" and llm.base_url and llm._has_auth():
        try:
            return _write_sections_llm(
                llm, outline, matrix, verified_gaps,
                synthesis_map=synthesis_map, organization=organization,
                section_plans=section_plans, paragraph_plans=paragraph_plans,
            )
        except Exception:
            pass
    return _write_sections_rule_based(outline, matrix, verified_gaps, synthesis_map=synthesis_map, organization=organization)


def _write_sections_llm(
    llm: LLMAdapter,
    outline: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
    section_plans: list[dict[str, Any]] | None = None,
    paragraph_plans: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    # Load learning corpus context to inject into prompt
    learning_ref = _build_learning_context()

    # Build plans if not provided so we can annotate LLM output with move metadata
    if section_plans is None or paragraph_plans is None:
        _sp, _pp = _build_plan_maps(outline, matrix, verified_gaps, synthesis_map, organization)
        section_plans = section_plans or list(_sp.values())
        paragraph_plans = paragraph_plans or list(_pp.values())

    system_prompt = PROMPT_PATH.read_text(encoding="utf-8") + "\n" + learning_ref + "\nReturn ONLY JSON with key sections as a list of section drafts. Each item must contain: section_id, title, text. Write substantive academic prose, not placeholders."
    user_prompt = (
        "Write concise review-ready section drafts from the outline, verified gaps, and comparison matrix.\n\n"
        f"Outline:\n{json.dumps(outline, ensure_ascii=False)}\n\n"
        f"Verified gaps:\n{json.dumps(verified_gaps, ensure_ascii=False)}\n\n"
        f"Matrix:\n{json.dumps(matrix, ensure_ascii=False)}"
    )
    if organization:
        user_prompt += f"\n\nOrganization:\n{json.dumps(organization, ensure_ascii=False)}"
    if synthesis_map:
        user_prompt += f"\n\nSynthesis map:\n{json.dumps(synthesis_map, ensure_ascii=False)}"
    response = llm.generate_json(system_prompt, user_prompt)
    if isinstance(response.content, dict):
        raw_sections = response.content.get("sections") or response.content.get("data") or []
    elif isinstance(response.content, list):
        raw_sections = response.content
    else:
        raw_sections = []
    sections = normalize_sections(raw_sections, outline)

    # Annotate LLM sections with paragraph-level move metadata from paragraph_plans
    sections = _annotate_sections_with_plan_metadata(sections, section_plans, paragraph_plans)

    return sections or _write_sections_rule_based(outline, matrix, verified_gaps, synthesis_map=synthesis_map, organization=organization)


def _build_learning_context() -> str:
    """Load key writing patterns from review_learning corpus for injection into LLM prompt."""
    try:
        patterns_path = Path(__file__).resolve().parents[2] / "knowledge" / "review_learning" / "writing_patterns.md"
        blueprints_path = Path(__file__).resolve().parents[2] / "knowledge" / "review_learning" / "section_blueprints.md"
        patterns = patterns_path.read_text(encoding="utf-8") if patterns_path.exists() else ""
        blueprints = blueprints_path.read_text(encoding="utf-8") if blueprints_path.exists() else ""
        if patterns or blueprints:
            return (
                "\n\n## ADDITIONAL WRITING GUIDANCE FROM REVIEW_LEARNING_CORPUS\n"
                + "Do NOT deviate from the following patterns:\n"
                + patterns[:3000]
                + "\n\n## SECTION BLUEPRINTS\n"
                + blueprints[:2000]
            )
    except Exception:
        pass
    return ""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _humanize(text: str) -> str:
    """Replace underscores with spaces, then title-case the result."""
    if not text or text == "None":
        return ""
    # Named replacements BEFORE underscore split
    text = text.replace("e_hmi", "eHMI").replace("ehmi", "eHMI")
    # Split on underscore, rejoin with spaces
    text = " ".join(text.split("_"))
    # Known special cases / acronyms
    text = re.sub(r"\behmi\b", "eHMI", text, flags=re.IGNORECASE)
    text = re.sub(r"\bav\b", "AV", text)
    text = re.sub(r"\bmachine learning\b", "machine learning", text, flags=re.IGNORECASE)
    text = re.sub(r"\bdeep learning\b", "deep learning", text, flags=re.IGNORECASE)
    text = re.sub(r"\bneural network\b", "neural network", text, flags=re.IGNORECASE)
    text = re.sub(r"\biot\b", "IoT", text, flags=re.IGNORECASE)
    # Collapse multiple spaces
    text = re.sub(r"  +", " ", text)
    return text.strip()


def _dedupe_mixed(items: list[str]) -> list[str]:
    seen, out = set(), []
    for i in items:
        if i and i.lower() not in seen:
            seen.add(i.lower())
            out.append(i)
    return out


def _token_set(value: Any) -> set[str]:
    text = str(value or "").lower().replace("e_hmi", "ehmi")
    return set(re.findall(r"[a-z][a-z0-9_+-]{1,}", text))


def _dedupe_preserve(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.strip().lower()
        if key and key not in seen:
            seen.add(key)
            out.append(item.strip())
    return out


# ---------------------------------------------------------------------------
# Pre-compute matrix statistics
# ---------------------------------------------------------------------------

def _select_relevant_rows(section: dict[str, Any], matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    title = (section.get("title") or "").lower()
    objective = (section.get("objective") or "").lower()
    cue = f"{title} {objective}"
    cue_tokens = set(re.findall(r"[a-z][a-z0-9]{2,}", cue))
    if not cue_tokens:
        return matrix

    scored: list[tuple[int, dict[str, Any]]] = []
    for row in matrix:
        hay = " ".join([
            row.get("title", ""),
            row.get("research_problem", ""),
            row.get("method_family", ""),
            row.get("tasks", ""),
            row.get("claim_text", ""),
            row.get("datasets", ""),
        ]).lower()
        row_tokens = set(re.findall(r"[a-z][a-z0-9]{2,}", hay))
        score = len(cue_tokens & row_tokens)
        if score > 0:
            scored.append((score, row))

    if not scored:
        return matrix
    scored.sort(key=lambda x: x[0], reverse=True)
    return [row for _, row in scored[: max(3, min(8, len(scored)))]]


def _matrix_stats(matrix: list[dict[str, Any]]) -> dict[str, Any]:
    paper_ids = _dedupe_mixed([r.get("paper_id", "") for r in matrix if r.get("paper_id")])
    method_families = _dedupe_mixed([
        _humanize(r.get("method_family", "")) for r in matrix
        if r.get("method_family") and r.get("method_family") not in ("None", "none")
    ])
    tasks = _dedupe_mixed([
        _humanize(t) for r in matrix if r.get("tasks")
        for t in r["tasks"].split("; ")
        if t and t not in ("None", "none")
    ])
    metrics = _dedupe_mixed([
        _humanize(r.get("metrics", "")) for r in matrix
        if r.get("metrics") and r.get("metrics") not in ("None", "none")
    ])
    claims = [
        (r.get("paper_id", ""), r.get("claim_text", ""))
        for r in matrix if r.get("claim_text")
    ]
    return {
        "paper_ids": paper_ids,
        "method_families": method_families,
        "tasks": tasks,
        "metrics": metrics,
        "claims": claims,
    }


def _gap_stats(verified_gaps: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "statements": [g.get("gap_statement", "") for g in verified_gaps if g.get("gap_statement")],
        "severities": {g.get("gap_id", ""): g.get("severity", "medium") for g in verified_gaps},
        "all": verified_gaps,
    }


# ---------------------------------------------------------------------------
# Section-specific builders
# ---------------------------------------------------------------------------

def _build_intro(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    n = len(stats["paper_ids"])
    tasks = stats["tasks"]
    methods = stats["method_families"]
    claims = stats["claims"]
    gaps = gap_stats["statements"]

    task_str = (", ".join(_humanize(t) for t in tasks[:3])) if tasks else "various pedestrian and traffic behavior topics"
    method_str = (", ".join(methods[:3])) if methods else "varied methodological approaches"
    claim_count = len(claims)
    gap_count = len(gaps)

    if n <= 1:
        opening = (
            f"This review synthesizes the currently available evidence on {task_str}. "
            f"The working matrix presently contains a very small evidence base, with {claim_count} grounded claim{'s' if claim_count != 1 else ''} "
            f"and {method_str} as the main analytical lens."
        )
    else:
        opening = (
            f"This review synthesizes evidence from {n} papers examining {task_str}, "
            f"with findings organized around {claim_count} grounded pattern{'s' if claim_count != 1 else ''} charted across the reviewed studies. "
            f"The reviewed evidence employs {method_str} as primary analytical frameworks."
        )

    challenge = (
        " A persistent challenge in this literature is the heterogeneity in how studies operationalize "
        "crossing behavior constructs, report metrics, and handle context specificity, "
        "factors that collectively limit direct cross-study comparison."
    )

    scope = (
        " This review structures its analysis around methodological families, "
        "task-level performance patterns, metric reporting practices, and the verified gap profile "
        f"({gap_count} gap signal{'s' if gap_count != 1 else ''}), moving beyond siloed paper summaries toward a structured evidence synthesis."
    )

    roadmap = (
        " The review is organized as follows: "
        "Section 2 examines methodological approaches and their representational tradeoffs; "
        "Section 3 addresses task-level findings and performance patterns; "
        "Section 4 evaluates metric reporting and comparability; "
        "Section 5 identifies verified research gaps and implications; "
        "Section 6 provides a field-level synthesis and research priorities."
    )

    text = _clean_underscores(opening + challenge + scope + roadmap)
    return text

def _build_methods(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    methods = stats["method_families"]

    if not methods:
        return "The reviewed literature employs a diversity of methodological approaches. Key tradeoffs between ecological validity, internal validity, and interpretability are discussed below."

    paragraphs = []
    method_strengths = {
        "discrete choice model": "offers interpretable policy-relevant parameters but relies on strong distributional assumptions",
        "social force model": "captures emergent group behaviors including collective waiting dynamics but requires careful parameter calibration",
        "cellular automaton": "computationally tractable for large-scale simulation but discretizes continuous pedestrian motion",
        "machine learning": "achieves high predictive accuracy on benchmark datasets but offers limited causal interpretation",
        "neural network": "captures complex nonlinear interactions but requires large training corpora and performs poorly out-of-distribution",
        "random forest": "provides feature importance rankings interpretable to practitioners but cannot represent sequential decision dynamics",
        "support vector machine": "effective in high-dimensional feature spaces but sensitive to kernel choice and scaling",
        "data driven": "captures patterns in observed data but cannot by itself support counterfactual policy analysis",
        "rule based": "is transparent and interpretable but limited in handling stochastic pedestrian behavior",
    }

    for i, method in enumerate(methods[:5]):
        method_lower = method.lower()
        strength = next(
            (v for k, v in method_strengths.items() if k in method_lower),
            "this approach has characteristic strengths and limitations that need to be interpreted cautiously"
        )

        para = f"The {_humanize(method)} family {'constitutes' if i == 0 else 'represents'} "
        para += f"a {'primary' if i < 2 else 'secondary'} methodological strand in the reviewed literature. "
        para += f"{strength[0].upper() + strength[1:]}. "
        para += "Evidence across reviewed studies suggests that this approach "
        para += "is particularly well-suited to analyzing "
        para += f"{'pedestrian-vehicle interaction patterns' if 'force' in method_lower or 'automaton' in method_lower else 'crossing decision determinants under specific traffic conditions'}. "
        para += "Limitations of this approach include reduced generalizability to contexts with substantially different "
        para += f"{'group compositions' if 'force' in method_lower else 'traffic signal configurations'}."

        paragraphs.append(_clean_underscores(para))

    if len(methods) == 1:
        cross = (
            f"The current evidence base is concentrated in a single methodological family ({methods[0]}), "
            "which makes the review analytically coherent but also limits the strength of cross-method comparison. "
            "Broader validation across additional paradigms is still needed before stronger claims about methodological tradeoffs can be made."
        )
    else:
        cross = (
            f"Across these {len(methods)} methodological families, a clear tension emerges between "
            "interpretive richness and predictive performance. "
            "Structural models, including discrete choice and social force approaches, provide parameters "
            "directly interpretable for traffic engineering and policy purposes, "
            "whereas data-driven approaches achieve higher predictive accuracy on specific benchmark datasets "
            "but lack comparable policy utility. "
            "No single paradigm has been validated across the full range of "
            "pedestrian populations, traffic environments, and signal configurations represented in this corpus."
        )

    return " ".join(paragraphs) + " " + _clean_underscores(cross)

def _build_tasks(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    tasks = stats["tasks"]
    methods = stats["method_families"]
    metrics = stats["metrics"]
    claims = stats["claims"]
    n = len(stats["paper_ids"])

    if not tasks:
        return f"This review covers {n} paper{'s' if n != 1 else ''} addressing {', '.join(methods[:3]) if methods else 'varied analytical tasks'}. Performance claims vary substantially across task types, limiting direct cross-study comparison."

    task_str = ", ".join(_humanize(t) for t in tasks[:5])
    metric_str = ", ".join(_humanize(m) for m in metrics[:4]) if metrics else "varied performance metrics"
    claim_total = len([c for c in claims if c[1]])

    opening = (
        f"The reviewed literature addresses a heterogeneous set of crossing-related tasks, "
        f"including {task_str}. "
        f"This task diversity reflects the variety of questions the field has sought to answer: "
        f"from predicting individual crossing initiation decisions to evaluating system-level safety outcomes."
    )

    if claim_total <= 1:
        evidence = (
            "Task-level evidence remains thin in the current matrix, so the available comparison should be read as an early signal rather than a settled ranking of task performance. "
            f"The strongest directly grounded observation concerns {_humanize(tasks[0]) if tasks else 'the main task focus'}, "
            f"and the reported metrics include {metric_str}. "
            "Even at this scale, metric reporting heterogeneity is already visible, which makes direct comparison difficult without explicit normalization."
        )
    else:
        evidence = (
            f"Performance claims vary significantly across task categories. "
            f"Task-level performance is most consistently reported for {_humanize(tasks[0]) if tasks else 'the primary task'}, "
            f"where {claim_total} grounded evidence claim{'s' if claim_total != 1 else ''} were extracted from the reviewed studies. "
            f"Reported metrics include: {metric_str}. "
            "Metric reporting heterogeneity is substantial, with some studies reporting normalized rates "
            "while others report absolute counts or time-based measures, making cross-study performance comparison difficult without explicit normalization."
        )

    closing = (
        "A cross-cutting observation is that task definitions themselves vary across studies: "
        "what constitutes a 'crossing violation' or an 'acceptable gap' is operationalized differently "
        "across contexts, contributing to the apparent heterogeneity in findings. "
        "Standardizing task and metric definitions would substantially improve comparability across studies."
    )

    return _clean_underscores(opening + " " + evidence + " " + closing)

def _build_metrics(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    metrics = stats["metrics"]
    tasks = stats["tasks"]
    claims = stats["claims"]
    n = len(stats["paper_ids"])

    if not metrics:
        return "Metric reporting across the reviewed literature is heterogeneous, with studies using varied normalization approaches and reporting conventions. This heterogeneity limits the ability to draw rigorous cross-paper comparisons."

    metric_str = ", ".join(_humanize(m) for m in metrics[:5])
    task_str = _humanize(tasks[0]) if tasks else "crossing behavior"

    opening = (
        f"Reported metrics in the reviewed literature span multiple dimensions of crossing behavior "
        f"and traffic system performance, including: {metric_str}. "
        f"Performance reporting is most complete for {task_str} tasks."
    )

    heterogeneity = (
        "Metric reporting practices vary considerably across papers in two key respects. "
        "First, normalization approaches differ: some studies express outcomes as normalized rates "
        "per unit time or per pedestrian, while others report raw counts. "
        "Second, the temporal resolution of reported metrics ranges from instantaneous "
        "(e.g., crossing initiation delay at a single phase) to aggregate "
        "(e.g., violation frequency over a multi-hour observation window). "
        "These differences make direct cross-study comparison difficult without explicit standardization."
    )

    implication = (
        "Addressing this heterogeneity will require consensus on metric definitions "
        "and reporting standards within the pedestrian behavior modeling community. "
        "The absence of such standards currently forces reviewers to rely on narrative synthesis "
        "rather than formal meta-analysis, limiting the precision of conclusions that can be drawn."
    )

    return _clean_underscores(opening + " " + heterogeneity + " " + implication)


def _build_gaps(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    gaps = gap_stats["all"]
    severities = gap_stats["severities"]
    n_papers = len(stats["paper_ids"])

    if not gaps:
        return (
            "Analysis of the current literature corpus reveals gaps in coverage, methodological rigor, and evaluation standardization. "
            "Specific gaps, their evidence anchors, and their severity are detailed in the evidence matrix. "
            "Addressing these gaps will require coordinated effort across study design, measurement, and reporting practices."
        )

    structured_gaps = [gap for gap in gaps if has_structured_gap_data(gap)]
    if structured_gaps:
        return _clean_underscores(build_gap_section(structured_gaps, paper_count=n_papers))

    paragraphs = [
        f"The comparative analysis of the current evidence base reveals {len(gaps)} verified gap signal{'s' if len(gaps) != 1 else ''} that current approaches have not adequately resolved. These gaps are documented through verified evidence from the review matrix and are categorized by severity below."
    ]

    for g in gaps[:5]:
        gid = g.get("gap_id", "?")
        stmt = g.get("gap_statement", "")
        sev = severities.get(gid, "medium")
        partial = g.get("partial_evidence", "")
        insufficiency = g.get("insufficiency_reason", "")
        consequence = g.get("consequence", "This gap limits the ability to draw robust conclusions from the existing literature.")

        entry = f"Gap [{gid[:8]}] ({sev} severity): {stmt}. "
        if partial:
            entry += f"Partial evidence: {partial}. "
        if insufficiency:
            entry += f"The existing evidence is insufficient because {insufficiency}. "
        entry += consequence

        paragraphs.append(_clean_underscores(entry))

    closing = (
        "These gaps collectively indicate that the field lacks the empirical foundation needed "
        "to support confident generalization of crossing behavior models across contexts, populations, and technologies. "
        "Prioritizing the most severe gaps in future empirical work will be essential for advancing both scientific understanding "
        "and the practical applicability of crossing behavior models."
    )

    return " ".join(paragraphs) + " " + _clean_underscores(closing)

def _build_legacy_discussion(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    n = len(stats["paper_ids"])
    tasks = stats["tasks"]
    methods = stats["method_families"]
    metrics = stats["metrics"]
    claims = [str(text).strip() for _, text in stats.get("claims", []) if str(text).strip()]
    gaps = [str(text).strip() for text in gap_stats.get("statements", []) if str(text).strip()]

    task_str = _humanize(tasks[0]) if tasks else "the main review focus"
    method_str = ", ".join(_humanize(m) for m in methods[:2]) if methods else "the currently available approach"
    metric_str = ", ".join(_humanize(m) for m in metrics[:3]) if metrics else "the reported evaluation measures"

    lead = (
        f"This discussion interprets the current evidence cautiously. The available matrix is anchored in {method_str} "
        f"and focuses most directly on {task_str}."
    )
    if claims:
        lead += f" The strongest grounded observation is that {claims[0].rstrip('.')}."

    limitations = (
        f"Because the evidence base currently spans {n} paper{'s' if n != 1 else ''}, the review can identify a defensible direction of evidence, "
        "but it cannot yet support strong generalization across contexts, populations, or deployment settings. "
        f"This caution is reinforced by uneven reporting of {metric_str}."
    )

    if gaps:
        implication = (
            f"The main interpretive implication is that {gaps[0].rstrip('.')} "
            "Until that limitation is reduced, comparisons across studies should be treated as provisional rather than definitive."
        )
    else:
        implication = (
            "The main interpretive implication is that the field still needs stronger cross-study alignment before broader synthesis claims can be made confidently."
        )

    return _clean_underscores(" ".join([lead, limitations, implication]))


def _build_legacy_conclusion(item: dict[str, Any], stats: dict[str, Any], gap_stats: dict[str, Any]) -> str:
    n = len(stats["paper_ids"])
    tasks = stats["tasks"]
    methods = stats["method_families"]
    claims = [str(text).strip() for _, text in stats.get("claims", []) if str(text).strip()]
    gaps = [str(text).strip() for text in gap_stats.get("statements", []) if str(text).strip()]

    task_str = _humanize(tasks[0]) if tasks else "the current review focus"
    method_str = ", ".join(_humanize(m) for m in methods[:3]) if methods else "the available methodological evidence"

    if n <= 1:
        field = (
            f"The current review provides a provisional synthesis rather than a settled field consensus. "
            f"At this stage, the available evidence is most useful for clarifying how {task_str} is currently being studied through {method_str}."
        )
    else:
        field = (
            f"Taken together, the evidence across {n} reviewed papers supports a structured synthesis of how {task_str} is being studied through {method_str}."
        )

    if claims:
        stable = (
            f"The most defensible conclusion from the present matrix is that {claims[0].rstrip('.')} "
            "This should be read as the strongest grounded pattern in the corpus rather than as a universal rule."
        )
    else:
        stable = (
            "The most defensible conclusion is that the existing evidence is coherent enough to support structured synthesis, but not yet broad enough to support sweeping generalization."
        )

    if gaps:
        priorities = (
            f"Future work should directly address {gaps[0].rstrip('.')} "
            "A second priority is to improve comparability across studies through clearer metric definitions and more explicit contextual reporting."
        )
    else:
        priorities = (
            "Future work should prioritize stronger cross-study comparability, clearer metric definitions, and more explicit contextual reporting."
        )

    return _clean_underscores(" ".join([field, stable, priorities]))

def _clean_underscores(text: str) -> str:
    """Replace underscores in snake_case terms with readable spaces (iterative)."""
    if not text:
        return ""
    # Named replacements for known acronyms/terms
    replacements = {
        " e_hmi ": " eHMI ",
        " ehmi ": " eHMI ",
        " av_pedestrian ": " AV-pedestrian ",
        " av_": " AV-",
        "_av": "-AV",
        " e.g.,": " e.g.,",
        " i.e.,": " i.e.,",
        " machine_learning ": " machine learning ",
        " deep_learning ": " deep learning ",
        " neural_network ": " neural network ",
    }
    text = " " + text + " "
    for old, new in replacements.items():
        text = text.replace(old, new)
    # Iterative snake_case 鈫?space conversion (handles multi-underscore terms)
    prev = None
    while prev != text:
        prev = text
        text = re.sub(r"\b([a-z]+)_([a-z_]+)\b", lambda m: m.group(1) + " " + m.group(2).replace("_", " "), text, flags=re.IGNORECASE)
    # Fix double spaces and leading/trailing
    text = re.sub(r"  +", " ", text)
    text = text.strip()
    # Title-case known acronyms after cleaning
    text = re.sub(r"\bAv\b", "AV", text)
    text = re.sub(r"\bEhmi\b", "eHMI", text)
    text = re.sub(r"\bAv-pedestrian\b", "AV-pedestrian", text)
    return text


def _organization_structure(organization: dict[str, Any] | None) -> str | None:
    if isinstance(organization, dict):
        structure = organization.get("recommended_structure")
        if isinstance(structure, str) and structure:
            return structure
    return None


def _structure_axis(structure: str | None) -> str | None:
    mapping = {
        "scoping_review_theme": "task",
        "method_taxonomy": "method",
        "task_taxonomy": "task",
        "factor_taxonomy": "factor",
        "application_scenario": "application",
    }
    return mapping.get(structure or "")


def _resolved_structure_axis(organization: dict[str, Any] | None) -> str | None:
    structure = _organization_structure(organization)
    axis = _structure_axis(structure)
    if structure == "scoping_review_theme" and isinstance(organization, dict):
        primary_axis = str(organization.get("primary_axis") or "").strip()
        if primary_axis in {"task", "factor", "application", "method"}:
            return primary_axis
    return axis


def _section_gap_entries(item: dict[str, Any], verified_gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    gap_ids = [gap_id for gap_id in item.get("gap_inputs", []) if gap_id]
    if not gap_ids:
        return []
    by_id = {gap.get("gap_id"): gap for gap in verified_gaps if gap.get("gap_id")}
    return [by_id[gap_id] for gap_id in gap_ids if gap_id in by_id]


def _find_theme_for_section(
    item: dict[str, Any],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(synthesis_map, dict):
        return None

    title = str(item.get("title", ""))
    label = title.split(":", 1)[1].strip() if ":" in title else ""
    if not label:
        return None

    axis = _resolved_structure_axis(organization)
    theme_axes = synthesis_map.get("theme_axes", {})
    pools: list[dict[str, Any]] = []
    if isinstance(theme_axes, dict) and axis and isinstance(theme_axes.get(axis), list):
        pools.extend(theme for theme in theme_axes[axis] if isinstance(theme, dict))
    top_themes = synthesis_map.get("top_themes", [])
    if isinstance(top_themes, list):
        pools.extend(theme for theme in top_themes if isinstance(theme, dict))

    label_tokens = _token_set(label)
    for theme in pools:
        theme_label = str(theme.get("label") or theme.get("theme_id") or "")
        if theme_label.lower() == label.lower():
            return theme
    for theme in pools:
        theme_tokens = _token_set(theme.get("label") or theme.get("theme_id") or "")
        if label_tokens and label_tokens <= theme_tokens:
            return theme
    return None


def _rows_for_theme(theme: dict[str, Any] | None, axis: str | None, matrix: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not theme or not axis:
        return []

    label = str(theme.get("label") or theme.get("theme_id") or "")
    label_tokens = _token_set(label)
    if not label_tokens:
        return []

    field_map = {
        "method": "method_family",
        "task": "tasks",
        "application": "datasets",
    }
    field = field_map.get(axis)
    rows: list[dict[str, Any]] = []
    for row in matrix:
        hay_parts = [
            row.get("claim_text", ""),
            row.get("research_problem", ""),
            row.get("limitations", ""),
            row.get("notes", ""),
        ]
        if field:
            hay_parts.append(row.get(field, ""))
        hay = " ".join(str(part) for part in hay_parts)
        if label_tokens & _token_set(hay):
            rows.append(row)
    return rows


def _gap_summary(gaps: list[dict[str, Any]]) -> str:
    if not gaps:
        return ""
    fragments: list[str] = []
    for gap in gaps[:2]:
        statement = str(gap.get("gap_statement", "")).strip()
        if not statement:
            continue
        gap_type = _gap_type_label(gap)
        if gap_type:
            fragments.append(f"Linked {gap_type.lower()} evidence indicates that {statement}")
        else:
            fragments.append(f"Linked gap evidence indicates that {statement}")
    return _clean_underscores(" ".join(_dedupe_preserve(fragments)))


def _gap_type_label(gap: dict[str, Any]) -> str:
    mapping = {
        "context_heterogeneity": "context heterogeneity",
        "metric_heterogeneity": "metric heterogeneity",
        "sample_heterogeneity": "sample heterogeneity",
        "methodological_heterogeneity": "methodological heterogeneity",
        "comparison": "comparability",
        "evaluation": "metric",
        "language": "language and coverage",
    }
    gap_type = str(gap.get("gap_type") or "").strip().lower()
    return mapping.get(gap_type, "")


def _theme_summary_bits(rows: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str]]:
    methods = _dedupe_mixed([
        _humanize(row.get("method_family", "")) for row in rows
        if row.get("method_family") and row.get("method_family") not in {"None", "none"}
    ])
    tasks = _dedupe_mixed([
        _humanize(task) for row in rows if row.get("tasks")
        for task in str(row.get("tasks", "")).split(";")
        if task.strip() and task.strip() not in {"None", "none"}
    ])
    datasets = _dedupe_mixed([
        _humanize(dataset) for row in rows if row.get("datasets")
        for dataset in str(row.get("datasets", "")).split(";")
        if dataset.strip() and dataset.strip() not in {"None", "none"}
    ])
    return methods, tasks, datasets


def _build_structured_taxonomy_section(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> str:
    structure = _organization_structure(organization)
    axis = _resolved_structure_axis(organization)
    axis_themes = []
    if isinstance(synthesis_map, dict):
        theme_axes = synthesis_map.get("theme_axes", {})
        if isinstance(theme_axes, dict) and axis and isinstance(theme_axes.get(axis), list):
            axis_themes = [theme for theme in theme_axes[axis] if isinstance(theme, dict)]
    lead_themes = axis_themes[:3]
    gap_entries = _section_gap_entries(item, verified_gaps)

    theme_names = [_humanize(str(theme.get("label") or theme.get("theme_id") or "")) for theme in lead_themes]
    theme_phrase = ", ".join(name for name in theme_names if name) or "the dominant evidence clusters"
    evidence_total = sum(int(theme.get("evidence_count", 0) or 0) for theme in lead_themes)
    contradiction_total = sum(int(theme.get("contradiction_count", 0) or 0) for theme in lead_themes)
    gap_total = sum(int(theme.get("gap_count", 0) or 0) for theme in lead_themes)
    paper_count = canonical_paper_count(matrix, build_canonical_paper_id_map(matrix))

    opening = (
        f"This section explains how the scoping review is organized around {_humanize(axis or 'dominant')} themes, with the framework anchored by {theme_phrase}. "
        f"Across {paper_count} included stud{'ies' if paper_count != 1 else 'y'}, these themes account for {evidence_total or len(matrix)} charted finding{'s' if (evidence_total or len(matrix)) != 1 else ''} and highlight {gap_total} unresolved comparison issue{'s' if gap_total != 1 else ''} "
        f"alongside {contradiction_total} contradiction signal{'s' if contradiction_total != 1 else ''}."
    )
    if lead_themes:
        theme_notes = " ".join(
            _clean_underscores(
                f"{_humanize(str(theme.get('label') or theme.get('theme_id') or 'This theme'))} serves as a focal cluster because {str(theme.get('synthesis_note') or '').strip()}"
            )
            for theme in lead_themes[:2]
        )
    else:
        theme_notes = "The available evidence still clusters around a small number of recurring themes, even when reporting detail is uneven."
    gap_text = _gap_summary(gap_entries)
    closing = (
        "Taken together, the taxonomy makes it easier to trace where the corpus is dense enough for synthesis and where fragmented reporting still limits direct comparison across studies."
    )
    return _clean_underscores(" ".join(part for part in [opening, theme_notes, gap_text, closing] if part))


def _build_structured_theme_section(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> str:
    structure = _organization_structure(organization)
    axis = _resolved_structure_axis(organization)
    theme = _find_theme_for_section(item, synthesis_map, organization)
    theme_rows = _rows_for_theme(theme, axis, matrix) or _select_relevant_rows(item, matrix)
    methods, tasks, datasets = _theme_summary_bits(theme_rows)
    gap_entries = _section_gap_entries(item, verified_gaps)
    label = item.get("title", "").split(":", 1)[1].strip() if ":" in str(item.get("title", "")) else item.get("title", "Theme")
    evidence_count = int((theme or {}).get("evidence_count", 0) or len(theme_rows))
    contradiction_count = int((theme or {}).get("contradiction_count", 0) or 0)
    gap_count = int((theme or {}).get("gap_count", 0) or len(gap_entries))

    opening = (
        f"The {label} theme brings together {evidence_count} charted finding{'s' if evidence_count != 1 else ''} that share a common {_humanize(axis or 'review')} focus. "
        f"Within this cluster, the evidence is carried primarily by {', '.join(methods[:3]) if methods else 'a mixed set of approaches'}"
        f"{' and tasks such as ' + ', '.join(tasks[:3]) if tasks else ''}"
        f"{' in datasets such as ' + ', '.join(datasets[:2]) if datasets else ''}."
    )
    synthesis_note = str((theme or {}).get("synthesis_note") or "").strip()
    middle = _clean_underscores(
        synthesis_note
        or "The pattern across these studies is that similar substantive questions recur, but they are operationalized with different measures and context assumptions."
    )
    gap_text = _gap_summary(gap_entries)
    closing = (
        f"This focus area therefore combines {gap_count} linked gap signal{'s' if gap_count != 1 else ''}"
        f" with {contradiction_count} contradiction signal{'s' if contradiction_count != 1 else ''}, "
        "showing where the theme is mature enough for synthesis and where the current evidence remains incomplete."
    )
    return _clean_underscores(" ".join(part for part in [opening, middle, gap_text, closing] if part))


def _build_structured_comparison_section(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> str:
    structure = _organization_structure(organization)
    axis = _resolved_structure_axis(organization)
    axis_themes = []
    if isinstance(synthesis_map, dict):
        theme_axes = synthesis_map.get("theme_axes", {})
        if isinstance(theme_axes, dict) and axis and isinstance(theme_axes.get(axis), list):
            axis_themes = [theme for theme in theme_axes[axis] if isinstance(theme, dict)]
    compared = axis_themes[:2]
    labels = [_humanize(str(theme.get("label") or theme.get("theme_id") or "")) for theme in compared]
    rows = []
    for theme in compared:
        rows.extend(_rows_for_theme(theme, axis, matrix))
    rows = rows or _select_relevant_rows(item, matrix)
    methods, tasks, datasets = _theme_summary_bits(rows)
    gap_entries = _section_gap_entries(item, verified_gaps)

    opening = (
        f"The comparative synthesis contrasts {', '.join(label for label in labels if label) if labels else 'the strongest themes'} to identify where the evidence base is genuinely cumulative and where it remains difficult to align. "
        f"Across the compared studies, the literature shows recurring use of {', '.join(methods[:3]) if methods else 'mixed methodological families'}"
        f"{' across tasks such as ' + ', '.join(tasks[:3]) if tasks else ''}."
    )
    heterogeneity = (
        f"Comparison remains constrained by variation in datasets ({', '.join(datasets[:3]) if datasets else 'uneven dataset coverage'}), metric definitions, and reporting granularity. "
        "Even when studies appear to address the same theme, they often rely on different outcome variables, context windows, or evaluation thresholds, which weakens direct cross-paper equivalence."
    )
    gap_text = _gap_summary(gap_entries)
    closing = (
        "The most defensible comparison is therefore thematic rather than purely metric-by-metric: the synthesis can show where themes converge in direction, but it also makes explicit where unresolved gaps prevent stronger generalization."
    )
    return _clean_underscores(" ".join(part for part in [opening, heterogeneity, gap_text, closing] if part))


def _build_structured_section(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> str | None:
    title = str(item.get("title", ""))
    lowered = title.lower()
    structure = _organization_structure(organization)
    if not structure:
        return None
    if "taxonomy" in lowered or "analytical framework" in lowered or "review method" in lowered:
        return _build_structured_taxonomy_section(item, matrix, verified_gaps, synthesis_map, organization)
    if title.startswith(_STRUCTURED_SECTION_PREFIXES):
        return _build_structured_theme_section(item, matrix, verified_gaps, synthesis_map, organization)
    if (
        any(token in lowered for token in ("comparative", "comparison", "difference", "inconsistenc", "limitation"))
        and "comparison" in str(item.get("section_id", "")).lower()
    ):
        return _build_structured_comparison_section(item, matrix, verified_gaps, synthesis_map, organization)
    return None


def _build_plan_maps(
    outline: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    if not synthesis_map and not organization:
        return {}, {}
    try:
        section_plans = build_section_plans(
            outline,
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
        paragraph_plans = build_paragraph_plans(
            section_plans,
            matrix,
            verified_gaps,
            synthesis_map=synthesis_map,
            organization=organization,
        )
    except Exception:
        return {}, {}
    return (
        {plan.get("section_id", ""): plan for plan in section_plans if isinstance(plan, dict)},
        {plan.get("section_id", ""): plan for plan in paragraph_plans if isinstance(plan, dict)},
    )


def _annotate_sections_with_plan_metadata(
    sections: list[dict[str, Any]],
    section_plans: list[dict[str, Any]] | None,
    paragraph_plans: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """Split LLM-written section text into paragraphs and inject move metadata from paragraph_plans.

    The LLM returns flat {section_id, title, text} without paragraph boundaries or move_type.
    This function:
      1. Splits each section's text on double newlines (paragraph boundaries)
      2. Maps each paragraph to the corresponding block in paragraph_plan by index
      3. Injects move_type, purpose, theme_refs, gap_refs, citation_targets from the plan block
    """
    if not sections:
        return sections

    section_plan_map = {str(sp.get("section_id") or ""): sp for sp in (section_plans or []) if isinstance(sp, dict)}
    paragraph_plan_map = {str(pp.get("section_id") or ""): pp for pp in (paragraph_plans or []) if isinstance(pp, dict)}

    annotated = []
    for section in sections:
        section_id = str(section.get("section_id") or "")
        section_title = str(section.get("title") or "")
        text = str(section.get("text") or "")

        # Split text into paragraphs on blank-line boundaries
        raw_chunks = [c.strip() for c in re.split(r"\n\s*\n+", text) if c.strip()]
        if not raw_chunks:
            annotated.append(section)
            continue

        section_plan = section_plan_map.get(section_id, {})
        para_plan = paragraph_plan_map.get(section_id, {})
        blocks = para_plan.get("blocks", []) if isinstance(para_plan, dict) else []
        matrix_signals = section_plan.get("matrix_signals", {}) if isinstance(section_plan, dict) else {}
        section_theme_refs = section_plan.get("theme_refs", []) if isinstance(section_plan, dict) else []
        section_gap_refs = section_plan.get("gap_refs", []) if isinstance(section_plan, dict) else []

        paragraphs = []
        for idx, chunk_text in enumerate(raw_chunks):
            block = blocks[idx] if idx < len(blocks) else {}
            move_type = str(block.get("move_type") or "synthesis").strip()
            purpose = str(block.get("purpose") or "").strip()
            theme_refs = block.get("theme_refs") if isinstance(block.get("theme_refs"), list) else []
            gap_refs = block.get("gap_refs") if isinstance(block.get("gap_refs"), list) else []
            citation_targets = block.get("citation_targets") if isinstance(block.get("citation_targets"), list) else []
            allowed_citation_keys = block.get("allowed_citation_keys") if isinstance(block.get("allowed_citation_keys"), list) else []
            supporting_points = block.get("supporting_points") if isinstance(block.get("supporting_points"), list) else []
            required_evidence_count = int(block.get("required_evidence_count") or 0)
            max_citations = int(block.get("max_citations") or 0)
            coverage_policy = str(block.get("coverage_policy") or "optional")
            must_include_gap_statement = bool(block.get("must_include_gap_statement"))
            forbidden_patterns = block.get("forbidden_patterns") if isinstance(block.get("forbidden_patterns"), list) else []
            evidence_bundle_id = block.get("evidence_bundle_id")
            polish_eligible = bool(block.get("polish_eligible"))
            claim_boundary = block.get("claim_boundary") if isinstance(block.get("claim_boundary"), list) else []
            must_not_say = block.get("must_not_say") if isinstance(block.get("must_not_say"), list) else []

            paragraphs.append({
                "block_id": block.get("block_id"),
                "text": chunk_text,
                "move_type": move_type,
                "purpose": purpose,
                "theme_refs": theme_refs,
                "gap_refs": gap_refs,
                "citation_targets": citation_targets,
                "supporting_citations": block.get("supporting_citations", []),
                "allowed_citation_keys": allowed_citation_keys,
                "supporting_points": supporting_points,
                "required_evidence_count": required_evidence_count,
                "max_citations": max_citations,
                "coverage_policy": coverage_policy,
                "must_include_gap_statement": must_include_gap_statement,
                "claim_boundary": claim_boundary,
                "must_not_say": must_not_say,
                "forbidden_patterns": forbidden_patterns,
                "evidence_bundle_id": evidence_bundle_id,
                "polish_eligible": polish_eligible,
                "track": "live",
            })

        # section-level aggregates
        section_citation_keys: list[str] = []
        for p in paragraphs:
            section_citation_keys.extend(p.get("citation_targets") or [])

        annotated.append({
            **section,
            "text": "\n\n".join(p["text"] for p in paragraphs if p["text"].strip()),
            "paragraphs": paragraphs,
            "section_role": _infer_role_from_plan(section_plan),
            "role": _infer_role_from_plan(section_plan),
            "section_goal": str(section_plan.get("section_goal") or "") if isinstance(section_plan, dict) else "",
            "theme_refs": section_theme_refs,
            "gap_refs": section_gap_refs,
            "citation_keys": section_citation_keys,
        })

    return annotated


def _infer_role_from_plan(section_plan: dict[str, Any] | None) -> str:
    """Infer section role from section_plan title/role field."""
    if not isinstance(section_plan, dict):
        return "body"
    role = str(section_plan.get("section_role") or section_plan.get("role") or "").strip().lower()
    if role:
        return role
    title = str(section_plan.get("title") or "").lower()
    for key, role_candidate in (
        ("intro", "introduction"), ("background", "introduction"),
        ("compar", "comparison"), ("tradeoff", "comparison"),
        ("gap", "gap"), ("opportun", "gap"), ("limitation", "gap"),
        ("conclus", "conclusion"), ("summar", "conclusion"),
        ("taxonomy", "taxonomy"),
    ):
        if key in title:
            return role_candidate
    return "body"


def _render_planned_section(
    section_plan: dict[str, Any] | None,
    paragraph_plan: dict[str, Any] | None,
    matrix: list[dict[str, Any]] | None = None,
    verified_gaps: list[dict[str, Any]] | None = None,
) -> dict[str, Any] | None:
    if not isinstance(section_plan, dict) or not isinstance(paragraph_plan, dict):
        return None

    theme_labels = [str(theme.get("label") or "").strip() for theme in section_plan.get("theme_refs", []) if theme.get("label")]
    gap_labels = [str(gap.get("gap_statement") or "").strip() for gap in section_plan.get("gap_refs", []) if gap.get("gap_statement")]
    matrix_signals = section_plan.get("matrix_signals", {}) if isinstance(section_plan.get("matrix_signals"), dict) else {}
    methods = matrix_signals.get("method_families", []) if isinstance(matrix_signals.get("method_families"), list) else []
    tasks = matrix_signals.get("tasks", []) if isinstance(matrix_signals.get("tasks"), list) else []
    datasets = matrix_signals.get("datasets", []) if isinstance(matrix_signals.get("datasets"), list) else []
    metrics = matrix_signals.get("metrics", []) if isinstance(matrix_signals.get("metrics"), list) else []
    row_count = int(matrix_signals.get("row_count", 0) or 0)
    paper_count = int(matrix_signals.get("paper_count", 0) or 0)

    paragraphs: list[dict[str, Any]] = []
    for block in paragraph_plan.get("blocks", []):
        if not isinstance(block, dict):
            continue
        move_type = str(block.get("move_type") or "synthesis")
        critical_focus = str(block.get("critical_focus") or "").strip()
        purpose = str(block.get("purpose") or "").strip()
        comparison_dimensions = [str(item).strip() for item in block.get("comparison_dimensions", []) if str(item).strip()]
        supporting_points = _normalize_supporting_points(
            [str(point).strip() for point in block.get("supporting_points", []) if str(point).strip()]
        )
        text = _compose_planned_paragraph(
            section_title=str(section_plan.get("title") or "This section"),
            section_goal=str(section_plan.get("section_goal") or "").strip(),
            move_type=move_type,
            critical_focus=critical_focus,
            purpose=purpose,
            sentence_plan=block.get("sentence_plan", []),
            theme_labels=theme_labels,
            gap_labels=gap_labels,
            methods=methods,
            tasks=tasks,
            datasets=datasets,
            metrics=metrics,
            comparison_dimensions=comparison_dimensions,
            supporting_points=supporting_points,
            citation_targets=[str(item).strip() for item in block.get("citation_targets", []) if str(item).strip()],
            paper_count=paper_count,
            row_count=row_count,
        )
        cleaned = _finalize_paragraph_text(_clean_underscores(text))
        if cleaned:
            paragraphs.append(
                {
                    "block_id": block.get("block_id"),
                    "text": cleaned,
                    "move_type": move_type,
                    "critical_focus": critical_focus,
                    "purpose": purpose,
                    "theme_refs": block.get("theme_refs", []),
                    "gap_refs": block.get("gap_refs", []),
                    "comparison_dimensions": comparison_dimensions,
                    "citation_targets": block.get("citation_targets", []),
                    "supporting_citations": block.get("supporting_citations", []),
                    "supporting_points": block.get("supporting_points", []),
                    "local_study_count": block.get("local_study_count", 0),
                    "sentence_plan": block.get("sentence_plan", []),
                    "required_evidence_count": block.get("required_evidence_count", 0),
                    "max_citations": block.get("max_citations", 0),
                    "allowed_citation_keys": block.get("allowed_citation_keys", []),
                    "coverage_policy": block.get("coverage_policy", "optional"),
                    "must_include_gap_statement": block.get("must_include_gap_statement", False),
                    "claim_boundary": block.get("claim_boundary", []),
                    "must_not_say": block.get("must_not_say", []),
                    "forbidden_patterns": block.get("forbidden_patterns", []),
                    "evidence_bundle_id": block.get("evidence_bundle_id"),
                    "polish_eligible": block.get("polish_eligible", False),
                    "track": "safe",
                    "evidence_bundle": build_evidence_bundle(section_plan, block, [], gap_labels and [{"gap_statement": label} for label in gap_labels] or []),
                }
            )

    if not paragraphs:
        return None

    return {
        "section_role": str(section_plan.get("section_role") or _infer_role_from_plan(section_plan)),
        "role": str(section_plan.get("section_role") or _infer_role_from_plan(section_plan)),
        "text": "\n\n".join(paragraph["text"] for paragraph in paragraphs),
        "paragraphs": paragraphs,
    }


def _compose_planned_paragraph(
    *,
    section_title: str,
    section_goal: str,
    move_type: str,
    critical_focus: str,
    purpose: str,
    sentence_plan: list[dict[str, Any]],
    theme_labels: list[str],
    gap_labels: list[str],
    methods: list[str],
    tasks: list[str],
    datasets: list[str],
    metrics: list[str],
    comparison_dimensions: list[str],
    supporting_points: list[str],
    citation_targets: list[str],
    paper_count: int,
    row_count: int,
) -> str:
    evidence_units = len({str(item).strip() for item in citation_targets if str(item).strip()}) or paper_count or row_count or 0
    focus_label = _planned_focus_label(section_title, theme_labels)
    section_anchor = _planned_section_anchor(section_title, focus_label)
    theme_phrase = ", ".join(theme_labels[:2]) if theme_labels else "the strongest available evidence clusters"
    detail_bits = []
    if methods:
        detail_bits.append(f"methods including {', '.join(methods[:3])}")
    if tasks:
        detail_bits.append(f"research foci including {', '.join(tasks[:3])}")
    if datasets:
        detail_bits.append(f"study settings including {', '.join(datasets[:2])}")
    if metrics:
        detail_bits.append(f"outcome measures including {', '.join(metrics[:3])}")
    detail_text = ", ".join(detail_bits) if detail_bits else "the reviewed studies"
    evidence_text = _clean_underscores(" ".join(supporting_points[:2])) if supporting_points else ""
    gap_text = (_clean_underscores(" ".join(gap_labels[:2])) if gap_labels else "linked evidence gaps remain unresolved").rstrip(". ")
    evidence_text = _normalize_planned_evidence_text(evidence_text, gap_labels)
    sentences = _planned_sentence_triplet(
        focus_label=focus_label,
        section_anchor=section_anchor,
        section_title=section_title,
        section_goal=section_goal,
        move_type=move_type,
        critical_focus=critical_focus,
        sentence_plan=sentence_plan,
        theme_phrase=theme_phrase,
        detail_text=detail_text,
        evidence_text=evidence_text,
        gap_text=gap_text,
        evidence_units=evidence_units,
        purpose=purpose,
        comparison_dimensions=comparison_dimensions,
        supporting_points=supporting_points,
    )
    return " ".join(sentence for sentence in sentences if sentence)


def _planned_sentence_triplet(
    *,
    focus_label: str,
    section_anchor: str,
    section_title: str,
    section_goal: str,
    move_type: str,
    critical_focus: str,
    sentence_plan: list[dict[str, Any]],
    theme_phrase: str,
    detail_text: str,
    evidence_text: str,
    gap_text: str,
    evidence_units: int,
    purpose: str,
    comparison_dimensions: list[str],
    supporting_points: list[str],
) -> list[str]:
    del sentence_plan
    evidence_unit_label = f"{evidence_units} included stud{'ies' if evidence_units != 1 else 'y'}" if evidence_units else ""
    seed = f"{section_title}|{move_type}|{focus_label}|{theme_phrase}|{detail_text}|{gap_text}"
    evidence_sentences = _supporting_observation_sentences(supporting_points)
    if move_type == "framing" and critical_focus == "core_question":
        return [
            _select_variant(
                "framing-core-topic",
                seed,
                [
                    f"The core question in this section is how {focus_label.lower()} is framed and investigated across the included studies.",
                    f"This section examines how prior research has approached {focus_label.lower()} across comparable settings.",
                    f"The review first clarifies what researchers are trying to explain when they study {focus_label.lower()}.",
                ],
            ),
            _section_subset_sentence(evidence_unit_label, detail_text, focus_label, seed) or evidence_text or _select_variant(
                "framing-core-middle",
                seed,
                [
                    f"The reviewed studies make that question legible through {detail_text}.",
                    f"Within this theme, the available studies connect the question to {detail_text}.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "framing-core-close",
                    seed,
                    [
                        "That framing establishes the common analytical problem before the section turns to convergent findings.",
                        "This opening step defines the shared problem space that makes the later comparison meaningful.",
                        "The subsection therefore starts with a shared question rather than a list of disconnected study summaries.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "framing":
        return [
            _select_variant(
                "framing-topic",
                seed,
                [
                    f"{section_anchor} centers this section on {theme_phrase}.",
                    f"This section organizes the evidence on {focus_label.lower()} around {theme_phrase}.",
                    f"The review situates {focus_label.lower()} within {theme_phrase} before turning to more detailed comparison.",
                ],
            ),
            _section_subset_sentence(evidence_unit_label, detail_text, focus_label, seed) or evidence_text or _select_variant(
                "framing-evidence",
                seed,
                [
                    f"The evidence base brings together {detail_text}.",
                    f"The relevant studies connect {detail_text}.",
                    f"The available studies highlight {detail_text} as the main context for interpretation.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "framing-close",
                    seed,
                    [
                        "This framing keeps the subsection anchored in a shared analytical problem rather than isolated paper summaries.",
                        "That setup defines a common evidence lens before the section turns to specific findings.",
                        "The opening move therefore establishes a common evidence frame before the detailed claims appear.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "evidence" and critical_focus == "convergence":
        return [
            _select_variant(
                "evidence-convergence-topic",
                seed,
                [
                    f"A recurring pattern emerges when {focus_label.lower()} is examined across the studies cited in this section.",
                    f"The clearest area of agreement in this section is a repeated empirical pattern rather than an isolated result.",
                    f"The convergent evidence on {focus_label.lower()} is visible in a small set of recurring findings drawn from the most relevant studies.",
                ],
            ),
            evidence_sentences[0] if evidence_sentences else evidence_text or _select_variant(
                "evidence-convergence-middle",
                seed,
                [
                    f"That agreement is visible across {detail_text}, even though the individual studies do not use identical designs.",
                    f"The reviewed studies repeatedly connect {focus_label.lower()} to {detail_text}.",
                    f"Within this theme, the strongest overlap appears across {detail_text}.",
                ],
            ),
            _closing_sentence(
                evidence_sentences[1] if len(evidence_sentences) > 1 else _select_variant(
                    "evidence-convergence-close",
                    seed,
                    [
                        "This convergence gives the theme an empirical center before the section turns to why some findings remain only partly comparable.",
                        "That repeated pattern defines the provisional point of agreement against which later divergences can be read.",
                        "The subsection can therefore move from what the literature broadly agrees on to how design choices complicate interpretation.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "evidence":
        return [
            _select_variant(
                "evidence-topic",
                seed,
                [
                    f"The strongest evidence in this section points to a consistent pattern in {focus_label.lower()}.",
                    f"The reviewed findings on {focus_label.lower()} converge on a specific empirical pattern.",
                    f"Across the matched studies, several findings recur around {focus_label.lower()}.",
                ],
            ),
            evidence_sentences[0] if evidence_sentences else evidence_text or _select_variant(
                "evidence-middle",
                seed,
                [
                    f"The reviewed studies highlight {detail_text} as the strongest basis for comparing results across studies.",
                    f"The clearest supporting details come from {detail_text}.",
                    f"The matched evidence is most explicit in {detail_text}.",
                ],
            ),
            _closing_sentence(
                evidence_sentences[1] if len(evidence_sentences) > 1 else _select_variant(
                    "evidence-close",
                    seed,
                    [
                        "Together, these observations justify a bounded section-level claim rather than a descriptive list of papers.",
                        "Taken together, these findings support a comparative claim without implying that every study reports the same effect.",
                        "These results advance the subsection argument while keeping the evidentiary boundary conditions visible.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "comparison" and critical_focus == "method_lens":
        dimension_phrase = _comparison_dimension_phrase(comparison_dimensions)
        return [
            _select_variant(
                "comparison-method-topic",
                seed,
                [
                    f"The studies grouped under {focus_label.lower()} are not methodologically uniform, which shapes how the evidence should be interpreted.",
                    f"A first source of variation within {focus_label.lower()} lies in the {dimension_phrase} used across studies.",
                    f"Methodological comparison matters here because similar questions are pursued through different designs and reporting strategies.",
                ],
            ),
            evidence_text or _select_variant(
                "comparison-method-middle",
                seed,
                [
                    f"Across the reviewed studies, the main methodological spread involves {detail_text}.",
                    f"The available studies rely on {detail_text}, and those design choices shape the strength and scope of their claims.",
                    f"These studies differ in {detail_text}, so their findings should be read as related rather than interchangeable.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "comparison-method-close",
                    seed,
                    [
                        "As a result, methodological variation is part of the substantive interpretation rather than background detail.",
                        "These design differences help explain why superficially similar findings do not always carry the same evidentiary weight.",
                        "The comparison therefore shows that study design is one reason the literature cannot be synthesized as if every result were directly equivalent.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "comparison" and critical_focus == "conflict_sources":
        dimension_phrase = _comparison_dimension_phrase(comparison_dimensions)
        return [
            _select_variant(
                "comparison-conflict-topic",
                seed,
                [
                    f"When findings diverge within {focus_label.lower()}, the disagreement usually tracks differences in {dimension_phrase} rather than a single binary contradiction.",
                    f"The main tensions in this section are best interpreted through differences in {dimension_phrase}.",
                    f"Apparent disagreement becomes more interpretable once the studies are compared by {dimension_phrase}.",
                ],
            ),
            evidence_text or _select_variant(
                "comparison-conflict-middle",
                seed,
                [
                    f"The reviewed studies point to {detail_text} as the main sources of non-equivalence across results.",
                    f"These differences are visible in {detail_text}, which limits one-to-one comparison across the literature.",
                    f"The strongest explanation for the mixed findings lies in {detail_text}.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "comparison-conflict-close",
                    seed,
                    [
                        "This makes the divergence analytically useful: it shows where comparison is still possible and where boundary conditions change the meaning of the findings.",
                        "The resulting contrast separates substantive disagreement from disagreement produced by non-equivalent study conditions.",
                        "The subsection therefore treats divergence as interpretable variation, not simply as noise in the literature.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "comparison":
        return [
            _select_variant(
                "comparison-topic",
                seed,
                [
                    f"The most revealing contrast within {focus_label.lower()} appears when similar aims are operationalized differently.",
                    f"Comparison becomes most useful where studies agree in direction but differ in implementation.",
                    f"The key comparison here lies in how similar questions are answered with different designs.",
                ],
            ),
            evidence_text or _select_variant(
                "comparison-middle",
                seed,
                [
                    f"The compared studies rely on {detail_text}, although reporting granularity and outcome definitions still differ.",
                    f"Matched studies draw on {detail_text}, but they still diverge in reporting detail and outcome definitions.",
                    f"Even when studies use {detail_text}, the reported outcomes are not fully equivalent.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "comparison-close",
                    seed,
                    [
                        "The contrast clarifies where convergence is substantive and where apparent agreement depends on non-equivalent designs.",
                        "This comparison separates genuine agreement from overlap that is only superficial.",
                        "The resulting contrast shows which similarities are robust and which rest on mismatched study designs.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "gap":
        return [
            _planned_gap_opening(gap_text, seed),
            evidence_text or _select_variant(
                "gap-middle",
                seed,
                [
                    "The available evidence makes the limitation visible, but the reporting pattern remains too partial to support strong generalization.",
                    "The evidence base identifies the limitation clearly, yet still lacks the consistency needed for stronger claims.",
                    "Current reporting shows why the issue matters, but not with enough coverage to justify broad generalization.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "gap-close",
                    seed,
                    [
                        f"Until that gap is addressed, any synthesis of {focus_label.lower()} remains provisional.",
                        f"Without resolving this issue, conclusions about {focus_label.lower()} stay bounded by the current evidence base.",
                        f"As long as the gap persists, claims about {focus_label.lower()} should be read with explicit caution.",
                    ],
                ),
                purpose,
            ),
        ]
    if move_type == "synthesis" and critical_focus == "field_takeaway":
        return [
            _select_variant(
                "synthesis-field-topic",
                seed,
                [
                    f"Taken together, the mapped studies support a bounded interpretation of {focus_label.lower()} rather than a fully settled conclusion.",
                    f"At the theme level, the literature yields a clear but qualified takeaway about {focus_label.lower()}.",
                    f"The main contribution of this theme is a bounded synthesis of what the studies jointly suggest about {focus_label.lower()}, not a single definitive result.",
                ],
            ),
            evidence_text or _clean_underscores(section_goal) or _select_variant(
                "synthesis-field-middle",
                seed,
                [
                    f"That takeaway remains tied to {detail_text}, which means the strongest claim is one of patterned evidence rather than universal generalization.",
                    f"The synthesis is most convincing when it is read alongside {detail_text}.",
                    f"The field-level interpretation holds most clearly once the evidence is read against {detail_text}.",
                ],
            ),
            _closing_sentence(
                _select_variant(
                    "synthesis-field-close",
                    seed,
                    [
                        "The section therefore closes with a cautious synthesis that keeps both the main implication and its boundary conditions visible.",
                        "This synthesis makes the contribution of the theme visible without hiding the limits attached to it.",
                        "The closing takeaway is strongest when read as a bounded explanation rather than a blanket claim across all settings.",
                    ],
                ),
                purpose,
            ),
        ]
    return [
        _select_variant(
            "synthesis-topic",
            seed,
                [
                    f"Taken together, the studies in this section support a bounded pattern in {focus_label.lower()}.",
                    f"At the section level, the evidence points to a qualified takeaway about {focus_label.lower()}.",
                    f"Read together, these studies suggest a constrained takeaway about {focus_label.lower()}.",
                ],
            ),
        evidence_text or _clean_underscores(section_goal) or _select_variant(
            "synthesis-middle",
            seed,
            [
                f"The section-level pattern is visible across {detail_text}, even though direct equivalence remains limited.",
                f"That pattern is visible across {detail_text}, although not every study is directly comparable.",
                f"The broad signal can be traced across {detail_text}, even with limits on one-to-one comparability.",
            ],
        ),
        _closing_sentence(
            _select_variant(
                "synthesis-close",
                seed,
                [
                    "The synthesis clarifies both the main takeaway and the conditions that qualify it.",
                    "This synthesis makes the central takeaway visible while preserving its boundary conditions.",
                    "This closing synthesis keeps the main implication visible without overstating what the current evidence can support.",
                ],
            ),
            purpose,
        ),
    ]


def _closing_sentence(default_sentence: str, purpose: str) -> str:
    return default_sentence


def _comparison_dimension_phrase(dimensions: list[str]) -> str:
    cleaned = [str(item).strip().lower() for item in dimensions if str(item).strip()]
    if not cleaned:
        return "study design, context, and measurement choices"
    mapping = {
        "method": "study design",
        "context": "study context",
        "metric": "outcome definition",
        "sample": "sample composition",
    }
    labels = [mapping.get(item, item) for item in cleaned]
    if len(labels) == 1:
        return labels[0]
    if len(labels) == 2:
        return f"{labels[0]} and {labels[1]}"
    return f"{', '.join(labels[:-1])}, and {labels[-1]}"


def _select_variant(label: str, seed: str, variants: list[str]) -> str:
    if not variants:
        return ""
    digest = hashlib.sha256(f"{label}|{seed}".encode("utf-8")).hexdigest()
    index = int(digest[:8], 16) % len(variants)
    return variants[index]


def _planned_section_anchor(section_title: str, focus_label: str) -> str:
    title = str(section_title or "").strip()
    if title.startswith(_STRUCTURED_SECTION_PREFIXES):
        return _clean_underscores(focus_label)
    return _clean_underscores(title or focus_label or "This section")


def _planned_gap_opening(gap_text: str, seed: str) -> str:
    cleaned = _clean_underscores(gap_text).strip().rstrip(".")
    if not cleaned:
        cleaned = "the evidence base remains incomplete"
    lowered = cleaned.lower()
    if lowered.startswith(("there is ", "there are ", "existing studies ", "current studies ", "available studies ", "evidence remains ", "validated ", "comparable findings ", "studies report ", "reported outcomes ")):
        clause = cleaned[:1].lower() + cleaned[1:] if cleaned else "the evidence remains incomplete"
        return _select_variant(
            "gap-topic-clausal",
            seed,
            [
                f"One unresolved issue is that {clause}.",
                f"A persistent limitation is that {clause}.",
                f"The remaining difficulty is that {clause}.",
            ],
        )
    return _select_variant(
        "gap-topic-nominal",
        seed,
        [
            f"One unresolved issue concerns {cleaned}.",
            f"A persistent limitation in this evidence base concerns {cleaned}.",
            f"The main unresolved issue in this subsection concerns {cleaned}.",
        ],
    )



def _build_discussion_paragraphs(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    section_plan: dict[str, Any] | None,
) -> tuple[str, list[dict[str, Any]]]:
    stats = _matrix_stats(matrix)
    gap_stats = _gap_stats(verified_gaps)
    theme_refs = section_plan.get("theme_refs", []) if isinstance(section_plan, dict) else []
    gap_refs = section_plan.get("gap_refs", []) if isinstance(section_plan, dict) else []
    if not gap_refs:
        gap_refs = [gap for gap in verified_gaps[:2] if isinstance(gap, dict)]
    matrix_signals = section_plan.get("matrix_signals", {}) if isinstance(section_plan, dict) else {}
    citation_targets = matrix_signals.get("paper_ids", []) if isinstance(matrix_signals, dict) else []

    parts = [
        ("synthesis", _build_legacy_discussion(item, stats, gap_stats)),
    ]
    if gap_refs or gap_stats.get("statements"):
        gap_text = (
            f"The most immediate unresolved issue is that {str((gap_refs[0] if gap_refs else {}).get('gap_statement') or (gap_stats.get('statements') or [''])[0]).strip()}"
            if (gap_refs or gap_stats.get("statements"))
            else "The remaining evidence gaps still constrain strong generalization."
        )
        parts.append(("gap", _clean_underscores(gap_text)))

    purpose_map = {
        "synthesis": "Interpret the evidence base cautiously and explain what the current review can actually support.",
        "gap": "Translate the discussion into explicit unresolved issues that still limit interpretation.",
    }
    paragraphs = [
        {
            "text": _finalize_paragraph_text(_clean_underscores(text)),
            "move_type": move_type,
            "purpose": purpose_map.get(move_type, "Advance the discussion."),
            "theme_refs": theme_refs[:2],
            "gap_refs": gap_refs[:2],
            "citation_targets": citation_targets[:2],
            "supporting_citations": citation_targets[:2],
            "supporting_points": [str(ref.get("gap_statement") or "").strip() for ref in gap_refs[:2] if str(ref.get("gap_statement") or "").strip()],
            "sentence_plan": [],
        }
        for move_type, text in parts
        if str(text).strip()
    ]
    return "\n\n".join(paragraph["text"] for paragraph in paragraphs), paragraphs

def _build_conclusion_paragraphs(
    item: dict[str, Any],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None,
    organization: dict[str, Any] | None,
    section_plan: dict[str, Any] | None,
) -> tuple[str, list[dict[str, Any]]]:
    artifact = build_conclusion_artifact(
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )
    theme_refs = section_plan.get("theme_refs", []) if isinstance(section_plan, dict) else []
    gap_refs = section_plan.get("gap_refs", []) if isinstance(section_plan, dict) else []
    if not gap_refs:
        gap_refs = [gap for gap in verified_gaps[:2] if isinstance(gap, dict)]
    matrix_signals = section_plan.get("matrix_signals", {}) if isinstance(section_plan, dict) else {}
    citation_targets = matrix_signals.get("paper_ids", []) if isinstance(matrix_signals, dict) else []

    parts: list[tuple[str, str]] = []
    lead = str(artifact.get("text") or "").split("Stable conclusions:", 1)[0].strip()
    if lead:
        parts.append(("synthesis", lead.rstrip()))
    stable = artifact.get("stable_conclusions") or []
    if stable:
        parts.append(("synthesis", "Stable conclusions: " + " ".join(str(item).strip() for item in stable if str(item).strip())))
    tensions = artifact.get("unresolved_tensions") or []
    if tensions:
        parts.append(("comparison", "Unresolved tensions: " + " ".join(str(item).strip() for item in tensions if str(item).strip())))
    priorities = artifact.get("research_priorities") or []
    if priorities:
        parts.append(("gap", "Research priorities: " + " ".join(str(item).strip() for item in priorities if str(item).strip())))

    purpose_map = {
        "synthesis": "Close the review with the main field-level takeaway.",
        "comparison": "Surface the key unresolved tensions that still differentiate evidence clusters.",
        "gap": "Translate unresolved tensions into explicit future priorities.",
    }
    paragraphs = [
        {
            "text": _finalize_paragraph_text(_clean_underscores(text)),
            "move_type": move_type,
            "purpose": purpose_map.get(move_type, "Advance the conclusion."),
            "theme_refs": theme_refs[:2],
            "gap_refs": gap_refs[:2],
            "citation_targets": citation_targets[:2],
            "supporting_citations": citation_targets[:2],
            "supporting_points": [str(ref.get("gap_statement") or "").strip() for ref in gap_refs[:2] if str(ref.get("gap_statement") or "").strip()],
            "sentence_plan": [],
        }
        for move_type, text in parts
        if str(text).strip()
    ]
    return "\n\n".join(paragraph["text"] for paragraph in paragraphs), paragraphs


def _planned_focus_label(section_title: str, theme_labels: list[str]) -> str:
    title = str(section_title or "").strip()
    if ":" in title:
        label = title.split(":", 1)[1].strip()
        if label:
            return _clean_underscores(label)
    if title:
        return _clean_underscores(title)
    if theme_labels:
        return _clean_underscores(theme_labels[0])
    return "the focal topic"


def _normalize_planned_evidence_text(evidence_text: str, gap_labels: list[str]) -> str:
    cleaned = evidence_text.strip()
    if not cleaned:
        return ""
    cleaned_sentences = [_clean_underscores(part).strip() for part in re.split(r"(?<=[.!?])\s+", cleaned) if part.strip()]
    gap_sentence_keys = {
        _sentence_key(str(label))
        for label in gap_labels
        if str(label).strip()
    }
    filtered = [sentence for sentence in cleaned_sentences if _sentence_key(sentence) not in gap_sentence_keys]
    return " ".join(filtered).strip()


def _section_subset_sentence(evidence_unit_label: str, detail_text: str, focus_label: str, seed: str) -> str:
    if not evidence_unit_label:
        return ""
    return _select_variant(
        "framing-subset-middle",
        seed,
        [
            f"This section draws on a focused subset of {evidence_unit_label}, using {detail_text} to ground the discussion.",
            f"A focused subset of {evidence_unit_label} is used here to examine {focus_label.lower()} through {detail_text}.",
            f"The discussion that follows is grounded in a focused subset of {evidence_unit_label}, with emphasis on {detail_text}.",
        ],
    )


def _supporting_observation_sentences(points: list[str]) -> list[str]:
    sentences: list[str] = []
    for point in points:
        for part in re.split(r"(?<=[.!?])\s+", _clean_underscores(point).strip()):
            cleaned = _finalize_paragraph_text(part)
            if cleaned and cleaned not in sentences:
                sentences.append(cleaned)
            if len(sentences) >= 2:
                return sentences
    return sentences


def _sentence_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _finalize_paragraph_text(text: str) -> str:
    cleaned = " ".join(str(text or "").split()).strip()
    if not cleaned:
        return ""
    cleaned = cleaned.replace("…", ".").replace("...", ".")
    cleaned = re.sub(r"([.?!]){2,}", r"\1", cleaned)
    cleaned = re.sub(r"(?:\b(?:and|or|with|including|such as)\b)\s*$", "", cleaned, flags=re.I).strip(" ,;:")
    cleaned = _dedupe_adjacent_sentences(cleaned)
    if cleaned and cleaned[-1] not in ".?!":
        cleaned += "."
    return cleaned


def _dedupe_adjacent_sentences(text: str) -> str:
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if part.strip()]
    if not parts:
        return str(text or "").strip()
    deduped: list[str] = []
    previous_key = ""
    for part in parts:
        key = _sentence_key(part)
        if key and key == previous_key:
            continue
        deduped.append(part)
        previous_key = key
    return " ".join(deduped)


def _normalize_supporting_points(points: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for point in points:
        cleaned = _clean_underscores(point).replace(" | ", "; ").replace("|", "; ").strip()
        cleaned = re.sub(r"\s+", " ", cleaned)
        if len(cleaned) > 280:
            cleaned = _trim_to_sentences(cleaned, limit=2)
        key = cleaned.lower().strip(" .")
        if cleaned and key not in seen:
            seen.add(key)
            normalized.append(cleaned)
    return normalized


def _trim_to_sentences(text: str, limit: int = 2) -> str:
    parts = re.split(r"(?<=[.!?])\s+", str(text or "").strip())
    parts = [part.strip() for part in parts if part.strip()]
    if not parts:
        return str(text or "").strip()
    return " ".join(parts[:limit])


# ---------------------------------------------------------------------------
# Main rule-based dispatcher
# ---------------------------------------------------------------------------

def _write_sections_rule_based(
    outline: list[dict[str, Any]],
    matrix: list[dict[str, Any]],
    verified_gaps: list[dict[str, Any]],
    synthesis_map: dict[str, Any] | None = None,
    organization: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Rule-based fallback synthesizing matrix and gap data into prose.

    Follows the review_learning writing patterns:
      - No underscores in technical terms
      - Evidence-grounded claims (paper-specific anchors)
      - Gap section uses structured entry template
      - Conclusion uses field-level framing, not summary recap
      - Each section closes with synthesis / tension / gap statement
    """
    sections = []
    gap_stats = _gap_stats(verified_gaps)
    section_plan_map, paragraph_plan_map = _build_plan_maps(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    BUILDERS = [
        ("intro", _build_intro),
        ("method", _build_methods),
        ("approach", _build_methods),
        ("technical", _build_methods),
        ("task", _build_tasks),
        ("capabilit", _build_tasks),
        ("scope", _build_tasks),
        ("metric", _build_metrics),
        ("evalu", _build_metrics),
        ("compar", _build_metrics),
        ("gap", _build_gaps),
        ("opportun", _build_gaps),
        ("limitation", _build_gaps),
        ("conflict", _build_gaps),
        ("claim", _build_gaps),
        # "synthes" must come AFTER "conclus"/"futur"/"discuss"
        # so that section titles like "Discussion: Synthesis and Future Directions"
        # match "discuss" or "futur" before falling into gap-match on "synthes"
        ("conclus", _build_legacy_conclusion),
        ("summar", _build_legacy_conclusion),
        ("futur", _build_legacy_conclusion),
        ("discuss", _build_legacy_conclusion),
        ("synthes", _build_gaps),
    ]

    for item in outline:
        title = item.get("title", "").lower()
        section_id = item.get("section_id", "sec-x")
        is_conclusion_like = any(key in title for key in ("conclus", "summar", "futur", "discuss"))
        planned = None if is_conclusion_like else _render_planned_section(section_plan_map.get(section_id), paragraph_plan_map.get(section_id), matrix, verified_gaps)
        structured_text = _build_structured_section(item, matrix, verified_gaps, synthesis_map, organization)
        section_matrix = _select_relevant_rows(item, matrix)
        stats = _matrix_stats(section_matrix)

        text = planned["text"] if planned else structured_text
        paragraph_data = planned.get("paragraphs") if planned else None
        if text is None:
            if is_conclusion_like:
                try:
                    if "discuss" in title:
                        text, paragraph_data = _build_discussion_paragraphs(
                            item,
                            matrix,
                            verified_gaps,
                            section_plan_map.get(section_id),
                        )
                    else:
                        text, paragraph_data = _build_conclusion_paragraphs(
                            item,
                            matrix,
                            verified_gaps,
                            synthesis_map,
                            organization,
                            section_plan_map.get(section_id),
                        )
                except Exception:
                    text = None
                    paragraph_data = None
                if text is None:
                    text = _build_legacy_discussion(item, stats, gap_stats) if "discuss" in title else _build_legacy_conclusion(item, stats, gap_stats)
                section_role = _infer_role_from_plan(section_plan_map.get(section_id))
                payload = {
                    "section_id": section_id,
                    "title": item["title"],
                    "text": text,
                    "section_role": section_role,
                    "role": section_role,
                }
                if isinstance(paragraph_data, list):
                    payload["paragraphs"] = paragraph_data
                sections.append(payload)
                continue
            for key, builder in BUILDERS:
                if key in title:
                    try:
                        text = builder(item, stats, gap_stats)
                    except Exception:
                        text = None
                    break

        if text is None:
            n = len(stats["paper_ids"])
            task_str = _humanize(", ".join(stats["tasks"][:3])) if stats["tasks"] else "varied pedestrian crossing tasks"
            method_str = _humanize(", ".join(stats["method_families"][:3])) if stats["method_families"] else "varied methodological approaches"
            text = _clean_underscores(
                f"This section synthesizes findings from {n} papers examining {task_str} "
                f"using {method_str}. The reviewed studies are compared through structured charting, "
                f"with claims, outcome measures, and limitations aligned for thematic synthesis. "
                f"A key observation is that {' and '.join([_humanize(m) for m in stats['method_families'][:2]])} "
                f"approaches are the dominant methodological families in this corpus, "
                f"though significant heterogeneity in reporting practices limits direct cross-study comparison."
            )

        section_role = str((planned or {}).get("section_role") or _infer_role_from_plan(section_plan_map.get(section_id)))
        payload = {
            "section_id": section_id,
            "title": item["title"],
            "text": text,
            "section_role": section_role,
            "role": section_role,
        }
        if isinstance(paragraph_data, list):
            payload["paragraphs"] = paragraph_data
        sections.append(payload)

    return sections

