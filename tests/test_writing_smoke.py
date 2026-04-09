from services.analysis.synthesis_mapper import build_synthesis_map
from services.writing.outline_planner import build_outline
from services.writing.section_planner import build_section_plans
from services.writing.paragraph_planner import build_paragraph_plan
from services.writing.section_writer import write_sections
from services.writing.gap_section_builder import build_gap_section
from services.writing.conclusion_builder import build_conclusion_artifact
from services.writing.appendix_builder import build_appendix_artifact
from services.writing.abstract_builder import build_review_abstract
from services.writing.keywords_builder import build_review_keywords
from services.writing.markdown_composer import compose_review_markdown
from services.writing.review_validator import validate_review_writing
from services.writing.citation_grounder import ground_citations
from services.writing.style_rewriter import rewrite_style
import services.writing.style_rewriter as style_rewriter_module
import services.writing.section_writer as section_writer_module
from services.bib.bib_manager import apply_bib_autofix, build_bib_autofix_report, build_bib_entries, build_bib_quality_report, build_bib_review_queue_artifact, prune_bib_entries
from services.latex.latex_composer import compose_latex
from services.latex.compiler import LatexCompiler
from services.llm.adapter import LLMResponse
from core.models import PaperProfile


def test_writing_smoke() -> None:
    verified_gaps = [{"gap_id": "g1", "gap_statement": "Chinese coverage is underrepresented."}]
    matrix = [{"paper_id": "p1", "claim_text": "Claim", "metrics": "coverage"}]
    outline = build_outline(verified_gaps, matrix)
    sections = write_sections(outline, matrix, verified_gaps)
    grounded = ground_citations(sections, matrix)
    rewritten = rewrite_style(grounded)
    bib = build_bib_entries(matrix)
    pruned = prune_bib_entries(bib, ["p1"])
    tex = compose_latex("Demo Review", rewritten, pruned)
    result = LatexCompiler().compile("demo.tex")
    assert len(outline) >= 2
    assert len(sections) >= 2
    assert len(pruned) == 1
    assert "\\section" in tex
    assert result["status"] in {"stub_compiled", "missing_tex"}


def test_review_abstract_uses_scoping_review_language_instead_of_matrix_language() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "eye_tracking",
            "tasks": "gaze_behavior",
            "metrics": "fixation_duration",
        },
        {
            "paper_id": "p2",
            "method_family": "discrete_choice_modeling",
            "tasks": "red_light_violation",
            "metrics": "odds_ratio",
        },
    ]
    synthesis_map = {
        "top_themes": [
            {"label": "Gaze, Attention, and Visual Search"},
            {"label": "Signal Compliance and Red-Light Violations"},
        ]
    }
    verified_gaps = [
        {"gap_id": "g1", "gap_type": "context_heterogeneity", "gap_statement": "Comparable findings remain difficult to interpret across settings."},
        {"gap_id": "g2", "gap_type": "metric_heterogeneity", "gap_statement": "Outcome measures are not standardized across studies."},
    ]

    abstract = build_review_abstract(
        "Demo Review",
        matrix,
        synthesis_map=synthesis_map,
        organization={"recommended_structure": "scoping_review_theme"},
        verified_gaps=verified_gaps,
    )

    lowered = abstract["text"].lower()
    assert "scoping review" in lowered
    assert "structured review matrix" not in lowered
    assert "studies were charted and synthesized thematically" in lowered
    assert "context heterogeneity" in lowered


def test_conclusion_artifact_uses_gap_categories_for_priorities() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "eye_tracking",
            "tasks": "gaze_behavior",
            "metrics": "fixation_duration",
        }
    ]
    verified_gaps = [
        {"gap_id": "g1", "gap_type": "context_heterogeneity", "gap_statement": "Comparable findings remain difficult to interpret across settings."},
        {"gap_id": "g2", "gap_type": "metric_heterogeneity", "gap_statement": "Outcome measures are not standardized across studies."},
    ]

    artifact = build_conclusion_artifact(
        matrix,
        verified_gaps,
        synthesis_map={"top_themes": [{"label": "Gaze, Attention, and Visual Search"}]},
        organization={"recommended_structure": "scoping_review_theme"},
    )

    text = artifact["text"].lower()
    assert "directly address the problem that" not in text
    assert any("comparative study designs" in item.lower() for item in artifact["research_priorities"])
    assert any("aligned outcome definitions" in item.lower() for item in artifact["research_priorities"])


def test_review_abstract_and_conclusion_count_unique_studies_by_signature() -> None:
    matrix = [
        {
            "paper_id": "05_2018_demo",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "year": 2018,
            "venue": "Transportation Research Part F",
            "method_family": "virtual reality experiment",
            "tasks": "fav_interface",
            "claim_text": "External features improve trust.",
            "metrics": "crossing_time",
        },
        {
            "paper_id": "07_2006_wrong_id",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "year": 2018,
            "venue": "Transportation Research Part F",
            "method_family": "virtual reality experiment",
            "tasks": "fav_interface",
            "claim_text": "Walking silhouette is preferred.",
            "metrics": "crossing_time",
        },
    ]

    abstract = build_review_abstract("Demo Review", matrix)
    conclusion = build_conclusion_artifact(matrix, [])

    assert abstract["paper_count"] == 1
    assert conclusion["paper_count"] == 1


def test_build_bib_entries_normalizes_suspicious_author_blocks() -> None:
    matrix = [
        {
            "paper_id": "01_2021_carruth_demo",
            "title": "Pedestrian Interaction Study",
            "authors": "Carruth, S. D. L. J. S. D. W.",
            "year": 2021,
            "venue": "Transportation Research",
        }
    ]

    entries = build_bib_entries(matrix)

    assert len(entries) == 1
    assert entries[0]["authors"] == ["Carruth, Unknown"]
    assert "author={Carruth, Unknown}" in entries[0]["entry"]


def test_build_bib_entries_adds_quality_flags_and_normalizes_doi_pages() -> None:
    matrix = [
        {
            "paper_id": "02_2022_bellet_demo",
            "title": "Pedestrian Signal Interaction.",
            "authors": "Bellet, L. L. M. R. J. D. J. C. B. T.",
            "year": 2022,
            "venue": "Transportation Research Part F.",
            "doi": "https://doi.org/10.1000/demo.2022.15.",
            "volume": "15",
            "issue": "2",
            "pages": "101–120",
        }
    ]

    entries = build_bib_entries(matrix)

    assert len(entries) == 1
    assert entries[0]["authors"] == ["Bellet, Unknown"]
    assert entries[0]["doi"] == "10.1000/demo.2022.15"
    assert entries[0]["pages"] == "101--120"
    assert "volume={15}" in entries[0]["entry"]
    assert "number={2}" in entries[0]["entry"]
    assert "pages={101--120}" in entries[0]["entry"]
    assert "suspicious_author_block" in entries[0]["quality_flags"]
    assert entries[0]["needs_manual_review"] is True
    assert entries[0]["citation_ready"] is True
    assert entries[0]["source_validation"]["has_minimum_citable_fields"] is True
    assert entries[0]["source_validation"]["recommended_action"] == "manual_review"


def test_build_bib_entries_normalizes_year_and_marks_incomplete_metadata() -> None:
    matrix = [
        {
            "paper_id": "03_2020_demo",
            "title": "Scoping review source",
            "authors": ["Nguyen, A."],
            "year": "Published online 2020/07/14",
            "venue": "",
            "doi": "",
        }
    ]

    entries = build_bib_entries(matrix)

    assert len(entries) == 1
    assert entries[0]["year"] == "2020"
    assert entries[0]["citation_ready"] is True
    assert entries[0]["source_validation"]["field_quality"]["venue"] == "missing"
    assert entries[0]["source_validation"]["has_recoverable_source"] is False
    assert entries[0]["source_validation"]["recommended_action"] == "complete_metadata"
    assert entries[0]["source_validation"]["critical_missing_fields"] == []


def test_build_bib_entries_marks_missing_core_fields_for_completion() -> None:
    matrix = [
        {
            "paper_id": "04_demo_missing",
            "title": "",
            "authors": [],
            "year": "",
            "venue": "Journal of Testing",
        }
    ]

    entries = build_bib_entries(matrix)

    assert len(entries) == 1
    assert entries[0]["citation_ready"] is False
    assert entries[0]["needs_manual_review"] is True
    assert entries[0]["source_validation"]["has_minimum_citable_fields"] is False
    assert entries[0]["source_validation"]["recommended_action"] == "complete_metadata"


def test_build_bib_entries_aggregates_metadata_across_rows_for_same_paper() -> None:
    matrix = [
        {
            "paper_id": "05_demo_aggregate",
            "title": "Crossing behavior in mixed traffic",
            "authors": ["Lee, J."],
            "year": "",
            "venue": "",
            "doi": "",
            "claim_text": "Pedestrian behavior shifts under mixed traffic conditions.",
        },
        {
            "paper_id": "05_demo_aggregate",
            "title": "",
            "authors": [],
            "year": "2021",
            "venue": "Accident Analysis and Prevention",
            "doi": "10.1016/j.aap.2021.106000",
            "volume": "155",
            "issue": "1",
            "pages": "106000-106010",
        },
    ]

    entries = build_bib_entries(matrix)

    assert len(entries) == 1
    assert entries[0]["year"] == "2021"
    assert entries[0]["venue"] == "Accident Analysis and Prevention"
    assert entries[0]["doi"] == "10.1016/j.aap.2021.106000"
    assert entries[0]["volume"] == "155"
    assert entries[0]["field_sources"]["year"]["row_index"] == 1
    assert entries[0]["field_sources"]["venue"]["row_index"] == 1
    assert "year" in entries[0]["completion_summary"]["completed_from_secondary_rows"]
    assert "venue" in entries[0]["completion_summary"]["completed_from_secondary_rows"]


def test_build_bib_entries_prefers_profile_metadata_when_available() -> None:
    matrix = [
        {
            "paper_id": "06_demo_profile",
            "title": "Noisy row title",
            "authors": ["Unknown, U."],
            "year": "",
            "venue": "",
            "doi": "10.1000/demo.profile",
        }
    ]
    profiles = [
        PaperProfile(
            paper_id="06_demo_profile",
            title="Trusted profile title",
            authors=["Garcia, M."],
            year=2024,
            venue="Journal of Scoping Review Systems",
            research_problem="Summarize profile-level metadata precedence.",
            method_summary="LLM-assisted charting.",
        )
    ]

    entries = build_bib_entries(matrix, profiles=profiles)

    assert len(entries) == 1
    assert entries[0]["title"] == "Trusted profile title"
    assert entries[0]["authors"] == ["Garcia, M."]
    assert entries[0]["year"] == "2024"
    assert entries[0]["venue"] == "Journal of Scoping Review Systems"
    assert entries[0]["doi"] == "10.1000/demo.profile"
    assert entries[0]["field_sources"]["title"]["source"] == "profile"
    assert entries[0]["field_sources"]["authors"]["source"] == "profile"
    assert entries[0]["field_sources"]["year"]["source"] == "profile"
    assert entries[0]["field_sources"]["venue"]["source"] == "profile"


def test_build_bib_quality_report_summarizes_manual_review_and_completion() -> None:
    matrix = [
        {
            "paper_id": "07_demo_manual",
            "title": "Observed crossing decisions",
            "authors": "Bellet, L. L. M. R. J. D. J. C. B. T.",
            "year": 2022,
            "venue": "Transportation Research Part F",
        },
        {
            "paper_id": "08_demo_complete",
            "title": "Context-sensitive review methods",
            "authors": ["Nguyen, A."],
            "year": "2021",
            "venue": "",
            "doi": "",
        },
    ]

    entries = build_bib_entries(matrix)
    report = build_bib_quality_report(entries, used_keys=["07_demo_manual"])

    assert report["total_entries"] == 2
    assert report["used_entry_count"] == 1
    assert report["recommended_action_counts"]["manual_review"] == 1
    assert report["recommended_action_counts"]["complete_metadata"] == 1
    assert report["field_gap_counts"]["venue"] == 1
    assert report["manual_review_entries"][0]["paper_id"] == "07_demo_manual"
    assert report["complete_metadata_entries"][0]["paper_id"] == "08_demo_complete"
    assert report["priority_review_count"] == 2
    assert report["priority_review_queue"][0]["paper_id"] == "07_demo_manual"
    assert report["priority_review_queue"][0]["priority_level"] == "high"
    assert "manual_review_required" in report["priority_review_queue"][0]["priority_reasons"]
    assert "authors" in report["priority_review_queue"][0]["checklist_categories"]
    assert report["top_priority_entries"][0]["paper_id"] == "07_demo_manual"
    assert report["review_checklist_counts"]["authors"] == 1
    assert report["review_checklist_counts"]["doi"] == 2
    assert report["review_checklist_counts"]["venue"] == 1
    assert any(item["group_key"] == "authors" for item in report["top_checklist_groups"])
    author_group = next(item for item in report["top_checklist_groups"] if item["group_key"] == "authors")
    assert author_group["completion_goal"]
    assert author_group["recommended_steps"]
    assert author_group["entries"][0]["suggested_actions"]

    queue_artifact = build_bib_review_queue_artifact(report)
    assert queue_artifact["priority_review_count"] == 2
    assert queue_artifact["review_checklist_counts"]["authors"] == 1
    assert queue_artifact["priority_review_queue"][0]["paper_id"] == "07_demo_manual"
    assert any(item["group_key"] == "authors" for item in queue_artifact["top_checklist_groups"])

    autofix_report = build_bib_autofix_report(entries, report)
    assert autofix_report["candidate_count"] == 2
    assert "review_then_apply_count" in autofix_report
    assert "review_gate_status_counts" in autofix_report
    assert autofix_report["top_autofix_candidates"][0]["paper_id"] == "07_demo_manual"
    assert "manual_follow_up_fields" in autofix_report["top_autofix_candidates"][0]


def test_apply_bib_autofix_marks_safe_apply_entries() -> None:
    entries = build_bib_entries(
        [{"paper_id": "09_demo_profile", "title": "", "authors": ["Unknown, U."], "year": "", "venue": "", "doi": "10.1000/demo.profile"}],
        profiles=[
            {
                "paper_id": "09_demo_profile",
                "title": "Trusted profile title",
                "authors": ["Garcia, M."],
                "year": 2024,
                "venue": "Journal of Scoping Review Systems",
            }
        ],
    )
    quality_report = build_bib_quality_report(entries, used_keys=["09_demo_profile"])
    autofix_report = build_bib_autofix_report(entries, quality_report)

    resolved_entries, applied_report = apply_bib_autofix(entries, autofix_report)

    assert applied_report["applied_count"] == 1
    assert applied_report["applied_safe_count"] == 1
    assert applied_report["applied_entries"][0]["paper_id"] == "09_demo_profile"
    assert resolved_entries[0]["autofix_applied"] is True
    assert "title" in resolved_entries[0]["autofix_applied_fields"]


def test_apply_bib_autofix_gates_review_then_apply_low_risk_fields() -> None:
    entries = build_bib_entries(
        [
            {
                "paper_id": "10_2020_demo_gate",
                "claim_text": "A claim-derived fallback title.",
                "authors": [],
                "year": "",
                "venue": "Accident Analysis and Prevention",
                "doi": "10.1000/demo.gate",
            }
        ]
    )
    quality_report = build_bib_quality_report(entries, used_keys=["10_2020_demo_gate"])
    autofix_report = build_bib_autofix_report(entries, quality_report)

    candidate = autofix_report["top_autofix_candidates"][0]
    assert candidate["autofix_status"] == "review_then_apply"
    assert candidate["review_gate_status"] == "partial"
    assert candidate["review_gate_approved_fields"] == ["doi"]
    assert candidate["review_gate_blocked_fields"] == ["year"]

    resolved_entries, applied_report = apply_bib_autofix(
        entries,
        autofix_report,
        allow_review_then_apply=True,
    )

    assert applied_report["applied_count"] == 1
    assert applied_report["applied_review_gate_count"] == 1
    assert applied_report["review_gate_applied_field_counts"]["doi"] == 1
    assert resolved_entries[0]["autofix_applied"] is True
    assert resolved_entries[0]["autofix_applied_mode"] == "review_then_apply_gate"
    assert resolved_entries[0]["autofix_review_gate_status"] == "partial"
    assert resolved_entries[0]["autofix_pending_review_fields"] == ["year"]


def test_legacy_single_paper_sections_avoid_template_artifacts_and_duplicate_endings() -> None:
    verified_gaps = [
        {
            "gap_id": "gap-1",
            "gap_statement": "Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies.",
            "review_worthiness": 0.92,
        }
    ]
    matrix = [
        {
            "paper_id": "demo-paper-1",
            "claim_text": "Pedestrian crossing decisions vary with traffic context and perceived gap safety.",
            "method_family": "observational",
            "theme": "crossing_behavior",
        }
    ]

    outline = build_outline(verified_gaps, matrix)
    sections = write_sections(outline, matrix, verified_gaps)

    intro = next(section for section in sections if section["section_id"] == "sec-intro")
    methods = next(section for section in sections if section["section_id"] == "sec-methods")
    claims = next(section for section in sections if section["section_id"] == "sec-claims")
    gaps = next(section for section in sections if section["section_id"] == "sec-gaps")
    discussion = next(section for section in sections if section["section_id"] == "sec-discussion")
    conclusion = next(section for section in sections if section["section_id"] == "sec-conclusion")

    combined = " ".join(section["text"] for section in [intro, methods, claims, gaps])
    lowered = combined.lower()

    assert "1 papers" not in lowered
    assert "1 discrete claims" not in lowered
    assert "1 methodological families" not in lowered
    assert "1 persistent gaps" not in lowered
    assert " Has characteristic strengths and limitations that need to be interpreted cautiously" not in methods["text"]
    assert "This approach has characteristic strengths and limitations that need to be interpreted cautiously" in methods["text"]
    assert "waiting time is among the most consistent predictors" not in discussion["text"].lower()
    assert "automated vehicles" not in discussion["text"].lower()
    assert "do not clearly compare" in discussion["text"].lower()
    assert "do not clearly compare" in conclusion["text"].lower()
    assert discussion["text"] != conclusion["text"]


def test_write_sections_smoke_with_task_taxonomy_structure() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Gap acceptance under traffic pressure",
            "limitations": "Metric definitions are inconsistent.",
            "notes": "",
            "metrics": "acceptance_rate",
        },
        {
            "paper_id": "p2",
            "method_family": "simulation",
            "tasks": "gap_acceptance; safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Safety assessment varies by signal phase.",
            "research_problem": "Task-level pedestrian behavior",
            "limitations": "",
            "notes": "Gap acceptance thresholds vary across datasets.",
            "metrics": "waiting_time",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Gap acceptance reporting remains inconsistent across studies.",
            "status": "verified",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["simulation"]},
        {"contradiction_count": 1, "contradictions": [{"task": "gap_acceptance", "related_tasks": ["gap_acceptance"]}]},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Gap acceptance reporting remains inconsistent across studies.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}

    outline = build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
    sections = write_sections(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    taxonomy = next(section for section in sections if section["title"] == "Major Research Themes and Analytical Framework")
    focus = next(section for section in sections if section["title"] == "Task Focus: Gap Acceptance")
    comparison = next(section for section in sections if section["title"] == "Methodological Differences, Inconsistencies, and Limitations")
    paragraphs = focus.get("paragraphs", [])
    paragraph_text = " ".join(paragraph["text"].lower() for paragraph in paragraphs[:4])
    opener_signatures = [
        " ".join(paragraph["text"].lower().split()[:5])
        for paragraph in paragraphs[:4]
        if paragraph.get("text")
    ]

    assert "gap acceptance" in taxonomy["text"].lower()
    assert len(paragraphs) >= 3
    assert focus["section_role"] == "body"
    assert [paragraph["move_type"] for paragraph in paragraphs[:4]] == ["framing", "evidence", "synthesis", "gap"]
    assert len(set(opener_signatures)) >= 3
    assert "analytic entry point" not in paragraph_text
    assert "recurring pattern emerges" not in paragraph_text
    assert "taken together, the literature on" not in paragraph_text
    assert "an unresolved problem in this literature concerns" not in paragraph_text
    assert "concerns there are" not in paragraph_text
    assert "sets up the evidence" not in paragraphs[0]["text"].lower()
    assert "transition-ready takeaway" not in paragraphs[2]["text"].lower()
    assert "minor aside" not in paragraphs[3]["text"].lower()
    assert "core claim in this section" not in paragraphs[1]["text"].lower()

    grounded = ground_citations(sections, matrix)
    grounded_focus = next(section for section in grounded if section["title"] == "Task Focus: Gap Acceptance")
    rewritten = rewrite_style(grounded)
    rewritten_focus = next(section for section in rewritten if section["title"] == "Task Focus: Gap Acceptance")

    assert grounded_focus["paragraphs"][0]["citation_keys"] == paragraphs[0]["citation_targets"]
    assert grounded_focus["paragraphs"][1]["citation_keys"] == paragraphs[1]["citation_targets"]
    assert rewritten_focus["paragraphs"][0]["move_type"] == "framing"
    assert rewritten_focus["paragraphs"][1]["move_type"] == "evidence"
    assert rewritten_focus["paragraphs"][2]["move_type"] == "synthesis"
    assert rewritten_focus["paragraphs"][0]["citation_keys"] == grounded_focus["paragraphs"][0]["citation_keys"]
    assert rewritten_focus["paragraphs"][1]["citation_keys"] == grounded_focus["paragraphs"][1]["citation_keys"]
    comparison_paragraphs = comparison.get("paragraphs", [])
    assert [paragraph["move_type"] for paragraph in comparison_paragraphs[:2]] == ["framing", "comparison"]
    assert "comparison" in comparison_paragraphs[1]["text"].lower()


def test_paragraph_planner_prefers_frame_evidence_synthesis_progression_and_preserves_metadata() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Gap acceptance under traffic pressure",
            "limitations": "Metric definitions are inconsistent.",
            "notes": "",
            "metrics": "acceptance_rate",
        },
        {
            "paper_id": "p2",
            "method_family": "simulation",
            "tasks": "gap_acceptance; safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Safety assessment varies by signal phase.",
            "research_problem": "Task-level pedestrian behavior",
            "limitations": "",
            "notes": "Gap acceptance thresholds vary across datasets.",
            "metrics": "waiting_time",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Gap acceptance reporting remains inconsistent across studies.",
            "status": "verified",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["simulation"]},
        {"contradiction_count": 1, "contradictions": [{"task": "gap_acceptance", "related_tasks": ["gap_acceptance"]}]},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Gap acceptance reporting remains inconsistent across studies.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}

    outline = build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
    section_plans = build_section_plans(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )
    paragraph_plan = build_paragraph_plan(
        next(plan for plan in section_plans if plan["title"] == "Task Focus: Gap Acceptance"),
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    blocks = paragraph_plan["blocks"]

    assert paragraph_plan["section_id"].startswith("sec-task")
    assert [block["move_type"] for block in blocks[:3]] == ["framing", "evidence", "synthesis"]
    assert blocks[-1]["move_type"] == "gap"
    assert blocks[0]["move_id"].startswith("sec-task-")
    assert blocks[0]["block_id"].startswith("sec-task-")
    assert blocks[0]["citation_targets"] == blocks[0]["supporting_citations"]
    assert blocks[0]["required_evidence_count"] == 0
    assert blocks[1]["required_evidence_count"] == 1
    assert blocks[1]["coverage_policy"] == "grounded_only"
    assert blocks[1]["allowed_citation_keys"] == blocks[1]["citation_targets"]
    assert blocks[-1]["must_include_gap_statement"] is True
    assert blocks[-1]["polish_eligible"] is True
    assert blocks[0]["theme_refs"]
    assert blocks[0]["gap_refs"]
    assert [sentence["role"] for sentence in blocks[0]["sentence_plan"]] == ["topic", "evidence", "closing"]
    assert "Introduce the subsection focus" in blocks[0]["sentence_plan"][0]["directive"]
    assert blocks[1]["supporting_points"]
    assert "Gap acceptance remains sensitive to traffic volume." in blocks[1]["supporting_points"]
    assert "Gap acceptance reporting remains inconsistent across studies." in blocks[-1]["supporting_points"]


def test_scoping_review_theme_sections_use_critical_review_progression() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_intersection",
            "claim_text": "Gap acceptance thresholds decrease as traffic volume rises.",
            "research_problem": "Gap acceptance under dense traffic",
            "limitations": "Signalized and unsignalized settings are not directly comparable.",
            "notes": "Young adult participants dominate the sample.",
            "metrics": "acceptance_rate",
        },
        {
            "paper_id": "p2",
            "method_family": "field study",
            "tasks": "gap_acceptance",
            "datasets": "midblock_crossing",
            "claim_text": "Pedestrians accept smaller gaps when vehicles clearly yield.",
            "research_problem": "Gap acceptance during yielding interaction",
            "limitations": "Yielding is operationalized differently across field sites.",
            "notes": "Outcome thresholds vary across studies.",
            "metrics": "crossing_delay",
        },
        {
            "paper_id": "p3",
            "method_family": "eye tracking",
            "tasks": "gap_acceptance",
            "datasets": "vr_crossing",
            "claim_text": "Visual attention shifts toward approaching vehicles before late acceptance decisions.",
            "research_problem": "Attention and gap acceptance",
            "limitations": "VR tasks do not reproduce every street-level cue.",
            "notes": "Older adults are underrepresented in the sample.",
            "metrics": "gaze_duration",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Gap acceptance findings remain difficult to compare across contexts and outcome definitions.",
            "research_need": "aligned comparison criteria across crossing settings",
            "status": "verified",
            "gap_type": "metric_heterogeneity",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 3, "themes": ["gap_acceptance"]},
        {"contradiction_count": 1, "contradictions": [{"task": "gap_acceptance", "related_tasks": ["gap_acceptance"]}]},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": verified_gaps[0]["gap_statement"], "review_worthiness": 0.91}],
    )
    organization = {"recommended_structure": "scoping_review_theme", "primary_axis": "task", "comparison_axes": ["method", "context", "metric"]}

    outline = build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
    sections = write_sections(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    theme_section = next(section for section in sections if section["title"].startswith("Research Theme:"))
    paragraphs = theme_section.get("paragraphs", [])
    move_types = [paragraph["move_type"] for paragraph in paragraphs[:6]]
    critical_focuses = [paragraph.get("critical_focus") for paragraph in paragraphs[:6]]
    joined_text = " ".join(paragraph["text"].lower() for paragraph in paragraphs[:6])

    assert move_types[:5] == ["framing", "evidence", "comparison", "comparison", "synthesis"]
    assert critical_focuses[:5] == ["core_question", "convergence", "method_lens", "conflict_sources", "field_takeaway"]
    assert "comparison matrix" not in joined_text
    assert "matrix evidence" not in joined_text
    assert "evidence unit" not in joined_text
    assert (
        "core question" in paragraphs[0]["text"].lower()
        or "theme asks" in paragraphs[0]["text"].lower()
        or "researchers are trying to explain" in paragraphs[0]["text"].lower()
    )
    assert any(token in paragraphs[2]["text"].lower() for token in ("methodological", "study design", "method"))
    assert any(token in paragraphs[3]["text"].lower() for token in ("study context", "outcome definition", "sample composition", "diverge"))


def test_write_sections_smoke_with_factor_taxonomy_structure() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "discrete choice",
            "tasks": "crossing_violation",
            "datasets": "signalized_intersection",
            "claim_text": "Older pedestrians show longer waiting time under heavy traffic.",
            "research_problem": "Behavioral factors at signalized crossings",
            "limitations": "Age-specific reporting is incomplete.",
            "notes": "",
            "metrics": "waiting_time",
        },
        {
            "paper_id": "p2",
            "method_family": "simulation",
            "tasks": "crossing_violation",
            "datasets": "signalized_intersection",
            "claim_text": "Female pedestrians show lower violation rates at signalized crossings.",
            "research_problem": "Demographic factors in crossing behavior",
            "limitations": "",
            "notes": "Gender effects depend on traffic density.",
            "metrics": "violation_rate",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g2",
            "gap_statement": "Demographic factor reporting remains inconsistent across pedestrian studies.",
            "status": "verified",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["demographic_factors"]},
        {"contradiction_count": 0, "contradictions": []},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Demographic factor reporting remains inconsistent across pedestrian studies.", "review_worthiness": 0.8}],
    )
    organization = {"recommended_structure": "factor_taxonomy"}

    outline = build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
    sections = write_sections(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    focus = next(section for section in sections if section["title"] == "Factor Focus: Demographic Factors")
    assert "demographic factors" in focus["text"].lower()
    assert "inconsistent across pedestrian studies" in focus["text"].lower()


def test_build_gap_section_prefers_structured_gap_fields() -> None:
    text = build_gap_section(
        [
            {
                "gap_id": "g-structured",
                "gap_statement": "validated cross-context transfer remains untested",
                "partial_evidence_paper_ids": ["p1", "p2"],
                "partial_evidence_summary": "Two simulation studies report promising transfer within a single urban dataset family",
                "why_insufficient": "both studies share the same city-scale context and omit external validation",
                "practical_consequence": "deployed systems may appear robust in review tables while failing in new cities",
                "research_need": "multi-city evaluation with aligned outcome definitions and external validation",
            }
        ],
        paper_count=2,
    )

    lowered = text.lower()
    assert "partial evidence:" in lowered
    assert "this evidence remains insufficient because" in lowered
    assert "as a result," in lowered
    assert "resolving this gap requires" in lowered
    assert "p1, p2" in text


def test_conclusion_builder_smoke_uses_synthesis_and_gaps() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "title": "Task Study",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Task-level pedestrian behavior",
            "metrics": "waiting_time",
        },
        {
            "paper_id": "p2",
            "title": "Task Study Two",
            "method_family": "discrete choice",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Waiting time varies with context.",
            "research_problem": "Task-level pedestrian behavior",
            "metrics": "waiting_time",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Cross-context transfer remains under-tested.",
            "research_need": "multi-city evaluation with aligned outcome definitions",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["simulation"]},
        {"contradiction_count": 1, "contradictions": []},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Cross-context transfer remains under-tested.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}

    artifact = build_conclusion_artifact(matrix, verified_gaps, synthesis_map=synthesis_map, organization=organization)

    lowered = artifact["text"].lower()
    assert artifact["stable_conclusions"]
    assert artifact["unresolved_tensions"]
    assert artifact["research_priorities"]
    assert "this review contributes by" in lowered
    assert "however, the current evidence base still has clear interpretive limits" in lowered
    assert "future studies should" in lowered


def test_write_sections_uses_dedicated_conclusion_builder_when_synthesis_is_available() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "title": "Task Study",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Task-level pedestrian behavior",
            "metrics": "waiting_time",
        },
        {
            "paper_id": "p2",
            "title": "Task Study Two",
            "method_family": "discrete choice",
            "tasks": "safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Safety assessment varies with signal phase.",
            "research_problem": "Task-level pedestrian behavior",
            "metrics": "violation_rate",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Cross-context transfer remains under-tested.",
            "research_need": "multi-city evaluation with aligned outcome definitions",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["simulation"]},
        {"contradiction_count": 1, "contradictions": []},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Cross-context transfer remains under-tested.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}

    outline = build_outline(verified_gaps, matrix, synthesis_map=synthesis_map, organization=organization)
    sections = write_sections(
        outline,
        matrix,
        verified_gaps,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    conclusion = next(section for section in sections if section["section_id"] == "sec-conclusion")
    lowered = conclusion["text"].lower()

    assert "stable conclusions:" in lowered
    assert "unresolved tensions:" in lowered
    assert "research priorities:" in lowered
    assert "major research themes" in lowered
    assert "cross-context transfer remains under-tested" in lowered


def test_write_sections_uses_dedicated_gap_builder_when_structured_gaps_available() -> None:
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "metric reporting remains inconsistent across studies",
            "status": "verified",
            "partial_evidence_paper_ids": ["p1"],
            "partial_evidence_summary": "One study reports waiting time while another reports violation rate",
            "why_insufficient": "the metrics are not commensurate enough for direct comparison",
            "practical_consequence": "the review cannot support a defensible cross-paper performance ranking",
            "research_need": "shared reporting standards for evaluation metrics",
        }
    ]
    matrix = [
        {
            "paper_id": "p1",
            "claim_text": "Waiting time is the dominant reported metric.",
            "metrics": "waiting_time",
        }
    ]
    outline = build_outline(verified_gaps, matrix)

    sections = write_sections(outline, matrix, verified_gaps)
    gap_section = next(section for section in sections if section["section_id"] == "sec-gaps")
    lowered = gap_section["text"].lower()

    assert "partial evidence:" in lowered
    assert "this evidence remains insufficient because" in lowered
    assert "as a result," in lowered
    assert "resolving this gap requires" in lowered


def test_ground_citations_adds_paragraph_level_keys() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Methods and Evaluation",
            "objective": "Compare methods and evaluation evidence.",
            "text": (
                "Transformer-based summarization systems improve accuracy on benchmark tasks.\n\n"
                "ROUGE reporting remains inconsistent across evaluation studies."
            ),
        }
    ]
    matrix = [
        {
            "paper_id": "p1",
            "title": "Transformer Summarization",
            "claim_text": "Transformer-based summarization systems improve accuracy on benchmark tasks.",
            "method_summary": "A transformer encoder-decoder for summarization.",
            "method_family": "transformer",
            "tasks": "summarization",
            "research_problem": "summarization accuracy",
            "metrics": "accuracy",
            "limitations": "",
        },
        {
            "paper_id": "p2",
            "title": "Evaluation Metrics Study",
            "claim_text": "ROUGE reporting remains inconsistent across evaluation studies.",
            "method_summary": "An analysis of metric reporting quality.",
            "method_family": "evaluation",
            "tasks": "evaluation",
            "research_problem": "metric reporting consistency",
            "metrics": "rouge",
            "limitations": "",
        },
    ]

    grounded = ground_citations(sections, matrix)

    assert grounded[0]["citation_keys"] == ["p1", "p2"]
    assert grounded[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert grounded[0]["paragraphs"][1]["citation_keys"] == ["p2"]


def test_compose_latex_renders_paragraph_level_citations_and_fallback() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Methods and Evaluation",
            "text": "unused fallback text",
            "citation_keys": ["p1", "p2"],
            "paragraphs": [
                {"text": "Transformer evidence is strong.", "citation_keys": ["p1"]},
                {"text": "Metric reporting remains inconsistent.", "citation_keys": ["p2"]},
            ],
        },
        {
            "section_id": "sec-2",
            "title": "Conclusion",
            "text": "This claim is grounded by prior work [p1].",
            "citation_keys": ["p1"],
        },
    ]
    bib_entries = [
        {"key": "p1", "entry": "@article{p1, title={One}}"},
        {"key": "p2", "entry": "@article{p2, title={Two}}"},
    ]

    tex = compose_latex("Demo Review", sections, bib_entries)

    assert "Transformer evidence is strong. \\cite{p1}" in tex
    assert "Metric reporting remains inconsistent. \\cite{p2}" in tex
    assert "This claim is grounded by prior work \\cite{p1}." in tex


def test_ground_citations_prefers_planner_targets_over_lexical_overlap() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Evaluation Details",
            "objective": "Ground the evaluation discussion.",
            "text": "Transformer baseline wording appears repeatedly in the draft.",
            "paragraphs": [
                {
                    "text": "Transformer baseline wording appears repeatedly in the draft.",
                    "citation_targets": ["p1"],
                    "supporting_citations": ["p1"],
                }
            ],
        }
    ]
    matrix = [
        {
            "paper_id": "p1",
            "title": "Sparse Evaluation Study",
            "claim_text": "Sparse evaluation reporting remains inconsistent across studies.",
            "method_family": "evaluation",
            "tasks": "reporting",
            "research_problem": "metric reporting",
            "metrics": "rouge",
            "limitations": "",
        },
        {
            "paper_id": "p2",
            "title": "Transformer Baseline",
            "claim_text": "Transformer baseline improves accuracy on benchmark tasks.",
            "method_family": "transformer",
            "tasks": "summarization",
            "research_problem": "benchmark accuracy",
            "metrics": "accuracy",
            "limitations": "",
        },
    ]

    grounded = ground_citations(sections, matrix)

    assert grounded[0]["citation_keys"][0] == "p1"
    assert grounded[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert grounded[0]["paragraphs"][0]["_citation_rationale"]["strategy"] == "planner_targets"


def test_ground_citations_canonicalizes_duplicate_study_ids_by_signature() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Signal Compliance And Red Light Violations",
            "objective": "Discuss signal compliance evidence.",
            "text": "Signal compliance evidence remains mixed.",
            "paragraphs": [
                {
                    "text": "Signal compliance evidence remains mixed.",
                    "citation_targets": ["07_2006_wrong_id"],
                    "supporting_citations": ["07_2006_wrong_id"],
                }
            ],
        }
    ]
    matrix = [
        {
            "paper_id": "05_2018_demo",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "year": 2018,
            "claim_text": "Walking silhouette is preferred.",
            "method_family": "virtual reality experiment",
            "tasks": "fav_interface",
            "research_problem": "Pedestrian-FAV interaction",
            "metrics": "crossing_time",
            "limitations": "",
        },
        {
            "paper_id": "07_2006_wrong_id",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "year": 2018,
            "claim_text": "Walking silhouette is preferred.",
            "method_family": "virtual reality experiment",
            "tasks": "fav_interface",
            "research_problem": "Pedestrian-FAV interaction",
            "metrics": "crossing_time",
            "limitations": "",
        },
    ]

    grounded = ground_citations(sections, matrix)

    assert grounded[0]["citation_keys"] == ["05_2018_demo"]
    assert grounded[0]["paragraphs"][0]["citation_keys"] == ["05_2018_demo"]


def test_write_sections_uses_local_study_subset_count_and_dedupes_gap_statement(monkeypatch) -> None:
    class FakeLLMAdapter:
        provider = "stub"
        base_url = ""

        def _has_auth(self) -> bool:
            return False

    monkeypatch.setattr(section_writer_module, "LLMAdapter", FakeLLMAdapter)

    outline = [
        {
            "section_id": "sec-gaps",
            "title": "Unresolved Issues and Research Opportunities",
            "objective": "Summarize unresolved comparability issues.",
        }
    ]
    matrix = [
        {"paper_id": "p1", "title": "Paper One", "claim_text": "Signalized settings differ.", "method_family": "field study", "tasks": "gap_acceptance", "datasets": "signalized intersection", "metrics": "waiting_time"},
        {"paper_id": "p2", "title": "Paper Two", "claim_text": "Metrics vary across studies.", "method_family": "simulation", "tasks": "gap_acceptance", "datasets": "midblock crossing", "metrics": "compliance_rate"},
        {"paper_id": "p3", "title": "Paper Three", "claim_text": "A third paper exists in the broader section pool.", "method_family": "survey", "tasks": "gap_acceptance", "datasets": "questionnaire", "metrics": "willingness_to_cross"},
    ]
    gap_refs = [
        {
            "gap_id": "g1",
            "gap_statement": "Comparable findings remain difficult to interpret across settings.",
            "gap_type": "context_heterogeneity",
            "research_need": "comparative study designs with aligned outcome definitions",
        }
    ]
    section_plans = [
        {
            "section_id": "sec-gaps",
            "title": "Unresolved Issues and Research Opportunities",
            "objective": "Summarize unresolved comparability issues.",
            "section_role": "gap",
            "section_goal": "Surface the main unresolved comparability issue.",
            "theme_refs": [{"theme_id": "task:gap_acceptance", "label": "Gap Acceptance"}],
            "gap_refs": gap_refs,
            "matrix_signals": {
                "row_count": 3,
                "paper_count": 3,
                "paper_ids": ["p1", "p2", "p3"],
                "method_families": ["field study", "simulation"],
                "tasks": ["gap acceptance"],
                "datasets": ["signalized intersection", "midblock crossing"],
                "metrics": ["waiting time", "compliance rate"],
                "claim_count": 3,
            },
        }
    ]
    paragraph_plans = [
        {
            "section_id": "sec-gaps",
            "title": "Unresolved Issues and Research Opportunities",
            "blocks": [
                {
                    "block_id": "sec-gaps-block-1",
                    "move_type": "framing",
                    "critical_focus": "section_frame",
                    "purpose": "Frame the unresolved issue.",
                    "theme_refs": [{"theme_id": "task:gap_acceptance", "label": "Gap Acceptance"}],
                    "gap_refs": gap_refs,
                    "citation_targets": ["p1", "p2"],
                    "supporting_citations": ["p1", "p2"],
                    "supporting_points": ["Studies compare signalized intersections and midblock crossings under non-equivalent reporting conditions."],
                    "sentence_plan": [],
                    "comparison_dimensions": ["context", "metric"],
                    "allowed_citation_keys": ["p1", "p2"],
                },
                {
                    "block_id": "sec-gaps-block-2",
                    "move_type": "gap",
                    "critical_focus": "research_need",
                    "purpose": "State the unresolved research need.",
                    "theme_refs": [{"theme_id": "task:gap_acceptance", "label": "Gap Acceptance"}],
                    "gap_refs": gap_refs,
                    "citation_targets": ["p1", "p2"],
                    "supporting_citations": ["p1", "p2"],
                    "supporting_points": [
                        "Comparable findings remain difficult to interpret across settings.",
                        "Research therefore needs comparative study designs with aligned outcome definitions.",
                    ],
                    "sentence_plan": [],
                    "comparison_dimensions": ["context", "metric"],
                    "allowed_citation_keys": ["p1", "p2"],
                },
            ],
        }
    ]

    section = section_writer_module._render_planned_section(
        section_plans[0],
        paragraph_plans[0],
        matrix,
        gap_refs,
    )

    assert "2 included studies" in section["paragraphs"][0]["text"]
    assert section["paragraphs"][1]["text"].lower().count("comparable findings remain difficult to interpret across settings") == 1
    assert "main empirical signal concerns" not in section["paragraphs"][1]["text"].lower()


def test_ground_citations_uses_theme_and_gap_refs_when_targets_missing() -> None:
    sections = [
        {
            "section_id": "sec-2",
            "title": "Task Focus: Gap Acceptance",
            "objective": "Discuss evidence and remaining gaps.",
            "text": "Transformer baseline wording appears in the section, but the planning signal points elsewhere.",
            "paragraphs": [
                {
                    "text": "Transformer baseline wording appears in the section, but the planning signal points elsewhere.",
                    "theme_refs": [
                        {
                            "theme_id": "task:gap_acceptance",
                            "label": "Gap Acceptance",
                            "synthesis_note": "gap acceptance evidence",
                        }
                    ],
                    "gap_refs": [
                        {
                            "gap_id": "g1",
                            "gap_statement": "Gap acceptance evidence remains underdeveloped.",
                            "research_need": "aligned outcome definitions",
                        }
                    ],
                }
            ],
        }
    ]
    matrix = [
        {
            "paper_id": "p1",
            "title": "Gap Acceptance Study",
            "claim_text": "Gap acceptance evidence remains underdeveloped.",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "research_problem": "gap acceptance",
            "metrics": "acceptance_rate",
            "limitations": "",
        },
        {
            "paper_id": "p2",
            "title": "Transformer Baseline",
            "claim_text": "Transformer baseline improves accuracy on benchmark tasks.",
            "method_family": "transformer",
            "tasks": "summarization",
            "research_problem": "benchmark accuracy",
            "metrics": "accuracy",
            "limitations": "",
        },
    ]

    grounded = ground_citations(sections, matrix)

    assert grounded[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert grounded[0]["citation_keys"][0] == "p1"


def test_compose_latex_renders_appendix_evidence_table() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Methods and Evaluation",
            "text": "Body text.",
        }
    ]
    matrix = [
        {
            "paper_id": "p1",
            "title": "Demo Paper",
            "year": 2023,
            "venue": "Demo Venue",
            "authors": "A. Author",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "metrics": "waiting_time",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Task-level pedestrian behavior",
            "evidence_chunk_ids": "c1",
        }
    ]
    appendix = build_appendix_artifact(
        matrix,
        profiles=[{"paper_id": "p1", "title": "Demo Paper", "year": 2023, "venue": "Demo Venue", "authors": ["A. Author"]}],
        verified_gaps=[{"gap_id": "g1", "gap_statement": "Cross-context transfer remains under-tested.", "research_need": "multi-city evaluation"}],
    )

    tex = compose_latex("Demo Review", sections, [{"key": "p1", "entry": "@article{p1, title={One}}"}], appendix=appendix)

    assert "\\appendix" in tex
    assert "\\section{Appendix}" in tex
    assert "\\subsection{Included Studies and Their Characteristics}" in tex
    assert "Demo Paper" in tex


def test_build_review_abstract_uses_conclusion_and_appendix_signals() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "title": "Demo Paper",
            "year": 2023,
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "metrics": "waiting_time",
        },
        {
            "paper_id": "p2",
            "title": "Field Study",
            "year": 2022,
            "method_family": "field_study",
            "tasks": "gap_acceptance; safety_assessment",
            "claim_text": "Safety assessment varies with context.",
            "metrics": "violation_rate",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Cross-context transfer remains under-tested.",
            "research_need": "multi-city evaluation with aligned outcome definitions",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["gap_acceptance"]},
        {"contradiction_count": 0, "contradictions": []},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Cross-context transfer remains under-tested.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}
    conclusion = build_conclusion_artifact(matrix, verified_gaps, synthesis_map=synthesis_map, organization=organization)
    appendix = build_appendix_artifact(matrix, verified_gaps=verified_gaps, synthesis_map=synthesis_map, organization=organization)

    abstract = build_review_abstract(
        "Demo Review",
        matrix,
        synthesis_map=synthesis_map,
        organization=organization,
        verified_gaps=verified_gaps,
        conclusion=conclusion,
        appendix=appendix,
    )

    lowered = abstract["text"].lower()
    assert abstract["paper_count"] == 2
    assert abstract["dominant_axis"] == "major research themes"
    assert "included studies" in lowered
    assert "structured review matrix" not in lowered
    assert "charted and synthesized thematically" in lowered
    assert "cross-context transfer remains under-tested" in lowered


def test_compose_latex_renders_abstract_and_structured_gap_index() -> None:
    sections = [{"section_id": "sec-1", "title": "Methods", "text": "Body text."}]
    appendix = {
        "summary": {
            "paper_count": 2,
            "top_methods": ["simulation"],
            "top_tasks": ["gap acceptance"],
            "top_datasets": ["urban video"],
            "top_metrics": ["waiting time"],
            "narrative": ["The appendix summarizes the included studies and their main analytical characteristics."],
        },
        "evidence_table": [
            {
                "paper_id": "p1",
                "title": "Demo Paper",
                "year": 2023,
                "methods": ["simulation"],
                "topics": ["gap acceptance"],
                "contexts": ["urban video"],
                "outcomes": ["waiting time"],
            }
        ],
        "gap_index": [
            {
                "gap_theme": "Context heterogeneity",
                "description": "Cross-context transfer remains under-tested.",
                "research_need": "multi-city evaluation",
            }
        ],
    }

    tex = compose_latex(
        "Demo Review",
        sections,
        [{"key": "p1", "entry": "@article{p1, title={One}}"}],
        appendix=appendix,
        abstract={"text": "This review synthesizes evidence around task structure."},
    )

    assert "\\begin{abstract}" in tex
    assert "\\subsection{Appendix Summary}" in tex
    assert "\\textbf{Included studies}: 2" in tex
    assert "Gap theme & Description & Research need" in tex
    assert "Cross-context transfer remains under-tested." in tex


def test_compose_latex_renders_keywords_under_abstract() -> None:
    sections = [{"section_id": "sec-1", "title": "Methods", "text": "Body text."}]
    tex = compose_latex(
        "Demo Review",
        sections,
        [{"key": "p1", "entry": "@article{p1, title={One}}"}],
        abstract={"text": "This review synthesizes evidence around task structure."},
        keywords={"keywords": ["task structure", "gap acceptance"]},
    )

    assert "\\begin{abstract}" in tex
    assert "\\noindent\\textbf{Keywords:} task structure, gap acceptance" in tex


def test_keywords_builder_smoke_prefers_structured_review_signals() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "metrics": "waiting_time",
            "research_problem": "gap acceptance under traffic pressure",
        },
        {
            "paper_id": "p2",
            "method_family": "field study",
            "tasks": "safety_assessment",
            "datasets": "urban_video",
            "metrics": "violation_rate",
            "research_problem": "cross-context transfer and metric reporting",
        },
    ]
    synthesis_map = {
        "overview": {"dominant_axis": "task"},
        "top_themes": [{"label": "gap_acceptance"}, {"label": "cross_context_transfer"}],
    }
    organization = {"recommended_structure": "task_taxonomy"}
    appendix = {
        "summary": {
            "dominant_axis": "task",
            "top_methods": ["simulation"],
            "top_tasks": ["gap acceptance"],
            "top_datasets": ["urban video"],
        },
        "gap_index": [
            {
                "gap_id": "g1",
                "gap_statement": "Cross-context transfer remains under-tested.",
                "research_need": "multi-city evaluation",
            }
        ],
    }
    abstract = {
        "dominant_axis": "task structure",
        "top_methods": ["simulation"],
        "top_tasks": ["gap acceptance"],
        "top_themes": ["gap acceptance"],
    }

    keywords = build_review_keywords(matrix, synthesis_map=synthesis_map, organization=organization, appendix=appendix, abstract=abstract)

    lowered = [item.lower() for item in keywords["keywords"]]
    assert keywords["keyword_count"] == len(keywords["keywords"])
    assert len(keywords["keywords"]) <= 8
    assert "task structure" in lowered or "task taxonomy" in lowered
    assert "gap acceptance" in lowered
    assert any(item in lowered for item in {"simulation", "urban video", "cross context transfer"})


def test_compose_review_markdown_renders_keywords_and_appendix() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Introduction",
            "paragraphs": [{"text": "Opening paragraph.", "citation_keys": ["p1"]}],
        }
    ]
    appendix = {
        "summary": {
            "paper_count": 2,
            "top_methods": ["simulation"],
            "top_tasks": ["gap acceptance"],
            "top_datasets": ["urban video"],
            "top_metrics": ["waiting time"],
            "narrative": ["The appendix summarizes the included studies and their main analytical characteristics."],
        },
        "evidence_table": [
            {
                "paper_id": "p1",
                "title": "Demo Paper",
                "year": 2023,
                "methods": ["simulation"],
                "topics": ["gap acceptance"],
                "contexts": ["urban video"],
                "outcomes": ["waiting time"],
            }
        ],
        "gap_index": [
            {
                "gap_theme": "Context heterogeneity",
                "description": "Cross-context transfer remains under-tested.",
                "research_need": "multi-city evaluation",
            }
        ],
    }

    markdown = compose_review_markdown(
        "Demo Review",
        sections,
        abstract={"text": "This review synthesizes evidence around task structure."},
        keywords={"keywords": ["task structure", "gap acceptance"]},
        appendix=appendix,
        citation_metadata=[{"paper_id": "p1", "authors": ["Alice Smith", "Bob Jones"], "year": 2023, "title": "Demo Paper"}],
        citation_style="apa",
    )

    assert "# Demo Review" in markdown
    assert "## Abstract" in markdown
    assert "**Keywords:** task structure, gap acceptance" in markdown
    assert "## Introduction" in markdown
    assert "Opening paragraph (Smith & Jones, 2023)." in markdown
    assert "## Appendix" in markdown
    assert "### Included Studies and Their Characteristics" in markdown
    assert "Demo Paper" in markdown
    assert "### Research Gap Themes" in markdown
    assert "Cross-context transfer remains under-tested." in markdown
    assert "## References" in markdown
    assert "- Smith, A., & Jones, B. (2023). Demo Paper." in markdown


def test_build_appendix_artifact_prefers_explicit_gap_type_labels() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "title": "Demo Paper",
            "year": 2023,
            "venue": "Demo Venue",
            "authors": "A. Author",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "metrics": "waiting_time",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Task-level pedestrian behavior",
            "evidence_chunk_ids": "c1",
        }
    ]
    appendix = build_appendix_artifact(
        matrix,
        profiles=[{"paper_id": "p1", "title": "Demo Paper", "year": 2023, "venue": "Demo Venue", "authors": ["A. Author"]}],
        verified_gaps=[
            {
                "gap_id": "g1",
                "gap_type": "metric_heterogeneity",
                "gap_statement": "Studies report non-equivalent outcome measures.",
                "research_need": "aligned outcome definitions",
            }
        ],
    )

    assert appendix["gap_index"][0]["gap_theme"] == "Metric heterogeneity"
    assert appendix["charted_studies"][0]["paper_id"] == "p1"
    assert appendix["charted_studies"][0]["method_family"] == ["simulation"]


def test_compose_review_markdown_renders_apa_reference_fallbacks() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Findings",
            "paragraphs": [{"text": "Key result.", "citation_keys": ["p2_2024_chen_demo"]}],
        }
    ]

    markdown = compose_review_markdown(
        "Demo Review",
        sections,
        citation_metadata=[{"paper_id": "p2_2024_chen_demo", "authors": ["Liang Chen", "Mina Park"], "year": 2024, "title": "Structured Review Systems", "venue": "Journal of Review Engineering", "doi": "10.1000/demo"}],
        citation_style="apa",
    )

    assert "Key result (Chen & Park, 2024)." in markdown
    assert "## References" in markdown
    assert "- Chen, L., & Park, M. (2024). Structured Review Systems. Journal of Review Engineering. https://doi.org/10.1000/demo" in markdown


def test_rewrite_style_preserves_paragraph_structure_and_metadata() -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Introduction",
            "text": "It is worth noting that this paragraph utilize evidence [p1].\n\nIt should be noted that a pivotal result remains [p2].",
            "citation_keys": ["p1", "p2"],
            "theme_refs": [{"theme_id": "t1", "label": "Theme One"}],
            "gap_refs": [{"gap_id": "g1", "gap_statement": "Gap statement"}],
            "paragraphs": [
                {
                    "text": "It is worth noting that this paragraph utilize evidence [p1].",
                    "move_type": "framing",
                    "purpose": "Set up the section.",
                    "citation_keys": ["p1"],
                    "citation_targets": ["p1"],
                    "supporting_citations": ["p1"],
                    "theme_refs": [{"theme_id": "t1", "label": "Theme One"}],
                    "gap_refs": [{"gap_id": "g1", "gap_statement": "Gap statement"}],
                },
                {
                    "text": "It should be noted that a pivotal result remains [p2].",
                    "move_type": "evidence",
                    "purpose": "Present supporting evidence.",
                    "citation_keys": ["p2"],
                    "citation_targets": ["p2"],
                    "supporting_citations": ["p2"],
                    "theme_refs": [{"theme_id": "t1", "label": "Theme One"}],
                    "gap_refs": [{"gap_id": "g1", "gap_statement": "Gap statement"}],
                },
            ],
        }
    ]

    rewritten = rewrite_style(sections)

    assert len(rewritten) == 1
    assert rewritten[0]["section_id"] == "sec-1"
    assert rewritten[0]["citation_keys"] == ["p1", "p2"]
    assert len(rewritten[0]["paragraphs"]) == 2
    assert [paragraph["move_type"] for paragraph in rewritten[0]["paragraphs"]] == ["framing", "evidence"]
    assert [paragraph["purpose"] for paragraph in rewritten[0]["paragraphs"]] == ["Set up the section.", "Present supporting evidence."]
    assert rewritten[0]["paragraphs"][0]["citation_targets"] == ["p1"]
    assert rewritten[0]["paragraphs"][0]["supporting_citations"] == ["p1"]
    assert rewritten[0]["paragraphs"][0]["theme_refs"] == [{"theme_id": "t1", "label": "Theme One"}]
    assert rewritten[0]["paragraphs"][0]["gap_refs"] == [{"gap_id": "g1", "gap_statement": "Gap statement"}]
    assert rewritten[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert rewritten[0]["paragraphs"][1]["citation_keys"] == ["p2"]
    assert rewritten[0]["paragraphs"][0]["text"] == "It is worth noting that this paragraph utilize evidence [p1]."
    assert rewritten[0]["paragraphs"][1]["text"] == "It should be noted that a pivotal result remains [p2]."
    assert rewritten[0]["text"] == "It is worth noting that this paragraph utilize evidence [p1].\n\nIt should be noted that a pivotal result remains [p2]."


def test_rewrite_style_falls_back_when_llm_reorders_or_collapses_paragraphs(monkeypatch) -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Results",
            "text": "It is worth noting that the first paragraph uses [p1].\n\nIt should be noted that the second paragraph remains pivotal [p2].",
            "paragraphs": [
                {
                    "text": "It is worth noting that the first paragraph uses [p1].",
                    "move_type": "framing",
                    "purpose": "Open.",
                    "citation_keys": ["p1"],
                    "citation_targets": ["p1"],
                    "supporting_citations": ["p1"],
                    "theme_refs": [{"theme_id": "t1"}],
                    "gap_refs": [{"gap_id": "g1"}],
                },
                {
                    "text": "It should be noted that the second paragraph remains pivotal [p2].",
                    "move_type": "evidence",
                    "purpose": "Support.",
                    "citation_keys": ["p2"],
                    "citation_targets": ["p2"],
                    "supporting_citations": ["p2"],
                    "theme_refs": [{"theme_id": "t2"}],
                    "gap_refs": [{"gap_id": "g2"}],
                },
            ],
        }
    ]

    class FakeLLMAdapter:
        def __init__(self) -> None:
            self.provider = "openai-compatible"
            self.base_url = "http://example.test"

        def _has_auth(self) -> bool:
            return True

        def generate_json(self, system_prompt: str, user_prompt: str, *, metadata=None) -> LLMResponse:
            return LLMResponse(
                content={
                    "sections": [
                        {
                            "section_id": "sec-1",
                            "title": "Results",
                            "paragraphs": [{"text": "Collapsed output [p1][p2]."}],
                        }
                    ]
                },
                raw_text="",
                model="fake",
                provider="fake",
                latency_ms=0,
                usage={},
            )

    monkeypatch.setattr(style_rewriter_module, "LLMAdapter", FakeLLMAdapter)

    rewritten = rewrite_style(sections)

    assert len(rewritten[0]["paragraphs"]) == 2
    assert [paragraph["move_type"] for paragraph in rewritten[0]["paragraphs"]] == ["framing", "evidence"]
    assert rewritten[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert rewritten[0]["paragraphs"][1]["citation_keys"] == ["p2"]
    assert rewritten[0]["paragraphs"][0]["text"] == "It is worth noting that the first paragraph uses [p1]."
    assert rewritten[0]["paragraphs"][1]["text"] == "It should be noted that the second paragraph remains pivotal [p2]."


def test_rewrite_style_llm_path_preserves_paragraph_order_and_metadata(monkeypatch) -> None:
    sections = [
        {
            "section_id": "sec-1",
            "title": "Discussion",
            "text": "Original one [p1].\n\nOriginal two [p2].",
            "citation_keys": ["p1", "p2"],
            "paragraphs": [
                {
                    "text": "Original one [p1].",
                    "move_type": "framing",
                    "purpose": "Frame.",
                    "citation_keys": ["p1"],
                    "citation_targets": ["p1"],
                    "supporting_citations": ["p1"],
                    "theme_refs": [{"theme_id": "t1"}],
                    "gap_refs": [{"gap_id": "g1"}],
                },
                {
                    "text": "Original two [p2].",
                    "move_type": "synthesis",
                    "purpose": "Synthesize.",
                    "citation_keys": ["p2"],
                    "citation_targets": ["p2"],
                    "supporting_citations": ["p2"],
                    "theme_refs": [{"theme_id": "t2"}],
                    "gap_refs": [{"gap_id": "g2"}],
                },
            ],
        }
    ]

    class FakeLLMAdapter:
        def __init__(self) -> None:
            self.provider = "openai-compatible"
            self.base_url = "http://example.test"

        def _has_auth(self) -> bool:
            return True

        def generate_json(self, system_prompt: str, user_prompt: str, *, metadata=None) -> LLMResponse:
            return LLMResponse(
                content={
                    "sections": [
                        {
                            "section_id": "sec-1",
                            "title": "Discussion",
                            "paragraphs": [
                                {"text": "Refined first paragraph [p1]."},
                                {"text": "Refined second paragraph [p2]."},
                            ],
                        }
                    ]
                },
                raw_text="",
                model="fake",
                provider="fake",
                latency_ms=0,
                usage={},
            )

    monkeypatch.setattr(style_rewriter_module, "LLMAdapter", FakeLLMAdapter)

    rewritten = rewrite_style(sections)

    assert rewritten[0]["text"] == "Refined first paragraph [p1].\n\nRefined second paragraph [p2]."
    assert [paragraph["text"] for paragraph in rewritten[0]["paragraphs"]] == [
        "Refined first paragraph [p1].",
        "Refined second paragraph [p2].",
    ]
    assert [paragraph["move_type"] for paragraph in rewritten[0]["paragraphs"]] == ["framing", "synthesis"]
    assert [paragraph["purpose"] for paragraph in rewritten[0]["paragraphs"]] == ["Frame.", "Synthesize."]
    assert rewritten[0]["paragraphs"][0]["citation_keys"] == ["p1"]
    assert rewritten[0]["paragraphs"][1]["citation_keys"] == ["p2"]


def test_rewrite_style_llm_path_preserves_protected_gap_language(monkeypatch) -> None:
    sections = [
        {
            "section_id": "sec-gap",
            "title": "Discussion",
            "text": "The main unresolved issue is that Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies.",
            "paragraphs": [
                {
                    "text": "The main unresolved issue is that Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies.",
                    "move_type": "synthesis",
                    "purpose": "Interpret.",
                    "citation_keys": ["p1"],
                    "citation_targets": ["p1"],
                    "supporting_citations": ["p1"],
                    "gap_refs": [
                        {
                            "gap_id": "gap-1",
                            "gap_statement": "Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies.",
                        }
                    ],
                    "supporting_points": [
                        "Existing studies do not clearly compare how different crossing contexts affect pedestrian decision strategies."
                    ],
                }
            ],
        }
    ]

    class FakeLLMAdapter:
        def __init__(self) -> None:
            self.provider = "openai-compatible"
            self.base_url = "http://example.test"

        def _has_auth(self) -> bool:
            return True

        def generate_json(self, system_prompt: str, user_prompt: str, *, metadata=None) -> LLMResponse:
            return LLMResponse(
                content={
                    "sections": [
                        {
                            "section_id": "sec-gap",
                            "title": "Discussion",
                            "paragraphs": [
                                {
                                    "text": "Taken together, the main unresolved issue is that Existing studies do not consistently compare how different crossing contexts affect pedestrian decision strategies."
                                }
                            ],
                        }
                    ]
                },
                raw_text="",
                model="fake",
                provider="fake",
                latency_ms=0,
                usage={},
            )

    monkeypatch.setattr(style_rewriter_module, "LLMAdapter", FakeLLMAdapter)

    rewritten = rewrite_style(sections)

    assert "do not clearly compare" in rewritten[0]["paragraphs"][0]["text"].lower()
    assert "do not consistently compare" not in rewritten[0]["paragraphs"][0]["text"].lower()


def test_review_validator_passes_on_balanced_section() -> None:
    outline = [
        {
            "section_id": "sec-task",
            "title": "Task Focus: Evaluation Scope",
            "objective": "Synthesize evaluation evidence across studies.",
        }
    ]
    section_plans = [
        {
            "section_id": "sec-task",
            "title": "Task Focus: Evaluation Scope",
            "objective": "Synthesize evaluation evidence across studies.",
            "section_role": "body",
            "section_goal": "Use the strongest task evidence across the corpus.",
            "argument_moves": [
                {"move_id": "m1", "move_type": "framing"},
                {"move_id": "m2", "move_type": "evidence"},
                {"move_id": "m3", "move_type": "synthesis"},
            ],
        }
    ]
    paragraph_plans = [
        {
            "section_id": "sec-task",
            "section_role": "body",
            "blocks": [
                {"block_id": "b1", "move_type": "framing"},
                {"block_id": "b2", "move_type": "evidence"},
                {"block_id": "b3", "move_type": "synthesis"},
            ],
        }
    ]
    drafted_sections = [
        {
            "section_id": "sec-task",
            "title": "Task Focus: Evaluation Scope",
            "section_role": "body",
            "paragraphs": [
                {"text": "This section frames the task evidence [p1].", "move_type": "framing", "citation_keys": ["p1"]},
                {"text": "This section presents the strongest findings [p1].", "move_type": "evidence", "citation_keys": ["p1"]},
                {"text": "This section closes with a synthesis of the task evidence [p2].", "move_type": "synthesis", "citation_keys": ["p2"]},
            ],
            "citation_keys": ["p1", "p2"],
        }
    ]

    report = validate_review_writing(
        outline=outline,
        section_plans=section_plans,
        paragraph_plans=paragraph_plans,
        drafted_sections=drafted_sections,
        grounded_sections=drafted_sections,
        rewritten_sections=drafted_sections,
        verified_gaps=[],
    )

    assert report["status"] == "pass"
    assert report["counts"]["findings"] == 0
    assert report["sections"][0]["status"] == "pass"


def test_review_validator_flags_weak_gap_section() -> None:
    outline = [
        {
            "section_id": "sec-gaps",
            "title": "Research Gaps and Opportunities",
            "objective": "Surface unresolved issues and future opportunities.",
        }
    ]
    section_plans = [
        {
            "section_id": "sec-gaps",
            "title": "Research Gaps and Opportunities",
            "objective": "Surface unresolved issues and future opportunities.",
            "section_role": "gap",
            "section_goal": "Keep the linked unresolved issue visible.",
            "argument_moves": [
                {"move_id": "m1", "move_type": "framing"},
                {"move_id": "m2", "move_type": "gap"},
                {"move_id": "m3", "move_type": "synthesis"},
            ],
        }
    ]
    paragraph_plans = [
        {
            "section_id": "sec-gaps",
            "section_role": "gap",
            "blocks": [
                {"block_id": "b1", "move_type": "framing"},
                {"block_id": "b2", "move_type": "gap"},
                {"block_id": "b3", "move_type": "synthesis"},
            ],
        }
    ]
    weak_sections = [
        {
            "section_id": "sec-gaps",
            "title": "Research Gaps and Opportunities",
            "section_role": "gap",
            "paragraphs": [
                {"text": "This section briefly introduces the topic.", "move_type": "framing", "citation_keys": []},
            ],
            "citation_keys": [],
        }
    ]

    report = validate_review_writing(
        outline=outline,
        section_plans=section_plans,
        paragraph_plans=paragraph_plans,
        drafted_sections=weak_sections,
        grounded_sections=weak_sections,
        rewritten_sections=weak_sections,
        verified_gaps=[{"gap_id": "g1", "gap_statement": "Linked gap remains unresolved."}],
    )

    section_report = report["sections"][0]
    finding_codes = {finding["code"] for finding in section_report["findings"]}

    assert report["status"] == "fail"
    assert "missing_paragraph_citations" in finding_codes
    assert "missing_linked_gap_handling" in finding_codes
    assert "missing_expected_moves" in finding_codes
    assert section_report["status"] == "fail"


def test_review_validator_prefers_explicit_role_over_title_heuristics_for_interaction_focus() -> None:
    outline = [
        {
            "section_id": "sec-gap-acceptance",
            "title": "Task Focus: Gap Acceptance Modeling for Pedestrian-Vehicle Interaction",
            "objective": "Synthesize task-level evidence without forcing a comparison section role.",
        }
    ]
    section_plans = [
        {
            "section_id": "sec-gap-acceptance",
            "title": "Task Focus: Gap Acceptance Modeling for Pedestrian-Vehicle Interaction",
            "section_role": "body",
            "section_goal": "Keep the section focused on task evidence and an explicit linked gap.",
            "argument_moves": [
                {"move_id": "m1", "move_type": "framing"},
                {"move_id": "m2", "move_type": "evidence"},
                {"move_id": "m3", "move_type": "synthesis"},
                {"move_id": "m4", "move_type": "gap"},
            ],
            "gap_refs": [{"gap_id": "g1", "gap_statement": "Comparable task reporting remains limited."}],
        }
    ]
    paragraph_plans = [
        {
            "section_id": "sec-gap-acceptance",
            "title": "Task Focus: Gap Acceptance Modeling for Pedestrian-Vehicle Interaction",
            "section_role": "body",
            "blocks": [
                {"block_id": "b1", "move_type": "framing"},
                {"block_id": "b2", "move_type": "evidence"},
                {"block_id": "b3", "move_type": "synthesis"},
                {"block_id": "b4", "move_type": "gap", "gap_refs": [{"gap_id": "g1", "gap_statement": "Comparable task reporting remains limited."}]},
            ],
        }
    ]
    drafted_sections = [
        {
            "section_id": "sec-gap-acceptance",
            "title": "Task Focus: Gap Acceptance Modeling for Pedestrian-Vehicle Interaction",
            "section_role": "body",
            "paragraphs": [
                {"text": "Gap acceptance modeling frames the section lens [p1].", "move_type": "framing", "citation_keys": ["p1"]},
                {"text": "Matched studies report task evidence with different operational choices [p1][p2].", "move_type": "evidence", "citation_keys": ["p1", "p2"]},
                {"text": "The synthesized takeaway remains bounded by reporting differences [p2].", "move_type": "synthesis", "citation_keys": ["p2"]},
                {
                    "text": "One unresolved issue is that comparable task reporting remains limited [p2].",
                    "move_type": "gap",
                    "citation_keys": ["p2"],
                    "gap_refs": [{"gap_id": "g1", "gap_statement": "Comparable task reporting remains limited."}],
                },
            ],
            "citation_keys": ["p1", "p2"],
        }
    ]

    report = validate_review_writing(
        outline=outline,
        section_plans=section_plans,
        paragraph_plans=paragraph_plans,
        drafted_sections=drafted_sections,
        grounded_sections=drafted_sections,
        rewritten_sections=drafted_sections,
        verified_gaps=[{"gap_id": "g1", "gap_statement": "Comparable task reporting remains limited."}],
    )

    section_report = report["sections"][0]
    finding_codes = {finding["code"] for finding in section_report["findings"]}

    assert section_report["role"] == "body"
    assert "weak_move_mix_for_role" not in finding_codes
    assert report["status"] == "pass"


def test_review_validator_flags_repetitive_section_openings() -> None:
    outline = []
    section_plans = []
    paragraph_plans = []
    sections = []
    for idx in range(1, 4):
        section_id = f"sec-{idx}"
        outline.append({"section_id": section_id, "title": f"Task Focus: Example {idx}", "objective": "Synthesize section evidence."})
        section_plans.append(
            {
                "section_id": section_id,
                "title": f"Task Focus: Example {idx}",
                "section_role": "body",
                "argument_moves": [
                    {"move_id": f"{section_id}-m1", "move_type": "framing"},
                    {"move_id": f"{section_id}-m2", "move_type": "evidence"},
                    {"move_id": f"{section_id}-m3", "move_type": "synthesis"},
                ],
            }
        )
        paragraph_plans.append(
            {
                "section_id": section_id,
                "section_role": "body",
                "blocks": [
                    {"block_id": f"{section_id}-b1", "move_type": "framing"},
                    {"block_id": f"{section_id}-b2", "move_type": "evidence"},
                    {"block_id": f"{section_id}-b3", "move_type": "synthesis"},
                ],
            }
        )
        sections.append(
            {
                "section_id": section_id,
                "title": f"Task Focus: Example {idx}",
                "section_role": "body",
                "citation_keys": [f"p{idx}", f"p{idx+3}"],
                "paragraphs": [
                    {"text": f"A common framing sentence introduces the evidence lens [p{idx}].", "move_type": "framing", "citation_keys": [f"p{idx}"]},
                    {"text": f"Section {idx} then adds distinct evidence details [p{idx}].", "move_type": "evidence", "citation_keys": [f"p{idx}"]},
                    {"text": f"Section {idx} closes with a distinct synthesis [p{idx+3}].", "move_type": "synthesis", "citation_keys": [f"p{idx+3}"]},
                ],
            }
        )

    report = validate_review_writing(
        outline=outline,
        section_plans=section_plans,
        paragraph_plans=paragraph_plans,
        drafted_sections=sections,
        grounded_sections=sections,
        rewritten_sections=sections,
        verified_gaps=[],
    )

    assert report["status"] == "warn"
    for section_report in report["sections"]:
        finding_codes = {finding["code"] for finding in section_report["findings"]}
        assert "repetitive_section_opening" in finding_codes


from services.writing.evidence_bundle import build_evidence_bundle
from services.writing.version_selector import select_best_version


def test_build_evidence_bundle_collects_allowed_rows_and_gap_refs() -> None:
    section_plan = {"section_id": "sec-1"}
    block = {
        "block_id": "sec-1-block-1",
        "move_type": "comparison",
        "citation_targets": ["p1"],
        "supporting_citations": ["p1", "p2"],
        "required_evidence_count": 1,
        "supporting_points": ["shared benchmark", "reporting mismatch"],
        "gap_refs": [{"gap_id": "g1", "gap_statement": "Need aligned reporting."}],
    }
    matrix = [{"paper_id": "p1", "claim_text": "A"}, {"paper_id": "p2", "claim_text": "B"}, {"paper_id": "p3", "claim_text": "C"}]
    verified = [{"gap_id": "g1", "gap_statement": "Need aligned reporting.", "research_need": "shared metrics"}]

    bundle = build_evidence_bundle(section_plan, block, matrix, verified)

    assert bundle["bundle_id"] == "sec-1-block-1-evidence"
    assert bundle["allowed_citation_keys"] == ["p1", "p2"]
    assert [row["paper_id"] for row in bundle["evidence_rows"]] == ["p1", "p2"]
    assert bundle["gap_refs"][0]["gap_id"] == "g1"


def test_version_selector_prefers_polished_when_not_worse() -> None:
    choice = select_best_version(
        {"sections": [{"section_id": "sec-1"}], "paragraph_validation": {"summary": {"finding_count": 1}}, "section_validation": {"status": "pass", "summary": {"finding_count": 1}}},
        {"sections": [{"section_id": "sec-1", "track": "polished", "paragraphs": [{"move_type": "synthesis", "track": "polished", "quality_notes": ["polished_synthesis_flow", "citation_retained"]}]}], "paragraph_validation": {"summary": {"finding_count": 0}}, "section_validation": {"status": "pass", "summary": {"finding_count": 0}}},
    )

    assert choice["selected_track"] == "polished"
    assert choice["selected_sections"][0]["track"] == "polished"
    assert choice["selection_report"]["reason"] == "polished_quality_gain_within_risk_budget"


def test_rewrite_style_strengthens_high_value_polished_moves_without_dropping_citations() -> None:
    sections = [
        {
            "section_id": "sec-comp",
            "title": "Comparative Task Evidence and Evaluation Tradeoffs",
            "paragraphs": [
                {
                    "text": "Studies show similar trends across datasets [p1][p2].",
                    "move_type": "synthesis",
                    "citation_keys": ["p1", "p2"],
                    "citation_targets": ["p1", "p2"],
                    "supporting_citations": ["p1", "p2"],
                    "polish_eligible": True,
                },
                {
                    "text": "The results differ across metrics [p1][p2].",
                    "move_type": "comparison",
                    "citation_keys": ["p1", "p2"],
                    "citation_targets": ["p1", "p2"],
                    "supporting_citations": ["p1", "p2"],
                    "polish_eligible": True,
                },
                {
                    "text": "No studies resolve the reporting issue [p2].",
                    "move_type": "gap",
                    "citation_keys": ["p2"],
                    "citation_targets": ["p2"],
                    "supporting_citations": ["p2"],
                    "polish_eligible": True,
                },
            ],
        }
    ]

    rewritten = rewrite_style(sections, track="polished")
    paragraphs = rewritten[0]["paragraphs"]

    assert paragraphs[0]["text"] != sections[0]["paragraphs"][0]["text"]
    assert any(marker in paragraphs[0]["text"].lower() for marker in ("taken together", "across these studies", "viewed jointly"))
    assert any(marker in paragraphs[1]["text"].lower() for marker in ("comparison", "compared with", "tradeoff", "contrast"))
    assert "no studies" not in paragraphs[2]["text"].lower()
    assert "limited evidence" in paragraphs[2]["text"].lower() or "remains unresolved" in paragraphs[2]["text"].lower()
    assert paragraphs[0]["citation_keys"] == ["p1", "p2"]
    assert paragraphs[0]["text"].count("[p1]") == 1
    assert paragraphs[0]["text"].count("[p2]") == 1
    assert "citation_retained" in paragraphs[0]["quality_notes"]
    assert "risk_checked" in paragraphs[2]["quality_notes"]


def test_version_selector_rejects_polished_when_risk_constraints_fail() -> None:
    choice = select_best_version(
        {
            "sections": [{"section_id": "sec-1", "track": "safe"}],
            "paragraph_validation": {"status": "pass", "summary": {"finding_count": 0}, "findings": []},
            "section_validation": {"status": "pass", "summary": {"finding_count": 0}, "extended_findings": []},
        },
        {
            "sections": [{"section_id": "sec-1", "track": "polished", "paragraphs": [{"move_type": "synthesis", "track": "polished", "quality_notes": ["polished_synthesis_flow"]}]}],
            "paragraph_validation": {"status": "fail", "summary": {"finding_count": 1}, "findings": [{"code": "citation_outside_bundle"}]},
            "section_validation": {"status": "pass", "summary": {"finding_count": 0}, "extended_findings": []},
            "metrics": {"citation_retention_penalty": 1, "unsupported_assertion_penalty": 0, "role_drift_penalty": 0, "overstatement_penalty": 1},
        },
    )

    assert choice["selected_track"] == "safe"
    assert choice["selection_report"]["reason"] == "safe_due_to_hard_risk"
    assert choice["selection_report"]["polished"]["hard_risk"] >= 1
