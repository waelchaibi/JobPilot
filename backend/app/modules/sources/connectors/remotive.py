from typing import Any
from urllib.parse import urlencode

import httpx

from app.modules.search.filters import role_matches_text
from app.modules.search.locations import infer_country, location_matches
from app.modules.search.normalize import plain_text
from app.modules.sources.connectors.common import as_text, now, parse_datetime, search_config
from app.modules.sources.http import fetch_json
from app.modules.sources.protocol import ConnectorError, ConnectorFetchResult, NormalizedJobListing

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"
REMOTIVE_ALLOWED_HOSTS = {"remotive.com", "www.remotive.com"}
REMOTIVE_ATTRIBUTION = "Remotive"


def map_remotive_job(raw: dict[str, Any], *, fetched_at) -> NormalizedJobListing | None:
    url = as_text(raw.get("url"))
    description = raw.get("description")
    if isinstance(description, str):
        description = description.strip() or None
    else:
        description = None
    if not url or not description:
        return None
    location = as_text(raw.get("candidate_required_location"))
    job_type = as_text(raw.get("job_type"))
    return NormalizedJobListing(
        source_name="remotive",
        external_id=as_text(raw.get("id")),
        url=url,
        title=as_text(raw.get("title")),
        company_name=as_text(raw.get("company_name")),
        location_text=location,
        country=infer_country(location),
        work_arrangement="remote",
        contract_type=job_type,
        description=description,
        published_at=parse_datetime(raw.get("publication_date")),
        fetched_at=fetched_at,
        metadata={
            "attribution": REMOTIVE_ATTRIBUTION,
            "attribution_url": url,
            "category": raw.get("category"),
            "salary_text": as_text(raw.get("salary")),
            "permitted_method": "official_api",
            "api_endpoint": REMOTIVE_API_URL,
        },
    )


class RemotiveConnector:
    source_name = "Remotive"
    source_type = "api"
    connector_key = "remotive"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        search = search_config(configuration)
        params: dict[str, str | int] = {"limit": int(configuration.get("count") or 50)}
        role = as_text(search.get("role"))
        if role:
            params["search"] = role
        url = f"{REMOTIVE_API_URL}?{urlencode(params)}"
        payload = fetch_json(url, allowed_hosts=REMOTIVE_ALLOWED_HOSTS, client=self._client)
        if not isinstance(payload, dict):
            raise ConnectorError("INVALID_PAYLOAD", "Remotive returned an unexpected payload.")
        jobs = payload.get("jobs") or []
        if not isinstance(jobs, list):
            raise ConnectorError("INVALID_PAYLOAD", "Remotive jobs payload was not a list.")
        locations = [str(item) for item in (search.get("locations") or []) if str(item).strip()]
        fetched_at = now()
        listings: list[NormalizedJobListing] = []
        errors: list[str] = []
        for raw in jobs:
            if not isinstance(raw, dict):
                errors.append("Skipped a Remotive listing that was not an object.")
                continue
            listing = map_remotive_job(raw, fetched_at=fetched_at)
            if listing is None:
                errors.append("Skipped a Remotive listing missing a URL or description.")
                continue
            role_text = listing.title or plain_text(listing.description)
            if not role_matches_text(role_text, role):
                continue
            if locations and not location_matches(
                requested=locations,
                location_text=listing.location_text,
                country=listing.country,
                work_arrangement=listing.work_arrangement,
            ):
                continue
            listings.append(listing)
        return ConnectorFetchResult(listings=listings, pages_fetched=1, errors=errors)

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        result = self.fetch_jobs({**configuration, "search": {}})
        for listing in result.listings:
            if listing.external_id == external_id:
                return listing
        return None
