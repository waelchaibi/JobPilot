from datetime import UTC, datetime
from typing import Any

from app.modules.sources.protocol import (
    ConnectorError,
    ConnectorFetchResult,
    NormalizedJobListing,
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
        listings = [_listing(item, "fixture_success") for item in FIXTURE_SUCCESS_LISTINGS]
        return ConnectorFetchResult(listings=listings, pages_fetched=1)

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None:
        for item in FIXTURE_SUCCESS_LISTINGS:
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
