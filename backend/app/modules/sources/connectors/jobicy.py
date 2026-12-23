from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from app.modules.sources.http import fetch_json
from app.modules.sources.protocol import (
    ConnectorError,
    ConnectorFetchResult,
    NormalizedJobListing,
)

JOBICY_API_URL = "https://jobicy.com/api/jobs"
JOBICY_ALLOWED_HOSTS = {"jobicy.com", "www.jobicy.com"}
JOBICY_ATTRIBUTION = "Jobicy"
DEFAULT_GEOS = ("france", "europe")
DEFAULT_COUNT = 50
DEFAULT_MAX_PAGES = 1
MAX_COUNT = 100
MAX_PAGES = 3
COUNTRY_BY_GEO = {
    "france": "FR",
    "luxembourg": "LU",
}


def _now() -> datetime:
    return datetime.now(UTC)


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, list):
        parts = [str(item).strip() for item in value if str(item).strip()]
        return ", ".join(parts) or None
    text = str(value).strip()
    return text or None


def _as_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _parse_datetime(value: Any) -> datetime | None:
    text = _as_text(value)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _country_from_geo(job_geo: str | None) -> str | None:
    if not job_geo:
        return None
    key = job_geo.strip().lower()
    return COUNTRY_BY_GEO.get(key)


def map_jobicy_job(raw: dict[str, Any], *, fetched_at: datetime) -> NormalizedJobListing | None:
    external_id = _as_text(raw.get("id"))
    url = _as_text(raw.get("url"))
    description = raw.get("jobDescription")
    if isinstance(description, str):
        description = description.strip() or None
    else:
        description = None
    if not url or not description:
        return None

    location = _as_text(raw.get("jobGeo"))
    salary_currency = _as_text(raw.get("salaryCurrency"))
    if salary_currency:
        salary_currency = salary_currency.upper()[:3]

    return NormalizedJobListing(
        source_name="jobicy",
        external_id=external_id,
        url=url,
        title=_as_text(raw.get("jobTitle")),
        company_name=_as_text(raw.get("companyName")),
        location_text=location,
        country=_country_from_geo(location),
        work_arrangement="remote",
        contract_type=None,
        seniority=None,
        salary_min=_as_int(raw.get("salaryMin")),
        salary_max=_as_int(raw.get("salaryMax")),
        salary_currency=salary_currency,
        salary_period=_as_text(raw.get("salaryPeriod")),
        description=description,
        published_at=_parse_datetime(raw.get("pubDate")),
        fetched_at=fetched_at,
        metadata={
            "attribution": JOBICY_ATTRIBUTION,
            "attribution_url": url,
            "job_slug": _as_text(raw.get("jobSlug")),
            "company_slug": _as_text(raw.get("companySlug")),
            "job_industry": raw.get("jobIndustry"),
            "job_type": raw.get("jobType"),
            "job_level": _as_text(raw.get("jobLevel")),
            "job_geo": location,
            "expiry_date": _as_text(raw.get("expiryDate")),
            "permitted_method": "official_api",
            "api_endpoint": JOBICY_API_URL,
        },
    )


class JobicyConnector:
    source_name = "Jobicy"
    source_type = "api"
    connector_key = "jobicy"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        geos = configuration.get("geos") or list(DEFAULT_GEOS)
        if not isinstance(geos, list) or not geos:
            geos = list(DEFAULT_GEOS)
        count = configuration.get("count", DEFAULT_COUNT)
        max_pages = configuration.get("max_pages", DEFAULT_MAX_PAGES)
        try:
            count = max(1, min(int(count), MAX_COUNT))
            max_pages = max(1, min(int(max_pages), MAX_PAGES))
        except (TypeError, ValueError) as exc:
            raise ConnectorError(
                "INVALID_CONFIGURATION", "Jobicy count and max_pages must be integers."
            ) from exc

        fetched_at = _now()
        listings: list[NormalizedJobListing] = []
        errors: list[str] = []
        pages_fetched = 0
        seen_ids: set[str] = set()

        for geo in geos:
            geo_slug = str(geo).strip().lower()
            if not geo_slug:
                continue
            cursor: str | None = None
            for _ in range(max_pages):
                params: dict[str, str | int] = {"count": count, "geo": geo_slug}
                if cursor:
                    params["cursor"] = cursor
                url = f"{JOBICY_API_URL}?{urlencode(params)}"
                try:
                    payload = fetch_json(
                        url,
                        allowed_hosts=JOBICY_ALLOWED_HOSTS,
                        client=self._client,
                    )
                except ConnectorError as exc:
                    errors.append(f"Jobicy geo {geo_slug} failed: {exc.message}")
                    break
                pages_fetched += 1
                if not isinstance(payload, dict):
                    raise ConnectorError(
                        "INVALID_PAYLOAD", "Jobicy returned an unexpected payload."
                    )
                jobs = payload.get("jobs") or []
                if not isinstance(jobs, list):
                    raise ConnectorError("INVALID_PAYLOAD", "Jobicy jobs payload was not a list.")
                for raw in jobs:
                    if not isinstance(raw, dict):
                        errors.append("Skipped a Jobicy listing that was not an object.")
                        continue
                    listing = map_jobicy_job(raw, fetched_at=fetched_at)
                    if listing is None:
                        errors.append("Skipped a Jobicy listing missing a URL or description.")
                        continue
                    dedupe_key = listing.external_id or listing.url or ""
                    if dedupe_key in seen_ids:
                        continue
                    seen_ids.add(dedupe_key)
                    listings.append(listing)
                next_cursor = payload.get("nextCursor")
                has_more = bool(payload.get("hasMore"))
                if not has_more or not next_cursor:
                    break
                cursor = str(next_cursor)

        return ConnectorFetchResult(
            listings=listings, pages_fetched=pages_fetched, errors=errors
        )

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        params = urlencode({"jobId": external_id, "count": 1})
        payload = fetch_json(
            f"{JOBICY_API_URL}?{params}",
            allowed_hosts=JOBICY_ALLOWED_HOSTS,
            client=self._client,
        )
        if not isinstance(payload, dict):
            raise ConnectorError("INVALID_PAYLOAD", "Jobicy returned an unexpected payload.")

        jobs = payload.get("jobs") or []
        if not jobs or not isinstance(jobs[0], dict):
            return None
        return map_jobicy_job(jobs[0], fetched_at=_now())
