from typing import Any
from urllib.parse import urlencode

import httpx

from app.modules.search.locations import infer_country, search_countries
from app.modules.sources.connectors.common import (
    as_int,
    as_text,
    now,
    parse_datetime,
    search_config,
)
from app.modules.sources.http import fetch_json
from app.modules.sources.protocol import ConnectorError, ConnectorFetchResult, NormalizedJobListing

HIMALAYAS_SEARCH_URL = "https://himalayas.app/jobs/api/search"
HIMALAYAS_ALLOWED_HOSTS = {"himalayas.app", "www.himalayas.app"}
HIMALAYAS_ATTRIBUTION = "Himalayas"
DEFAULT_MAX_PAGES = 2
MAX_PAGES = 4
COUNTRY_QUERY = {
    "FR": "FR",
    "LU": "LU",
    "DE": "DE",
    "BE": "BE",
    "NL": "NL",
    "GB": "GB",
    "ES": "ES",
    "IT": "IT",
    "IE": "IE",
    "CH": "CH",
    "AT": "AT",
    "PL": "PL",
    "PT": "PT",
}


def _compact_location(restrictions: Any) -> tuple[str | None, str | None]:
    if isinstance(restrictions, list):
        names = [str(item).strip() for item in restrictions if str(item).strip()]
    elif isinstance(restrictions, str) and restrictions.strip():
        names = [restrictions.strip()]
    else:
        names = []
    if not names:
        return None, None
    country = infer_country(names[0], names[0]) if len(names) == 1 else None
    joined = ", ".join(names)
    if len(joined) <= 255:
        return joined, country
    # Keep named countries visible to location filters after the column limit.
    preferred: list[str] = []
    rest: list[str] = []
    for name in names:
        if infer_country(name, name):
            preferred.append(name)
        else:
            rest.append(name)
    compact = ", ".join(preferred + rest)
    if len(compact) > 255:
        compact = compact[:252].rsplit(",", 1)[0].rstrip() + "..."
    return compact or "Remote", country


def _listing_url(raw: dict[str, Any]) -> str | None:
    guid = as_text(raw.get("guid"))
    if guid:
        return guid.split("?")[0]
    link = as_text(raw.get("applicationLink"))
    if link:
        return link.split("?")[0]
    return None


def map_himalayas_job(raw: dict[str, Any], *, fetched_at) -> NormalizedJobListing | None:
    url = _listing_url(raw)
    description = raw.get("description") or raw.get("excerpt")
    if isinstance(description, str):
        description = description.strip() or None
    else:
        description = None
    if not url or not description:
        return None
    restrictions = raw.get("locationRestrictions")
    location, country = _compact_location(restrictions)
    seniority_raw = raw.get("seniority")
    seniority_value = (
        seniority_raw[0] if isinstance(seniority_raw, list) and seniority_raw else seniority_raw
    )
    seniority = as_text(seniority_value)
    employment = raw.get("employmentType")
    contract = as_text(employment[0] if isinstance(employment, list) and employment else employment)
    return NormalizedJobListing(
        source_name="himalayas",
        external_id=as_text(raw.get("guid")) or url,
        url=url,
        title=as_text(raw.get("title")),
        company_name=as_text(raw.get("companyName")),
        location_text=location or "Remote",
        country=country,
        work_arrangement="remote",
        contract_type=contract,
        seniority=seniority,
        salary_min=as_int(raw.get("minSalary")),
        salary_max=as_int(raw.get("maxSalary")),
        salary_currency=as_text(raw.get("currency")),
        salary_period=as_text(raw.get("salaryPeriod")),
        description=description,
        published_at=parse_datetime(raw.get("pubDate")),
        fetched_at=fetched_at,
        metadata={
            "attribution": HIMALAYAS_ATTRIBUTION,
            "attribution_url": url,
            "location_restrictions": restrictions,
            "categories": raw.get("categories"),
            "permitted_method": "official_api",
            "api_endpoint": HIMALAYAS_SEARCH_URL,
        },
    )


class HimalayasConnector:
    source_name = "Himalayas"
    source_type = "api"
    connector_key = "himalayas"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        max_pages = configuration.get("max_pages", DEFAULT_MAX_PAGES)
        try:
            max_pages = max(1, min(int(max_pages), MAX_PAGES))
        except (TypeError, ValueError) as exc:
            raise ConnectorError(
                "INVALID_CONFIGURATION", "Himalayas max_pages must be an integer."
            ) from exc

        search = search_config(configuration)
        role = as_text(search.get("role"))
        locations = [str(item) for item in (search.get("locations") or []) if str(item).strip()]
        countries = [
            COUNTRY_QUERY[code] for code in search_countries(locations) if code in COUNTRY_QUERY
        ]
        if not countries:
            countries = [None]  # type: ignore[list-item]

        fetched_at = now()
        listings: list[NormalizedJobListing] = []
        errors: list[str] = []
        pages_fetched = 0
        seen: set[str] = set()

        for country in countries:
            for page in range(1, max_pages + 1):
                params: dict[str, str | int] = {"limit": 20, "page": page, "sort": "recent"}
                if role:
                    params["q"] = role
                if country:
                    params["country"] = country
                url = f"{HIMALAYAS_SEARCH_URL}?{urlencode(params)}"
                try:
                    payload = fetch_json(
                        url, allowed_hosts=HIMALAYAS_ALLOWED_HOSTS, client=self._client
                    )
                except ConnectorError as exc:
                    errors.append(
                        f"Himalayas country {country or 'any'} page {page} failed: {exc.message}"
                    )
                    break
                pages_fetched += 1
                if not isinstance(payload, dict):
                    raise ConnectorError(
                        "INVALID_PAYLOAD", "Himalayas returned an unexpected payload."
                    )
                jobs = payload.get("jobs") or []
                if not isinstance(jobs, list):
                    raise ConnectorError(
                        "INVALID_PAYLOAD", "Himalayas jobs payload was not a list."
                    )
                if not jobs:
                    break
                for raw in jobs:
                    if not isinstance(raw, dict):
                        errors.append("Skipped a Himalayas listing that was not an object.")
                        continue
                    listing = map_himalayas_job(raw, fetched_at=fetched_at)
                    if listing is None:
                        errors.append("Skipped a Himalayas listing missing a URL or description.")
                        continue
                    key = listing.external_id or listing.url or ""
                    if key in seen:
                        continue
                    seen.add(key)
                    listings.append(listing)

        return ConnectorFetchResult(listings=listings, pages_fetched=pages_fetched, errors=errors)

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        result = self.fetch_jobs({**configuration, "search": {"role": external_id}, "max_pages": 1})
        for listing in result.listings:
            if listing.external_id == external_id:
                return listing
        return None
