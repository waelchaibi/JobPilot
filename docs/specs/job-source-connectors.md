# Job Source Connectors — Initial Specification

## Purpose

Ingest job listings from permitted sources through a common interface.

## Supported source categories

- Official job-board APIs.
- Permitted RSS/Atom feeds.
- Authorized integrations.
- Job-alert emails where the user has connected an inbox.
- Company career pages where access and automated retrieval are permitted.
- Manual URL or pasted-text imports.

Do not assume that a website permits scraping just because its pages are publicly viewable. Check terms, robots guidance, rate limits and applicable restrictions before implementing a connector. Do not bypass authentication, CAPTCHAs, paywalls or anti-bot controls.

## Connector responsibilities

A connector:
1. Fetches listings using an allowed method.
2. Maps source-specific fields into a normalized schema.
3. Returns source metadata and original content.
4. Reports pagination and fetch errors.
5. Respects rate limits.
6. Does not directly modify unrelated domain records.

## Normalized input

```json
{
  "source_name": "example_source",
  "external_id": "source-specific-id",
  "url": "https://example.com/job/123",
  "title": "Data Engineer",
  "company_name": "Example Company",
  "location_text": "Montpellier, France",
  "description": "Original job description...",
  "published_at": null,
  "fetched_at": "2026-12-23T08:00:00Z",
  "metadata": {}
}
```

All fields except source name, URL and fetched timestamp may be unknown depending on the source. Never fabricate missing values.

## Deduplication

Use, in order:
1. Source + external ID.
2. Canonical URL.
3. Conservative cross-source fingerprint using normalized company, title, location and description similarity.

Do not merge solely on similar job titles.

## Initial implementation order

1. Manual pasted-text import. Implemented in Sprint 2.
2. Manual URL import, subject to permitted retrieval. Implemented in Sprint 2. Fetches are limited to public http/https hosts, with size and timeout limits. If retrieval is not possible, the candidate pastes the original text.
3. One source with a documented permitted API/feed/alert method. Implemented in Sprint 5 with the Jobicy official Jobs API (`GET https://jobicy.com/api/jobs`). Jobicy documents this public API for internal dashboards and personal discovery tools, allows storing listings, and requires attribution plus the original Jobicy URL. The connector uses that API only. It does not scrape Jobicy HTML pages.
4. Additional sources only after validating access method and reliability.

The Job Intelligence Engine adds official public APIs that returned real vacancies in live checks:

- Arbeitnow job-board API (`https://www.arbeitnow.com/api/job-board-api`).
- Himalayas search API (`https://himalayas.app/jobs/api/search`).
- Remotive remote jobs API (`https://remotive.com/api/remote-jobs`). Results are filtered locally because search parameters were not reliable.
- Remote OK public API (`https://remoteok.com/api`).

Jobicy still uses `GET https://jobicy.com/api/jobs`. Jobicy has no Luxembourg geo slug, so a Luxembourg search uses the Europe geo and then applies local location matching. Indeed, LinkedIn, and Welcome to the Jungle are not connected: their terms or access controls do not permit this application to scrape them, and no official connector is implemented.

Sprint 5 also registers fixture connectors that stay disabled unless explicitly enabled. `fixture_failure` exists so connector isolation can be proven.

## Operational requirements

- Per-source enable/disable.
- Per-source fetch schedule.
- Rate-limit handling.
- Retry with backoff for transient errors.
- Source fetch run history.
- Last successful fetch timestamp.
- Connector-specific error visibility.
- Idempotent ingestion.
