# JobPilot — Development Roadmap

## Guiding approach

Build a useful, testable system in increments. Do not start with autonomous agents, scraping breadth or sophisticated AI before the core data model works.

## Sprint 0 — Repository and documentation

Deliverables:
- Repository initialized.
- README and architecture documentation committed.
- `.gitignore` and `.env.example`.
- Initial architecture decision record.
- Basic CI or local lint/test commands.

Acceptance:
- A developer can understand the project and run the documented checks.

## Sprint 1 — Backend foundation and candidate profile

Deliverables:
- FastAPI application.
- PostgreSQL and pgvector Docker service.
- SQLAlchemy 2 and Alembic.
- Health/readiness endpoints.
- Candidate profile, skills, experience, education, projects and evidence models.
- Profile CRUD API.
- Unit and integration tests.

Acceptance:
- `docker compose up --build` starts the required development services.
- Profile can be created, retrieved and updated.
- Migrations can be applied from a clean database.

## Sprint 2 — Jobs and manual import

Deliverables:
- Job and source models.
- Job listing API.
- Manual URL/text import.
- Original content preservation.
- Canonical URL and source ID deduplication.
- Basic job explorer UI.

Acceptance:
- A candidate can import, inspect, shortlist and dismiss a job.
- Duplicate import does not create duplicate records.

## Sprint 3 — Structured AI extraction

Deliverables:
- LLM provider abstraction.
- Prompt templates under version control.
- Pydantic extraction schema.
- Job requirements persistence.
- Extraction run logging.
- Evaluation fixtures and tests.

Acceptance:
- A representative test set produces valid structured output.
- Missing or ambiguous fields remain unknown rather than being invented.
- Failed extraction can be retried safely.

## Sprint 4 — Matching and ranking

Deliverables:
- Deterministic scoring implementation.
- Configurable weights.
- Semantic matching where useful.
- Match explanations and evidence references.
- Match history.
- Ranked dashboard.

Acceptance:
- Score breakdown is visible.
- Score is reproducible for a fixed profile, job and scoring version.
- Score is explicitly not presented as hiring probability.

## Sprint 5 — Source connectors and scheduled discovery

Deliverables:
- Connector protocol and registry.
- First permitted source integration.
- Celery and Redis.
- Scheduled discovery.
- Idempotent ingestion.
- Source fetch run monitoring.

Acceptance:
- A scheduled run can discover, normalize and store jobs.
- A connector failure does not stop other connectors.
- Source limits and terms are respected.

Sprint 5 implementation notes:
- The first permitted source is Jobicy's official public Jobs API, fetched for France and Europe by default. Jobicy has no Luxembourg geo slug.
- Discovery is scheduled daily at 06:17 UTC and can also be queued with `POST /api/v1/sources/discover`.
- Extraction and match recalculation keep the same HTTP contracts and now run on Celery.

## Sprint 6 — Application preparation

Deliverables:
- Document upload and private storage.
- Versioned generated documents.
- Evidence retrieval.
- CV suggestions and cover-letter drafts.
- Unsupported-claim checks.
- Review/approval UI.

Acceptance:
- Every generated claim is supported or flagged.
- No external submission occurs automatically.

Sprint 6 implementation notes:
- Documents are stored privately on local disk. Uploaded and generated files stay out of Git.
- Generation uses the existing LLM provider abstraction. Without an API key, the fixture provider drafts from profile evidence and may include a job-requirement claim that the checker then flags.
- Approval marks a draft ready for the candidate. It does not submit an application.

## Sprint 7 — Application management and interview preparation

Deliverables:
- Application pipeline.
- Event timeline.
- Follow-up reminders.
- Interview preparation workflow.
- Weekly report.

Acceptance:
- Candidate can manage applications from shortlist through outcome.

Sprint 7 implementation notes:
- Applications start from a shortlisted job. Pipeline status changes are validated. The candidate records later recruiter, interview and outcome events on the timeline.
- Follow-up scheduling creates reminders only. Daily evaluation reuses Celery beat. No recruiter message is sent.
- Interview preparation uses the existing LLM provider abstraction and never claims to know the interviewer's actual questions.
- The weekly report covers discovery, matching, pipeline conversion, follow-up workload and observed skill demand.

## Sprint 8 — Cloud deployment

Deliverables:
- Cloud Docker Compose configuration.
- HTTPS reverse proxy.
- Authentication.
- Backups and restore procedure.
- Monitoring and log rotation.
- Private document storage.

Acceptance:
- System runs independently of the developer's computer.
- Database restore is tested.
- No secrets or personal files are exposed.

Sprint 8 implementation notes:
- `docker-compose.prod.yml` runs the cloud stack: HTTPS reverse proxy, production frontend, API, worker, scheduler, PostgreSQL, Redis, backup and monitor.
- The development `docker-compose.yml` stays available for local work and remains unauthenticated on localhost.
- Single-user authentication protects `/api/v1` except health, readiness and the sign-in endpoints.
- Backups and restore cover PostgreSQL and private document storage.
- Let's Encrypt or another public CA is optional and needs a public DNS name. Until then the proxy uses generated certificates.

## Job Intelligence Engine

Deliverables:
- One Search action with role, locations, and optional filters.
- Concurrent permitted-source discovery with independent errors.
- Cross-source deduplication with provenance.
- Structured extraction, deterministic matching, ranked results, and match explanations.
- Market intelligence report with coverage counts.
- Saved and recurring searches, notification preferences, and master CV verification.

Acceptance:
- A search for a role and locations returns real discovered listings from enabled permitted sources.
- Duplicates are consolidated without merging different vacancies.
- Scores stay explainable and are not hiring probabilities.

## Definition of done for every feature

- Code is in the correct domain module.
- Request and response schemas are validated.
- Tests cover normal and failure cases.
- Logging is useful but does not expose secrets or unnecessary personal data.
- Documentation is updated.
- No unrelated architectural changes are introduced.
