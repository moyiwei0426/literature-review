from services.analysis.synthesis_mapper import build_synthesis_map
from services.writing.organization_selector import select_organization


def test_synthesis_and_organization_smoke() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation; discrete choice",
            "tasks": "gap_acceptance; safety_assessment",
            "datasets": "urban_video",
            "claim_text": "Older pedestrians show longer waiting time under heavy traffic.",
            "research_problem": "Pedestrian gap acceptance at signalized crossings",
            "limitations": "Small sample under one signal configuration.",
            "notes": "",
        },
        {
            "paper_id": "p2",
            "method_family": "simulation",
            "tasks": "gap_acceptance",
            "datasets": "urban_video",
            "claim_text": "Female pedestrians show lower violation rates at signalized crossings.",
            "research_problem": "Behavioral factors at signalized intersections",
            "limitations": "",
            "notes": "",
        },
    ]
    coverage = {
        "paper_count": 2,
        "themes": ["simulation", "discrete choice"],
    }
    contradiction = {
        "contradiction_count": 1,
        "contradictions": [{"task": "gap_acceptance", "related_tasks": ["gap_acceptance"]}],
    }
    verified_gaps = [{"gap_statement": "Metric reporting for gap acceptance remains limited.", "status": "verified"}]
    scored_gaps = [{"gap_statement": "Metric reporting for gap acceptance remains limited.", "review_worthiness": 0.7}]

    synthesis_map = build_synthesis_map(
        matrix,
        coverage,
        contradiction,
        verified_gaps=verified_gaps,
        scored_gaps=scored_gaps,
    )
    organization = select_organization(synthesis_map, matrix)

    assert synthesis_map["overview"]["paper_count"] == 2
    assert synthesis_map["theme_axes"]["method"]
    assert organization["recommended_structure"] == "scoping_review_theme"
    assert organization["primary_axis"] in {"task", "factor", "application", "method"}
    assert organization["scores"]["scoping_review_theme"] >= organization["scores"]["method_taxonomy"]


def test_synthesis_map_filters_meta_workflow_themes() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "pipeline; eye tracking",
            "tasks": "data_charting; gap_acceptance",
            "datasets": "stub charting response for local development.; signalized intersection field observation",
            "claim_text": "Pedestrian gap acceptance changes with traffic volume at signalized intersections.",
            "research_problem": "Pedestrian gap acceptance at crossings",
            "limitations": "",
            "notes": "",
        }
    ]
    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 1, "themes": ["eye tracking"]},
        {"contradiction_count": 0, "contradictions": []},
        verified_gaps=[],
        scored_gaps=[],
    )

    task_labels = [item["label"] for item in synthesis_map["theme_axes"]["task"]]
    method_labels = [item["label"] for item in synthesis_map["theme_axes"]["method"]]
    application_labels = [item["label"] for item in synthesis_map["theme_axes"]["application"]]

    assert "Gap Acceptance" in task_labels
    assert "data_charting" not in task_labels
    assert "pipeline" not in method_labels
    assert not any("stub charting response" in label.lower() for label in application_labels)


def test_synthesis_map_canonicalizes_long_task_labels_into_theme_titles() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "method_family": "simulation",
            "tasks": "simulating_traffic_flow_with_vy_and_pga_behaviors; modeling_vehicle_pedestrian_interaction_at_unsignalized_midblock_crosswalks",
            "datasets": "midblock_crosswalk_field_data",
            "claim_text": "Vehicle yielding and gap acceptance are jointly modeled in a microscopic framework.",
            "research_problem": "Pedestrian-vehicle negotiation at unsignalized crossings",
            "limitations": "",
            "notes": "",
        }
    ]

    synthesis_map = build_synthesis_map(
        matrix,
        {"paper_count": 1, "themes": ["simulation"]},
        {"contradiction_count": 0, "contradictions": []},
        verified_gaps=[],
        scored_gaps=[],
    )

    task_labels = [item["label"] for item in synthesis_map["theme_axes"]["task"]]

    assert any(
        label in {"Gap Acceptance and Pedestrian-Vehicle Negotiation", "Behavioral and Simulation Models"}
        for label in task_labels
    )
    assert not any("simulating traffic flow" in label.lower() for label in task_labels)
