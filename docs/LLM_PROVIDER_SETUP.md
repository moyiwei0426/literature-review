# LLM Provider Setup

## Supported Adapter Modes

The current [`adapter.py`](D:/新建文件夹/literature-review-main/services/llm/adapter.py) supports:

1. `stub`
   - default local-development mode
   - useful when we want deterministic charting and writing smoke tests without external providers
2. `openai_compatible`
   - for providers that expose an OpenAI-style chat completions API
   - expected to support JSON-formatted responses
3. `minimaxi`
   - for the MiniMax-specific text chat endpoint used by the current mixed-provider topology

## Environment Variables

### OpenAI-compatible

```env
LLM_PROVIDER=openai_compatible
LLM_MODEL=<your-model>
LLM_BASE_URL=<https://.../v1>
LLM_API_KEY=<your-key>
LLM_TIMEOUT_SECONDS=120
```

### MiniMax

```env
LLM_PROVIDER=minimaxi
LLM_MODEL=MiniMax-M2.5
LLM_BASE_URL=https://api.minimaxi.com
LLM_API_KEY=<your-key>
LLM_TIMEOUT_SECONDS=120
```

## Behavior

- If provider, base URL, or API key is incomplete, the adapter falls back to `stub`.
- This keeps local parsing, charting, and writing workflows usable during setup.

## Recommended Validation Order

1. validate charting with a real provider
2. validate gap generation
3. validate workflow writing and audit
