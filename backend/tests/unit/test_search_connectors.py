from datetime import UTC, datetime

import httpx
import pytest

from app.modules.sources.connectors.arbeitnow import ArbeitnowConnector, map_arbeitnow_job
from app.modules.sources.connectors.himalayas import HimalayasConnector, map_himalayas_job
from app.modules.sources.connectors.jobicy import JobicyConnector
from app.modules.sources.connectors.remoteok import RemoteOkConnector, map_remoteok_job
from app.modules.sources.connectors.remotive import RemotiveConnector, map_remotive_job
from app.modules.sources.protocol import ConnectorError


def test_jobicy_search_maps_luxembourg_to_europe_and_keeps_attribution() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 9,
                        "url": "https://jobicy.com/jobs/9-ai-engineer",
                        "jobTitle": "AI Engineer",
                        "companyName": "Example",
                        "jobGeo": "France",
                        "jobDescription": "Original Jobicy description",
                        "jobLevel": "Junior",
                    }
                ],
                "hasMore": False,
            },
        )

    connector = JobicyConnector(client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = connector.fetch_jobs(
        {"search": {"role": "AI Engineer", "locations": ["France", "Luxembourg"]}}
    )
    assert any("geo=france" in url for url in seen)
    assert any("geo=europe" in url for url in seen)
    assert all("geo=luxembourg" not in url for url in seen)
    assert result.listings[0].metadata["attribution"] == "Jobicy"
    assert result.listings[0].seniority == "Junior"


def test_arbeitnow_connector_filters_role_and_location() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "www.arbeitnow.com"
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "slug": "ai-paris",
                        "url": "https://www.arbeitnow.com/jobs/ai-paris",
                        "title": "Junior AI Engineer",
                        "company_name": "Paris Labs",
                        "location": "Paris",
                        "description": "Build machine learning systems.",
                        "remote": False,
                        "job_types": ["berufseinstieg"],
                    },
                    {
                        "slug": "sales-berlin",
                        "url": "https://www.arbeitnow.com/jobs/sales-berlin",
                        "title": "Sales Manager",
                        "company_name": "Berlin Sales",
                        "location": "Berlin",
                        "description": "Sell software.",
                        "remote": False,
                    },
                ],
                "links": {},
            },
        )

    connector = ArbeitnowConnector(client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = connector.fetch_jobs(
        {"search": {"role": "AI Engineer", "locations": ["France"]}, "max_pages": 1}
    )
    assert [item.title for item in result.listings] == ["Junior AI Engineer"]
    listing = map_arbeitnow_job(
        {
            "slug": "ai-paris",
            "url": "https://www.arbeitnow.com/jobs/ai-paris",
            "title": "Junior AI Engineer",
            "description": "Original text",
            "location": "Paris",
        },
        fetched_at=datetime.now(UTC),
    )
    assert listing is not None
    assert listing.country == "FR"
    assert listing.salary_min is None


def test_himalayas_search_queries_each_country() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "guid": "https://himalayas.app/jobs/example",
                        "title": "AI Engineer",
                        "companyName": "Remote Co",
                        "description": "Original Himalayas description",
                        "locationRestrictions": ["France"],
                    }
                ]
            },
        )

    connector = HimalayasConnector(client=httpx.Client(transport=httpx.MockTransport(handler)))
    result = connector.fetch_jobs(
        {"search": {"role": "AI Engineer", "locations": ["France", "Luxembourg"]}, "max_pages": 1}
    )
    assert any("country=FR" in url for url in seen)
    assert any("country=LU" in url for url in seen)
    assert result.listings[0].work_arrangement == "remote"
    mapped = map_himalayas_job(
        {
            "guid": "https://himalayas.app/jobs/example",
            "title": "AI Engineer",
            "description": "Original Himalayas description",
        },
        fetched_at=datetime.now(UTC),
    )
    assert mapped is not None
    assert mapped.salary_min is None
    long_restrictions = [f"Country {index}" for index in range(40)] + ["France", "Luxembourg"]
    compacted = map_himalayas_job(
        {
            "guid": "https://himalayas.app/jobs/long-location",
            "title": "AI Engineer",
            "description": "Original Himalayas description",
            "locationRestrictions": long_restrictions,
        },
        fetched_at=datetime.now(UTC),
    )
    assert compacted is not None
    assert compacted.location_text is not None
    assert len(compacted.location_text) <= 255
    assert "France" in compacted.location_text
    assert "Luxembourg" in compacted.location_text
    assert compacted.country is None


def test_remotive_and_remoteok_filter_by_role() -> None:
    def remotive_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 1,
                        "url": "https://remotive.com/remote-jobs/ai-engineer",
                        "title": "AI Engineer",
                        "company_name": "Remotive Co",
                        "candidate_required_location": "Europe",
                        "description": "Original Remotive description",
                    },
                    {
                        "id": 2,
                        "url": "https://remotive.com/remote-jobs/writer",
                        "title": "Content Writer",
                        "company_name": "Words",
                        "candidate_required_location": "Worldwide",
                        "description": "Write articles.",
                    },
                ]
            },
        )

    remotive = RemotiveConnector(
        client=httpx.Client(transport=httpx.MockTransport(remotive_handler))
    )
    remotive_result = remotive.fetch_jobs(
        {"search": {"role": "AI Engineer", "locations": ["France"]}}
    )
    assert [item.title for item in remotive_result.listings] == ["AI Engineer"]
    mapped = map_remotive_job(
        {
            "id": 1,
            "url": "https://remotive.com/remote-jobs/ai-engineer",
            "title": "AI Engineer",
            "description": "Original Remotive description",
        },
        fetched_at=datetime.now(UTC),
    )
    assert mapped is not None
    assert mapped.seniority is None

    def remoteok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {"legal": "attribution"},
                {
                    "id": 11,
                    "url": "https://remoteok.com/remote-jobs/11",
                    "position": "AI Engineer",
                    "company": "Remote OK Co",
                    "location": "Europe",
                    "description": "Original Remote OK description",
                },
                {
                    "id": 12,
                    "url": "https://remoteok.com/remote-jobs/12",
                    "position": "Accountant",
                    "company": "Books",
                    "location": "Europe",
                    "description": "Reconcile accounts.",
                },
            ],
        )

    remoteok = RemoteOkConnector(
        client=httpx.Client(transport=httpx.MockTransport(remoteok_handler))
    )
    remoteok_result = remoteok.fetch_jobs(
        {"search": {"role": "AI Engineer", "locations": ["Luxembourg"]}}
    )
    assert [item.title for item in remoteok_result.listings] == ["AI Engineer"]
    mapped_ok = map_remoteok_job(
        {
            "id": 11,
            "url": "https://remoteok.com/remote-jobs/11",
            "position": "AI Engineer",
            "description": "Original Remote OK description",
        },
        fetched_at=datetime.now(UTC),
    )
    assert mapped_ok is not None
    assert mapped_ok.contract_type is None


def test_connector_http_failure_is_isolated_as_connector_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "unavailable"})

    connector = RemotiveConnector(client=httpx.Client(transport=httpx.MockTransport(handler)))
    with pytest.raises(ConnectorError):
        connector.fetch_jobs({"search": {"role": "AI Engineer"}})
