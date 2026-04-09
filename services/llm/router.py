from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from infra.settings import PROJECT_ROOT, get_settings
from services.llm.adapter import LLMAdapter, LLMResponse


DEFAULT_ROLE_ORDER = ("executor", "critic", "stylist", "auditor")


@dataclass
class RoleConfig:
    provider: str
    model: str
    base_url: str = ""
    api_key_env: str = ""
    api_key: str = ""
    timeout_seconds: int = 120
    max_retries: int = 2

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> "RoleConfig":
        return cls(
            provider=str(payload.get("provider") or "stub"),
            model=str(payload.get("model") or "stub-model"),
            base_url=str(payload.get("base_url") or ""),
            api_key_env=str(payload.get("api_key_env") or ""),
            api_key=str(payload.get("api_key") or ""),
            timeout_seconds=int(payload.get("timeout_seconds") or 120),
            max_retries=int(payload.get("max_retries") or 2),
        )

    def resolved_api_key(self) -> str:
        if self.api_key_env:
            return str(os.environ.get(self.api_key_env) or self.api_key or "")
        return self.api_key


class LLMRouter:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._config, self._config_source = self._load_router_config()
        self._dotenv_values = self._load_dotenv_values()

    def resolve(self, role: str) -> RoleConfig:
        payload = (self._config.get("roles", {}) if isinstance(self._config.get("roles"), dict) else {}).get(role)
        if isinstance(payload, dict):
            return RoleConfig.from_payload(payload)
        return self._legacy_role_config(role)

    def build_adapter(self, role: str) -> LLMAdapter:
        config = self.resolve(role)
        return LLMAdapter(
            provider=config.provider,
            model=config.model,
            base_url=config.base_url or None,
            api_key=self._resolve_api_key(config) or None,
            timeout_seconds=config.timeout_seconds,
        )

    def call_json(
        self,
        role: str,
        system_prompt: str,
        user_prompt: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> LLMResponse:
        config = self.resolve(role)
        last_error: Exception | None = None
        for _ in range(max(1, config.max_retries)):
            try:
                adapter = self.build_adapter(role)
                return adapter.generate_json(system_prompt, user_prompt, metadata=metadata)
            except Exception as exc:
                last_error = exc
        if last_error is not None:
            raise last_error
        raise RuntimeError(f"Failed to call LLM role {role}")

    def role_model_map(self) -> dict[str, str]:
        return {role: self.resolve(role).model for role in DEFAULT_ROLE_ORDER}

    def config_source(self) -> str:
        return self._config_source

    def diagnostics(self) -> dict[str, Any]:
        roles = {}
        for role in DEFAULT_ROLE_ORDER:
            config = self.resolve(role)
            provider = str(config.provider or "").strip().lower()
            base_url_ready = bool(config.base_url)
            api_key_ready = bool(self._resolve_api_key(config))
            status = "ok"
            issues: list[str] = []
            if provider in {"", "stub"}:
                status = "stub"
                issues.append("role is using stub configuration")
            elif provider in {"openai_compatible", "oauth_openai_compatible"}:
                if not base_url_ready:
                    status = "invalid"
                    issues.append("missing base_url")
                if not api_key_ready and provider != "oauth_openai_compatible":
                    status = "invalid"
                    issues.append("missing api key")
            elif provider == "minimax":
                if not base_url_ready:
                    status = "invalid"
                    issues.append("missing base_url")
                if not api_key_ready:
                    status = "invalid"
                    issues.append("missing api key")
            elif provider == "anthropic":
                if not api_key_ready:
                    status = "invalid"
                    issues.append("missing api key")
            else:
                status = "invalid"
                issues.append(f"unsupported provider: {provider}")
            roles[role] = {
                "provider": config.provider,
                "model": config.model,
                "base_url": config.base_url,
                "api_key_env": config.api_key_env,
                "has_api_key": api_key_ready,
                "timeout_seconds": config.timeout_seconds,
                "max_retries": config.max_retries,
                "status": status,
                "issues": issues,
            }
        return {
            "config_source": self._config_source,
            "roles": roles,
        }

    def _load_router_config(self) -> tuple[dict[str, Any], str]:
        if self.settings.llm_router_config_json:
            return self._safe_json_load(self.settings.llm_router_config_json, "LLM_ROUTER_CONFIG_JSON"), "env:LLM_ROUTER_CONFIG_JSON"
        config_path = self.settings.llm_router_config_path
        if config_path:
            path = Path(config_path)
            return self._read_config_file(path), f"file:{path}"
        default_path = PROJECT_ROOT / "config" / "llm_router.json"
        if default_path.exists():
            return self._read_config_file(default_path), f"file:{default_path}"
        return {}, "legacy_env_or_stub"

    def _legacy_role_config(self, role: str) -> RoleConfig:
        del role
        return RoleConfig(
            provider=self.settings.llm_provider or "stub",
            model=self.settings.llm_model or "stub-model",
            base_url=self.settings.llm_base_url or "",
            api_key=self.settings.llm_api_key or "",
            timeout_seconds=self.settings.llm_timeout_seconds,
            max_retries=1,
        )

    def _safe_json_load(self, raw: str, source: str) -> dict[str, Any]:
        raw = raw.lstrip("\ufeff")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid JSON in {source}: {exc}") from exc
        return parsed if isinstance(parsed, dict) else {}

    def _read_config_file(self, path: Path) -> dict[str, Any]:
        if not path.exists():
            raise FileNotFoundError(f"Router config file not found: {path}")
        return self._safe_json_load(path.read_text(encoding="utf-8"), str(path))

    def _resolve_api_key(self, config: RoleConfig) -> str:
        if config.api_key_env:
            value = os.environ.get(config.api_key_env)
            if value:
                return str(value)
            dotenv_value = self._dotenv_values.get(config.api_key_env, "")
            if dotenv_value:
                return str(dotenv_value)
        return config.api_key

    def _load_dotenv_values(self) -> dict[str, str]:
        path = PROJECT_ROOT / ".env"
        if not path.exists():
            return {}
        values: dict[str, str] = {}
        raw_text = path.read_text(encoding="utf-8").lstrip("\ufeff")
        for raw_line in raw_text.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
        return values
