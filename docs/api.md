# JobPilot — API Contract (Initial)

Base path: `/api/v1`

The API is private to the single-user installation. Protect it even if initially exposed only on a local network. Cloud deployment requires authentication and HTTPS before public access. When `AUTH_ENABLED=true`, every `/api/v1` route except health, readiness, sign-in status and login requires a valid session cookie.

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

Implemented in Sprint 2. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/jobs` | List, filter and paginate jobs |
| GET | `/jobs/{job_id}` | Get full job record |
| POST | `/jobs/import` | Manually import URL or text |
| PATCH | `/jobs/{job_id}` | Update permitted listing fields |
| POST | `/jobs/{job_id}/shortlist` | Add to shortlist |
| POST | `/jobs/{job_id}/dismiss` | Dismiss with optional reason |

Sprint 3 adds structured analysis:

| Method | Path | Purpose |
|---|---|---|
| POST | `/jobs/{job_id}/analyze` | Queue requirement extraction and return a run id |
| GET | `/jobs/{job_id}/requirements` | Get the latest successful structured extraction |
| GET | `/jobs/{job_id}/extraction-runs` | List extraction runs for a job |
| GET | `/jobs/{job_id}/extraction-runs/{run_id}` | Get extraction run status and safe output |

`POST /jobs/{job_id}/analyze` returns HTTP 202 with `run_id`, `job_id` and `status`. Extraction is long-running work, so the request does not wait for the model. Poll the run until `status` is `succeeded` or `failed`. A failed run can be retried by calling analyze again; the retry creates a new run and does not keep partial requirements from the failed attempt.

Missing or ambiguous extracted fields stay `null`. Original job content is not replaced by extraction output.

Import accepts `url`, `text`, or both. At least one is required. Optional fields such as `title`, `company_name` and `location_text` are stored only when supplied by the candidate or present in fetched source content. Missing values stay unknown. The original description is preserved and is never replaced on duplicate import.

Import responses include `created`. A new record returns HTTP 201. A duplicate match returns HTTP 200 and the existing job.

Job statuses used in this sprint: `new`, `shortlisted`, `dismissed`.

Allowlisted list filters:
- `country`
- `location`
- `role`
- `contract_type`
- `seniority`
- `source_id`
- `published_after`
- `status`
- `minimum_score`

`minimum_score` filters to jobs whose current match score is greater than or equal to the given value. Jobs without a current score are excluded. An unknown score is not treated as zero.

Allowlisted sort fields: `first_seen_at`, `published_at`, `title`, `company_name`, `last_seen_at`. Default sort is `first_seen_at` descending.

PATCH may update listing metadata such as title, company, location, country, work arrangement, contract type, seniority, salary fields and language requirements. It cannot replace `original_description`, provenance fields, or status. Use shortlist and dismiss for status changes.

Dismiss accepts an optional JSON body: `{ "reason": "..." }`.

## 4. Matching

Implemented in Sprint 4. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/matches` | List ranked current matches |
| GET | `/matches/{match_id}` | Get match explanation |
| POST | `/matches/recalculate` | Queue recalculation |
| GET | `/matches/settings` | Read scoring weights |
| PUT | `/matches/settings` | Update scoring weights |
| GET | `/matches/runs/{run_id}` | Get recalculation run status |
| GET | `/jobs/{job_id}/matches` | List match history for a job |

A score is a prioritization aid. Responses include `score_disclaimer` and `score_is_hiring_probability: false`. The score is never a probability of interview, hiring, or success. Match explanations also list `missing_required_skills` separately from `missing_preferred_skills`. A skill is listed there only when the evidence supports a confirmed gap. An unverified potential match stays out of that list. If technical skills were not compared, `compatibility_status` is `insufficient_evidence` and `overall_score` is null.

`GET /matches` returns the latest match per job, ranked by `overall_score` descending. Unknown overall scores sort last. Allowlisted filters: `status`, `minimum_score`. Allowlisted sort fields: `overall_score`, `coverage`, `created_at`, `title`.

`POST /matches/recalculate` returns HTTP 202 with `run_id`, optional `job_id`, `status` and `scoring_version`. Recalculation appends a new match history row and does not overwrite earlier scores. Poll `/matches/runs/{run_id}` until `status` is `succeeded` or `failed`. Optional JSON body: `{ "job_id": "..." }` to score one job.

`PUT /matches/settings` accepts `{ "weights": { ... } }` for the six documented dimensions. Weights must be non-negative numbers and at least one must be greater than zero. If they do not sum to 100, they are scaled so the stored weights sum to 100 while keeping the same proportions.

Scoring version `2.0` is deterministic. The same profile snapshot, job snapshot, weights and scoring version reproduce the same score. Match explanations include `requirement_matches`, with original wording, canonical skill, relationship, confidence, evidence, and verification status. Related skills never receive a full skill match.

## 5. Sources and discovery

Implemented in Sprint 5. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/sources` | List job sources |
| GET | `/sources/{source_id}` | Get one source |
| PATCH | `/sources/{source_id}` | Enable, disable or update non-secret configuration |
| POST | `/sources/discover` | Queue discovery for enabled connectors |
| GET | `/sources/fetch-runs` | List source fetch runs |
| GET | `/sources/fetch-runs/{run_id}` | Get one source fetch run |
| GET | `/sources/{source_id}/fetch-runs` | List fetch runs for one source |

`POST /sources/discover` returns HTTP 202 with `status`, `trigger_type`, `task_id` and `source_ids`. Discovery is long-running work. Poll fetch runs until each `status` is `succeeded`, `failed` or `skipped`. A scheduled run uses the same discovery task with `trigger_type` `scheduled`.

Fetch run responses include `fetched_count`, `created_count`, `updated_count`, `skipped_count`, `error_code` and `error_summary`. One failed connector does not stop the others. Re-running discovery is idempotent: existing jobs keep their original description and only `last_seen_at` is updated.

## 6. Applications

Implemented in Sprint 7. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/applications` | List applications |
| POST | `/applications` | Create application |
| GET | `/applications/{application_id}` | Get application |
| PATCH | `/applications/{application_id}` | Update status and notes |
| GET | `/applications/{application_id}/events` | Get activity timeline |
| POST | `/applications/{application_id}/events` | Add an event |
| POST | `/applications/{application_id}/follow-up` | Schedule follow-up |
| POST | `/applications/{application_id}/interview-prep` | Queue interview preparation |
| GET | `/applications/{application_id}/interview-prep` | Get the latest interview pack |
| GET | `/applications/interview-prep-runs/{run_id}` | Get interview preparation run status |

Application status changes must be validated by the domain service. Do not permit arbitrary status strings.

Statuses: `shortlisted`, `preparing`, `ready_for_review`, `applied`, `screening`, `interview`, `assessment`, `offer`, `rejected`, `withdrawn`, `archived`.

`POST /applications` accepts `{ "job_id": "...", "notes": "..." }`. The job must already be shortlisted. One application is stored per candidate and job. Creating an application records a timeline event and does not submit anything externally. `submitted_externally` remains false.

Allowlisted list filters: `status`, `job_id`.

`PATCH` may update `status` and `notes`. Invalid transitions return HTTP 409 with `INVALID_STATUS_TRANSITION`. Recording `applied` stores `applied_at` and still does not submit an application. After a verified execution submission, `GET /applications/{id}` may show `submitted_externally: true` and the confirmation id on the timeline.

Candidate event types: `note`, `recruiter_reply`, `interview`, `assessment`, `outcome`, `other`. System events include `created`, `status_change`, `follow_up_scheduled`, `reminder_due` and `interview_prep`.

`POST /applications/{application_id}/follow-up` accepts `{ "follow_up_at": "...", "note": "..." }`. `follow_up_at` must be timezone-aware. Scheduling a follow-up does not send a recruiter message. A daily Celery task creates in-app reminders for due follow-ups and is idempotent.

`POST /applications/{application_id}/interview-prep` returns HTTP 202 with `run_id`. Poll `/applications/interview-prep-runs/{run_id}` until `status` is `succeeded` or `failed`. The pack includes technical topics, project questions, behavioural questions, system-design scenarios, questions for the employer and a preparation checklist. `knows_interviewer_questions` is always false.

## 7. Documents

Implemented in Sprint 6. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/documents` | List documents |
| POST | `/documents/upload` | Upload candidate document |
| GET | `/documents/{document_id}` | Get document metadata, draft text and claims |
| POST | `/documents/generate` | Queue generation workflow |
| GET | `/documents/generation-runs/{run_id}` | Get generation run status |
| GET | `/documents/evidence` | Retrieve profile evidence for drafting |
| POST | `/documents/{document_id}/approve` | Approve a draft |
| POST | `/documents/{document_id}/reject` | Reject a draft |
| GET | `/documents/{document_id}/download` | Download authorized file |

`POST /documents/upload` accepts multipart form data with `file`, optional `document_type` (`base_cv`, `portfolio`, `other`) and optional `title`. Allowed files are PDF, UTF-8 plain text and Markdown, up to `DOCUMENT_MAX_BYTES`. Files are stored under generated keys in private local storage. Original filenames are sanitized. Re-uploading the same sanitized filename and type creates a new version and does not overwrite the previous file.

`POST /documents/generate` accepts `{ "job_id": "..." }` and returns HTTP 202 with `run_id`, `job_id`, `status` and `submitted_externally: false`. Generation retrieves candidate profile evidence, drafts a tailored CV and cover letter, then checks every generated claim. Poll `/documents/generation-runs/{run_id}` until `status` is `succeeded` or `failed`. Each successful run creates new document versions. Earlier versions stay unchanged.

Generated documents start with `approval_status` `draft`. `GET /documents/{document_id}` includes `body_text`, `claims` and `unsupported_claim_count`. A claim is `supported` only when it matches candidate profile evidence. Otherwise it is `unsupported` and flagged for review. Uploaded documents and job text are untrusted and are not treated as verified profile evidence.

`POST /documents/{document_id}/approve` accepts optional `{ "acknowledge_unsupported_claims": true }`. If unsupported claims remain, approval is rejected until the candidate acknowledges them. Approval marks the draft ready for the candidate. It does not submit an application or send a message. `submitted_externally` remains false.

Allowlisted list filters: `job_id`, `document_type`.

## 8. Agents and background runs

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

## 9. Notifications and dashboard

Implemented in Sprint 7. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/notifications` | List notifications |
| PATCH | `/notifications/{id}` | Mark read |
| GET | `/dashboard/summary` | Dashboard metrics |
| GET | `/dashboard/activity` | Recent activity |
| GET | `/analytics/weekly` | Weekly summary |

`GET /notifications` supports `unread_only`. `PATCH /notifications/{id}` accepts `{ "read": true }`.

`GET /analytics/weekly` returns the report for the current UTC week and regenerates the stored snapshot from current pipeline data. Optional query `week_start` selects another Monday. The weekly Celery task also regenerates the current week. The payload includes discovery volume, match distribution, application conversion, follow-up workload and observed skill demand. Match scores remain a prioritization aid, not a hiring probability.

## 10. Authentication

Implemented in Sprint 8. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/auth/status` | Report whether sign-in is required and whether the current session is valid |
| POST | `/auth/login` | Sign in the single owner account and set an HttpOnly session cookie |
| POST | `/auth/logout` | Clear the session cookie |

`POST /auth/login` accepts `{ "username": "...", "password": "..." }`. Failed attempts return a generic invalid-credentials error. Repeated failures are rate limited. There is no public registration.

The local development stack keeps `AUTH_ENABLED=false`. The production Compose stack sets `AUTH_ENABLED=true` and `COOKIE_SECURE=true`.

## 11. Job search and market intelligence

All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/searches` | Queue a one-click search |
| GET | `/searches` | List search history |
| GET | `/searches/{run_id}` | Get search progress and source outcomes |
| GET | `/searches/{run_id}/results` | Get ranked listings for a finished search |
| GET | `/searches/{run_id}/market-report` | Get the market intelligence report |
| GET | `/searches/saved` | List saved searches |
| PATCH | `/searches/saved/{saved_search_id}` | Update cadence or query |
| POST | `/searches/saved/{saved_search_id}/run` | Re-run a saved search |
| GET | `/searches/notification-preferences` | Read in-app search notification preferences |
| PATCH | `/searches/notification-preferences` | Update notification preferences |
| POST | `/profile/cv/{document_id}/extract` | Extract unverified master CV facts |
| GET | `/profile/cv/{document_id}/extraction` | Get the latest CV extraction |
| POST | `/profile/cv/extractions/{run_id}/verify` | Confirm extracted facts before they update the profile |
| POST | `/profile/cv/extractions/{run_id}/reject` | Reject extracted facts without changing the profile |

`POST /searches` requires `role` and at least one geographical area in `locations`. Optional filters: `experience_levels`, `contract_types`, `salary_min`, `salary_max`, `work_arrangements`, `keywords`, `company_preferences`, `published_within_days`, `exclusions`, `radius_km`. Defaults keep `prioritize_junior` true so junior, graduate, entry-level, and 0–2 years listings rank first. Experience levels do not exclude other seniorities unless the candidate also adds exclusions. The request returns HTTP 202 with `run_id`. Poll `/searches/{run_id}` until `status` is `succeeded`, `partial`, or `failed`. Progress stages are `started`, `sources_queried`, `discovered`, `normalized`, `duplicates_removed`, `analyzed`, `scored`, `completed`, and `partial`. A source queried again inside its `min_interval_seconds` is recorded as succeeded with `error_code` `RATE_LIMITED` and reuses listings from the last successful fetch.

Each source row records `status` (`succeeded`, `failed`, `unavailable`, or `skipped`), counts, attribution, timestamps, and a safe error summary. One failed source does not stop the others. A search keeps a listing only when its stated location includes the requested area, or when a remote listing does not restrict the role away from that area. Cross-source duplicates of the same vacancy are consolidated and every source URL is kept. Different vacancies at the same company stay separate. A salary of 0 is treated as missing, not as a disclosed salary.

Match scores remain a prioritization aid. Junior ranking changes order only and does not inflate `overall_score`. When the search asks for junior or graduate roles, a senior-only title ranks after matching junior listings and after listings that do not state a senior level. If technical requirements were not extracted, or none of them could be scored against the profile, the search result is marked insufficient evidence and no overall compatibility score is shown. The listing does not show prioritize, consider, or low priority in that case. Location remains visible and is not treated as overall job compatibility. Ranked results include score coverage. The default fixture provider extracts only skills and other facts that the listing text states. The market report separates `coverage`, `observed` listing counts, labeled `estimates`, candidate insights, and `recommendations`.

Extracted CV facts stay unverified until `POST /profile/cv/extractions/{run_id}/verify` with `confirm: true`. Unverified extraction does not change the candidate profile. CV extraction `status` is `succeeded`, `partial`, `empty`, `provider_unavailable`, `invalid_response`, or `failed`. Empty extraction is not `succeeded` and cannot be verified. Verify accepts optional `overwrite_existing`. Without that consent, manually edited profile fields stay unchanged. Matching uses the verified profile.

## 12. Application preparation

Implemented in Phase 5. All routes below are under `/api/v1`. Preparation drafts a job-specific tailored CV, cover letter, and application questions from the verified profile. It does not overwrite the master CV or the saved profile, and it does not submit applications.

| Method | Path | Purpose |
|---|---|---|
| POST | `/jobs/{job_id}/preparations` | Create or return the preparation for this job |
| GET | `/preparations` | List preparations |
| GET | `/preparations/{preparation_id}` | Workspace payload |
| POST | `/preparations/{preparation_id}/generate` | Queue analysis, drafts, questions, and PDF render |
| GET | `/preparations/runs/{run_id}` | Poll a preparation run |
| GET | `/preparations/{preparation_id}/versions` | List versions |
| GET | `/preparations/{preparation_id}/versions/{version}` | One version |
| GET | `/preparations/{preparation_id}/compare` | Master CV beside the current tailored CV |
| PATCH | `/preparations/{preparation_id}/answers` | Save user answers on the preparation only |
| POST | `/preparations/{preparation_id}/review` | Move `draft` to `ready_for_review` |
| POST | `/preparations/{preparation_id}/ready` | Move `ready_for_review` to `ready` |
| GET | `/preparations/{preparation_id}/documents/{document_id}/pdf` | Download the tailored CV or cover letter PDF |

`POST /preparations/{preparation_id}/generate` returns HTTP 202 with `run_id`. Poll `/preparations/runs/{run_id}` until `status` is `succeeded` or `failed`. A live provider failure marks the run `failed` and does not fall back to the fixture provider.

Lifecycle values are `not_started`, `preparing`, `draft`, `ready_for_review`, and `ready`. There is no submission status. Responses keep `submitted_externally: false`. Marking `ready` does not create an application or send a message.

Drafts use only verified profile facts. A job skill with no profile skill evidence is a gap and is not written onto the CV or letter as a candidate skill. Missing salary expectation or start date is listed as `needs_user_input`. A later user answer is stored on the preparation only.

Allowlisted list filters: `job_id`, `status`. Existing `POST /documents/generate` remains available.

## 13. Application execution

Implemented in Phase 6. All routes below are under `/api/v1`. Execution fills and, only after explicit authorization, may submit on the synthetic local portal. Greenhouse, Lever, Workday, SmartRecruiters, LinkedIn Easy Apply, and generic career-page adapters are registered and disabled. Default policy is `preparation_only`. `submitted` is recorded only after reliable portal confirmation. `submission_unverified` is not retried automatically.

| Method | Path | Purpose |
|---|---|---|
| GET | `/execution/policy` | Read the persisted policy |
| PUT | `/execution/policy` | Set mode, pause, or disable |
| POST | `/preparations/{preparation_id}/executions` | Create or return the execution for a `ready` preparation |
| GET | `/executions` | List executions |
| GET | `/executions/{execution_id}` | Workspace payload |
| POST | `/executions/{execution_id}/start` | Queue form open, extract, and fill |
| GET | `/executions/runs/{run_id}` | Poll an execution run |
| POST | `/executions/{execution_id}/answers` | Save intervention answers on the execution record |
| POST | `/executions/{execution_id}/authorize` | Record per-execution submit authorization |
| POST | `/executions/{execution_id}/submit` | Queue the authorized submit click |
| POST | `/executions/{execution_id}/pause` | Pause the execution |
| POST | `/executions/{execution_id}/resume` | Resume after intervention if policy still allows |
| POST | `/executions/{execution_id}/cancel` | Cancel before submit |
| GET | `/executions/{execution_id}/evidence` | List stored evidence metadata |
| GET | `/executions/{execution_id}/evidence/{evidence_id}/screenshot` | Download a private screenshot |

`POST /executions/{execution_id}/start`, `/resume`, and `/submit` return HTTP 202 with `run_id`. Poll `/executions/runs/{run_id}` until `status` is `succeeded` or `failed`. Start is refused in `preparation_only`, or when the policy is paused or disabled.

Policy modes are `preparation_only`, `assisted`, and `authorized_automation`. `authorized_automation` still requires a per-execution authorization. A destination that is not the synthetic local portal returns HTTP 409 with `DESTINATION_NOT_ALLOWED` or `ADAPTER_NOT_IMPLEMENTED`.

Execution statuses are independent of preparation and pipeline status: `not_started`, `queued`, `running`, `filling`, `awaiting_user`, `awaiting_authorization`, `paused`, `blocked_challenge`, `duplicate_blocked`, `submitting`, `submitted`, `submission_unverified`, `failed`, and `cancelled`. After reliable confirmation, execution may set the pipeline to `applied`, store `applied_at`, set `applications.submitted_externally` true, and add an `execution_submitted` timeline event that cites the confirmation id. Manual pipeline `applied` without execution evidence keeps `submitted_externally` false.

The synthetic portal is served at `/synthetic-portal` on the API process. It is not a recruitment site. Discovery fetch rules stay unchanged. Execution uses a separate allowlist that permits only that local portal.

## 13a. JobPilot Browser

Phase 7 adds a dedicated persistent Playwright browser. All routes below are under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/browser` | Read browser status, login state, current allowlisted host, and lock |
| POST | `/browser/start` | Start the persistent browser |
| POST | `/browser/stop` | Stop the persistent browser and release the profile lock |
| POST | `/browser/restart` | Stop and start the same profile directory so cookies can persist |
| POST | `/browser/open` | Open an allowlisted synthetic-portal URL |
| POST | `/browser/confirm-login` | Record that the candidate signed in manually |

The candidate signs in by hand. JobPilot does not type passwords, MFA codes, or CAPTCHA answers. Opening a URL does not mark a platform supported. Cookies stay in the private profile directory and are not returned by the API. `POST /browser/start` queues the worker and returns `starting`. The worker starts Playwright after the process forks, then writes `ready` or `failed` with the real start error.

Allowlisted list filters: `job_id`, `status`.

## 14. Health and readiness

All routes, including health and readiness, live under `/api/v1`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/v1/health` | Process liveness |
| GET | `/api/v1/ready` | Database, pgvector, and Redis readiness |
| GET | `/api/v1/health/ai` | Active AI provider, configured model, and reachability without secrets |

Health and readiness stay unauthenticated so the reverse proxy, container health checks and monitor can probe them. Do not expose detailed secrets, internal paths or stack traces in public error responses.
