# ADR 001 — Modular Monolith and Hybrid Deployment

- **Status:** Accepted
- **Date:** 2026-12-23
- **Decision owners:** Project owner

## Context

JobPilot is a personal, single-user job-hunting assistant. It needs a web interface, a Python AI ecosystem, scheduled discovery, asynchronous processing, persistent state and a path from local development to always-on cloud hosting.

## Decision

Adopt:
- React + TypeScript + Vite frontend.
- FastAPI modular-monolith backend.
- PostgreSQL + pgvector.
- Redis + Celery for background tasks.
- LangGraph for selected stateful AI workflows.
- Docker Compose for local development and initial cloud deployment.

## Rationale

- Python provides a strong ecosystem for AI, extraction and data processing.
- FastAPI and Pydantic provide typed API boundaries.
- PostgreSQL supports relational data and vector search without introducing a separate vector database.
- Celery and Redis support asynchronous tasks and scheduled workloads.
- LangGraph is useful for workflows that need checkpoints and human approval.
- A modular monolith avoids distributed-system overhead for a personal application.
- Docker Compose makes local development reproducible and allows a straightforward cloud move.

## Consequences

Positive:
- Relatively simple operations.
- Clear domain boundaries.
- Shared database transactions.
- Easy local development.
- Components can be extracted later if justified.

Trade-offs:
- Backend modules require discipline to avoid tight coupling.
- Celery and Redis add operational complexity.
- Cloud deployment requires security, backups and authentication work.

## Rejected alternatives

### Microservices
Rejected because the project does not justify the operational overhead.

### Agent-first architecture
Rejected because deterministic code is more reliable for ingestion, scoring arithmetic, persistence and state transitions.

### Separate vector database
Deferred because pgvector is sufficient for the initial scale and simplifies operations.

### Cloud-only development
Rejected because local Docker development is cheaper and easier to debug. Cloud deployment remains a later target.
