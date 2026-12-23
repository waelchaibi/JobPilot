from app.ai.evaluation.fixtures import load_evaluation_fixtures

JUNIOR = next(item for item in load_evaluation_fixtures() if item.id == "junior-data-engineer")


def _seed_profile(client) -> None:
    response = client.put(
        "/api/v1/profile",
        json={
            "full_name": "Alex Martin",
            "email": "alex.martin@example.com",
            "location": "Lyon, France",
            "professional_summary": "Owner-provided summary.",
            "preferences": {
                "target_roles": ["Data Engineer"],
                "target_countries": ["FR"],
                "contract_types": ["CDI"],
                "work_arrangements": ["hybrid"],
                "seniority_levels": ["junior"],
                "salary_min": 35000,
                "salary_max": 45000,
                "salary_currency": "EUR",
                "languages": ["French", "English"],
                "matching_weights": None,
            },
            "experience": [
                {
                    "company": "Example Studio",
                    "job_title": "Junior Data Engineer",
                    "location": "Lyon",
                    "description": "Built Python and SQL pipelines.",
                }
            ],
            "education": [
                {
                    "institution": "Example University",
                    "degree": "Bachelor",
                    "field_of_study": "Computer Science",
                }
            ],
            "projects": [
                {
                    "name": "Warehouse prototype",
                    "description": "Personal project using Python.",
                    "technologies": ["Python", "SQL"],
                }
            ],
        },
    )
    assert response.status_code == 200
    skill = client.post(
        "/api/v1/profile/skills",
        json={"name": "Python", "proficiency": "intermediate"},
    )
    assert skill.status_code == 201
    sql = client.post("/api/v1/profile/skills", json={"name": "SQL", "proficiency": "intermediate"})
    assert sql.status_code == 201


def _import_and_analyze(client) -> dict:
    imported = client.post(
        "/api/v1/jobs/import",
        json={
            "text": JUNIOR.description,
            "title": "Junior Data Engineer",
            "company_name": "Example Analytics",
            "location_text": "Lyon, France",
            "country": "FR",
        },
    )
    assert imported.status_code == 201
    job = imported.json()["job"]
    analyzed = client.post(f"/api/v1/jobs/{job['id']}/analyze")
    assert analyzed.status_code == 202
    run = client.get(f"/api/v1/jobs/{job['id']}/extraction-runs/{analyzed.json()['run_id']}")
    assert run.json()["status"] == "succeeded"
    return job


def test_recalculate_creates_ranked_explainable_matches(client) -> None:
    _seed_profile(client)
    job = _import_and_analyze(client)

    accepted = client.post("/api/v1/matches/recalculate", json={"job_id": job["id"]})
    assert accepted.status_code == 202
    run = client.get(f"/api/v1/matches/runs/{accepted.json()['run_id']}")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"
    assert run.json()["scoring_version"] == "1.0"

    listed = client.get("/api/v1/matches")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] >= 1
    assert body["score_is_hiring_probability"] is False
    assert "not a probability" in body["score_disclaimer"].lower()
    current = next(item for item in body["items"] if item["job_id"] == job["id"])
    assert current["overall_score"] is not None

    detail = client.get(f"/api/v1/matches/{current['id']}")
    assert detail.status_code == 200
    explanation = detail.json()
    assert explanation["score_breakdown"]["technical_skills"] is not None
    assert explanation["score_breakdown"]["salary"] is None
    assert explanation["score_is_hiring_probability"] is False
    assert any("python" in item.lower() for item in explanation["strengths"])
    assert any(
        ref["entity_type"] in {"skill", "project", "experience"}
        for ref in explanation["evidence_refs"]
    )
    assert "hiring probability" not in explanation["recommendation"]


def test_same_profile_job_and_version_reproduce_the_same_score(client) -> None:
    _seed_profile(client)
    job = _import_and_analyze(client)

    first = client.post("/api/v1/matches/recalculate", json={"job_id": job["id"]})
    first_run = client.get(f"/api/v1/matches/runs/{first.json()['run_id']}").json()
    assert first_run["status"] == "succeeded"
    history = client.get(f"/api/v1/jobs/{job['id']}/matches").json()
    assert history["total"] >= 2
    latest = history["items"][0]
    previous = history["items"][1]
    assert latest["overall_score"] == previous["overall_score"]
    assert latest["coverage"] == previous["coverage"]
    assert latest["score_breakdown"] == previous["score_breakdown"]
    assert latest["scoring_version"] == previous["scoring_version"] == "1.0"
    assert latest["id"] != previous["id"]

    second = client.post("/api/v1/matches/recalculate", json={"job_id": job["id"]})
    second_history = client.get(f"/api/v1/jobs/{job['id']}/matches").json()
    newest = second_history["items"][0]
    assert newest["overall_score"] == latest["overall_score"]
    assert newest["profile_snapshot_version"] == latest["profile_snapshot_version"]
    assert newest["job_snapshot_version"] == latest["job_snapshot_version"]
    assert second.json()["run_id"] != first.json()["run_id"]


def test_match_history_is_append_only(client) -> None:
    _seed_profile(client)
    job = _import_and_analyze(client)
    client.post("/api/v1/matches/recalculate", json={"job_id": job["id"]})
    history = client.get(f"/api/v1/jobs/{job['id']}/matches").json()
    ids = [item["id"] for item in history["items"]]
    assert len(ids) == len(set(ids))
    assert history["total"] >= 2


def test_settings_round_trip_and_invalid_weights(client) -> None:
    current = client.get("/api/v1/matches/settings")
    assert current.status_code == 200
    assert current.json()["weights"]["technical_skills"] == 35
    assert current.json()["score_is_hiring_probability"] is False

    updated = client.put(
        "/api/v1/matches/settings",
        json={
            "weights": {
                "technical_skills": 50,
                "experience_alignment": 10,
                "seniority_alignment": 10,
                "location_contract": 10,
                "languages": 10,
                "salary": 10,
            }
        },
    )
    assert updated.status_code == 200
    assert updated.json()["weights"]["technical_skills"] == 50

    rejected = client.put(
        "/api/v1/matches/settings",
        json={"weights": {"technical_skills": -5}},
    )
    assert rejected.status_code == 422


def test_minimum_score_filters_jobs_and_matches(client) -> None:
    _seed_profile(client)
    job = _import_and_analyze(client)
    client.post("/api/v1/matches/recalculate", json={"job_id": job["id"]})
    listed = client.get("/api/v1/matches").json()["items"][0]
    score = listed["overall_score"]
    assert score is not None

    included = client.get("/api/v1/jobs", params={"minimum_score": score})
    assert included.status_code == 200
    assert included.json()["total"] == 1

    excluded = client.get("/api/v1/jobs", params={"minimum_score": min(score + 1, 100)})
    if score < 100:
        assert excluded.json()["total"] == 0

    matches = client.get("/api/v1/matches", params={"minimum_score": score})
    assert matches.json()["total"] == 1


def test_missing_match_returns_consistent_error(client) -> None:
    response = client.get("/api/v1/matches/00000000-0000-0000-0000-000000000001")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "MATCH_NOT_FOUND"


def test_unanalyzed_job_keeps_unknown_dimensions(client) -> None:
    _seed_profile(client)
    imported = client.post(
        "/api/v1/jobs/import",
        json={"text": "A listing with no extracted requirements yet.", "title": "Unknown role"},
    )
    job_id = imported.json()["job"]["id"]
    accepted = client.post("/api/v1/matches/recalculate", json={"job_id": job_id})
    run = client.get(f"/api/v1/matches/runs/{accepted.json()['run_id']}").json()
    assert run["status"] == "succeeded"
    history = client.get(f"/api/v1/jobs/{job_id}/matches").json()
    match = history["items"][0]
    assert match["score_breakdown"]["technical_skills"] is None
    assert match["score_breakdown"]["salary"] is None
    assert match["coverage"] < 100
