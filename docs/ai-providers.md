# AI provider configuration

JobPilot calls language models through a provider abstraction. Domain services do not depend on one vendor SDK.

## Selection

| Variable | Purpose |
|---|---|
| `AI_PROVIDER` | Active provider: `fixture`, `xai`, or `openai` |
| `AI_MODEL` | Model name for the selected live provider |
| `XAI_API_KEY` | xAI API key. Never commit or log this value |
| `XAI_BASE_URL` | xAI API base URL. Default `https://api.x.ai/v1` |
| `LLM_TIMEOUT_SECONDS` | Request timeout |
| `LLM_MAX_RETRIES` | Retry count for timeouts, rate limits, and retryable server errors |

`LLM_PROVIDER` remains an alias for `AI_PROVIDER`. If both are set, `AI_PROVIDER` wins. `OPENAI_API_KEY` and `OPENAI_MODEL` remain available for the OpenAI provider. If `AI_MODEL` is empty, OpenAI uses `OPENAI_MODEL` and xAI uses `grok-4.7`.

The default local provider is `fixture`. It is deterministic and needs no API key. Use it for tests, CI, and explicit development.

Set `AI_PROVIDER=xai` only when a real `XAI_API_KEY` is available. A missing key is a configuration error. JobPilot does not treat that case as fixture mode and does not silently fall back to the fixture provider.

If the configured xAI model is unavailable, extraction fails with a configuration error that names the model.

## xAI

The xAI provider uses the official chat completions API and structured JSON schema output. It retries timeouts, rate limits, and retryable server errors. Authentication failures, missing keys, and unavailable models are not retried as if they were transient network errors.

Automated tests mock the xAI API. They do not make paid calls. A live probe runs only when `XAI_LIVE_TEST=1` and `XAI_API_KEY` is set.

## CV extraction and job analysis

CV extraction and job analysis both use the active provider. A successful HTTP response is not a successful extraction. CV extraction statuses are `succeeded`, `partial`, `empty`, `provider_unavailable`, `invalid_response`, and `failed`. Empty facts are never marked `succeeded`.

Extracted CV facts stay unverified until the candidate reviews and confirms them. Verification does not overwrite manually edited profile fields unless the candidate consents.

Matching stays deterministic. The provider is used for semantic interpretation of CVs and job listings, not for arbitrary match scores.

## Diagnostic

`GET /api/v1/health/ai` reports the active provider, configured model, reachability, and a safe error kind. It does not return API keys, CV text, or other secrets.

## Local commands

```bash
cp .env.example .env
# Keep AI_PROVIDER=fixture unless a live xAI key is available.
docker compose up --build
```

Host-side backend tests:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
export DATABASE_URL=postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot
export AI_PROVIDER=fixture
alembic upgrade head
pytest
```

To use xAI locally, set these values in `.env` and restart the API and worker:

```bash
AI_PROVIDER=xai
AI_MODEL=grok-4.7
XAI_API_KEY=replace-with-a-real-key
```

Never put a real key in `.env.example`, Git, logs, or the frontend.
