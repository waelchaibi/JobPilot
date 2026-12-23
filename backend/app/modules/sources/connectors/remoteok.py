from typing import Any

import httpx

from app.modules.search.filters import role_matches_text
from app.modules.search.locations import infer_country, location_matches
from app.modules.search.normalize import plain_text
from app.modules.sources.connectors.common import (
    as_int,
    as_text,
    now,
    parse_datetime,
    search_config,
)
from app.modules.sources.http import fetch_json
from app.modules.sources.protocol import ConnectorError, ConnectorFetchResult, NormalizedJobListing

REMOTEOK_API_URL = "https://remoteok.com/api"
REMOTEOK_ALLOWED_HOSTS = {"remoteok.com", "www.remoteok.com", "remoteok.io"}
REMOTEOK_ATTRIBUTION = "Remote OK"


def map_remoteok_job(raw: dict[str, Any], *, fetched_at) -> NormalizedJobListing | None:
    url = as_text(raw.get("url") or raw.get("apply_url"))
    description = raw.get("description")
    if isinstance(description, str):
        description = description.strip() or None
    else:
        description = None
    if not url or not description:
        return None
    location = as_text(raw.get("location"))
    return NormalizedJobListing(
        source_name="remoteok",
        external_id=as_text(raw.get("id")),
        url=url,
        title=as_text(raw.get("position") or raw.get("title")),
        company_name=as_text(raw.get("company")),
        location_text=location,
        country=infer_country(location),
        work_arrangement="remote",
        salary_min=as_int(raw.get("salary_min")),
        salary_max=as_int(raw.get("salary_max")),
        description=description,
        published_at=parse_datetime(raw.get("date") or raw.get("epoch")),
        fetched_at=fetched_at,
        metadata={
            "attribution": REMOTEOK_ATTRIBUTION,
            "attribution_url": url,
            "tags": raw.get("tags"),
            "permitted_method": "official_api",
            "api_endpoint": REMOTEOK_API_URL,
        },
    )


class RemoteOkConnector:
    source_name = "Remote OK"
    source_type = "api"
    connector_key = "remoteok"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        payload = fetch_json(
            REMOTEOK_API_URL, allowed_hosts=REMOTEOK_ALLOWED_HOSTS, client=self._client
        )
        if not isinstance(payload, list):
            raise ConnectorError("INVALID_PAYLOAD", "Remote OK returned an unexpected payload.")
        search = search_config(configuration)
        role = as_text(search.get("role"))
        locations = [str(item) for item in (search.get("locations") or []) if str(item).strip()]
        fetched_at = now()
        listings: list[NormalizedJobListing] = []
        errors: list[str] = []
        for raw in payload:
            if not isinstance(raw, dict) or not raw.get("id"):
                continue
            listing = map_remoteok_job(raw, fetched_at=fetched_at)
            if listing is None:
                errors.append("Skipped a Remote OK listing missing a URL or description.")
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
