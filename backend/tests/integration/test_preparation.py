from io import BytesIO

from app.evaluation.catalog import JOBS, PROFILES


def _profile_p1() -> dict:
    return next(item for item in PROFILES if item["profile_key"] == "P1")


def _job(job_key: str) -> dict:
    return next(item for item in JOBS if item["job_key"] == job_key)


def _seed_p1(client, *, salary: bool = False) -> dict:
    profile = _profile_p1()
    prefs = dict(profile["preferences"])
    if not salary:
        prefs["salary_min"] = None
        prefs["salary_max"] = None
        prefs["salary_currency"] = None
    response = client.patch(
        "/api/v1/profile",
        json={
            "full_name": profile["full_name"],
            "phone": profile["phone"],
            "location": profile["location"],
            "professional_summary": profile["professional_summary"],
            "experience": profile["experience"],
            "education": profile["education"],
            "projects": profile["projects"],
            "preferences": {
                "target_roles": prefs["target_roles"],
                "target_countries": prefs["target_countries"],
                "contract_types": prefs["contract_types"],
                "work_arrangements": prefs["work_arrangements"],
                "seniority_levels": prefs["seniority_levels"],
                "salary_min": prefs["salary_min"],
                "salary_max": prefs["salary_max"],
                "salary_currency": prefs["salary_currency"],
                "languages": prefs["languages"],
            },
        },
    )
    assert response.status_code == 200, response.text
    for skill in profile["skills"]:
        added = client.post("/api/v1/profile/skills", json={"name": skill["name"]})
        assert added.status_code == 201
    for evidence in profile["evidence"]:
        added = client.post(
            "/api/v1/profile/evidence",
            json={
                "evidence_type": evidence["evidence_type"],
                "title": evidence["title"],
                "description": evidence["description"],
                "verified_by_candidate": True,
            },
        )
        assert added.status_code == 201
    return client.get("/api/v1/profile").json()


def _import_eval_job(client, job_key: str) -> dict:
    job = _job(job_key)
    response = client.post(
        "/api/v1/jobs/import",
        json={
            "title": job["title"],
            "company_name": job["company_name"],
            "location_text": job["location_text"],
            "text": job["original_description"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["job"]


def _upload_master_cv(client) -> dict:
    pdf = (
        __import__("pathlib").Path(__file__).resolve().parents[2]
        / "app"
        / "evaluation"
        / "dataset"
        / "cvs"
        / "P1.pdf"
    )
    response = client.post(
        "/api/v1/documents/upload",
        data={"document_type": "base_cv", "title": "P1 synthetic master CV"},
        files={"file": ("P1.pdf", BytesIO(pdf.read_bytes()), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _prepare(client, job_id: str) -> dict:
    created = client.post(f"/api/v1/jobs/{job_id}/preparations")
    assert created.status_code == 200, created.text
    preparation = created.json()
    generated = client.post(f"/api/v1/preparations/{preparation['id']}/generate")
    assert generated.status_code == 202, generated.text
    run = client.get(f"/api/v1/preparations/runs/{generated.json()['run_id']}")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded", run.json()
    assert run.json()["submitted_externally"] is False
    return client.get(f"/api/v1/preparations/{preparation['id']}").json()


def test_preparation_uses_verified_p1_facts_and_omits_spark(client) -> None:
    before = _seed_p1(client)
    master = _upload_master_cv(client)
    job = _import_eval_job(client, "J07")
    workspace = _prepare(client, job["id"])

    assert workspace["status"] == "draft"
    assert workspace["submitted_externally"] is False
    assert "applied" not in workspace["allowed_next_statuses"]
    cv_text = workspace["tailored_cv"]["body_text"]
    letter_text = workspace["cover_letter"]["body_text"]
    assert "Lea Martin" in cv_text
    assert "Python" in cv_text
    assert "SQL" in cv_text
    lines = cv_text.splitlines()
    skills_index = lines.index("Skills")
    skills_line = lines[skills_index + 1]
    assert "Python" in skills_line
    assert "SQL" in skills_line
    assert "Spark" not in skills_line
    assert "Skill: Spark" not in cv_text
    assert "experience with Spark" not in cv_text.lower()
    assert "experience with Spark" not in letter_text.lower()
    assert "Skill: Spark" not in letter_text
    assert "has not been submitted" in letter_text
    gaps = workspace["analysis"].get("gaps") or []
    assert any("spark" in str(item).lower() for item in gaps)
    assert workspace["tailored_cv"]["mime_type"] == "application/pdf"

    after = client.get("/api/v1/profile").json()
    assert after["full_name"] == before["full_name"]
    assert [item["name"] for item in after["skills"]] == [item["name"] for item in before["skills"]]
    assert after["professional_summary"] == before["professional_summary"]
    assert after["experience"] == before["experience"]

    compare = client.get(f"/api/v1/preparations/{workspace['id']}/compare").json()
    assert compare["master_unchanged"] is True
    assert compare["master_cv"]["id"] == master["id"]
    master_after = client.get(f"/api/v1/documents/{master['id']}").json()
    assert master_after["version"] == master["version"]
    assert master_after["extracted_text"] == master["extracted_text"]

    pdf = client.get(
        f"/api/v1/preparations/{workspace['id']}/documents/{workspace['tailored_cv']['id']}/pdf"
    )
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")

    applications = client.get("/api/v1/applications")
    assert applications.json()["total"] == 0


def test_missing_salary_and_start_date_need_user_input(client) -> None:
    _seed_p1(client, salary=False)
    job = _import_eval_job(client, "J11")
    workspace = _prepare(client, job["id"])
    questions = {item["question_key"]: item for item in workspace["questions"]}
    assert questions["salary_expectation"]["status"] == "needs_user_input"
    assert questions["start_date"]["status"] == "needs_user_input"
    assert "Python" in workspace["tailored_cv"]["body_text"]

    saved = client.patch(
        f"/api/v1/preparations/{workspace['id']}/answers",
        json={"answers": [{"question_key": "start_date", "answer_text": "2026-09-01"}]},
    )
    assert saved.status_code == 200
    updated = {item["question_key"]: item for item in saved.json()["questions"]}
    assert updated["start_date"]["status"] == "answered_by_user"
    profile = client.get("/api/v1/profile").json()
    assert profile["preferences"]["salary_min"] is None


def test_preparation_versions_review_ready_and_profile_hash(client) -> None:
    before = _seed_p1(client)
    job = _import_eval_job(client, "J07")
    first = _prepare(client, job["id"])
    second = _prepare(client, job["id"])
    assert second["current_version"] == first["current_version"] + 1
    versions = client.get(f"/api/v1/preparations/{first['id']}/versions").json()
    assert [item["version"] for item in versions] == [1, 2]

    reviewed = client.post(f"/api/v1/preparations/{first['id']}/review")
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "ready_for_review"
    ready = client.post(f"/api/v1/preparations/{first['id']}/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["submitted_externally"] is False

    after = client.get("/api/v1/profile").json()
    assert after["updated_at"] == before["updated_at"]
    blocked = client.post(f"/api/v1/preparations/{first['id']}/review")
    assert blocked.status_code == 409


def test_live_provider_failure_does_not_fall_back_to_fixture(client) -> None:
    from app.ai.providers.base import LLMProviderError
    from app.ai.providers.factory import set_llm_provider_override

    class FailingProvider:
        name = "ollama"

        def generate_structured(self, request):
            raise LLMProviderError("PROVIDER_TIMEOUT", "The LLM provider timed out.")

    before = _seed_p1(client)
    job = _import_eval_job(client, "J07")
    created = client.post(f"/api/v1/jobs/{job['id']}/preparations")
    assert created.status_code == 200
    set_llm_provider_override(FailingProvider())
    try:
        generated = client.post(f"/api/v1/preparations/{created.json()['id']}/generate")
        assert generated.status_code == 202
        run = client.get(f"/api/v1/preparations/runs/{generated.json()['run_id']}")
        assert run.json()["status"] == "failed"
        assert run.json()["error_code"] == "PROVIDER_TIMEOUT"
        workspace = client.get(f"/api/v1/preparations/{created.json()['id']}").json()
        assert workspace["status"] == "not_started"
        assert workspace["current_version"] == 0
        after = client.get("/api/v1/profile").json()
        assert after["full_name"] == before["full_name"]
        assert [item["name"] for item in after["skills"]] == [
            item["name"] for item in before["skills"]
        ]
    finally:
        set_llm_provider_override(None)
