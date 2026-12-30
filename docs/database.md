# JobPilot — Database Design

**Status:** Initial logical model  
**Version:** 1.0

This document describes the initial relational model. Use SQLAlchemy 2 models and Alembic migrations. Exact column types and constraints should be finalized during implementation.

## 1. Design principles

- PostgreSQL is the source of truth.
- Use UUID primary keys for domain entities.
- Use timezone-aware timestamps, stored in UTC.
- Use foreign keys and database constraints for integrity.
- Keep original job-source content separate from AI-extracted fields.
- Keep candidate facts and AI-generated text separate.
- Version documents and extraction outputs.
- Store embeddings with model/version metadata.
- Avoid duplicating derived data unless there is a clear performance or audit reason.

## 2. Entity groups

### Candidate profile

#### `candidate_profile`
Single candidate record.

Suggested fields:
- `id`
- `full_name`
- `email` (optional; protect as personal data)
- `phone` (optional; protect as personal data)
- `location`
- `professional_summary`
- `created_at`
- `updated_at`

#### `candidate_preferences`
- `id`
- `candidate_id`
- `target_roles` (JSONB or normalized related table)
- `target_countries`
- `contract_types`
- `work_arrangements`
- `seniority_levels`
- `salary_min`
- `salary_max`
- `salary_currency`
- `languages`
- `matching_weights` (JSONB)
- `created_at`
- `updated_at`

Preferences must be editable through the UI.

#### `candidate_skills`
- `id`
- `candidate_id`
- `name`
- `normalized_name`
- `proficiency` (self-assessed or evidence-based; label its meaning)
- `experience_level` (optional)
- `created_at`
- `updated_at`

Do not imply that a self-assessed proficiency is objectively verified.

#### `candidate_evidence`
Evidence supporting candidate claims.
- `id`
- `candidate_id`
- `skill_id` (nullable)
- `evidence_type` (project, employment, education, certification, other)
- `title`
- `description`
- `source_document_id` (nullable)
- `verified_by_candidate`
- `created_at`
- `updated_at`

#### `experience`
- `id`
- `candidate_id`
- `company`
- `job_title`
- `location`
- `start_date`
- `end_date`
- `description`
- `created_at`
- `updated_at`

#### `education`
- `id`
- `candidate_id`
- `institution`
- `degree`
- `field_of_study`
- `start_date`
- `end_date`
- `description`

#### `projects`
- `id`
- `candidate_id`
- `name`
- `description`
- `technologies` (JSONB or related table)
- `url` (nullable)
- `outcomes` (text/JSONB; only verified claims)
- `created_at`
- `updated_at`

### Job discovery

#### `job_sources`
- `id`
- `name`
- `source_type` (api, feed, email_alert, company_page, manual)
- `enabled`
- `configuration` (JSONB; never store secrets in plaintext configuration)
- `created_at`
- `updated_at`

#### `jobs`
- `id`
- `source_id` (nullable for manual imports)
- `external_id` (nullable)
- `canonical_url`
- `title`
- `company_name`
- `location_text`
- `country`
- `work_arrangement`
- `contract_type`
- `seniority`
- `salary_min`
- `salary_max`
- `salary_currency`
- `salary_period`
- `language_requirements` (JSONB)
- `original_description`
- `description_hash`
- `published_at` (nullable)
- `first_seen_at`
- `last_seen_at`
- `source_metadata` (JSONB)
- `status`
- `created_at`
- `updated_at`

Deduplication should use source/external ID when available, canonical URL, and a cautious normalized fingerprint across sources. Do not merge two listings solely because their titles are similar.

Sprint 2 implementation notes:
- `job_sources` and `jobs` are created by migration `0002_jobs_and_sources`.
- Manual imports attach to the seeded `Manual import` source.
- `canonical_url` is stored after URL canonicalization and is unique when present.
- `(source_id, external_id)` is unique. PostgreSQL allows multiple rows when `external_id` is null.
- Text-only imports without a URL or external ID deduplicate on exact `description_hash` for the same source.
- `original_description` stores the pasted text or the readable source text from a permitted fetch. Duplicate import does not overwrite it.
- `source_metadata` records import method, original URL, fetch provenance and that the content is untrusted.
- Job `status` values in this sprint are `new`, `shortlisted` and `dismissed`.
- `dismiss_reason` stores the optional candidate-provided reason.
- Cross-source fuzzy fingerprinting is deferred; listings are not merged on similar titles.

Sprint 3 implementation notes:
- Migration `0003_job_requirements` creates `extraction_runs` and `job_requirements`.
- `extraction_runs` records status, provider, model, prompt version, schema version, input content hash, validated output snapshot, usage metadata and a safe error summary. It does not store API keys or the full job description.
- A failed run stores no `job_requirements` rows. Retrying creates a new run linked by `retry_of_run_id`.
- Current requirements are the rows from the latest successful run. Earlier successful versions are retained with their run.
- Extracted listing fields such as salary or seniority live on the run snapshot. They are not written over candidate-supplied job columns. Missing values stay null.

#### `job_requirements`
- `id`
- `job_id`
- `name`
- `normalized_name`
- `requirement_type` (required, preferred, inferred)
- `category` (technical, language, experience, education, other)
- `importance` (optional)
- `evidence_text`
- `confidence`
- `extraction_version`

An inferred requirement must be labelled as inferred, not presented as an explicit employer requirement.

#### `job_embeddings`
- `id`
- `job_id`
- `embedding`
- `model_name`
- `model_version`
- `content_hash`
- `created_at`

Use the pgvector dimension that matches the selected embedding model. Do not hardcode a dimension until the model is selected.

### Matching

#### `job_matches`
- `id`
- `job_id`
- `candidate_id`
- `overall_score`
- `score_breakdown` (JSONB)
- `strengths` (JSONB)
- `gaps` (JSONB)
- `concerns` (JSONB)
- `recommendation`
- `scoring_version`
- `profile_snapshot_version` (or profile hash)
- `created_at`

Store match history rather than silently overwriting old scores. A current-match view/query can select the latest applicable result.

Sprint 4 implementation notes:
- Migration `0004_job_matches` creates `match_runs` and `job_matches`.
- Each recalculation appends a new `job_matches` row. Current matches are the latest row per candidate and job.
- `job_matches` stores `coverage`, `unknowns`, `evidence_refs`, `weights_snapshot`, `profile_snapshot_version`, `job_snapshot_version` and `score_disclaimer` in addition to the fields above.
- `overall_score` is nullable when no dimension can be scored from known data.
- Embedding tables are not created in this sprint. No pgvector dimension is hardcoded.
- Migration `0010_match_requirement_matches` adds `job_matches.requirement_matches` so each scored requirement keeps original wording, canonical skill, relationship, confidence, evidence, and verification status.
- Migration `0011_application_preparation` adds `application_preparations`, `application_preparation_runs`, `application_preparation_versions`, `application_preparation_answers`, and optional `documents.preparation_id`. Preparation status is `not_started`, `preparing`, `draft`, `ready_for_review`, or `ready`. These tables do not alter the candidate profile, master CV, match scores, or evaluation tables.
- Migration `0012_application_execution` adds `application_execution_policies`, `application_executions`, `application_execution_runs`, `application_execution_forms`, `application_execution_mappings`, `application_execution_interventions`, and `application_execution_evidence`. Execution tables do not overwrite the candidate profile, master CV, or preparation packages. At most one execution row exists per candidate and job.
- Migration `0013_persistent_browser` adds `application_browser_sessions`. The row stores browser status, login state, profile directory key, last allowlisted URL, lock owner, heartbeat, and a safe error summary. It does not store cookies, passwords, or MFA codes. The Chromium profile directory is the session store.

Sprint 5 implementation notes:
- Migration `0005_source_fetch_runs` creates `source_fetch_runs` and adds `job_sources.last_success_at`.
- Each connector fetch writes one run with status, trigger type, Celery task id, counts, and a safe error summary.
- `last_success_at` is updated only after a successful fetch.
- Connector configuration stores non-secret settings such as connector key, geos and page limits. Secrets stay in environment variables.
- Duplicate discovery updates `last_seen_at` and does not replace `original_description`.

#### `candidate_embeddings`
- `id`
- `candidate_id`
- `evidence_id` (nullable)
- `content_type`
- `embedding`
- `model_name`
- `model_version`
- `content_hash`
- `created_at`

### Applications and documents

#### `applications`
- `id`
- `job_id`
- `candidate_id`
- `status`
- `applied_at` (nullable)
- `next_follow_up_at` (nullable)
- `last_activity_at`
- `notes`
- `created_at`
- `updated_at`

Suggested statuses:
`shortlisted`, `preparing`, `ready_for_review`, `applied`, `screening`, `interview`, `assessment`, `offer`, `rejected`, `withdrawn`, `archived`.

Use explicit state-transition validation in the service layer.

#### `application_events`
- `id`
- `application_id`
- `event_type`
- `description`
- `event_at`
- `metadata` (JSONB)
- `created_at`

This provides a timeline of recruiter replies, interviews, status changes and follow-ups.

#### `documents`
- `id`
- `candidate_id`
- `application_id` (nullable)
- `document_type` (base_cv, tailored_cv, cover_letter, portfolio, other)
- `title`
- `storage_key`
- `mime_type`
- `version`
- `generated_by_ai`
- `approval_status`
- `created_at`

Never overwrite a document version that has already been submitted.

#### `document_claims` (recommended)
- `id`
- `document_id`
- `claim_text`
- `evidence_id` (nullable)
- `validation_status`
- `created_at`

Use this to flag generated claims that lack candidate evidence. Candidate review remains mandatory.

Sprint 6 implementation notes:
- Migration `0006_documents_and_generation` creates `generation_runs`, `documents` and `document_claims`.
- Sprint 6 stores an optional `job_id` on documents. Application records remain a Sprint 7 concern, so `application_id` is not created yet.

Sprint 7 implementation notes:
- Migration `0007_applications_pipeline` creates `applications`, `application_events`, `notifications`, `interview_prep_runs` and `weekly_reports`.
- `applications` stores pipeline status, `applied_at`, `next_follow_up_at`, `last_activity_at` and notes. Status changes are validated in the applications service.
- `application_events.metadata` records timeline details such as status transitions and that no message was sent.
- One application is unique per candidate and job.
- `notifications.dedupe_key` makes follow-up reminder creation idempotent.
- `interview_prep_runs` stores prompt, schema and model versions plus the preparation pack. `knows_interviewer_questions` stays false.
- `weekly_reports` stores one payload per UTC week start.
- Documents now store optional `application_id` and are linked when an application is created for the same job.
- Generated drafts share a `family_id`. Each generation appends a new `version` and never overwrites an earlier version.
- Binary files live in private local storage under generated `storage_key` values. The database keeps metadata, extracted text when available, generated draft text, approval status and claims.
- `generation_runs.submitted_externally` stays false. Draft generation and approval do not submit applications.
- Claim `validation_status` is `supported` or `unsupported`. Unsupported claims stay visible for candidate review.

### Agent operations

#### `agent_runs`
- `id`
- `workflow_name`
- `status`
- `trigger_type` (scheduled, manual, event)
- `started_at`
- `completed_at`
- `input_references` (JSONB)
- `output_references` (JSONB)
- `error_code`
- `error_summary`
- `model_metadata` (JSONB)
- `created_at`

#### `notifications`
- `id`
- `notification_type`
- `title`
- `message`
- `related_entity_type`
- `related_entity_id`
- `read_at`
- `created_at`

#### `source_fetch_runs`
- `id`
- `source_id`
- `status`
- `started_at`
- `completed_at`
- `fetched_count`
- `created_count`
- `updated_count`
- `error_summary`

## 3. Relationships

```mermaid
erDiagram
    CANDIDATE_PROFILE ||--o{ CANDIDATE_SKILLS : has
    CANDIDATE_PROFILE ||--o{ CANDIDATE_EVIDENCE : supports
    CANDIDATE_PROFILE ||--o{ EXPERIENCE : has
    CANDIDATE_PROFILE ||--o{ EDUCATION : has
    CANDIDATE_PROFILE ||--o{ PROJECTS : has
    JOB_SOURCES ||--o{ JOBS : supplies
    JOBS ||--o{ JOB_REQUIREMENTS : contains
    JOBS ||--o{ JOB_MATCHES : evaluated_by
    CANDIDATE_PROFILE ||--o{ JOB_MATCHES : receives
    JOBS ||--o{ APPLICATIONS : receives
    APPLICATIONS ||--o{ APPLICATION_EVENTS : records
    APPLICATIONS ||--o{ DOCUMENTS : uses
    CANDIDATE_PROFILE ||--o{ DOCUMENTS : owns
    CANDIDATE_PROFILE ||--o{ AGENT_RUNS : initiates
```

The diagram is conceptual; adjust relationships as implementation details become clear.

## 4. Indexes and constraints

Recommended:
- Unique `(source_id, external_id)` when external ID is non-null.
- Index `jobs.first_seen_at`, `jobs.published_at`, `jobs.country`, `jobs.status`.
- Index `job_matches(candidate_id, overall_score DESC)`.
- Index `applications(candidate_id, status)`.
- Index `applications(next_follow_up_at)`.
- Index `agent_runs(status, started_at)`.
- GIN indexes for JSONB fields only where actual query patterns justify them.
- Vector indexes only after selecting dimensions and measuring query volume.

## 5. Data retention and privacy

- Keep personal profile data private.
- Do not log full CV contents or secrets.
- Provide a way to delete imported files and related derived data.
- Keep source URLs and provenance.
- Define retention for stale job listings and old agent logs.
- Back up the database and test restoration.

Sprint 8 stores backups outside Git on the `backups_data` volume. Each backup contains `database.dump`, `documents.tar.gz` and `SHA256SUMS`. `infrastructure/scripts/restore.sh` restores both the database and private documents. Retention defaults to 14 days.

## 6. Job Intelligence Engine

Migration `0008_job_intelligence_engine` adds:

- `jobs.fingerprint` for conservative cross-source matching.
- `job_provenance` so a unified job can keep every source URL, external id, attribution, and fetch timestamp.
- `saved_searches`, `search_runs`, `search_run_sources`, and `search_run_jobs`.
- `market_reports` with one payload per search run.
- `cv_extraction_runs` for unverified master CV facts.
- `notification_preferences` for in-app search notifications.

Migration `0009_match_missing_skills` adds `job_matches.missing_required_skills` and `job_matches.missing_preferred_skills` so match explanations can list unverified required skills separately from optional ones.

A search run records discovered, normalized, duplicate, analyzed, scored, and result counts. Source rows record success, failure, unavailability, and attribution.
