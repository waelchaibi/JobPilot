# JobPilot — System Architecture

**Status:** Approved baseline  
**Version:** 1.0

## 1. Architecture decision

Use a **modular monolith** for the backend, a separate React frontend, and asynchronous workers for background tasks.

Do not start with microservices. JobPilot is a single-user system with a manageable workload. Clear modules, interfaces, and database boundaries provide sufficient separation without distributed-system overhead.

## 2. Logical architecture

```mermaid
flowchart TD
    U[Candidate] --> FE[React + TypeScript Web UI]
    FE --> API[FastAPI Application]
    API --> MOD[Domain Modules]
    MOD --> DB[(PostgreSQL + pgvector)]
    API --> REDIS[(Redis)]
    REDIS --> WORKER[Celery Workers]
    WORKER --> SOURCES[Job Source Connectors]
    WORKER --> AI[AI Services / LangGraph Workflows]
    AI --> LLM[LLM Provider]
    WORKER --> DB
    API --> DB
```

### Components

- **Frontend:** dashboards, job exploration, profile editing, document review, application pipeline, agent-run history, settings.
- **FastAPI:** REST API, validation, authorization for the single-user deployment, domain-service entry points.
- **Domain modules:** profile, jobs, sources, matching, search, applications, documents, notifications, analytics.
- **PostgreSQL:** canonical persistent data.
- **pgvector:** semantic embeddings linked to source records.
- **Redis:** Celery broker and optional result backend; do not use it as the system of record.
- **Celery:** scheduled and asynchronous work.
- **AI layer:** provider abstraction, prompt templates, structured extraction, evaluation and selected LangGraph workflows.
- **Source connectors:** isolated integrations for job boards, company career pages, alerts and manual imports.

## 3. Request and task boundaries

Use synchronous HTTP requests for quick operations:
- Read or update profile.
- List/filter jobs.
- View a match.
- Change shortlist state.
- Create or update an application.
- Request a background workflow and receive its run ID.

Use background tasks for:
- Fetching listings.
- Parsing long descriptions.
- Embedding documents.
- Matching batches of jobs.
- Generating application drafts.
- Email monitoring.
- Scheduled reminders and reports.

Do not keep an HTTP request open while a long-running workflow executes. Return a task/run identifier and expose status endpoints.

## 4. Backend module responsibilities

### `profile`
Owns candidate profile, preferences, experience, education, projects, languages, skills, and evidence. It is the authoritative source for candidate facts.

### `jobs`
Owns normalized job listings, original source content, source metadata, job status, and job requirements.

### `sources`
Owns connector interfaces, source registry, source-specific parsing and ingestion. Connectors must return normalized input objects and must not write arbitrary database records directly.

### `search`
Owns one-click searches, saved searches, search-run progress, cross-source provenance, ranking after matching, and market reports. Search queries enabled connectors concurrently, isolates source failures, and does not treat mock listings as real vacancies.

### `matching`
Owns deterministic scoring, semantic similarity, match explanations, score configuration and match history. Matching must not be presented as a probability of hiring.

### `applications`
Owns application records, pipeline status, dates, notes, recruiter interactions, interviews and outcomes.

### `documents`
Owns document metadata, versions, storage references, generated drafts and approval status. Binary files should be stored in a private local or object-storage location, not as large database blobs.

### `notifications`
Owns in-app notifications, delivery preferences and reminder scheduling.

### `analytics`
Owns aggregate reporting: discovery volume, match distribution, application conversion, follow-up workload and observed skill demand.

### `ai`
Owns provider interfaces, prompt templates, structured extraction, evidence retrieval, workflow definitions and evaluation. It should call domain services through explicit interfaces rather than bypassing them.

Sprint 3 implements the provider abstraction, versioned extraction prompts, the Pydantic extraction schema, evaluation fixtures, and OpenAI as the first live provider. The default local provider is a deterministic fixture provider so development and CI do not require an API key. For ordinary listings it records only skills and other facts that the job text states. Unstated fields stay unknown. LangGraph workflows and embedding generation remain pending.

xAI is a later live provider behind the same abstraction. Selection uses `AI_PROVIDER`, with `LLM_PROVIDER` kept as an alias. The model comes from `AI_MODEL`. The xAI key comes from `XAI_API_KEY`. A configured xAI provider that is unavailable does not fall back to the fixture provider. CV extraction and job analysis share that provider. Matching remains deterministic. Provider configuration is documented in `docs/ai-providers.md`.

Ollama is a temporary local provider behind the same abstraction. The base URL comes from `OLLAMA_BASE_URL`, default `http://localhost:11434`. The model comes from `AI_MODEL`. If Ollama is unreachable, the model is missing, or the response is invalid, JobPilot reports a clear error and does not fall back to the fixture provider.

Sprint 4 implements deterministic matching in `modules/matching`. Scoring version 2.0 keeps synonym and related-skill tables, and adds local multilingual embeddings for different expressions of the same concept. Related concepts receive a partial score and are not treated as equivalent.

Sprint 5 implements Celery workers, Redis, scheduled discovery, the connector registry, and source fetch monitoring. LangGraph workflows remain pending.

Sprint 6 implements document upload, private local storage, versioned generated drafts, profile evidence retrieval, CV suggestions, cover-letter drafts, unsupported-claim checks and a review/approval UI. Draft generation runs on the existing Celery worker. LangGraph workflows remain pending.

Sprint 7 implements the application pipeline, event timeline, follow-up reminders, interview preparation packs, in-app notifications, dashboard summary and weekly reports. Reminder evaluation and weekly report generation reuse the existing Celery worker and beat schedule. LangGraph workflows remain pending.

Phase 5 implements application preparation in `modules/preparation`. For one job it drafts a tailored CV, cover letter, and application questions from the verified profile, stores PDF versions, and lists missing salary or start date as needing user input. Generation does not overwrite the master CV or the saved profile. Preparation status stays independent of the application pipeline and has no submission value. Matching scoring version 2.0 and the evaluation laboratory stay unchanged. Existing Sprint 6 document generation remains available.

Phase 6 implements controlled application execution in `modules/execution`. Playwright drives a synthetic local portal. Browser work runs on the existing Celery worker and is not retried automatically. The only implemented adapter is `synthetic_local`. Greenhouse, Lever, Workday, SmartRecruiters, LinkedIn Easy Apply, and generic career pages stay planned and disabled. Default policy is preparation only. Submit requires explicit authorization and reliable portal confirmation. CAPTCHA, MFA, and anti-bot challenges stop the run without submitting. Matching scoring version 2.0, the evaluation laboratory, and preparation factual rules stay unchanged.

Phase 7 adds a dedicated persistent Playwright browser with an isolated profile directory. The candidate signs in manually. Execution borrows a page from that browser instead of launching a fresh Chromium for every run. The worker starts the Playwright thread after the Celery process forks. A local desktop run can open a visible window. Automated tests and production stay headless. PostgreSQL stores browser status and a profile lock. The synthetic portal remains the automated test target. Employer API keys are not required to fill a form. Opening a site is not platform support.

### `workers`
Owns Celery configuration, task definitions, schedules, retries and task routing.

## 5. AI orchestration strategy

Do not build a collection of unconstrained autonomous agents.

Use:
- Deterministic Python functions for calculations and business rules.
- Typed service interfaces for database and external operations.
- LLM calls for extraction, semantic interpretation and drafting.
- LangGraph for workflows that need state, branching, checkpoints or human approval.

Initial workflows:
1. `process_job`: normalize → extract → validate → match → persist → notify.
2. `prepare_application`: retrieve job and candidate evidence → select relevant experience → draft documents → validate claims → await approval.
3. `prepare_interview`: retrieve job, candidate profile and submitted documents → generate a role-specific preparation pack.

Workflow state must be persisted or checkpointed. Every run needs a unique ID, status, timestamps, input references, output references and error information. Avoid storing secrets or unnecessary personal data in logs.

## 6. Provider abstraction

Create an interface for LLM and embedding providers so that application/domain code does not depend directly on one vendor's SDK.

The provider interface should support:
- Structured text generation.
- Plain text generation where needed.
- Embedding generation.
- Model and prompt version metadata.
- Usage/cost metadata where available.
- Timeouts and retry policy.

Keep model selection configurable. Use lower-cost models for routine extraction and stronger models only when evaluation shows a benefit.

## 7. Job source connector contract

Each connector should implement a common interface, conceptually:

```python
class JobSource:
    source_name: str

    async def fetch_jobs(self, filters) -> list:
        ...

    async def fetch_job_details(self, external_id: str):
        ...
```

Sprint 5 implements a typed connector protocol, a registry, the Jobicy official Jobs API connector, fixture connectors used to prove isolation, idempotent ingestion, and source fetch run monitoring.

Connector rules:
- Use official APIs, permitted feeds, authorized integrations, email alerts, or manual imports.
- Respect source terms, rate limits and robots/access restrictions.
- Do not bypass authentication, paywalls, CAPTCHAs or technical restrictions.
- Persist source URL, external ID, fetched timestamp and original content.
- Handle source failures independently; one failing connector must not stop all discovery.
- Make ingestion idempotent.

Initial source priority: one reliable source or alert feed plus manual URL/text import. Add other connectors only after validating their permitted access methods.

## 8. Hybrid deployment

### Local development
The target local stack is:
- `frontend`
- `api`
- `worker`
- `scheduler`
- `postgres`
- `redis`

Sprint 6 keeps those services and stores uploaded and generated files in a private local volume mounted into the API and worker.

Phase 7 mounts a private browser-profile volume on the worker. The worker concurrency for the persistent browser is 1 so two Chromium processes cannot open the same profile.

Sprint 7 keeps the same Compose services. Daily follow-up evaluation and weekly report generation run on the existing scheduler and worker.

Sprint 5 Compose starts `frontend`, `api`, `postgres`, `redis`, `worker` and `scheduler`. Extraction, match recalculation and source discovery run on Celery workers and are tracked with persisted run records. Redis is the broker only; PostgreSQL remains the system of record.

The developer may run frontend/backend processes outside Docker during active development if that improves iteration, but the documented Compose setup must remain functional.

### Cloud deployment
Sprint 8 deploys the same application images with `docker-compose.prod.yml`:
- HTTPS reverse proxy (`proxy`) terminating TLS and serving the UI plus `/api/v1`.
- Production frontend static build.
- API, worker and scheduler containers.
- PostgreSQL with a persistent volume and scheduled backups.
- Redis on the private Compose network only.
- Private document storage on a named volume shared by the API, worker and backup job.
- A monitor process with rotating logs, plus Docker `json-file` log rotation.

PostgreSQL and Redis publish no host ports. The development Compose file remains the local stack and stays usable without the production proxy. Self-signed certificates are generated for hosts without a public DNS name. A public certificate authority can replace those files later when a domain is available.

## 9. Reliability and observability

Every background task must have:
- Unique task/run identifier.
- Idempotency strategy.
- Timeout.
- Retry policy appropriate to the operation.
- Structured logs.
- Terminal success/failure state.

Do not automatically retry non-idempotent external actions. Human-approved application submission and outbound messages must never be retried blindly.

Track AI model, prompt version, extraction schema version and source provenance so that incorrect outputs can be investigated.

## 10. Architecture non-goals

Not in v1:
- Microservices.
- Kubernetes.
- Multi-tenancy.
- Billing/subscriptions.
- Public account registration.
- Autonomous mass applications.
- Fully autonomous recruiter communication.
- Mobile app.
- Predictive hiring probability model.
