# Environment And Deployment

## Deployment Goal

This project is currently configured and validated for a mixed-provider Shadow Workflow deployment:

1. `executor = Claude Sonnet 4.6`
2. `critic = GPT-4o`
3. `stylist = GPT-4o`
4. `auditor = MiniMax M2.7`

This keeps the intended multi-model collaboration while matching the provider topology that has already been smoke-tested in this repository.

## Provider Topology

### GPT And Claude

Use the third-party gateway:

```text
https://api.gptsapi.net/v1
```

Mapped roles:

1. `executor`
2. `critic`
3. `stylist`

Current models:

1. `executor -> claude-sonnet-4-6`
2. `critic -> gpt-4o`
3. `stylist -> gpt-4o`

Shared environment variable:

```env
GPTSAPI_API_KEY=your-gateway-key
```

### MiniMax

Use the separate MiniMax endpoint:

```text
https://api.minimax.io/v1
```

Mapped role:

1. `auditor`

Current model:

1. `auditor -> MiniMax-M2.7`

Environment variable:

```env
MINIMAX_API_KEY=your-minimax-key
```

## Required Files

### `.env`

The project loads secrets from `.env`.

Minimum example:

```env
GPTSAPI_API_KEY=your-gptsapi-key
MINIMAX_API_KEY=your-minimax-key
```

### `config/llm_router.json`

The active mixed-provider configuration is:

```json
{
  "roles": {
    "executor": {
      "provider": "anthropic",
      "model": "claude-sonnet-4-6",
      "base_url": "https://api.gptsapi.net/v1",
      "api_key_env": "GPTSAPI_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    },
    "critic": {
      "provider": "openai_compatible",
      "model": "gpt-4o",
      "base_url": "https://api.gptsapi.net/v1",
      "api_key_env": "GPTSAPI_API_KEY",
      "timeout_seconds": 120,
      "max_retries": 2
    },
    "stylist": {
      "provider": "openai_compatible",
      "model": "gpt-4o",
      "base_url": "https://api.gptsapi.net/v1",
      "api_key_env": "GPTSAPI_API_KEY",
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

## Configuration Precedence

The router resolves configuration in this order:

1. `LLM_ROUTER_CONFIG_JSON`
2. `LLM_ROUTER_CONFIG_PATH`
3. `config/llm_router.json`
4. legacy single-model environment variables
5. stub fallback

This means environment-based inline JSON or an explicit path can override the repo default without editing the checked-in file.

## Deployment Checklist

1. create or update `.env`
2. verify `config/llm_router.json`
3. run router diagnostics
4. run a workflow smoke test

### Router diagnostics

```bash
python scripts/cli.py check-llm-router
```

Expected result:

1. all four roles show `status: ok`
2. `executor` resolves to `claude-sonnet-4-6`
3. `critic` and `stylist` resolve to `gpt-4o`
4. `auditor` resolves to `MiniMax-M2.7`

### Workflow smoke test from existing artifacts

```bash
python scripts/cli.py run-workflow-writing \
  --gaps data/generated/.../verified_gaps.json \
  --matrix data/generated/.../matrix.json \
  --title "Workflow Check"
```

### Local end-to-end review

```bash
python scripts/run_local_review.py \
  --pdf-dir data/manual_uploads \
  --title "Workflow Check" \
  --no-compile
```

## Verified State In This Repository

The mixed-provider setup has already passed a real workflow smoke run in this project.

Example artifact directory:

```text
data/generated/gateway_smoke/output-minimax-openai-style-compact-audit-v2/workflow
```

Observed outcome:

1. `selected_track = audited`
2. `audit_status = accept`

## Troubleshooting

### `missing api key`

Check that `.env` contains the exact variable names:

1. `GPTSAPI_API_KEY`
2. `MINIMAX_API_KEY`

### `missing base_url`

Check that `config/llm_router.json` still points to:

1. `https://api.gptsapi.net/v1`
2. `https://api.minimax.io/v1`

### JSON parse failures

The router and CLI now tolerate UTF-8 BOM for config and JSON artifact files, but malformed JSON will still fail. Re-save edited JSON as valid UTF-8 if needed.

### `final_audit` fails while earlier stages pass

This usually indicates an auditor-side issue:

1. wrong MiniMax endpoint
2. wrong MiniMax model name
3. invalid MiniMax key
4. unexpected auditor JSON shape

The rest of the workflow may still be healthy even when this stage fails.

## Operational Recommendation

Keep the role split stable unless you have a clear evaluation reason to change it:

1. Claude only for `executor`
2. GPT only for `critic` and `stylist`
3. MiniMax only for `auditor`

This is the configuration that has already been exercised end-to-end and is the safest baseline for further prompt tuning and production hardening.
