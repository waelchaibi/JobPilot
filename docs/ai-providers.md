# AI provider configuration

JobPilot calls language models through a provider abstraction. Domain services do not depend on one vendor SDK.

## Selection

| Variable | Purpose |
|---|---|
| `AI_PROVIDER` | Active provider: `fixture`, `ollama`, `xai`, or `openai` |
| `AI_MODEL` | Model name for the selected live provider |
| `OLLAMA_BASE_URL` | Local Ollama base URL. Default `http://localhost:11434` |
| `XAI_API_KEY` | xAI API key. Never commit or log this value |
| `XAI_BASE_URL` | xAI API base URL. Default `https://api.x.ai/v1` |
| `LLM_TIMEOUT_SECONDS` | Request timeout |
| `LLM_MAX_RETRIES` | Retry count for timeouts, rate limits, and retryable server errors |

`LLM_PROVIDER` remains an alias for `AI_PROVIDER`. If both are set, `AI_PROVIDER` wins. `OPENAI_API_KEY` and `OPENAI_MODEL` remain available for the OpenAI provider. If `AI_MODEL` is empty, OpenAI uses `OPENAI_MODEL` and xAI uses `grok-4.7`. Ollama requires an explicit `AI_MODEL`.

The default code provider remains `fixture` when no environment value is set. Fixture mode is deterministic and needs no API key. Use it for tests, CI, and explicit development.

Ollama is a temporary local provider. Select it with configuration only: `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, and `AI_MODEL`. Switching later to xAI, OpenAI, or fixture is the same kind of configuration change.

Set `AI_PROVIDER=xai` only when a real `XAI_API_KEY` is available. A missing key is a configuration error. JobPilot does not treat that case as fixture mode and does not silently fall back to the fixture provider.

If Ollama is unreachable, the configured model is missing, or the response is invalid, extraction fails with a clear error. JobPilot does not fall back to the fixture provider and does not mark empty or fabricated output as succeeded.

## Ollama

Ollama runs on the local machine. JobPilot talks to it over HTTP with the existing HTTP client. No extra Python package is required.

Install Ollama, pull a model, then point JobPilot at that model:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
ollama serve
```

On Linux, the install script usually starts the Ollama service. Confirm it is listening:

```bash
curl -sS http://127.0.0.1:11434/api/tags
```

Copy `.env.example` to `.env` and set:

```bash
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
AI_MODEL=llama3.2
```

Replace `llama3.2` with the model you pulled. `your_selected_model` in `.env.example` is a placeholder, not a real model name.

When the API runs on the host, keep `OLLAMA_BASE_URL=http://localhost:11434`. When the API runs in Docker Compose and Ollama runs on the host, use `OLLAMA_BASE_URL=http://host.docker.internal:11434`. Compose maps that hostname to the host.

Local models can be slower than hosted APIs. Raise `LLM_TIMEOUT_SECONDS` if extraction times out.

The Ollama provider requests structured JSON that matches the existing Pydantic schemas. CV extraction, job analysis, and cover-letter drafting all use the active provider. Matching scores stay deterministic: Ollama may interpret requirements and profile facts, and JobPilot computes the numerical score.

Automated tests mock Ollama. They do not require a running Ollama server. A live probe runs only when `OLLAMA_LIVE_TEST=1`.

## xAI

The xAI provider uses the official chat completions API and structured JSON schema output. It retries timeouts, rate limits, and retryable server errors. Authentication failures, missing keys, and unavailable models are not retried as if they were transient network errors.

Automated tests mock the xAI API. They do not make paid calls. A live probe runs only when `XAI_LIVE_TEST=1` and `XAI_API_KEY` is set.

## CV extraction and job analysis

CV extraction and job analysis both use the active provider. A successful HTTP response is not a successful extraction. CV extraction statuses are `succeeded`, `partial`, `empty`, `provider_unavailable`, `invalid_response`, and `failed`. Empty facts are never marked `succeeded`.

Extracted CV facts stay unverified until the candidate reviews and confirms them. Verification does not overwrite manually edited profile fields unless the candidate consents.

Matching stays deterministic. The provider is used for semantic interpretation of CVs and job listings, not for arbitrary match scores.

## Diagnostic

`GET /api/v1/health/ai` reports the active provider, configured model, reachability, and a safe error kind. It does not return API keys, CV text, or other secrets. When `AI_PROVIDER=ollama`, the diagnostic reports provider `ollama` and the configured model.

## Local commands

```bash
cp .env.example .env
# Set AI_MODEL to a pulled Ollama model, or switch AI_PROVIDER to fixture.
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

To use Ollama locally, install it, pull a model, set these values in `.env`, and start JobPilot:

```bash
AI_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
AI_MODEL=llama3.2
```

To use xAI locally, set these values in `.env` and restart the API and worker:

```bash
AI_PROVIDER=xai
AI_MODEL=grok-4.7
XAI_API_KEY=replace-with-a-real-key
```

Never put a real key in `.env.example`, Git, logs, or the frontend.
