from uuid import UUID

from sqlalchemy import select

from app.core.db import SessionLocal
from app.modules.jobs.models import Job, JobProvenance
from app.modules.search.models import MarketReport, SearchRun
from app.modules.search.orchestrator import execute_search_run, run_due_saved_searches
from app.modules.sources.models import JobSource


def _source_by_name(name: str) -> JobSource:
    db = SessionLocal()
    try:
        source = db.query(JobSource).filter(JobSource.name == name).one()
        db.expunge(source)
        return source
    finally:
        db.close()


def _set_enabled(client, name: str, enabled: bool) -> None:
    source = _source_by_name(name)
    response = client.patch(f"/api/v1/sources/{source.id}", json={"enabled": enabled})
    assert response.status_code == 200


def test_search_requires_role_and_location(client) -> None:
    missing_role = client.post("/api/v1/searches", json={"locations": ["France"]})
    missing_location = client.post(
        "/api/v1/searches", json={"role": "AI Engineer", "locations": []}
    )
    assert missing_role.status_code == 422
    assert missing_location.status_code == 422


def test_search_run_deduplicates_ranks_and_writes_a_market_report(client) -> None:
    _set_enabled(client, "Fixture success", True)
    _set_enabled(client, "Fixture failure", True)
    client.post("/api/v1/profile/skills", json={"name": "Python"})
    client.patch("/api/v1/profile", json={"location": "Paris, France"})

    accepted = client.post(
        "/api/v1/searches",
        json={
            "role": "AI Engineer",
            "locations": ["France", "Luxembourg"],
            "experience_levels": ["Junior", "Graduate"],
            "save": True,
            "cadence": "daily",
        },
    )
    assert accepted.status_code == 202
    run_id = accepted.json()["run_id"]

    run = client.get(f"/api/v1/searches/{run_id}")
    assert run.status_code == 200
    body = run.json()
    assert body["status"] in {"succeeded", "partial"}
    assert body["stage"] in {"completed", "partial"}
    assert body["discovered_count"] >= 3
    assert body["duplicate_count"] >= 1
    assert body["analyzed_count"] >= 1
    assert body["scored_count"] >= 1
    statuses = {item["status"] for item in body["sources"]}
    assert "succeeded" in statuses
    assert "failed" in statuses

    results = client.get(f"/api/v1/searches/{run_id}/results")
    assert results.status_code == 200
    payload = results.json()
    assert payload["score_is_hiring_probability"] is False
    assert payload["total"] >= 1
    first = payload["items"][0]
    assert first["match_id"]
    assert first["score_disclaimer"]
    assert first["junior_priority"] is True
    match = client.get(f"/api/v1/matches/{first['match_id']}")
    assert match.status_code == 200
    assert match.json()["score_is_hiring_probability"] is False
    assert match.json()["strengths"] or match.json()["unknowns"]

    report = client.get(f"/api/v1/searches/{run_id}/market-report")
    assert report.status_code == 200
    market = report.json()["payload"]
    assert market["coverage"]["sources_queried"] >= 2
    assert market["observed"]["result_count"] == payload["total"]
    assert market["observed"]["analyzed_count"] >= 1
    assert market["candidate_insights"]
    assert market["estimates"][0]["label"] == "estimate"
    assert market["recommendations"]
    assert "not hiring advice" in market["recommendation_disclaimer"]

    history = client.get("/api/v1/searches")
    assert history.status_code == 200
    assert history.json()["total"] >= 1
    saved = client.get("/api/v1/searches/saved")
    assert saved.status_code == 200
    assert saved.json()["total"] == 1
    assert saved.json()["items"][0]["cadence"] == "daily"

    db = SessionLocal()
    try:
        jobs = list(db.scalars(select(Job)))
        paris = [job for job in jobs if job.title == "Junior AI Engineer"]
        assert len(paris) == 1
        provenance = list(
            db.scalars(select(JobProvenance).where(JobProvenance.job_id == paris[0].id))
        )
        assert len(provenance) >= 2
        stored = db.get(SearchRun, run_id)
        assert stored is not None
        assert db.scalar(select(MarketReport).where(MarketReport.search_run_id == stored.id))
    finally:
        db.close()


def test_search_reuses_listings_inside_the_source_rate_limit(client) -> None:
    _set_enabled(client, "Fixture success", True)
    first = client.post(
        "/api/v1/searches",
        json={"role": "AI Engineer", "locations": ["France"], "save": False},
    )
    assert first.status_code == 202
    first_run = client.get(f"/api/v1/searches/{first.json()['run_id']}").json()
    assert first_run["result_count"] >= 1

    source = _source_by_name("Fixture success")
    patched = client.patch(
        f"/api/v1/sources/{source.id}",
        json={"configuration": {"connector": "fixture_success", "min_interval_seconds": 3600}},
    )
    assert patched.status_code == 200

    second = client.post(
        "/api/v1/searches",
        json={"role": "AI Engineer", "locations": ["France"], "save": False},
    )
    assert second.status_code == 202
    second_run = client.get(f"/api/v1/searches/{second.json()['run_id']}").json()
    assert second_run["status"] in {"succeeded", "partial"}
    assert second_run["result_count"] >= 1
    fixture_row = next(
        item for item in second_run["sources"] if item["attribution"] == "Fixture success"
    )
    assert fixture_row["status"] in {"succeeded", "reused"}
    assert fixture_row["error_code"] == "RATE_LIMITED"
    assert fixture_row["fetched_count"] == 0


def test_search_does_not_reprocess_an_unchanged_job(client) -> None:
    _set_enabled(client, "Fixture success", True)
    first = client.post(
        "/api/v1/searches",
        json={"role": "AI Engineer", "locations": ["France"], "save": False},
    )
    second = client.post(
        "/api/v1/searches",
        json={"role": "AI Engineer", "locations": ["France"], "save": False},
    )
    assert first.status_code == 202
    assert second.status_code == 202
    jobs = client.get("/api/v1/jobs")
    titles = [
        item["title"] for item in jobs.json()["items"] if "AI Engineer" in (item["title"] or "")
    ]
    assert titles.count("Junior AI Engineer") == 1


def test_saved_search_can_be_patched_and_scheduled(client) -> None:
    _set_enabled(client, "Fixture success", True)
    created = client.post(
        "/api/v1/searches",
        json={
            "role": "AI Engineer",
            "locations": ["Luxembourg"],
            "save": True,
            "cadence": "weekly",
        },
    )
    assert created.status_code == 202
    saved = client.get("/api/v1/searches/saved").json()["items"][0]
    patched = client.patch(
        f"/api/v1/searches/saved/{saved['id']}",
        json={"cadence": "daily", "notify_in_app": False},
    )
    assert patched.status_code == 200
    assert patched.json()["cadence"] == "daily"
    prefs = client.patch(
        "/api/v1/searches/notification-preferences",
        json={"in_app_on_search_complete": False, "in_app_on_recurring_search": True},
    )
    assert prefs.status_code == 200
    assert prefs.json()["in_app_on_search_complete"] is False
    db = SessionLocal()
    try:
        from app.modules.search.models import SavedSearch

        stored = db.get(SavedSearch, UUID(saved["id"]))
        assert stored is not None
        stored.last_run_at = None
        db.commit()
    finally:
        db.close()
    due = run_due_saved_searches()
    assert due["started"] >= 1


def test_execute_search_run_is_idempotent_for_a_finished_run(client) -> None:
    _set_enabled(client, "Fixture success", True)
    accepted = client.post(
        "/api/v1/searches",
        json={"role": "AI Engineer", "locations": ["France"], "save": False},
    )
    run_id = accepted.json()["run_id"]
    first = client.get(f"/api/v1/searches/{run_id}").json()
    again = execute_search_run(UUID(first["id"]))
    assert again is not None
    assert again.status == first["status"]
    results = client.get(f"/api/v1/searches/{run_id}/results").json()
    assert results["total"] == first["result_count"]
