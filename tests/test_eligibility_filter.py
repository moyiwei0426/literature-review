from core.models import PaperClaim, PaperProfile
from services.review import build_eligibility_report


def _profile(
    paper_id: str,
    *,
    title: str,
    research_problem: str,
    method_summary: str,
    tasks: list[str],
    datasets: list[str],
    claims: list[str],
) -> PaperProfile:
    return PaperProfile(
        paper_id=paper_id,
        title=title,
        authors=[],
        year=2020,
        venue="Demo Venue",
        research_problem=research_problem,
        method_summary=method_summary,
        method_family=["observational"],
        tasks=tasks,
        datasets=datasets,
        main_claims=[
            PaperClaim(
                claim_id=f"{paper_id}-c{idx}",
                claim_text=claim,
                claim_type="application",
                evidence_chunk_ids=[f"{paper_id}-chunk-{idx}"],
                confidence=0.8,
            )
            for idx, claim in enumerate(claims, start=1)
        ],
        limitations=[],
    )


def test_build_eligibility_report_excludes_off_topic_occupational_safety_profile() -> None:
    profiles = [
        _profile(
            "paper_on_topic",
            title="Pedestrian gap acceptance at signalized intersections",
            research_problem="Understand how pedestrians decide when to cross near vehicles at signalized intersections.",
            method_summary="Observational study of pedestrian crossing behavior and gap acceptance.",
            tasks=["gap acceptance", "pedestrian crossing"],
            datasets=["signalized intersection field observations"],
            claims=["Pedestrian crossing decisions vary with traffic gaps and yielding cues."],
        ),
        _profile(
            "paper_off_topic",
            title="Safety climate and occupational injuries",
            research_problem="Investigate which workplace safety climate factors predict occupational injuries.",
            method_summary="Multivariate analysis of organizational injury records.",
            tasks=["predicting occupational injuries"],
            datasets=["industrial organizations"],
            claims=["Safety climate predicts injury outcomes in the workplace."],
        ),
    ]

    report = build_eligibility_report(
        title="Pedestrian Interaction Scoping Review",
        pdf_paths=["data/0402/paper_on_topic.pdf", "data/0402/paper_off_topic.pdf"],
        profiles=profiles,
    )

    assert report["included_count"] == 1
    assert report["excluded_count"] == 1
    assert report["included_paper_ids"] == ["paper_on_topic"]
    assert report["excluded_paper_ids"] == ["paper_off_topic"]
    excluded = report["excluded_records"][0]
    assert excluded["paper_id"] == "paper_off_topic"
    assert excluded["decision"] == "excluded"
    assert "occupational injuries" in excluded["matched_off_topic_phrases"]
    assert "safety climate" in excluded["matched_off_topic_phrases"]
