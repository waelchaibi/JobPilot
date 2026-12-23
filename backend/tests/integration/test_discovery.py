from sqlalchemy import func, select

from app.core.db import SessionLocal
from app.modules.jobs.models import Job
from app.modules.sources.discovery import discover_enabled_sources
from app.modules.sources.models import JobSource


def _source_by_name(name: str) -> JobSource:
    db = SessionLocal()
    try:
        source = db.query(JobSource).filter(JobSource.name == name).one()
        db.expunge(source)
        return source
    finally:
        db.close()


def _set_enabled(client, name: str, enabled: bool) -> dict:
    source = _source_by_name(name)
    response = client.patch(f"/api/v1/sources/{source.id}", json={"enabled": enabled})
    assert response.status_code == 200
    return response.json()


def test_sources_are_listed_under_api_v1(client) -> None:
    response = client.get("/api/v1/sources")
    assert response.status_code == 200
    names = {item["name"] for item in response.json()["items"]}
    assert {"Manual import", "Jobicy", "Fixture success", "Fixture failure"} <= names
    jobicy = next(item for item in response.json()["items"] if item["name"] == "Jobicy")
    assert jobicy["enabled"] is False
    assert jobicy["configuration"]["connector"] == "jobicy"
    assert jobicy["configuration"]["permitted_method"] == "official_api"


def test_scheduled_discovery_stores_jobs_and_records_fetch_run(client) -> None:
    _set_enabled(client, "Jobicy", False)
    _set_enabled(client, "Fixture success", True)
    _set_enabled(client, "Fixture failure", False)

    run_ids = discover_enabled_sources(trigger_type="scheduled", respect_interval=False)
    assert len(run_ids) == 1

    jobs = client.get("/api/v1/jobs")
    assert jobs.status_code == 200
    assert jobs.json()["total"] == 2
    titles = {item["title"] for item in jobs.json()["items"]}
    assert titles == {"Junior Data Engineer", "Analytics Engineer"}

    detail = client.get(f"/api/v1/jobs/{jobs.json()['items'][0]['id']}")
    assert detail.json()["original_description"]
    assert detail.json()["source_metadata"]["untrusted"] is True
    assert detail.json()["source_metadata"]["import_method"] == "connector"

    runs = client.get("/api/v1/sources/fetch-runs")
    assert runs.status_code == 200
    assert runs.json()["total"] == 1
    run = runs.json()["items"][0]
    assert run["status"] == "succeeded"
    assert run["trigger_type"] == "scheduled"
    assert run["created_count"] == 2
    assert run["fetched_count"] == 2

    source = client.get(f"/api/v1/sources/{run['source_id']}")
    assert source.json()["last_success_at"] is not None


def test_discovery_rerun_is_idempotent(client) -> None:
    _set_enabled(client, "Jobicy", False)
    _set_enabled(client, "Fixture success", True)

    first = discover_enabled_sources(trigger_type="manual", respect_interval=False)
    second = discover_enabled_sources(trigger_type="manual", respect_interval=False)
    assert first and second

    jobs = client.get("/api/v1/jobs")
    assert jobs.json()["total"] == 2

    db = SessionLocal()
    try:
        hashes = list(db.scalars(select(Job.description_hash)))
        originals = list(db.scalars(select(Job.original_description)))
        count = db.scalar(select(func.count()).select_from(Job))
    finally:
        db.close()
    assert count == 2
    assert len(set(hashes)) == 2
    assert all(originals)

    runs = client.get("/api/v1/sources/fetch-runs")
    succeeded = [item for item in runs.json()["items"] if item["status"] == "succeeded"]
    assert len(succeeded) == 2
    latest = succeeded[0]
    assert latest["created_count"] == 0
    assert latest["updated_count"] == 2


def test_connector_failure_does_not_stop_other_connectors(client) -> None:
    _set_enabled(client, "Jobicy", False)
    _set_enabled(client, "Fixture success", True)
    _set_enabled(client, "Fixture failure", True)

    discover_enabled_sources(trigger_type="scheduled", respect_interval=False)

    jobs = client.get("/api/v1/jobs")
    assert jobs.json()["total"] == 2

    runs = client.get("/api/v1/sources/fetch-runs")
    by_status = {item["status"] for item in runs.json()["items"]}
    assert "succeeded" in by_status
    assert "failed" in by_status
    failed = next(item for item in runs.json()["items"] if item["status"] == "failed")
    assert failed["error_code"] == "FIXTURE_CONNECTOR_FAILED"
    succeeded = next(item for item in runs.json()["items"] if item["status"] == "succeeded")
    assert succeeded["created_count"] == 2


def test_manual_discover_endpoint_returns_accepted(client) -> None:
    _set_enabled(client, "Jobicy", False)
    _set_enabled(client, "Fixture success", True)
    response = client.post("/api/v1/sources/discover")
    assert response.status_code == 202
    body = response.json()
    assert body["status"] in {"queued", "succeeded"}
    assert body["trigger_type"] == "manual"
    jobs = client.get("/api/v1/jobs")
    assert jobs.json()["total"] == 2


def test_disabled_source_is_not_fetched(client) -> None:
    _set_enabled(client, "Jobicy", False)
    _set_enabled(client, "Fixture success", False)
    _set_enabled(client, "Fixture failure", False)
    run_ids = discover_enabled_sources(trigger_type="scheduled", respect_interval=False)
    assert run_ids == []
    assert client.get("/api/v1/jobs").json()["total"] == 0
