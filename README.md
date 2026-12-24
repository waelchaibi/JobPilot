# JobPilot

**Personal AI-assisted job hunting system**  
Technical documentation package — v1.0

JobPilot is a single-user application that continuously discovers relevant job opportunities, structures and evaluates them against a candidate profile, prepares tailored application materials, and tracks recruitment activity.

The system is designed for personal use first. It is not a SaaS product and does not include multi-tenancy, billing, or public user registration.

## Product principles

1. **Autonomous research, human-controlled commitments.** The system may search, analyze, rank, draft, organize, and remind. It must not submit applications, send recruiter messages, accept offers, or make commitments without explicit approval.
2. **Evidence before claims.** Candidate facts must come from the candidate's profile, documents, or explicitly confirmed information. The AI must not invent experience, skills, achievements, dates, qualifications, or language levels.
3. **Deterministic software where possible.** Use conventional code for ingestion, normalization, deduplication, persistence, scheduling, scoring arithmetic, and state transitions. Use LLMs for language understanding, extraction, semantic interpretation, and drafting.
4. **Observable automation.** Every background task and AI workflow must be logged, traceable, retryable where safe, and inspectable.
5. **Source traceability.** Preserve original job descriptions, source URLs, timestamps, and extraction provenance.
6. **Modular monolith first.** Keep a single backend application with clear domain boundaries. Do not introduce microservices without a demonstrated need.

## Initial candidate-search configuration

The initial configuration is intentionally broad and editable:

- Target roles: AI Engineer, Machine Learning Engineer, Data Engineer, Analytics Engineer, MLOps Engineer, Python Backend Engineer, LLM/RAG Engineer.
- Geography: France first, Luxembourg second; additional European countries may be enabled later.
- Seniority: junior, graduate, entry-level.
- Contract: primarily CDI; configurable.
- Work arrangement: on-site, hybrid, remote.
- Languages: French and English.
- Salary: extract where available and apply configurable preferences; do not assume a salary if none is stated.

These are initial defaults, not permanent constraints. All search filters and role preferences must be editable in the application.

## Technology choices

| Area | Technology |
|---|---|
| Frontend | React, TypeScript, Vite |
| UI styling | Tailwind CSS |
| Backend | Python 3.12+, FastAPI |
| Validation | Pydantic |
| ORM | SQLAlchemy 2 |
| Migrations | Alembic |
| Database | PostgreSQL with pgvector |
| Background tasks | Celery |
| Broker | Redis |
| Stateful AI workflows | LangGraph, introduced only where useful |
| LLM integration | Provider abstraction; fixture by default, Ollama, xAI, or OpenAI when configured |
| Testing | Pytest, Vitest |
| Local infrastructure | Docker Compose |
| Deployment | Cloud VM using Docker Compose, when ready |

Pin compatible dependency versions during implementation. Do not blindly install the newest major versions without checking compatibility.

## Repository layout

```text
jobpilot/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── dependencies.py
│   │   ├── api/v1/
│   │   │   ├── router.py
│   │   │   └── endpoints/
│   │   ├── core/
│   │   ├── modules/
│   │   │   ├── profile/
│   │   │   ├── jobs/
│   │   │   ├── sources/
│   │   │   ├── matching/
│   │   │   ├── applications/
│   │   │   ├── documents/
│   │   │   ├── notifications/
│   │   │   └── analytics/
│   │   ├── ai/
│   │   │   ├── providers/
│   │   │   ├── prompts/
│   │   │   ├── extraction/
│   │   │   ├── evaluation/
│   │   │   └── workflows/
│   │   └── workers/
│   ├── migrations/
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/
│   │   ├── components/
│   │   ├── features/
│   │   ├── hooks/
│   │   ├── layouts/
│   │   ├── pages/
│   │   └── types/
│   ├── package.json
│   └── Dockerfile
├── infrastructure/
│   ├── docker/
│   ├── nginx/
│   └── scripts/
├── docs/
│   ├── architecture.md
│   ├── database.md
│   ├── api.md
│   ├── workflows.md
│   ├── roadmap.md
│   ├── security.md
│   ├── deployment.md
│   ├── grok_build_brief.md
│   └── decisions/
├── data/
│   ├── imports/
│   └── documents/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

The structure may be adjusted if implementation reveals a simpler arrangement, but preserve the domain boundaries and responsibilities.

## Quick-start expectations

The project should eventually support:

```bash
docker compose up --build
```

Sprint 0 through Sprint 8 are implemented. Local Docker Compose starts the FastAPI API, PostgreSQL with pgvector, Redis, a Celery worker, a Celery scheduler, and the React/Vite ranked dashboard, job explorer, document review, application pipeline, and weekly report UI. Production deployment uses `docker-compose.prod.yml` with an HTTPS reverse proxy, authentication, backups, monitoring and private document storage. See `docs/deployment.md`.

Structured extraction uses an LLM provider abstraction. The default code provider is `fixture`, which needs no API key. For temporary local use, install Ollama, pull a model, and set `AI_PROVIDER=ollama`, `OLLAMA_BASE_URL`, and `AI_MODEL`. Set `AI_PROVIDER=xai`, `XAI_API_KEY`, and `AI_MODEL` only when a live xAI key is available. `LLM_PROVIDER` remains an alias for `AI_PROVIDER`. If the selected live provider is unavailable, the model is missing, or the response is invalid, JobPilot reports a configuration or provider error and does not fall back to the fixture provider. Never commit a real key. See `docs/ai-providers.md`.

### Local setup

Install Ollama for temporary local extraction, then pull a model:

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull llama3.2
```

```bash
cp .env.example .env
# Edit .env and replace POSTGRES_PASSWORD / DATABASE_URL placeholders.
# Set AI_MODEL to the model you pulled, for example llama3.2.
# If the API runs in Docker Compose, set OLLAMA_BASE_URL=http://host.docker.internal:11434.
docker compose up --build
```

To keep using the deterministic fixture provider, set `AI_PROVIDER=fixture` and `LLM_PROVIDER=fixture` in `.env`.

The API container applies Alembic migrations on startup, then serves on `http://127.0.0.1:8000`. Redis, the Celery worker and the scheduler start with the stack. The search page, profile, ranked dashboard, job explorer, document review, application pipeline, and weekly report UI are served on `http://127.0.0.1:5173`. Scheduled discovery runs daily at 06:17 UTC. Follow-up reminders are evaluated daily at 07:23 UTC. The weekly report is generated on Mondays at 07:41 UTC. Saved daily or weekly searches are checked hourly. Uploaded and generated documents are stored privately under `data/documents` and are not committed.

- Liveness: `GET /api/v1/health`
- Readiness: `GET /api/v1/ready`
- AI provider diagnostic: `GET /api/v1/health/ai`
- Empty candidate profile: `GET /api/v1/profile`
- Job list: `GET /api/v1/jobs`
- Manual import: `POST /api/v1/jobs/import`
- Analyze a job: `POST /api/v1/jobs/{job_id}/analyze`
- Extraction result: `GET /api/v1/jobs/{job_id}/requirements`
- Ranked matches: `GET /api/v1/matches`
- Recalculate matches: `POST /api/v1/matches/recalculate`
- Scoring weights: `GET /api/v1/matches/settings`
- Start a search: `POST /api/v1/searches`
- Search history: `GET /api/v1/searches`
- Job sources: `GET /api/v1/sources`
- Queue discovery: `POST /api/v1/sources/discover`
- Source fetch runs: `GET /api/v1/sources/fetch-runs`
- Upload a document: `POST /api/v1/documents/upload`
- Generate drafts: `POST /api/v1/documents/generate`
- Review documents: `GET /api/v1/documents`
- Applications: `GET /api/v1/applications`
- Create application: `POST /api/v1/applications`
- Weekly report: `GET /api/v1/analytics/weekly`

Generated CVs and cover letters remain drafts until the candidate reviews and approves them. Every generated claim is either supported by profile evidence or flagged as unsupported. Preparing or approving a draft does not submit an application. Draft generation uses the configured provider. The fixture provider is used only when it is explicitly selected.

Applications start from a shortlisted job. Pipeline status changes are validated, timeline events are recorded by the candidate, and follow-up reminders stay in-app. Interview preparation packs never claim to know the interviewer's actual questions. JobPilot does not submit applications or send recruiter messages.

Permitted automated sources currently include Jobicy, Arbeitnow, Himalayas, Remotive, and Remote OK official public APIs. JobPilot stores the original listing, source URL and attribution. Fixture connectors stay disabled unless enabled for isolation testing. Indeed, LinkedIn, and Welcome to the Jungle are not scraped.

One Search action takes a role and geographical area, queries enabled sources, removes duplicates, analyzes and ranks listings against the candidate profile, and writes a market report. Junior listings rank first. Match scores are not hiring probabilities.

A match score is a prioritization aid. It is not a probability of interview, hiring, or success. Scoring version 1.0 is deterministic: the same profile, job and scoring version reproduce the same score. Unknown salary, seniority, language or skill data stays unknown and is not treated as a negative fact.

To apply migrations against a clean database without relying on container startup:

```bash
docker compose up -d postgres
docker compose run --rm api alembic upgrade head
```

From the host, point `DATABASE_URL` at `localhost` instead of `postgres`.

### Tests

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
# Requires PostgreSQL with pgvector and DATABASE_URL
# From the host, point DATABASE_URL at localhost.
export DATABASE_URL=postgresql+psycopg://jobpilot:change-me@localhost:5432/jobpilot
alembic upgrade head
pytest
ruff check app tests
```

Live Ollama checks stay off by default. To run the opt-in probe:

```bash
OLLAMA_LIVE_TEST=1 AI_MODEL=llama3.2 pytest tests/unit/test_ollama_provider.py::test_live_ollama_probe_opt_in
```

Live xAI checks stay off by default. To run the opt-in probe:

```bash
XAI_LIVE_TEST=1 XAI_API_KEY=... pytest tests/unit/test_xai_provider.py::test_live_xai_probe_opt_in
```

Frontend tests:

```bash
cd frontend
npm ci
npm test
npm run build
```

This local stack is unauthenticated and bound to localhost. Do not expose it beyond local development. Cloud deployment enables authentication and HTTPS.

### Production Compose

```bash
cp .env.production.example .env.production
# Replace placeholder secrets, including AUTH_PASSWORD_HASH and AUTH_SESSION_SECRET.
sh infrastructure/scripts/deploy.sh
```

The production stack publishes only the reverse proxy. Sign in before the workspace opens. Health is available at `GET /api/v1/health` through the proxy.

Never commit real API keys, passwords, tokens, private CVs, or other sensitive personal data. `.env` and local candidate documents must be excluded from Git.

## MVP acceptance criteria

The first usable MVP must:

1. Allow the candidate to create and edit a professional profile.
2. Import job listings from at least one permitted source and support manual URL/text import.
3. Store the original job description and source metadata.
4. Deduplicate listings.
5. Extract structured job requirements with validated output.
6. Compare jobs against the candidate profile using explainable scoring.
7. Display ranked opportunities in a web dashboard.
8. Log ingestion and analysis runs, including failures.
9. Allow the candidate to shortlist, dismiss, and track opportunities.

Application generation and advanced autonomous workflows come after this foundation works reliably.
