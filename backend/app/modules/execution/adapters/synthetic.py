from __future__ import annotations

from typing import Any
from urllib.parse import urljoin, urlparse

from app.modules.execution.adapters.allowlist import destination_allowed
from app.modules.execution.adapters.protocol import (
    AdapterError,
    Challenge,
    ConfirmationEvidence,
    DuplicateEvidence,
    FillResult,
    FormField,
    FormSnapshot,
    SubmitAttempt,
)
from app.modules.execution.browser import BrowserSession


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
        page = session.page
        if page is None:
            raise AdapterError("BROWSER_UNAVAILABLE", "The browser session is not open.")
        page.goto(destination_url, wait_until="domcontentloaded")
        if page.locator("[data-already-applied='true']").count():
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
            page.goto(target if destination_allowed(target) else urljoin(destination_url, href))
        return page.url

    def extract_form(self, session: BrowserSession) -> FormSnapshot:
        page = session.page
        if page is None:
            raise AdapterError("BROWSER_UNAVAILABLE", "The browser session is not open.")
        already = page.locator("[data-already-applied='true']").count() > 0
        challenge = self.detect_challenge(session)
        fields: list[FormField] = []
        if not already:
            for handle in page.locator("form[data-portal-form='true'] input, form textarea").all():
                name = handle.get_attribute("name") or ""
                if not name or name in {"captcha_answer", "mfa_code"}:
                    continue
                field_type = handle.get_attribute("type") or "text"
                required = handle.get_attribute("required") is not None
                label = name.replace("_", " ").title()
                label_node = page.locator(f"label:has(input[name='{name}'])")
                if label_node.count():
                    text = label_node.first.inner_text().strip()
                    if text:
                        label = text.split("\n")[0].strip()
                fields.append(
                    FormField(
                        field_key=name,
                        label=label,
                        field_type=field_type,
                        required=required,
                        name=name,
                    )
                )
        return FormSnapshot(
            page_url=page.url,
            fields=fields,
            challenge_kind=challenge.kind if challenge else None,
            already_applied=already,
        )

    def fill_verified_fields(
        self, session: BrowserSession, mappings: list[dict[str, Any]], files: dict[str, str]
    ) -> FillResult:
        page = session.page
        if page is None:
            raise AdapterError("BROWSER_UNAVAILABLE", "The browser session is not open.")
        filled: list[str] = []
        selected_cv = None
        for mapping in mappings:
            if mapping.get("status") != "verified":
                continue
            key = str(mapping.get("field_key") or "")
            locator = page.locator(f"[name='{key}']")
            if locator.count() == 0:
                continue
            field_type = locator.first.get_attribute("type") or "text"
            if field_type == "file":
                path = files.get(key)
                if path:
                    locator.first.set_input_files(path)
                    filled.append(key)
                    if key == "tailored_cv":
                        selected_cv = path.rsplit("/", 1)[-1]
            else:
                value = mapping.get("mapped_value")
                if value:
                    locator.first.fill(str(value))
                    filled.append(key)
        screenshot = page.screenshot(full_page=True)
        return FillResult(
            filled_keys=filled, screenshot_png=screenshot, selected_cv_name=selected_cv
        )

    def detect_challenge(self, session: BrowserSession) -> Challenge | None:
        page = session.page
        if page is None:
            return None
        if page.locator("[data-challenge='captcha']").count():
            return Challenge(kind="captcha", message="A simulated CAPTCHA is present.")
        if page.locator("[data-challenge='mfa']").count():
            return Challenge(kind="mfa", message="A simulated MFA prompt is present.")
        if page.locator("[data-challenge='anti_bot']").count():
            return Challenge(kind="anti_bot", message="An anti-bot control is present.")
        return None

    def submit(self, session: BrowserSession) -> SubmitAttempt:
        page = session.page
        if page is None:
            raise AdapterError("BROWSER_UNAVAILABLE", "The browser session is not open.")
        if self.detect_challenge(session) is not None:
            raise AdapterError(
                "CHALLENGE_PRESENT",
                "A CAPTCHA, MFA, or anti-bot challenge is present. Nothing was submitted.",
            )
        page.locator("#submit-application").click()
        page.wait_for_load_state("domcontentloaded")
        return SubmitAttempt(clicked=True, final_url=page.url)

    def read_confirmation(self, session: BrowserSession) -> ConfirmationEvidence | None:
        page = session.page
        if page is None:
            return None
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
        page = session.page
        if page is None:
            return None
        if page.locator("[data-already-applied='true']").count() == 0:
            return None
        return DuplicateEvidence(
            message="The synthetic portal reports this job as already applied.",
            final_url=page.url,
            screenshot_png=page.screenshot(full_page=True),
        )
