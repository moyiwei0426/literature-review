import json

from core.models import PaperChunk
from infra.settings import get_settings
from services.extraction.claim_linker import build_claim_evidence_links
from services.extraction.extractor import PaperExtractor
from services.llm.adapter import LLMAdapter


def test_extraction_smoke() -> None:
    chunks = [
        PaperChunk(chunk_id="c1", paper_id="p1", section="abstract", text="This paper proposes a pipeline.", order_index=0),
        PaperChunk(chunk_id="c2", paper_id="p1", section="method", text="The method links evidence to claims.", order_index=1),
    ]
    profile, report = PaperExtractor(llm=LLMAdapter(provider="stub", model="stub-model")).extract("p1", chunks)
    links = build_claim_evidence_links(profile)
    assert profile.paper_id == "p1"
    assert len(profile.main_claims) >= 1
    assert len(links) >= 1
    assert report["chunk_count"] == 2


def test_extractor_uses_router_backed_llm_when_legacy_llm_env_is_empty(monkeypatch) -> None:
    monkeypatch.setenv(
        "LLM_ROUTER_CONFIG_JSON",
        json.dumps(
            {
                "roles": {
                    "executor": {
                        "provider": "anthropic",
                        "model": "claude-test",
                        "api_key": "demo-key",
                    }
                }
            }
        ),
    )
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    get_settings.cache_clear()

    extractor = PaperExtractor()

    assert extractor.llm.provider == "anthropic"
    assert extractor.llm.model == "claude-test"
