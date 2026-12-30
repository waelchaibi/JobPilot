import os

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import get_settings
from app.evaluation.db import reset_eval_engine
from app.evaluation.isolation import reset_eval_database, snapshot_database
from app.main import app


def test_reset_eval_database_leaves_development_unchanged() -> None:
    development_url = get_settings().database_url
    eval_url = get_settings().eval_database_url
    assert "jobpilot_eval" in eval_url or eval_url.endswith("_eval")
    before = snapshot_database(development_url)
    reset_eval_database()
    after = snapshot_database(development_url)
    assert before == after
    eval_engine = create_engine(eval_url)
    with eval_engine.connect() as connection:
        name = connection.execute(text("SELECT current_database()")).scalar()
        profiles = connection.execute(text("SELECT COUNT(*) FROM candidate_profile")).scalar()
    eval_engine.dispose()
    assert name != before["database"]
    assert int(profiles or 0) == 0


def test_evaluation_dashboard_api_flow() -> None:
    os.environ["LLM_PROVIDER"] = "fixture"
    os.environ["AI_PROVIDER"] = "fixture"
    get_settings.cache_clear()
    reset_eval_engine()
    reset_eval_database()
    with TestClient(app) as client:
        overview = client.get("/api/v1/evaluation/overview")
        assert overview.status_code == 200
        body = overview.json()
        assert body["dataset"]["synthetic_only"] is True
        assert body["p0"]["profile_id"] == "P0"

        profiles = client.get("/api/v1/evaluation/profiles")
        assert profiles.status_code == 200
        assert len(profiles.json()["items"]) >= 8

        jobs = client.get("/api/v1/evaluation/jobs")
        assert jobs.status_code == 200
        first_job = jobs.json()["items"][0]
        assert first_job["not_a_real_opportunity"] is True
        assert "not a real job opportunity" in first_job["fixture_label"].lower()

        started = client.post("/api/v1/evaluation/lab/start")
        assert started.status_code == 200

        profile = client.get("/api/v1/evaluation/profiles/P1")
        assert profile.status_code == 200
        assert profile.json()["ground_truth"]["full_name"] == "Lea Martin"
        pdf = client.get("/api/v1/evaluation/profiles/P1/cv.pdf")
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF")
        preview = client.get("/api/v1/evaluation/profiles/P1/cv.png")
        if preview.status_code == 200:
            assert preview.content.startswith(b"\x89PNG")

        run = client.post("/api/v1/evaluation/runs")
        assert run.status_code == 200
        report = run.json()
        assert report["dataset_version"]
        assert report["matching_engine_version"] == "2.0"
        assert len(report["matches"]) == 8 * 16

        match = client.get(
            "/api/v1/evaluation/matches",
            params={"profile_key": "P1", "job_key": "J01"},
        )
        assert match.status_code == 200
        groups = match.json()["requirement_groups"]
        expected_groups = {
            "matched",
            "related",
            "missing",
            "uncertain",
            "insufficient_evidence",
        }
        assert set(groups) >= expected_groups

        compared = client.post(
            "/api/v1/evaluation/compare",
            json={"job_key": "J01", "profile_keys": ["P1", "P7"]},
        )
        assert compared.status_code == 200
        assert len(compared.json()["candidates"]) == 2

        exported = client.get("/api/v1/evaluation/export")
        assert exported.status_code == 200
        payload = exported.json()
        assert payload["dataset_version"]
        row = payload["results"][0]
        assert row["profile_id"]
        assert row["job_id"]
        assert "score" in row

        metrics = client.get("/api/v1/evaluation/metrics")
        assert metrics.status_code == 200
        definitions = metrics.json()["definitions"]
        assert definitions["cv_skill_precision"]["requires_ground_truth"] is True
