from services.analysis.synthesis_mapper import build_synthesis_map
from services.writing.outline_planner import build_outline


def test_outline_planner_smoke_with_organization_and_synthesis() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Gap acceptance under traffic pressure",
            "limitations": "Small sample.",
            "notes": "",
        },
        {
            "paper_id": "p2",
            "method_family": "simulation",
            "tasks": "gap_acceptance; safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Safety assessment varies by signal phase.",
            "research_problem": "Task-level pedestrian behavior",
            "limitations": "",
            "notes": "",
        },
    ]
    coverage = {"paper_count": 2, "themes": ["simulation"]}
    contradiction = {"contradiction_count": 0, "contradictions": []}
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Gap acceptance reporting remains inconsistent across studies.",
            "status": "verified",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        coverage,
        contradiction,
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Gap acceptance reporting remains inconsistent across studies.", "review_worthiness": 0.9}],
    )
    organization = {"recommended_structure": "task_taxonomy"}

    outline = build_outline(
        verified_gaps,
        matrix,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    assert outline[1]["title"] == "Major Research Themes and Analytical Framework"
    assert any("Task Focus: Gap Acceptance" in section["title"] for section in outline)
    assert any("g1" in section.get("gap_inputs", []) for section in outline)


def test_outline_planner_prefers_scoping_review_theme_structure() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Gap acceptance remains sensitive to traffic volume.",
            "research_problem": "Gap acceptance under traffic pressure",
            "limitations": "Small sample.",
            "notes": "",
        },
        {
            "paper_id": "p2",
            "method_family": "field study",
            "tasks": "safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Safety assessment varies by signal phase.",
            "research_problem": "Task-level pedestrian behavior",
            "limitations": "",
            "notes": "",
        },
    ]
    verified_gaps = [
        {
            "gap_id": "g1",
            "gap_statement": "Outcome reporting remains inconsistent across crossing themes.",
            "status": "verified",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 2, "themes": ["simulation"]},
        {"contradiction_count": 1, "contradictions": [{"task": "gap_acceptance", "related_tasks": ["gap_acceptance"]}]},
        verified_gaps=verified_gaps,
        scored_gaps=[{"gap_statement": "Outcome reporting remains inconsistent across crossing themes.", "review_worthiness": 0.8}],
    )
    organization = {
        "recommended_structure": "scoping_review_theme",
        "primary_axis": "task",
        "comparison_axes": ["method", "application", "factor"],
    }

    outline = build_outline(
        verified_gaps,
        matrix,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    assert outline[1]["title"] == "Review Method and Analytical Framework"
    assert any(section["title"].startswith("Research Theme:") for section in outline)
    assert any("Methodological Differences, Inconsistencies, and Limitations" == section["title"] for section in outline)


def test_outline_planner_skips_meta_theme_titles() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "eye tracking",
            "tasks": "gap_acceptance",
            "datasets": "signalized intersection",
            "claim_text": "Pedestrian gap acceptance changes with oncoming traffic.",
            "research_problem": "Pedestrian gap acceptance at signalized intersections",
            "limitations": "",
            "notes": "",
        }
    ]
    verified_gaps = [{"gap_id": "g1", "gap_statement": "Outcome reporting remains inconsistent across crossing contexts.", "status": "verified"}]
    synthesis_map = {
        "overview": {"paper_count": 1, "dominant_axis": "task"},
        "theme_axes": {
            "task": [
                {"theme_id": "task:data_charting", "theme_type": "task", "label": "data_charting", "evidence_count": 10, "gap_count": 0, "contradiction_count": 0, "priority_score": 10},
                {"theme_id": "task:gap_acceptance", "theme_type": "task", "label": "gap_acceptance", "evidence_count": 4, "gap_count": 1, "contradiction_count": 0, "priority_score": 14},
            ]
        },
        "top_themes": [
            {"theme_id": "task:data_charting", "theme_type": "task", "label": "data_charting", "evidence_count": 10, "gap_count": 0, "contradiction_count": 0, "priority_score": 10},
            {"theme_id": "task:gap_acceptance", "theme_type": "task", "label": "gap_acceptance", "evidence_count": 4, "gap_count": 1, "contradiction_count": 0, "priority_score": 14},
        ],
    }
    organization = {
        "recommended_structure": "scoping_review_theme",
        "primary_axis": "task",
        "comparison_axes": ["method", "context", "metric"],
    }

    outline = build_outline(
        verified_gaps,
        matrix,
        synthesis_map=synthesis_map,
        organization=organization,
    )

    titles = [section["title"] for section in outline]
    assert any(title == "Research Theme: Gap Acceptance" for title in titles)
    assert not any("Data Charting" in title for title in titles)
