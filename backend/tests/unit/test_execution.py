import pytest

from app.modules.execution.adapters.allowlist import assert_safe_destination, destination_allowed
from app.modules.execution.adapters.protocol import AdapterError, FormField
from app.modules.execution.adapters.registry import adapter_for_url, list_adapters
from app.modules.execution.forms import css_escape
from app.modules.execution.lifecycle import can_start, can_submit
from app.modules.execution.mapping import deterministic_key, unresolved_required


def test_allowlist_accepts_only_synthetic_local_portal() -> None:
    assert destination_allowed("http://127.0.0.1:8765/synthetic-portal/jobs/j11/apply")
    assert destination_allowed("http://localhost:8000/synthetic-portal/jobs/j11/apply")
    assert not destination_allowed("https://eval.jobpilot.test/jobs/j11")
    assert not destination_allowed("https://boards.greenhouse.io/example/jobs/1")
    assert not destination_allowed("https://www.linkedin.com/jobs/view/1")
    assert not destination_allowed("https://example.com/")
    try:
        assert_safe_destination("https://example.com/")
        raise AssertionError("expected refusal")
    except ValueError:
        pass
    assert css_escape('full_name"]') == 'full_name\\"]'


def test_planned_adapters_are_registered_and_disabled() -> None:
    rows = {item["adapter_key"]: item for item in list_adapters()}
    assert rows["synthetic_local"]["implemented"] is True
    for key in (
        "greenhouse",
        "lever",
        "workday",
        "smartrecruiters",
        "linkedin_easy_apply",
        "generic_career_page",
    ):
        assert rows[key]["implemented"] is False
        assert rows[key]["enabled"] is False
    with pytest.raises(AdapterError) as greenhouse:
        adapter_for_url("https://boards.greenhouse.io/example")
    assert greenhouse.value.code in {"ADAPTER_NOT_IMPLEMENTED", "DESTINATION_NOT_ALLOWED"}


def test_deterministic_field_keys_and_unresolved_required() -> None:
    salary = FormField(
        field_key="salary_expectation",
        label="Salary expectation",
        field_type="text",
        required=True,
        name="salary_expectation",
    )
    work = FormField(
        field_key="work_authorization",
        label="Work authorization",
        field_type="text",
        required=True,
        name="work_authorization",
    )
    assert deterministic_key(salary) == "salary_expectation"
    assert deterministic_key(work) == "work_authorization"
    missing = unresolved_required(
        [
            {"required": True, "status": "unresolved", "field_key": "salary_expectation"},
            {"required": True, "status": "verified", "field_key": "email"},
        ]
    )
    assert [item["field_key"] for item in missing] == ["salary_expectation"]


def test_local_desktop_can_open_a_visible_browser(monkeypatch) -> None:
    from app.config import get_settings
    from app.core.errors import AppError
    from app.modules.execution.browser import _start_error_summary, browser_runs_headless

    monkeypatch.setenv("BROWSER_HEADLESS", "false")
    monkeypatch.setenv("DISPLAY", ":1")
    get_settings.cache_clear()
    assert browser_runs_headless() is False
    monkeypatch.setenv("BROWSER_HEADLESS", "true")
    get_settings.cache_clear()
    assert browser_runs_headless() is True
    error = AppError(500, "BROWSER_START_FAILED", "Chromium exited before the page opened.")
    assert _start_error_summary(error) == "Chromium exited before the page opened."
    get_settings.cache_clear()


def test_lifecycle_start_and_submit_gates() -> None:
    assert can_start("not_started")
    assert can_start("awaiting_user")
    assert not can_start("submitted")
    assert not can_start("submission_unverified")
    assert can_submit("awaiting_authorization")
    assert not can_submit("awaiting_user")
