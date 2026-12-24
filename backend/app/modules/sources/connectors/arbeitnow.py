from typing import Any
from urllib.parse import urlencode

import httpx

from app.modules.search.filters import role_matches_text
from app.modules.search.locations import infer_country, location_matches
from app.modules.search.normalize import plain_text
from app.modules.sources.connectors.common import as_text, now, parse_datetime, search_config
from app.modules.sources.http import fetch_json
from app.modules.sources.protocol import ConnectorError, ConnectorFetchResult, NormalizedJobListing

ARBEITNOW_API_URL = "https://www.arbeitnow.com/api/job-board-api"
ARBEITNOW_ALLOWED_HOSTS = {"www.arbeitnow.com", "arbeitnow.com"}
ARBEITNOW_ATTRIBUTION = "Arbeitnow"
DEFAULT_MAX_PAGES = 6
MAX_PAGES = 10


def map_arbeitnow_job(raw: dict[str, Any], *, fetched_at) -> NormalizedJobListing | None:
    url = as_text(raw.get("url"))
    description = raw.get("description")
    if isinstance(description, str):
        description = description.strip() or None
    else:
        description = None
    if not url or not description:
        return None
    location = as_text(raw.get("location"))
    job_types = raw.get("job_types") if isinstance(raw.get("job_types"), list) else []
    contract = None
    seniority = None
    joined_types = " ".join(str(item) for item in job_types).lower()
    if "cdi" in joined_types or "unbefristet" in joined_types or "permanent" in joined_types:
        contract = "cdi"
    if "intern" in joined_types or "stage" in joined_types or "praktikum" in joined_types:
        seniority = "intern"
    if "berufseinstieg" in joined_types:
        seniority = seniority or "entry-level"
    remote = raw.get("remote")
    return NormalizedJobListing(
        source_name="arbeitnow",
        external_id=as_text(raw.get("slug")),
        url=url,
        title=as_text(raw.get("title")),
        company_name=as_text(raw.get("company_name")),
        location_text=location,
        country=infer_country(location),
        work_arrangement="remote" if remote is True else ("on-site" if remote is False else None),
        contract_type=contract,
        seniority=seniority,
        description=description,
        published_at=parse_datetime(raw.get("created_at")),
        fetched_at=fetched_at,
        metadata={
            "attribution": ARBEITNOW_ATTRIBUTION,
            "attribution_url": url,
            "tags": raw.get("tags"),
            "job_types": job_types,
            "remote": remote,
            "permitted_method": "official_api",
            "api_endpoint": ARBEITNOW_API_URL,
        },
    )


class ArbeitnowConnector:
    source_name = "Arbeitnow"
    source_type = "api"
    connector_key = "arbeitnow"

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        max_pages = configuration.get("max_pages", DEFAULT_MAX_PAGES)
        try:
            max_pages = max(1, min(int(max_pages), MAX_PAGES))
        except (TypeError, ValueError) as exc:
            raise ConnectorError(
                "INVALID_CONFIGURATION", "Arbeitnow max_pages must be an integer."
            ) from exc

        search = search_config(configuration)
        locations = [str(item) for item in (search.get("locations") or []) if str(item).strip()]
        role = as_text(search.get("role"))
        fetched_at = now()
        listings: list[NormalizedJobListing] = []
        errors: list[str] = []
        pages_fetched = 0
        seen: set[str] = set()
        filter_stats = {
            "raw_items": 0,
            "skipped_incomplete": 0,
            "skipped_location": 0,
            "skipped_role": 0,
            "skipped_duplicate": 0,
        }
        radius_km = search.get("radius_km")

        for page in range(1, max_pages + 1):
            url = f"{ARBEITNOW_API_URL}?{urlencode({'page': page})}"
            try:
                payload = fetch_json(
                    url, allowed_hosts=ARBEITNOW_ALLOWED_HOSTS, client=self._client
                )
            except ConnectorError as exc:
                errors.append(f"Arbeitnow page {page} failed: {exc.message}")
                break
            pages_fetched += 1
            if not isinstance(payload, dict):
                raise ConnectorError("INVALID_PAYLOAD", "Arbeitnow returned an unexpected payload.")
            jobs = payload.get("data") or []
            if not isinstance(jobs, list):
                raise ConnectorError("INVALID_PAYLOAD", "Arbeitnow jobs payload was not a list.")
            for raw in jobs:
                if not isinstance(raw, dict):
                    errors.append("Skipped an Arbeitnow listing that was not an object.")
                    continue
                filter_stats["raw_items"] += 1
                listing = map_arbeitnow_job(raw, fetched_at=fetched_at)
                if listing is None:
                    filter_stats["skipped_incomplete"] += 1
                    continue
                if locations and not location_matches(
                    requested=locations,
                    location_text=listing.location_text,
                    country=listing.country,
                    work_arrangement=listing.work_arrangement,
                    radius_km=radius_km,
                ):
                    filter_stats["skipped_location"] += 1
                    continue
                role_text = listing.title or plain_text(listing.description)
                if role and not role_matches_text(role_text, role):
                    filter_stats["skipped_role"] += 1
                    continue
                key = listing.external_id or listing.url or ""
                if key in seen:
                    filter_stats["skipped_duplicate"] += 1
                    continue
                seen.add(key)
                listings.append(listing)
            next_link = (payload.get("links") or {}).get("next")
            if not next_link:
                break

        if filter_stats["raw_items"] and not listings:
            errors.append(
                "Arbeitnow connector filter: "
                f"raw={filter_stats['raw_items']}, "
                f"location={filter_stats['skipped_location']}, "
                f"role={filter_stats['skipped_role']}, "
                f"incomplete={filter_stats['skipped_incomplete']}."
            )
        return ConnectorFetchResult(
            listings=listings,
            pages_fetched=pages_fetched,
            errors=errors,
            raw_items_seen=filter_stats["raw_items"],
            filter_stats=filter_stats,
        )

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        result = self.fetch_jobs({**configuration, "max_pages": 1, "search": {}})
        for listing in result.listings:
            if listing.external_id == external_id:
                return listing
        return None
