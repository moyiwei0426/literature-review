from services.analysis.gap_generator import generate_candidate_gaps
from services.analysis.gap_scorer import score_gaps
from services.analysis.gap_verifier import verify_gaps


def test_gap_smoke() -> None:
    matrix = [
        {
            "paper_id": "p1",
            "metrics": "waiting_time",
            "tasks": "gap_acceptance",
            "method_family": "simulation",
            "datasets": "signalized_intersection; vr_lab",
            "claim_text": "Older adults show longer waiting time in VR studies.",
            "research_problem": "Gap acceptance at signalized crossings",
            "limitations": "Student participants were recruited in a simulator setting.",
            "notes": "",
        },
        {
            "paper_id": "p2",
            "metrics": "gaze_duration",
            "tasks": "attention_allocation",
            "method_family": "eye_tracking",
            "datasets": "unsignalized_midblock; field",
            "claim_text": "Young adults allocate gaze differently at unsignalized midblock sites.",
            "research_problem": "Pedestrian gaze behavior in field settings",
            "limitations": "Older adults were not included.",
            "notes": "",
        },
    ]
    coverage = {
        "paper_count": 2,
        "language_distribution": {"english": 2},
    }
    contradiction = {
        "contradiction_count": 1,
    }
    candidates = generate_candidate_gaps(matrix, coverage, contradiction)
    verified = verify_gaps(candidates, coverage, matrix)
    scored = score_gaps(verified)
    assert len(candidates) >= 1
    assert {"context_heterogeneity", "metric_heterogeneity", "sample_heterogeneity", "methodological_heterogeneity"} <= {
        item["gap_type"] for item in candidates
    }
    assert len(verified) == len(candidates)
    assert all(item["confidence"] is not None for item in scored)
    assert all("partial_evidence_paper_ids" in item for item in verified)
    assert all("partial_evidence_summary" in item for item in verified)
    assert all("why_insufficient" in item for item in verified)
    assert all("practical_consequence" in item for item in verified)
    assert all("research_need" in item for item in verified)
    assert all(item["status"] == "verified" for item in verified)
