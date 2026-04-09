# Shadow Workflow Model Setup

## Goal

Configure the Shadow Workflow roles with a stable default profile.

Current default:

1. `executor = MiniMax-M2.7`
2. `critic = MiniMax-M2.7`
3. `stylist = MiniMax-M2.7`
4. `auditor = MiniMax-M2.7`

This repo keeps the previous mixed-vendor profile in:

`config/llm_router.mixed_vendor.json`

The workflow reads role config in this order:

1. `LLM_ROUTER_CONFIG_JSON`
2. `LLM_ROUTER_CONFIG_PATH`
3. `config/llm_router.json`
4. legacy single-model env vars
5. stub fallback

## Recommended Setup

Use `config/llm_router.json` plus `MINIMAX_API_KEY` in `.env`.

Example `config/llm_router.json`:

```json
{
  "roles": {
    "executor": {
      "provider": "openai_compatible",
      "model": "MiniMax-M2.7",
      "base_url": "https://api.minimax.io/v1",
      "api_key_env": "MINIMAX_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    },
    "critic": {
      "provider": "openai_compatible",
      "model": "MiniMax-M2.7",
      "base_url": "https://api.minimax.io/v1",
      "api_key_env": "MINIMAX_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    },
    "stylist": {
      "provider": "openai_compatible",
      "model": "MiniMax-M2.7",
      "base_url": "https://api.minimax.io/v1",
      "api_key_env": "MINIMAX_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    },
    "auditor": {
      "provider": "openai_compatible",
      "model": "MiniMax-M2.7",
      "base_url": "https://api.minimax.io/v1",
      "api_key_env": "MINIMAX_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    }
  }
}
```

Example `.env`:

```env
MINIMAX_API_KEY=your-minimax-key
```

## Alternate Profile

If you want to switch back to the previous mixed routing:

```powershell
$env:LLM_ROUTER_CONFIG_PATH="D:\新建文件夹\literature-review-main\config\llm_router.mixed_vendor.json"
python scripts/cli.py check-llm-router
```

That alternate profile keeps:

1. `executor = Claude Sonnet 4.6` through `api.gptsapi.net`
2. `critic = GPT-4o` through `api.gptsapi.net`
3. `stylist = GPT-4o` through `api.gptsapi.net`
4. `auditor = MiniMax-M2.7` through `api.minimax.io`

## Validate Your Setup

Run:

```bash
python scripts/cli.py check-llm-router
```

Expected output shape:

```json
{
  "config_source": "file:D:/.../config/llm_router.json",
  "roles": {
    "executor": {"status": "ok"},
    "critic": {"status": "ok"},
    "stylist": {"status": "ok"},
    "auditor": {"status": "ok"}
  }
}
```
