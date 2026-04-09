from __future__ import annotations

import json

from infra.settings import get_settings
from services.llm.router import LLMRouter


def test_router_uses_json_config_before_file(tmp_path, monkeypatch) -> None:
    config_path = tmp_path / "router.json"
    config_path.write_text(
        json.dumps(
            {
                "roles": {
                    "executor": {"provider": "anthropic", "model": "from-file"},
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_ROUTER_CONFIG_PATH", str(config_path))
    monkeypatch.setenv(
        "LLM_ROUTER_CONFIG_JSON",
        json.dumps({"roles": {"executor": {"provider": "anthropic", "model": "from-json"}}}),
    )
    get_settings.cache_clear()

    router = LLMRouter()

    assert router.resolve("executor").model == "from-json"


def test_router_falls_back_to_legacy_single_model_env(monkeypatch) -> None:
    monkeypatch.setenv("LLM_ROUTER_CONFIG_JSON", "{}")
    monkeypatch.delenv("LLM_ROUTER_CONFIG_PATH", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_MODEL", "legacy-model")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "demo-key")
    get_settings.cache_clear()

    router = LLMRouter()
    config = router.resolve("critic")

    assert config.provider == "openai_compatible"
    assert config.model == "legacy-model"
    assert config.base_url == "https://example.test/v1"
