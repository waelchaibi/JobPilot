from datetime import UTC, datetime
from typing import Any

from app.modules.sources.protocol import (
    ConnectorError,
    ConnectorFetchResult,
    NormalizedJobListing,
)

FIXTURE_SEARCH_LISTINGS = (
    {
        "external_id": "fixture-success-3",
        "url": "https://jobs.example.test/fixture/success-3",
        "title": "Junior AI Engineer",
        "company_name": "Fixture Intelligence",
        "location_text": "Paris, France",
        "country": "FR",
        "seniority": "junior",
        "description": (
            "Title: Junior AI Engineer\n"
            "Company: Fixture Intelligence\n"
            "Location: Paris, France\n"
            "Python required. Graduate or 0-2 years experience. "
            "This listing is fixture data for connector tests."
        ),
    },
    {
        "external_id": "fixture-success-4",
        "url": "https://jobs.example.test/fixture/success-4",
        "title": "AI Engineer",
        "company_name": "Fixture Intelligence",
        "location_text": "Luxembourg",
        "country": "LU",
        "description": (
            "Title: AI Engineer\n"
            "Company: Fixture Intelligence\n"
            "Location: Luxembourg\n"
            "Python required. This listing is fixture data for connector tests."
        ),
    },
    {
        "external_id": "fixture-dup-ai-paris",
        "url": "https://jobs.example.test/other-board/ai-engineer-paris",
        "title": "Junior AI Engineer",
        "company_name": "Fixture Intelligence",
        "location_text": "Paris, France",
        "country": "FR",
        "seniority": "junior",
        "description": (
            "Title: Junior AI Engineer\n"
            "Company: Fixture Intelligence\n"
            "Location: Paris, France\n"
            "Python required. Graduate or 0-2 years experience. "
            "This listing is fixture data for connector tests."
        ),
    },
)

FIXTURE_SUCCESS_LISTINGS = (
    {
        "external_id": "fixture-success-1",
        "url": "https://jobs.example.test/fixture/success-1",
        "title": "Junior Data Engineer",
        "company_name": "Fixture Analytics",
        "location_text": "Lyon, France",
        "country": "FR",
        "description": (
            "Title: Junior Data Engineer\n"
            "Company: Fixture Analytics\n"
            "Location: Lyon, France\n"
            "Python and SQL required. This listing is fixture data for connector tests."
        ),
    },
    {
        "external_id": "fixture-success-2",
        "url": "https://jobs.example.test/fixture/success-2",
        "title": "Analytics Engineer",
        "company_name": "Fixture Metrics",
        "location_text": "Paris, France",
        "country": "FR",
        "description": (
            "Title: Analytics Engineer\n"
            "Company: Fixture Metrics\n"
            "Location: Paris, France\n"
            "dbt and SQL required. This listing is fixture data for connector tests."
        ),
    },
)


def _listing(raw: dict[str, Any], source_name: str) -> NormalizedJobListing:
    return NormalizedJobListing(
        source_name=source_name,
        external_id=raw["external_id"],
        url=raw["url"],
        title=raw["title"],
        company_name=raw["company_name"],
        location_text=raw["location_text"],
        country=raw["country"],
        seniority=raw.get("seniority"),
        description=raw["description"],
        published_at=None,
        fetched_at=datetime.now(UTC),
        metadata={"permitted_method": "test_fixture", "untrusted": True},
    )


class FixtureSuccessConnector:
    source_name = "Fixture success"
    source_type = "api"
    connector_key = "fixture_success"

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        raw_items = list(FIXTURE_SUCCESS_LISTINGS)
        if configuration.get("search"):
            raw_items.extend(FIXTURE_SEARCH_LISTINGS)
        listings = [_listing(item, "fixture_success") for item in raw_items]
        return ConnectorFetchResult(listings=listings, pages_fetched=1)

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        for item in (*FIXTURE_SUCCESS_LISTINGS, *FIXTURE_SEARCH_LISTINGS):
            if item["external_id"] == external_id:
                return _listing(item, "fixture_success")
        return None


class FixtureFailureConnector:
    source_name = "Fixture failure"
    source_type = "api"
    connector_key = "fixture_failure"

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult:
        raise ConnectorError(
            "FIXTURE_CONNECTOR_FAILED",
            "The test connector failed so isolation can be proven.",
        )

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        raise ConnectorError(
            "FIXTURE_CONNECTOR_FAILED",
            "The test connector failed so isolation can be proven.",
        )
