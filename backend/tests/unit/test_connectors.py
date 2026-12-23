from datetime import UTC, datetime

import httpx
import pytest

from app.modules.sources.connectors.fixture import FixtureFailureConnector, FixtureSuccessConnector
from app.modules.sources.connectors.jobicy import JobicyConnector, map_jobicy_job
from app.modules.sources.http import _is_blocked_address
from app.modules.sources.protocol import ConnectorError
from app.modules.sources.registry import get_connector, list_connector_keys

JOBICY_JOB = {
    "id": 170490,
    "url": "https://jobicy.com/jobs/170490-senior-solutions-engineer-france-remote",
    "jobSlug": "170490-senior-solutions-engineer-france-remote",
    "jobTitle": "Senior Solutions Engineer | France | Remote",
    "companyName": "Grafana Labs",
    "jobGeo": "France",
    "jobDescription": "<p>Original Jobicy description</p>",
    "pubDate": "2026-12-22T11:25:42+00:00",
    "salaryMin": 127000,
    "salaryMax": 150000,
    "salaryCurrency": "EUR",
    "salaryPeriod": "yearly",
    "jobLevel": "Senior",
    "jobType": ["Full-Time"],
}


def test_registry_includes_permitted_and_fixture_connectors() -> None:
    keys = list_connector_keys()
    assert "jobicy" in keys
    assert "arbeitnow" in keys
    assert "himalayas" in keys
    assert "remotive" in keys
    assert "remoteok" in keys
    assert "fixture_success" in keys
    assert "fixture_failure" in keys
    assert get_connector("missing") is None


def test_map_jobicy_job_preserves_original_description_and_attribution() -> None:
    listing = map_jobicy_job(JOBICY_JOB, fetched_at=datetime.now(UTC))
    assert listing is not None
    assert listing.description == "<p>Original Jobicy description</p>"
    assert listing.external_id == "170490"
    assert listing.country == "FR"
    assert listing.work_arrangement == "remote"
    assert listing.contract_type is None
    assert listing.seniority == "Senior"
    assert listing.salary_min == 127000
    assert listing.metadata["attribution"] == "Jobicy"
    assert listing.metadata["permitted_method"] == "official_api"


def test_map_jobicy_job_does_not_invent_missing_fields() -> None:
    listing = map_jobicy_job(
        {
            "id": 1,
            "url": "https://jobicy.com/jobs/1-example",
            "jobDescription": "Original text",
            "jobGeo": "EMEA,  Argentina",
        },
        fetched_at=datetime.now(UTC),
    )
    assert listing is not None
    assert listing.title is None
    assert listing.company_name is None
    assert listing.country is None
    assert listing.salary_min is None
    assert listing.published_at is None


def test_jobicy_connector_maps_api_payload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "jobicy.com"
        return httpx.Response(
            200,
            json={"jobs": [JOBICY_JOB], "hasMore": False, "nextCursor": None},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    connector = JobicyConnector(client=client)
    result = connector.fetch_jobs({"geos": ["france"], "count": 1, "max_pages": 1})
    assert result.pages_fetched == 1
    assert len(result.listings) == 1
    assert result.listings[0].company_name == "Grafana Labs"


def test_jobicy_connector_keeps_listings_when_one_geo_fails() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params.get("geo") == "not-a-geo":
            return httpx.Response(400, json={"success": False, "error": "Invalid geo"})
        return httpx.Response(
            200,
            json={"jobs": [JOBICY_JOB], "hasMore": False, "nextCursor": None},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    connector = JobicyConnector(client=client)
    result = connector.fetch_jobs({"geos": ["france", "not-a-geo"], "count": 1, "max_pages": 1})
    assert len(result.listings) == 1
    assert result.errors
    assert "not-a-geo" in result.errors[0]


def test_fixture_success_connector_returns_listings() -> None:
    result = FixtureSuccessConnector().fetch_jobs({})
    assert len(result.listings) == 2
    assert result.listings[0].description


def test_connector_ssrf_blocks_loopback_and_rfc1918() -> None:
    assert _is_blocked_address("127.0.0.1")
    assert _is_blocked_address("10.0.0.8")
    assert _is_blocked_address("192.168.1.10")
    assert not _is_blocked_address("1.1.1.1")


def test_fixture_failure_connector_raises() -> None:
    with pytest.raises(ConnectorError) as exc:
        FixtureFailureConnector().fetch_jobs({})
    assert exc.value.code == "FIXTURE_CONNECTOR_FAILED"
