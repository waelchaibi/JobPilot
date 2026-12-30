from io import BytesIO
from pathlib import Path
from socket import socket
from threading import Thread
from time import sleep

import pytest
import uvicorn
from fastapi import FastAPI

from app.evaluation.catalog import JOBS, PROFILES
from app.modules.execution.portal import (
    mount_synthetic_portal,
    reset_portal_store,
    submission_count,
)


def _free_port() -> int:
    with socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@pytest.fixture(scope="module")
def portal_base() -> str:
    reset_portal_store()
    port = _free_port()
    app = FastAPI()
    mount_synthetic_portal(app)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            import httpx

            response = httpx.get(f"{base}/synthetic-portal/health", timeout=0.2)
            if response.status_code == 200:
                break
        except Exception:
            sleep(0.1)
    else:
        raise RuntimeError("Synthetic portal did not start.")
    yield base
    server.should_exit = True


@pytest.fixture(autouse=True)
def _reset_portal() -> None:
    reset_portal_store()
    yield
    reset_portal_store()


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
            "email": "lea.martin.eval@example.com",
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
    return client.get("/api/v1/profile").json()


def _upload_master_cv(client) -> dict:
    pdf = Path(__file__).resolve().parents[2] / "app" / "evaluation" / "dataset" / "cvs" / "P1.pdf"
    response = client.post(
        "/api/v1/documents/upload",
        data={"document_type": "base_cv", "title": "P1 synthetic master CV"},
        files={"file": ("P1.pdf", BytesIO(pdf.read_bytes()), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _import_portal_job(client, portal_base: str, job_key: str, scenario: str = "happy") -> dict:
    job = _job("J11")
    url = f"{portal_base}/synthetic-portal/jobs/{job_key}/apply?scenario={scenario}"
    response = client.post(
        "/api/v1/jobs/import",
        json={
            "title": job["title"],
            "company_name": job["company_name"],
            "location_text": job["location_text"],
            "url": url,
            "text": job["original_description"],
            "external_id": job_key,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["job"]


def _ready_preparation(client, job_id: str, *, answer_all: bool) -> dict:
    created = client.post(f"/api/v1/jobs/{job_id}/preparations")
    assert created.status_code == 200, created.text
    preparation = created.json()
    generated = client.post(f"/api/v1/preparations/{preparation['id']}/generate")
    assert generated.status_code == 202, generated.text
    run = client.get(f"/api/v1/preparations/runs/{generated.json()['run_id']}")
    assert run.json()["status"] == "succeeded", run.json()
    workspace = client.get(f"/api/v1/preparations/{preparation['id']}").json()
    if answer_all:
        answers = []
        for question in workspace["questions"]:
            if question["status"] == "needs_user_input":
                value = "2026-09-01" if question["question_key"] == "start_date" else "32000 EUR"
                answers.append({"question_key": question["question_key"], "answer_text": value})
        if answers:
            saved = client.patch(
                f"/api/v1/preparations/{preparation['id']}/answers",
                json={"answers": answers},
            )
            assert saved.status_code == 200, saved.text
    reviewed = client.post(f"/api/v1/preparations/{preparation['id']}/review")
    assert reviewed.status_code == 200, reviewed.text
    ready = client.post(f"/api/v1/preparations/{preparation['id']}/ready")
    assert ready.status_code == 200, ready.text
    assert ready.json()["status"] == "ready"
    return ready.json()


def _enable_automation(client) -> None:
    policy = client.put(
        "/api/v1/execution/policy",
        json={"mode": "authorized_automation", "paused": False, "disabled": False},
    )
    assert policy.status_code == 200, policy.text
    assert policy.json()["mode"] == "authorized_automation"


def _wait(client, run_id: str) -> dict:
    run = client.get(f"/api/v1/executions/runs/{run_id}")
    assert run.status_code == 200, run.text
    return run.json()


def test_default_policy_is_preparation_only_and_refuses_start(client, portal_base) -> None:
    policy = client.get("/api/v1/execution/policy")
    assert policy.status_code == 200
    assert policy.json()["mode"] == "preparation_only"
    _seed_p1(client)
    _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-default")
    preparation = _ready_preparation(client, job["id"], answer_all=True)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    assert created.status_code == 200, created.text
    started = client.post(f"/api/v1/executions/{created.json()['id']}/start")
    assert started.status_code == 409
    assert started.json()["detail"]["code"] == "PREPARATION_ONLY"
    assert submission_count() == 0


def test_authorized_submit_requires_confirmation(client, portal_base) -> None:
    before = _seed_p1(client)
    master = _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-happy")
    preparation = _ready_preparation(client, job["id"], answer_all=True)
    answers = client.post(
        f"/api/v1/preparations/{preparation['id']}/executions",
        json={},
    )
    execution_id = answers.json()["id"]
    _enable_automation(client)
    started = client.post(f"/api/v1/executions/{execution_id}/start")
    assert started.status_code == 202, started.text
    fill = _wait(client, started.json()["run_id"])
    assert fill["status"] == "succeeded", fill
    workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    if workspace["status"] == "awaiting_user":
        saved = client.post(
            f"/api/v1/executions/{execution_id}/answers",
            json={
                "answers": [
                    {
                        "field_key": "work_authorization",
                        "answer_text": "Yes, authorized to work in France",
                    },
                    {"field_key": "salary_expectation", "answer_text": "32000 EUR"},
                    {"field_key": "start_date", "answer_text": "2026-09-01"},
                ]
            },
        )
        assert saved.status_code == 200, saved.text
        resumed = client.post(f"/api/v1/executions/{execution_id}/resume")
        assert resumed.status_code == 202, resumed.text
        assert _wait(client, resumed.json()["run_id"])["status"] == "succeeded"
        workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    assert workspace["status"] == "awaiting_authorization", workspace
    assert workspace["tailored_cv"]["original_filename"].startswith("tailored_cv")
    filled = next(item for item in workspace["evidence"] if item["kind"] == "filled_form")
    shot = client.get(
        f"/api/v1/executions/{execution_id}/evidence/{filled['id']}/screenshot"
    )
    assert shot.status_code == 200
    assert shot.content.startswith(b"\x89PNG")
    denied = client.post(f"/api/v1/executions/{execution_id}/submit")
    assert denied.status_code == 409
    authorized = client.post(f"/api/v1/executions/{execution_id}/authorize")
    assert authorized.status_code == 200, authorized.text
    submitted = client.post(f"/api/v1/executions/{execution_id}/submit")
    assert submitted.status_code == 202, submitted.text
    submit_run = _wait(client, submitted.json()["run_id"])
    assert submit_run["status"] == "succeeded", submit_run
    done = client.get(f"/api/v1/executions/{execution_id}").json()
    assert done["status"] == "submitted"
    confirmation = next(item for item in done["evidence"] if item["kind"] == "confirmation")
    assert confirmation["reliable"] is True
    assert confirmation["confirmation_id"]
    assert submission_count() == 1
    after = client.get("/api/v1/profile").json()
    assert after["updated_at"] == before["updated_at"]
    master_after = client.get(f"/api/v1/documents/{master['id']}").json()
    assert master_after["extracted_text"] == master["extracted_text"]
    prep_after = client.get(f"/api/v1/preparations/{preparation['id']}").json()
    assert prep_after["status"] == "ready"
    assert prep_after["submitted_externally"] is False
    application = client.get("/api/v1/applications").json()["items"][0]
    assert application["status"] == "applied"
    assert application["submitted_externally"] is True


def test_missing_salary_or_work_authorization_pauses(client, portal_base) -> None:
    _seed_p1(client, salary=False)
    _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-missing")
    preparation = _ready_preparation(client, job["id"], answer_all=False)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    execution_id = created.json()["id"]
    _enable_automation(client)
    started = client.post(f"/api/v1/executions/{execution_id}/start")
    assert started.status_code == 202, started.text
    assert _wait(client, started.json()["run_id"])["status"] == "succeeded"
    workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    assert workspace["status"] == "awaiting_user"
    keys = {item["field_key"] for item in workspace["unresolved_fields"]}
    assert "salary_expectation" in keys or "work_authorization" in keys
    assert submission_count() == 0


def test_second_submission_is_duplicate(client, portal_base) -> None:
    _seed_p1(client)
    _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-dup")
    preparation = _ready_preparation(client, job["id"], answer_all=True)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    execution_id = created.json()["id"]
    _enable_automation(client)
    started = client.post(f"/api/v1/executions/{execution_id}/start")
    _wait(client, started.json()["run_id"])
    workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    if workspace["status"] == "awaiting_user":
        client.post(
            f"/api/v1/executions/{execution_id}/answers",
            json={
                "answers": [
                    {"field_key": "work_authorization", "answer_text": "Yes"},
                    {"field_key": "salary_expectation", "answer_text": "32000 EUR"},
                    {"field_key": "start_date", "answer_text": "2026-09-01"},
                ]
            },
        )
        resumed = client.post(f"/api/v1/executions/{execution_id}/resume")
        _wait(client, resumed.json()["run_id"])
    client.post(f"/api/v1/executions/{execution_id}/authorize")
    submitted = client.post(f"/api/v1/executions/{execution_id}/submit")
    _wait(client, submitted.json()["run_id"])
    assert client.get(f"/api/v1/executions/{execution_id}").json()["status"] == "submitted"
    again = client.post(f"/api/v1/executions/{execution_id}/start")
    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "DUPLICATE_SUBMISSION"
    blocked = client.get(f"/api/v1/executions/{execution_id}").json()
    assert blocked["status"] == "duplicate_blocked"
    assert submission_count() == 1


def test_captcha_stops_without_submit(client, portal_base) -> None:
    _seed_p1(client)
    _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-captcha", scenario="captcha")
    preparation = _ready_preparation(client, job["id"], answer_all=True)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    execution_id = created.json()["id"]
    _enable_automation(client)
    started = client.post(f"/api/v1/executions/{execution_id}/start")
    assert started.status_code == 202, started.text
    assert _wait(client, started.json()["run_id"])["status"] == "succeeded"
    workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    assert workspace["status"] == "blocked_challenge"
    assert workspace["challenge_kind"] == "captcha"
    assert submission_count() == 0


def test_unverified_submit_is_not_retried(client, portal_base) -> None:
    _seed_p1(client)
    _upload_master_cv(client)
    job = _import_portal_job(client, portal_base, "j11-unverified", scenario="unverified")
    preparation = _ready_preparation(client, job["id"], answer_all=True)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    execution_id = created.json()["id"]
    _enable_automation(client)
    started = client.post(f"/api/v1/executions/{execution_id}/start")
    _wait(client, started.json()["run_id"])
    workspace = client.get(f"/api/v1/executions/{execution_id}").json()
    if workspace["status"] == "awaiting_user":
        client.post(
            f"/api/v1/executions/{execution_id}/answers",
            json={
                "answers": [
                    {"field_key": "work_authorization", "answer_text": "Yes"},
                    {"field_key": "salary_expectation", "answer_text": "32000 EUR"},
                    {"field_key": "start_date", "answer_text": "2026-09-01"},
                ]
            },
        )
        resumed = client.post(f"/api/v1/executions/{execution_id}/resume")
        _wait(client, resumed.json()["run_id"])
    client.post(f"/api/v1/executions/{execution_id}/authorize")
    submitted = client.post(f"/api/v1/executions/{execution_id}/submit")
    _wait(client, submitted.json()["run_id"])
    done = client.get(f"/api/v1/executions/{execution_id}").json()
    assert done["status"] == "submission_unverified"
    retry = client.post(f"/api/v1/executions/{execution_id}/submit")
    assert retry.status_code == 409
    start_again = client.post(f"/api/v1/executions/{execution_id}/start")
    assert start_again.status_code == 409
    assert start_again.json()["detail"]["code"] == "SUBMISSION_UNVERIFIED"


def test_real_destination_is_rejected(client) -> None:
    _seed_p1(client)
    _upload_master_cv(client)
    job = _job("J11")
    imported = client.post(
        "/api/v1/jobs/import",
        json={
            "title": job["title"],
            "company_name": job["company_name"],
            "text": job["original_description"],
            "url": "https://eval.jobpilot.test/jobs/j11",
        },
    )
    assert imported.status_code == 201, imported.text
    preparation = _ready_preparation(client, imported.json()["job"]["id"], answer_all=True)
    created = client.post(f"/api/v1/preparations/{preparation['id']}/executions", json={})
    assert created.status_code == 409
    assert created.json()["detail"]["code"] in {
        "DESTINATION_NOT_ALLOWED",
        "ADAPTER_NOT_IMPLEMENTED",
    }
