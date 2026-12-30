from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlparse

from app.modules.execution.adapters.allowlist import assert_safe_destination, destination_allowed
from app.modules.execution.adapters.protocol import (
    AdapterError,
    Challenge,
    ConfirmationEvidence,
    DuplicateEvidence,
    FillResult,
    FormSnapshot,
    SubmitAttempt,
)
from app.modules.execution.browser import BrowserSession, get_browser_manager
from app.modules.execution.forms import (
    detect_challenge as detect_page_challenge,
)
from app.modules.execution.forms import extract_form as extract_page_form
from app.modules.execution.forms import fill_verified_fields as fill_page_fields
from app.modules.execution.forms import login_required, require_page


def _goto(session: BrowserSession, url: str) -> str:
    page = require_page(session)
    db = getattr(session, "_db", None)
    manager = get_browser_manager()
    if db is not None:
        return manager.goto(db, url)
    try:
        assert_safe_destination(url)
    except ValueError as exc:
        raise AdapterError("DESTINATION_NOT_ALLOWED", str(exc)) from exc
    page.goto(url, wait_until="domcontentloaded")
    try:
        assert_safe_destination(page.url)
    except ValueError as exc:
        raise AdapterError(
            "DESTINATION_NOT_ALLOWED",
            "The browser refused a redirect outside the allowlist.",
        ) from exc
    return page.url


class SyntheticLocalAdapter:
    adapter_key = "synthetic_local"
    implemented = True

    def can_handle(self, url: str) -> bool:
        return destination_allowed(url)

    def open_application(self, session: BrowserSession, destination_url: str) -> str:
        if not self.can_handle(destination_url):
            raise AdapterError(
                "DESTINATION_NOT_ALLOWED",
                "Execution can open only the synthetic local portal.",
            )
        _goto(session, destination_url)
        page = require_page(session)
        if page.locator("[data-already-applied='true']").count():
            return page.url
        if login_required(page):
            return page.url
        apply_link = page.locator("#apply-link")
        if apply_link.count():
            href = apply_link.first.get_attribute("href") or ""
            target = urljoin(page.url, href)
            if not destination_allowed(target) and not destination_allowed(
                urljoin(destination_url, href)
            ):
                raise AdapterError(
                    "DESTINATION_NOT_ALLOWED",
                    "The apply link left the synthetic local portal.",
                )
            next_url = target if destination_allowed(target) else urljoin(destination_url, href)
            _goto(session, next_url)
        return require_page(session).url

    def extract_form(self, session: BrowserSession) -> FormSnapshot:
        return extract_page_form(require_page(session))

    def fill_verified_fields(
        self, session: BrowserSession, mappings: list[dict[str, Any]], files: dict[str, str]
    ) -> FillResult:
        return fill_page_fields(require_page(session), mappings, files)

    def detect_challenge(self, session: BrowserSession) -> Challenge | None:
        page = getattr(session, "page", None)
        if page is None:
            return None
        return detect_page_challenge(page)

    def submit(self, session: BrowserSession) -> SubmitAttempt:
        page = require_page(session)
        if self.detect_challenge(session) is not None:
            raise AdapterError(
                "CHALLENGE_PRESENT",
                "A CAPTCHA, MFA, or anti-bot challenge is present. Nothing was submitted.",
            )
        page.locator("#submit-application").click()
        page.wait_for_load_state("domcontentloaded")
        try:
            assert_safe_destination(page.url)
        except ValueError as exc:
            raise AdapterError(
                "DESTINATION_NOT_ALLOWED",
                "The browser refused a redirect outside the allowlist.",
            ) from exc
        return SubmitAttempt(clicked=True, final_url=page.url)

    def read_confirmation(self, session: BrowserSession) -> ConfirmationEvidence | None:
        page = require_page(session)
        node = page.locator("[data-confirmation-id]")
        if node.count() == 0:
            return None
        confirmation_id = node.first.get_attribute("data-confirmation-id") or ""
        if not confirmation_id.strip():
            return None
        parsed = urlparse(page.url)
        if "/confirmation/" not in (parsed.path or ""):
            return None
        return ConfirmationEvidence(
            confirmation_id=confirmation_id.strip(),
            final_url=page.url,
            screenshot_png=page.screenshot(full_page=True),
            reliable=True,
        )

    def already_applied(self, session: BrowserSession) -> DuplicateEvidence | None:
        page = require_page(session)
        if page.locator("[data-already-applied='true']").count() == 0:
            return None
        return DuplicateEvidence(
            message="The synthetic portal reports this job as already applied.",
            final_url=page.url,
            screenshot_png=page.screenshot(full_page=True),
        )
