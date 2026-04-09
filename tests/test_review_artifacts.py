from pathlib import Path

from services.review import (
    build_eligibility_report,
    build_charted_studies,
    build_charting_process,
    build_charting_schema,
    build_funding_statement,
    build_prisma_flow,
    build_scoping_protocol,
    build_screening_metadata,
    build_search_metadata,
    flatten_charted_studies,
)


def test_review_method_artifacts_capture_local_scoping_run_metadata() -> None:
    pdf_dir = Path("data/manual_uploads")
    pdf_paths = [pdf_dir / "paper_01.pdf", pdf_dir / "paper_02.pdf"]
    matrix = [
        {
            "paper_id": "paper_01",
            "tasks": "gap_acceptance",
            "datasets": "urban_intersection",
            "method_family": "simulation",
            "metrics": "acceptance_rate",
        },
        {
            "paper_id": "paper_02",
            "tasks": "gap_acceptance",
            "datasets": "midblock_crossing",
            "method_family": "field study",
            "metrics": "crossing_delay",
        },
    ]

    protocol = build_scoping_protocol(
        title="Pedestrian Interaction Scoping Review",
        pdf_dir=pdf_dir,
        pdf_paths=pdf_paths,
        matrix=matrix,
        organization={"recommended_structure": "scoping_review_theme", "primary_axis": "task", "comparison_axes": ["method", "context", "metric"]},
    )
    search_metadata = build_search_metadata(
        title="Pedestrian Interaction Scoping Review",
        pdf_dir=pdf_dir,
        pdf_paths=pdf_paths,
    )
    screening_metadata = build_screening_metadata(
        pdf_paths=pdf_paths,
        included_paper_ids=["paper_01"],
        processing_errors=[{"paper_id": "paper_02", "error": "failed parsing or charting"}],
        eligibility_report={
            "decisions": [
                {"paper_id": "paper_01", "decision": "included", "reason": "aligned with pedestrian crossing scope"},
                {"paper_id": "paper_02", "decision": "excluded", "reason": "excluded as out of scope"},
            ]
        },
    )
    prisma_flow = build_prisma_flow(screening_metadata)
    charted_studies = build_charted_studies(
        matrix,
        verified_gaps=[
            {
                "gap_statement": "Gap acceptance metric definitions vary across the included studies.",
                "gap_type": "metric_heterogeneity",
            }
        ],
    )
    flat_charted_studies = flatten_charted_studies(charted_studies)
    charting_schema = build_charting_schema()
    charting_process = build_charting_process(protocol)
    funding = build_funding_statement(matrix)

    assert protocol["review_type"] == "scoping_review"
    assert protocol["pcc"]["concept"] == "gap acceptance"
    assert protocol["charting_schema"]
    assert protocol["review_decisions"]["decision_count"] == 8
    assert protocol["review_decisions"]["confirmed_count"] == 8
    assert protocol["review_decisions"]["pending_count"] == 0
    assert protocol["review_decisions"]["items"][0]["decision_id"] == "review_question_scope"
    assert protocol["review_decisions"]["items"][0]["status"] == "project_default"
    assert search_metadata["information_sources"][0]["record_count"] == 2
    assert "manual local corpus" in search_metadata["search_strategy"].lower()
    assert screening_metadata["records_identified"] == 2
    assert screening_metadata["sources_included"] == 1
    assert screening_metadata["excluded_with_reasons"][0]["paper_id"] == "paper_02"
    assert screening_metadata["excluded_with_reasons"][0]["reason"] == "excluded as out of scope"
    assert prisma_flow["sources_included"] == 1
    assert charted_studies[0]["paper_id"] == "paper_01"
    assert charted_studies[0]["method_family"]
    assert charted_studies[0]["gap_themes"] == ["Metric heterogeneity"]
    assert flat_charted_studies[0]["paper_id"] == "paper_01"
    assert charting_schema[0]["field"] == "paper_id"
    assert charting_process["mode"] == "single_reviewer_with_model_assist"
    assert funding["statement"]


def test_eligibility_report_prefers_pedestrian_scope_signals() -> None:
    protocol_like_profiles = [
        {
            "paper_id": "paper_01",
            "title": "Pedestrian gap acceptance at signalized intersections",
            "research_problem": "How pedestrians decide when to cross in front of vehicles.",
            "method_summary": "Field observation of pedestrian crossing behavior.",
            "tasks": ["gap acceptance"],
            "datasets": ["signalized intersections"],
            "main_claims": [{"claim_text": "Pedestrian crossing timing changes with traffic gaps."}],
        },
        {
            "paper_id": "paper_02",
            "title": "Safety climate and occupational injuries",
            "research_problem": "Which workplace safety climate dimensions predict injuries.",
            "method_summary": "Multivariate analysis of organizational injury records.",
            "tasks": ["occupational injury prediction"],
            "datasets": ["industrial organizations"],
            "main_claims": [{"claim_text": "Safety climate predicts workplace injuries."}],
        },
    ]

    report = build_eligibility_report(
        title="Pedestrian Interaction Scoping Review",
        pdf_paths=["data/manual_uploads/paper_01.pdf", "data/manual_uploads/paper_02.pdf"],
        profiles=protocol_like_profiles,
    )

    assert report["included_paper_ids"] == ["paper_01"]
    assert report["excluded_paper_ids"] == ["paper_02"]


def test_build_charted_studies_deduplicates_duplicate_title_year_signatures() -> None:
    matrix = [
        {
            "paper_id": "05_2018_demo",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "authors": "A. Author",
            "year": 2018,
            "venue": "Transportation Research Part F",
            "tasks": "fav_interface",
            "claim_text": "External features improve trust.",
        },
        {
            "paper_id": "07_2006_wrong_id",
            "title": "Investigating pedestrian suggestions for external features on fully autonomous vehicles",
            "authors": "A. Author",
            "year": 2018,
            "venue": "Transportation Research Part F",
            "tasks": "fav_interface",
            "claim_text": "Walking silhouette is preferred.",
        },
    ]

    charted = build_charted_studies(matrix)

    assert len(charted) == 1
    assert charted[0]["paper_id"] == "05_2018_demo"
    assert len(charted[0]["main_claims"]) == 2
