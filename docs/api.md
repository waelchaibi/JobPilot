# JobPilot — API Contract (Initial)

Base path: `/api/v1`

The API is private to the single-user installation. Protect it even if initially exposed only on a local network. For cloud deployment, add authentication and HTTPS before public access.

## 1. Conventions

- JSON request and response bodies.
- UUID identifiers.
- UTC ISO-8601 timestamps.
- Pydantic request/response schemas.
- Consistent error shape.
- Pagination for collection endpoints.
- Filtering and sorting must be allowlisted.
- Long-running operations return a run/task ID rather than blocking.

Suggested error format:

```json
{
  "detail": {
    "code": "JOB_NOT_FOUND",
    "message": "The requested job does not exist."
  }
}
```

## 2. Profile

| Method | Path | Purpose |
|---|---|---|
| GET | `/profile` | Retrieve candidate profile |
| PUT | `/profile` | Create or replace editable profile fields |
| PATCH | `/profile` | Partially update profile |
| GET | `/profile/skills` | List candidate skills |
| POST | `/profile/skills` | Add a skill |
| PATCH | `/profile/skills/{skill_id}` | Update a skill |
| DELETE | `/profile/skills/{skill_id}` | Remove a skill |
| GET | `/profile/evidence` | List evidence |
| POST | `/profile/evidence` | Add evidence |

## 3. Jobs

| Method | Path | Purpose |
|---|---|---|
| GET | `/jobs` | List, filter and paginate jobs |
| GET | `/jobs/{job_id}` | Get full job record |
| POST | `/jobs/import` | Manually import URL or text |
| POST | `/jobs/{job_id}/analyze` | Queue analysis |
| PATCH | `/jobs/{job_id}` | Update permitted fields |
| POST | `/jobs/{job_id}/shortlist` | Add to shortlist |
| POST | `/jobs/{job_id}/dismiss` | Dismiss with optional reason |

Example filters:
- `country`
- `location`
- `role`
- `contract_type`
- `seniority`
- `minimum_score`
- `source_id`
- `published_after`
- `status`

## 4. Matching

| Method | Path | Purpose |
|---|---|---|
| GET | `/matches` | List ranked matches |
| GET | `/matches/{match_id}` | Get match explanation |
| POST | `/matches/recalculate` | Queue recalculation |
| GET | `/matches/settings` | Read scoring weights |
| PUT | `/matches/settings` | Update scoring weights |

## 5. Applications

| Method | Path | Purpose |
|---|---|---|
| GET | `/applications` | List applications |
| POST | `/applications` | Create application |
| GET | `/applications/{application_id}` | Get application |
| PATCH | `/applications/{application_id}` | Update status and notes |
| GET | `/applications/{application_id}/events` | Get activity timeline |
| POST | `/applications/{application_id}/events` | Add an event |
| POST | `/applications/{application_id}/follow-up` | Schedule follow-up |

Application status changes must be validated by the domain service. Do not permit arbitrary status strings.

## 6. Documents

| Method | Path | Purpose |
|---|---|---|
| GET | `/documents` | List documents |
| POST | `/documents/upload` | Upload candidate document |
| GET | `/documents/{document_id}` | Get document metadata |
| POST | `/documents/generate` | Queue generation workflow |
| POST | `/documents/{document_id}/approve` | Approve a draft |
| POST | `/documents/{document_id}/reject` | Reject a draft |
| GET | `/documents/{document_id}/download` | Download authorized file |

Generated content must be a draft until explicitly reviewed and approved.

## 7. Agents and background runs

| Method | Path | Purpose |
|---|---|---|
| GET | `/agents/runs` | List workflow runs |
| GET | `/agents/runs/{run_id}` | Get run status and safe output |
| POST | `/agents/run` | Trigger an allowed workflow |
| POST | `/agents/runs/{run_id}/cancel` | Request cancellation where supported |

Example trigger:

```json
{
  "workflow": "discover_jobs",
  "parameters": {
    "countries": ["FR", "LU"]
  }
}
```

The server must validate workflow names and parameters against an allowlist.

## 8. Notifications and dashboard

| Method | Path | Purpose |
|---|---|---|
| GET | `/notifications` | List notifications |
| PATCH | `/notifications/{id}` | Mark read |
| GET | `/dashboard/summary` | Dashboard metrics |
| GET | `/dashboard/activity` | Recent activity |
| GET | `/analytics/weekly` | Weekly summary |

## 9. Health and readiness

All routes, including health and readiness, live under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Process liveness |
| GET | `/api/v1/ready` | Database and required dependency readiness |

Do not expose detailed secrets, internal paths or stack traces in public error responses.
