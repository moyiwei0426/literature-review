from __future__ import annotations

from fastapi.testclient import TestClient

from core.models import PaperClaim, PaperProfile
from api.main import app
import api.routes.extraction as extraction_route
import scripts.cli as cli


class _FakeLink:
    def __init__(self, claim_id: str, chunk_id: str) -> None:
        self.claim_id = claim_id
        self.chunk_id = chunk_id

    def model_dump(self, mode: str = "json") -> dict[str, str]:
        return {"claim_id": self.claim_id, "chunk_id": self.chunk_id}


class _FakeExtractor:
    def extract(self, paper_id: str, chunks: list[object]):
        profile = PaperProfile(
            paper_id=paper_id,
            title="Demo",
            authors=[],
            year=None,
            venue=None,
            research_problem="Understand crossing behavior.",
            method_summary="Structured charting.",
            method_family=["observational"],
            tasks=["crossing"],
            datasets=["field"],
            main_claims=[
                PaperClaim(
                    claim_id="c1",
                    claim_text="Crossing behavior varies by context.",
                    claim_type="application",
                    evidence_chunk_ids=[getattr(chunks[0], "chunk_id", "chunk-1")],
                    confidence=0.8,
                )
            ],
            limitations=[],
        )
        return profile, {"provider": "stub"}


class _NoopStorage:
    def save_profile(self, *args, **kwargs) -> None:
        return None

    def save_claims(self, *args, **kwargs) -> None:
        return None

    def save_links(self, *args, **kwargs) -> None:
        return None

    def save_report(self, *args, **kwargs) -> None:
        return None


class _NoopRepo:
    def save_json(self, *args, **kwargs) -> None:
        return None

    def save(self, *args, **kwargs) -> None:
        return None


def _patch_charting_dependencies(monkeypatch) -> None:
    monkeypatch.setattr(extraction_route, "PaperExtractor", lambda: _FakeExtractor())
    monkeypatch.setattr(extraction_route, "build_claim_evidence_links", lambda profile: [_FakeLink("c1", "chunk-1")])
    monkeypatch.setattr(extraction_route, "ExtractionStorage", lambda: _NoopStorage())
    monkeypatch.setattr(extraction_route, "FileRepository", lambda: _NoopRepo())
    monkeypatch.setattr(extraction_route, "ProfilesRepository", lambda: _NoopRepo())


def test_cli_parser_accepts_charting_demo_command() -> None:
    parser = cli.build_parser()
    args = parser.parse_args(["run-charting-demo", "--input", "demo.json"])
    assert args.command == "run-charting-demo"
    assert args.func is cli.cmd_run_charting_demo


def test_charting_endpoint_is_available(monkeypatch) -> None:
    _patch_charting_dependencies(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/charting/run",
        json={
            "paper_id": "demo-paper",
            "chunks": [{"chunk_id": "chunk-1", "paper_id": "demo-paper", "section": "Body", "text": "evidence", "order_index": 0}],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["paper_id"] == "demo-paper"
    assert payload["charting_status"] == "success"
    assert payload["claim_count"] == 1


def test_extraction_endpoint_remains_available_as_alias(monkeypatch) -> None:
    _patch_charting_dependencies(monkeypatch)
    client = TestClient(app)

    response = client.post(
        "/extraction/run",
        json={
            "paper_id": "demo-paper",
            "chunks": [{"chunk_id": "chunk-1", "paper_id": "demo-paper", "section": "Body", "text": "evidence", "order_index": 0}],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["paper_id"] == "demo-paper"
    assert payload["charting_status"] == "success"
    assert payload["link_count"] == 1
