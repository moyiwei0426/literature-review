from __future__ import annotations

from core.models import PaperChunk
from infra.settings import get_settings
from services.charting import (
    ChartingStorage,
    PaperChartingEngine,
    build_charting_claim_evidence_links,
    validate_charted_profile_payload,
)
from services.llm.adapter import LLMAdapter


def test_charting_engine_alias_runs_stub_flow() -> None:
    chunks = [
        PaperChunk(chunk_id="c1", paper_id="p1", section="abstract", text="This paper proposes a pipeline.", order_index=0),
        PaperChunk(chunk_id="c2", paper_id="p1", section="method", text="The method links evidence to claims.", order_index=1),
    ]

    profile, report = PaperChartingEngine(llm=LLMAdapter(provider="stub", model="stub-model")).chart("p1", chunks)
    links = build_charting_claim_evidence_links(profile)

    assert profile.paper_id == "p1"
    assert report["stage"] == "charting"
    assert report["legacy_stage"] == "extraction"
    assert len(links) >= 1
    assert validate_charted_profile_payload(profile.model_dump()).paper_id == "p1"


def test_charting_storage_writes_canonical_and_legacy_reports(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()

    try:
        storage = ChartingStorage()
        path = storage.save_report("demo-paper", {"status": "ok"})
        assert path.name == "charting_demo-paper.json"
        assert (tmp_path / "generated" / "reports" / "charting_demo-paper.json").exists()
        assert (tmp_path / "generated" / "reports" / "extraction_demo-paper.json").exists()
    finally:
        get_settings.cache_clear()
