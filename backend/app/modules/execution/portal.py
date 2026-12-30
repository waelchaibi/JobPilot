"""Synthetic local application portal. Loopback and private Compose only."""

from __future__ import annotations

import threading
import uuid
from html import escape
from typing import Any
from urllib.parse import parse_qs

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

PORTAL_PREFIX = "/synthetic-portal"
SYNTHETIC_BANNER = (
    "SYNTHETIC LOCAL PORTAL — not a real recruitment site. "
    "This form exists only for controlled JobPilot execution tests."
)

_lock = threading.Lock()
_submissions: dict[str, dict[str, Any]] = {}
SESSION_COOKIE = "jp_synthetic_session"
SESSION_VALUE = "signed-in"


def reset_portal_store() -> None:
    with _lock:
        _submissions.clear()


def submission_count() -> int:
    with _lock:
        return len(_submissions)


def get_submission(job_key: str) -> dict[str, Any] | None:
    with _lock:
        row = _submissions.get(job_key)
        return dict(row) if row is not None else None


def _page(title: str, body: str) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>{escape(title)}</title>
  <style>
    body {{ font-family: sans-serif; margin: 2rem; max-width: 720px; }}
    .banner {{ background: #fef3c7; padding: 0.75rem 1rem; border-radius: 8px; }}
    label {{ display: block; margin-top: 0.75rem; font-weight: 600; }}
    input, textarea {{ width: 100%; padding: 0.4rem; margin-top: 0.25rem; }}
    .challenge {{ border: 2px dashed #b45309; padding: 1rem; margin-top: 1rem; }}
    button {{ margin-top: 1rem; padding: 0.5rem 1rem; }}
  </style>
</head>
<body>
  <p class="banner">{escape(SYNTHETIC_BANNER)}</p>
  {body}
</body>
</html>
"""
    return HTMLResponse(html)


def _scenario(request: Request) -> str:
    value = (request.query_params.get("scenario") or "happy").strip().lower()
    if value in {
        "happy",
        "captcha",
        "mfa",
        "unverified",
        "login",
        "redirect",
        "private-redirect",
    }:
        return value
    return "happy"


def _signed_in(request: Request) -> bool:
    return request.cookies.get(SESSION_COOKIE) == SESSION_VALUE


def _job_key(job_key: str) -> str:
    cleaned = "".join(ch for ch in job_key if ch.isalnum() or ch in {"-", "_"})
    return cleaned or "job"


def create_portal_app() -> FastAPI:
    portal = FastAPI(title="JobPilot synthetic portal", docs_url=None, redoc_url=None)

    @portal.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "portal": "synthetic_local"}

    @portal.post("/reset")
    def reset() -> dict[str, int]:
        reset_portal_store()
        return {"submissions": 0}

    @portal.get("/jobs/{job_key}", response_class=HTMLResponse)
    def listing(job_key: str, request: Request) -> HTMLResponse:
        key = _job_key(job_key)
        scenario = _scenario(request)
        apply_href = f"{PORTAL_PREFIX}/jobs/{key}/apply?scenario={scenario}"
        return _page(
            f"Synthetic job {key}",
            f"""
            <h1>Graduate Data Engineer programme</h1>
            <p>Company: Campus Data Fixture</p>
            <p data-job-key="{escape(key)}">Job key: {escape(key)}</p>
            <p><a id="apply-link" href="{escape(apply_href)}">Apply</a></p>
            """,
        )

    @portal.get("/jobs/{job_key}/apply")
    def apply_form(job_key: str, request: Request):
        key = _job_key(job_key)
        scenario = _scenario(request)
        if scenario == "redirect":
            return RedirectResponse(url="https://example.com/", status_code=302)
        if scenario == "private-redirect":
            return RedirectResponse(url="http://169.254.169.254/", status_code=302)
        if scenario == "login" and not _signed_in(request):
            action = f"{PORTAL_PREFIX}/jobs/{key}/login?scenario=login"
            return _page(
                f"Sign in {key}",
                f"""
                <h1>Synthetic portal sign-in</h1>
                <p>Sign in by hand. JobPilot does not type the password.</p>
                <form method="post" action="{escape(action)}" data-login-form="true">
                  <label>Email
                    <input name="email" type="email" autocomplete="username"/>
                  </label>
                  <label>Password
                    <input name="password" type="password" autocomplete="current-password"/>
                  </label>
                  <button type="submit" id="portal-login">Sign in</button>
                </form>
                """,
            )
        existing = get_submission(key)
        if existing is not None:
            return _page(
                "Already applied",
                f"""
                <h1>Already applied</h1>
                <p data-already-applied="true">This synthetic job already has an application.</p>
                <p>Confirmation id: {escape(str(existing.get("confirmation_id") or ""))}</p>
                """,
            )
        challenge = ""
        if scenario == "captcha":
            challenge = """
            <div class="challenge" data-challenge="captcha" id="captcha-challenge">
              <p>Simulated CAPTCHA. JobPilot must stop and must not submit.</p>
              <label>Captcha answer <input name="captcha_answer" autocomplete="off"/></label>
            </div>
            """
        elif scenario == "mfa":
            challenge = """
            <div class="challenge" data-challenge="mfa" id="mfa-challenge">
              <p>Simulated MFA. JobPilot must stop and must not submit.</p>
              <label>One-time code <input name="mfa_code" autocomplete="off"/></label>
            </div>
            """
        action = f"{PORTAL_PREFIX}/jobs/{key}/apply?scenario={scenario}"
        return _page(
            f"Apply {key}",
            f"""
            <h1>Apply — synthetic fixture</h1>
            <p data-scenario="{escape(scenario)}">Scenario: {escape(scenario)}</p>
            {
                '<p data-signed-in="true">Signed in to the synthetic portal.</p>'
                if scenario == "login"
                else ""
            }
            <form method="post" action="{escape(action)}" enctype="multipart/form-data"
                  data-portal-form="true">
              <label>Full name <input name="full_name" required/></label>
              <label>Email <input name="email" type="email" required/></label>
              <label>Phone <input name="phone" required/></label>
              <label>Location <input name="location" required/></label>
              <label>Tailored CV
                <input name="tailored_cv" type="file" accept=".pdf" required/>
              </label>
              <label>Cover letter <input name="cover_letter" type="file" accept=".pdf"/></label>
              <label>Salary expectation <input name="salary_expectation" required/></label>
              <label>Start date or availability <input name="start_date" required/></label>
              <label>Work authorization <input name="work_authorization" required/></label>
              {challenge}
              <button type="submit" id="submit-application">Submit application</button>
            </form>
            """,
        )

    @portal.post("/jobs/{job_key}/login")
    async def login(job_key: str, request: Request):
        key = _job_key(job_key)
        form = await request.form()
        email = str(form.get("email") or "").strip()
        password = str(form.get("password") or "")
        if not email or not password:
            return _page(
                "Sign in failed",
                '<p data-login-form="true">Enter the synthetic email and password.</p>',
            )
        response = RedirectResponse(
            url=f"{PORTAL_PREFIX}/jobs/{key}/apply?scenario=login",
            status_code=303,
        )
        response.set_cookie(
            SESSION_COOKIE,
            SESSION_VALUE,
            httponly=True,
            samesite="lax",
            path=PORTAL_PREFIX,
            max_age=7 * 24 * 60 * 60,
        )
        return response

    @portal.post("/jobs/{job_key}/apply")
    async def submit_application(job_key: str, request: Request):
        key = _job_key(job_key)
        scenario = _scenario(request)
        existing = get_submission(key)
        if existing is not None:
            return _page(
                "Already applied",
                """
                <h1>Already applied</h1>
                <p data-already-applied="true">A second submission was refused as a duplicate.</p>
                """,
            )
        if scenario in {"captcha", "mfa"}:
            kind = "captcha" if scenario == "captcha" else "mfa"
            return _page(
                "Challenge required",
                f"""
                <h1>Challenge required</h1>
                <p data-challenge="{kind}">Submission refused. Complete the {kind} challenge.</p>
                """,
            )
        form = await request.form()
        cv = form.get("tailored_cv")
        cv_name = getattr(cv, "filename", None) or ""
        confirmation_id = uuid.uuid4().hex
        record = {
            "job_key": key,
            "confirmation_id": confirmation_id,
            "full_name": str(form.get("full_name") or ""),
            "email": str(form.get("email") or ""),
            "cv_filename": cv_name,
            "salary_expectation": str(form.get("salary_expectation") or ""),
            "start_date": str(form.get("start_date") or ""),
            "work_authorization": str(form.get("work_authorization") or ""),
        }
        with _lock:
            if key in _submissions:
                return _page(
                    "Already applied",
                    '<p data-already-applied="true">Duplicate submission refused.</p>',
                )
            _submissions[key] = record
        if scenario == "unverified":
            return _page(
                "Received",
                """
                <h1>Received</h1>
                <p data-unverified="true">
                  The portal accepted the form without a confirmation id.
                </p>
                """,
            )
        return RedirectResponse(
            url=f"{PORTAL_PREFIX}/jobs/{key}/confirmation/{confirmation_id}",
            status_code=303,
        )

    @portal.get("/jobs/{job_key}/confirmation/{confirmation_id}", response_class=HTMLResponse)
    def confirmation(job_key: str, confirmation_id: str) -> HTMLResponse:
        key = _job_key(job_key)
        stored = get_submission(key)
        if stored is None or stored.get("confirmation_id") != confirmation_id:
            return _page(
                "Confirmation missing",
                "<h1>Confirmation missing</h1><p>No reliable confirmation is available.</p>",
            )
        return _page(
            "Application confirmed",
            f"""
            <h1>Application confirmed</h1>
            <p data-confirmation-id="{escape(confirmation_id)}">
              Confirmation id: {escape(confirmation_id)}
            </p>
            <p data-cv-filename="{escape(str(stored.get("cv_filename") or ""))}">
              Tailored CV file: {escape(str(stored.get("cv_filename") or ""))}
            </p>
            """,
        )

    @portal.get("/submissions")
    def list_submissions() -> JSONResponse:
        with _lock:
            items = [
                {
                    "job_key": row["job_key"],
                    "confirmation_id": row["confirmation_id"],
                    "cv_filename": row.get("cv_filename"),
                }
                for row in _submissions.values()
            ]
        return JSONResponse({"items": items, "total": len(items)})

    return portal


def mount_synthetic_portal(application: FastAPI) -> None:
    application.mount(PORTAL_PREFIX, create_portal_app())


def parse_urlencoded(body: bytes) -> dict[str, str]:
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[0] if values else "" for key, values in parsed.items()}
