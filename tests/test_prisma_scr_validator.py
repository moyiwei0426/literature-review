from __future__ import annotations

from services.review.prisma_scr_validator import validate_prisma_scr


def test_validate_prisma_scr_reports_optional_items_without_penalizing_core_counts() -> None:
    report = validate_prisma_scr(
        title="Pedestrian Interaction Review",
        abstract={
            "text": (
                "Research on pedestrian interaction remains fragmented. "
                "This review synthesizes included studies to clarify thematic patterns. "
                "The studies are compared through a structured framework. "
                "Across the reviewed studies, major findings concern context and outcome heterogeneity. "
                "Future work should improve comparability."
            )
        },
        outline=[
            {"section_id": "sec-intro", "title": "Introduction"},
            {"section_id": "sec-methods", "title": "Review Method and Analytical Framework"},
            {"section_id": "sec-findings", "title": "Major Research Themes"},
            {"section_id": "sec-conclusion", "title": "Future Research Directions and Conclusion"},
        ],
        final_sections=[
            {
                "section_id": "sec-intro",
                "title": "Introduction",
                "text": "The literature is fragmented and needs a scoping review to map themes across contexts.",
            },
            {
                "section_id": "sec-methods",
                "title": "Review Method and Analytical Framework",
                "text": "Studies were grouped and compared through a thematic synthesis framework.",
            },
            {
                "section_id": "sec-conclusion",
                "title": "Future Research Directions and Conclusion",
                "text": "This review contributes by summarizing the evidence. However, limitations remain. Future studies should improve comparability.",
            },
        ],
        appendix={
            "summary": {"paper_count": 4},
            "evidence_table": [
                {
                    "paper_id": "p1",
                    "title": "Demo Study",
                    "year": 2024,
                    "authors": ["Author, A."],
                    "methods": ["observational"],
                    "topics": ["crossing decision"],
                    "outcomes": ["crossing time"],
                    "key_findings": ["Crossing time varies by context."],
                }
            ],
        },
        matrix=[{"paper_id": "p1", "claim_text": "Crossing time varies by context."}],
        synthesis_map={"top_themes": [{"label": "crossing decision"}]},
        organization={"recommended_structure": "task_taxonomy"},
    )

    item_12 = next(item for item in report["checklist"] if item["item_no"] == 12)
    item_16 = next(item for item in report["checklist"] if item["item_no"] == 16)
    item_15 = next(item for item in report["checklist"] if item["item_no"] == 15)

    assert report["core_items"]["total"] == 20
    assert report["optional_items"]["total"] == 2
    assert item_12["status"] == "not_reported"
    assert item_16["status"] == "not_reported"
    assert item_15["status"] == "pass"
    assert any(item["item_no"] == 1 and item["status"] == "missing" for item in report["checklist"])


def test_validate_prisma_scr_passes_search_and_protocol_items_when_metadata_exists() -> None:
    report = validate_prisma_scr(
        title="Pedestrian Interaction Scoping Review",
        abstract="This review maps the literature and reports search sources, synthesis methods, and future implications.",
        final_sections=[
            {"title": "Introduction", "text": "This scoping review addresses a fragmented evidence base and defines the review objectives."},
            {"title": "Review Method and Analytical Framework", "text": "Sources were grouped, compared, and synthesized."},
            {"title": "Future Research Directions and Conclusion", "text": "This review contributes by mapping the evidence and discussing limitations."},
        ],
        appendix={"evidence_table": [{"paper_id": "p1", "title": "Demo", "year": 2024, "authors": ["A"], "methods": ["obs"], "topics": ["crossing"], "outcomes": ["time"], "key_findings": ["Finding"]}]},
        protocol={
            "registered": True,
            "registry": "Open Science Framework",
            "protocol_url": "https://example.com/protocol",
            "eligibility_criteria": {"years": "2010-2026"},
            "charting_process": "Dual charting with reconciliation.",
            "charting_schema": ["authors", "year", "methods", "outcomes"],
            "pcc": {"population": "pedestrians", "concept": "crossing behavior", "context": "road environments"},
        },
        search_metadata={
            "information_sources": ["Scopus", "Web of Science"],
            "last_search_date": "2026-04-02",
            "search_strategy": "(pedestrian*) AND (crossing)",
        },
        screening_metadata={
            "selection_process": "Two-stage title/abstract and full-text screening.",
            "records_identified": 120,
            "records_screened": 80,
            "full_text_reviewed": 30,
            "sources_included": 12,
            "excluded_with_reasons": [{"reason": "Not relevant"}],
        },
    )

    passed = {item["item_no"] for item in report["checklist"] if item["status"] == "pass"}
    assert {1, 5, 6, 7, 8, 9, 10, 11, 14}.issubset(passed)


def test_validate_prisma_scr_accepts_explicit_unregistered_working_protocol() -> None:
    report = validate_prisma_scr(
        title="Pedestrian Interaction Scoping Review",
        abstract="This scoping review maps the literature and reports search sources, synthesis methods, and future implications.",
        final_sections=[
            {"title": "Introduction", "text": "This scoping review addresses a fragmented evidence base and defines the review objectives."},
            {"title": "Review Method and Analytical Framework", "text": "Sources were grouped, compared, and synthesized."},
            {"title": "Future Research Directions and Conclusion", "text": "This review contributes by mapping the evidence and discussing limitations."},
        ],
        appendix={"evidence_table": [{"paper_id": "p1", "title": "Demo", "year": 2024, "authors": ["A"], "methods": ["obs"], "topics": ["crossing"], "outcomes": ["time"], "key_findings": ["Finding"]}]},
        protocol={
            "review_type": "scoping_review",
            "protocol_status": "working_protocol",
            "registered": False,
            "protocol_location": "protocol.json",
            "statement": "This run used a local working protocol for a scoping review over a manually assembled PDF corpus.",
            "registration_statement": "No external protocol registration was completed for this run. The working protocol is recorded in the generated protocol.json artifact.",
            "eligibility_criteria": {"years": "2010-2026"},
            "charting_process": "Single-reviewer charting with model assistance.",
            "charting_schema": ["authors", "year", "methods", "outcomes"],
            "pcc": {"population": "pedestrians", "concept": "crossing behavior", "context": "road environments"},
        },
        search_metadata={
            "information_sources": ["Local PDF corpus"],
            "last_search_date": "2026-04-02",
            "search_strategy": "Manual local corpus screening with structured charting.",
        },
        screening_metadata={
            "selection_process": "Two-stage scope check and full-text screening.",
            "records_identified": 23,
            "records_screened": 23,
            "full_text_reviewed": 23,
            "sources_included": 12,
            "excluded_with_reasons": [{"reason": "Out of scope"}],
        },
    )

    item_5 = next(item for item in report["checklist"] if item["item_no"] == 5)
    assert item_5["status"] == "pass"
    assert "registered:False" in item_5["evidence"]
