from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from infra.settings import get_settings
from services.auth import OAuthClient


@dataclass
class LLMResponse:
    content: Any
    raw_text: str
    model: str
    provider: str
    latency_ms: int
    usage: dict[str, Any]


class LLMAdapter:
    def __init__(
        self,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        *,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ) -> None:
        settings = get_settings()
        self.settings = settings
        self.provider = self._normalize_provider(provider or settings.llm_provider or "stub")
        self.model = model or settings.llm_model or "stub-model"
        self.base_url = (base_url or settings.llm_base_url or "").rstrip("/")
        self.api_key = api_key if api_key is not None else settings.llm_api_key
        self.timeout = int(timeout_seconds or settings.llm_timeout_seconds or 120)
        self._oauth_client: OAuthClient | None = None

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        metadata: Optional[dict[str, Any]] = None,
    ) -> LLMResponse:
        start = time.time()
        if self._should_force_stub():
            return self._build_stub_response(user_prompt, metadata or {}, start)

        if self.provider in {"openai_compatible", "oauth_openai_compatible"} and self.base_url and self._has_auth():
            response = self._generate_openai_compatible(system_prompt, user_prompt)
        elif self.provider == "minimax" and self.base_url and self.api_key:
            response = self._generate_minimax(system_prompt, user_prompt)
        elif self.provider == "anthropic" and self._has_anthropic_auth():
            response = self._generate_anthropic(system_prompt, user_prompt)
        else:
            response = self._build_stub_response(user_prompt, metadata or {}, start)

        response.latency_ms = int((time.time() - start) * 1000)
        return response

    @property
    def oauth_client(self) -> OAuthClient:
        if self._oauth_client is None:
            self._oauth_client = OAuthClient(provider=self.provider)
        return self._oauth_client

    def _generate_openai_compatible(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        url = self.base_url if self.base_url.endswith("/chat/completions") else f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._get_bearer_token()}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.2,
        }
        with httpx.Client(timeout=self.timeout) as client:
            http_response = client.post(url, headers=headers, json=payload)
            http_response.raise_for_status()
            data = http_response.json()
        raw_text = self._extract_openai_message_text(data)
        return LLMResponse(
            content=self._safe_load_json(raw_text),
            raw_text=raw_text,
            model=data.get("model", self.model),
            provider=self.provider,
            latency_ms=0,
            usage=data.get("usage", {}),
        )

    def _generate_minimax(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        url = f"{self.base_url}/v1/text/chatcompletion_v2"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{user_prompt}\n\nReturn ONLY valid JSON."},
            ],
            "temperature": 0.2,
        }
        with httpx.Client(timeout=self.timeout) as client:
            http_response = client.post(url, headers=headers, json=payload)
            http_response.raise_for_status()
            data = http_response.json()
        raw_text = self._extract_openai_message_text(data)
        return LLMResponse(
            content=self._safe_load_json(raw_text),
            raw_text=raw_text,
            model=data.get("model", self.model),
            provider=self.provider,
            latency_ms=0,
            usage=data.get("usage", {}),
        )

    def _generate_anthropic(self, system_prompt: str, user_prompt: str) -> LLMResponse:
        url = self.base_url or "https://api.anthropic.com/v1/messages"
        if not url.endswith("/messages"):
            url = f"{url}/messages"
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "max_tokens": 4096,
            "temperature": 0.2,
            "system": f"{system_prompt}\n\nReturn ONLY valid JSON.",
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": user_prompt}]},
            ],
        }
        with httpx.Client(timeout=self.timeout) as client:
            http_response = client.post(url, headers=headers, json=payload)
            http_response.raise_for_status()
            data = http_response.json()
        raw_text = self._extract_anthropic_text(data)
        usage = data.get("usage", {})
        normalized_usage = {
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "total_tokens": int(usage.get("input_tokens", 0) or 0) + int(usage.get("output_tokens", 0) or 0),
        }
        return LLMResponse(
            content=self._safe_load_json(raw_text),
            raw_text=raw_text,
            model=data.get("model", self.model),
            provider=self.provider,
            latency_ms=0,
            usage=normalized_usage,
        )

    def _has_auth(self) -> bool:
        if self.api_key:
            return True
        if self.provider != "oauth_openai_compatible":
            return False
        return self.oauth_client.is_configured() and self.oauth_client.store.exists(self.provider)

    def _has_anthropic_auth(self) -> bool:
        return bool(self.api_key)

    def _get_bearer_token(self) -> str:
        if self.api_key:
            return self.api_key
        if self.provider == "oauth_openai_compatible":
            return self.oauth_client.get_valid_access_token()
        raise ValueError("No API key or OAuth access token available")

    def _should_force_stub(self) -> bool:
        return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("ARIS_LIT_FORCE_STUB"))

    def _extract_openai_message_text(self, data: dict[str, Any]) -> str:
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"No choices returned from provider: {data}")
        message = choices[0].get("message") or {}
        content = message.get("content", "")
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            texts = []
            for item in content:
                if isinstance(item, dict):
                    texts.append(str(item.get("text") or item.get("content") or ""))
                else:
                    texts.append(str(item))
            return "\n".join(texts).strip()
        return str(content)

    def _extract_anthropic_text(self, data: dict[str, Any]) -> str:
        content = data.get("content") or []
        texts = []
        for item in content:
            if isinstance(item, dict) and item.get("type") == "text":
                texts.append(str(item.get("text") or ""))
        raw_text = "\n".join(texts).strip()
        if not raw_text:
            raise ValueError(f"No textual content returned from Anthropic: {data}")
        return raw_text

    def _safe_load_json(self, raw_text: str) -> Any:
        try:
            return json.loads(raw_text)
        except json.JSONDecodeError:
            fenced = re.findall(r"```json\s*([\[{].*?[\]}])\s*```", raw_text, flags=re.DOTALL | re.IGNORECASE)
            if fenced:
                return json.loads(fenced[-1])
            obj_start = raw_text.find("{")
            obj_end = raw_text.rfind("}")
            arr_start = raw_text.find("[")
            arr_end = raw_text.rfind("]")
            candidates = []
            if obj_start != -1 and obj_end != -1 and obj_end > obj_start:
                candidates.append(raw_text[obj_start : obj_end + 1])
            if arr_start != -1 and arr_end != -1 and arr_end > arr_start:
                candidates.append(raw_text[arr_start : arr_end + 1])
            for candidate in candidates:
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    continue
            raise

    def _build_stub_response(self, user_prompt: str, metadata: dict[str, Any], start: float) -> LLMResponse:
        payload = self._stub_response(user_prompt, metadata or {})
        return LLMResponse(
            content=payload,
            raw_text=json.dumps(payload, ensure_ascii=False),
            model=self.model,
            provider="stub",
            latency_ms=int((time.time() - start) * 1000),
            usage={"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        )

    def _stub_response(self, user_prompt: str, metadata: dict[str, Any]) -> dict[str, Any]:
        del user_prompt
        paper_id = metadata.get("paper_id", "unknown-paper")
        chunk_ids = metadata.get("chunk_ids", [])
        sample_evidence = chunk_ids[:2] if chunk_ids else []
        return {
            "paper_id": paper_id,
            "research_problem": "Automatically chart structured literature review signals from academic papers.",
            "problem_type": "data_charting",
            "domain": "scholarly_nlp",
            "language_scope": "english",
            "method_summary": "A pipeline that combines retrieval, PDF parsing, chunking, and structured charting.",
            "method_family": ["pipeline", "llm-assisted-charting"],
            "datasets": [],
            "tasks": ["literature_review", "data_charting"],
            "metrics": [],
            "baselines": [],
            "main_claims": [
                {
                    "claim_id": "claim-1",
                    "claim_text": "The pipeline can transform parsed paper chunks into a structured paper profile.",
                    "claim_type": "methodological",
                    "evidence_chunk_ids": sample_evidence[:1],
                    "confidence": 0.7,
                },
                {
                    "claim_id": "claim-2",
                    "claim_text": "The system supports downstream gap analysis by preserving evidence links.",
                    "claim_type": "application",
                    "evidence_chunk_ids": sample_evidence[1:2] or sample_evidence[:1],
                    "confidence": 0.68,
                },
            ],
            "limitations": [
                {
                    "text": "The current output may rely on stubbed model behavior before real LLM integration.",
                    "source": "inferred",
                    "evidence_chunk_ids": sample_evidence[:1],
                }
            ],
            "future_work": ["Integrate real LLM provider", "Improve claim grounding"],
            "notes": "Stub charting response for local development.",
        }

    def _normalize_provider(self, provider: str) -> str:
        value = (provider or "stub").strip().lower().replace("-", "_")
        alias_map = {
            "openai_compatible": "openai_compatible",
            "openaicompatible": "openai_compatible",
            "oauth_openai_compatible": "oauth_openai_compatible",
            "oauthopenaicompatible": "oauth_openai_compatible",
            "minimax": "minimax",
            "minimaxi": "minimax",
            "anthropic": "anthropic",
            "stub": "stub",
        }
        return alias_map.get(value, value)
