"""Generic form extraction, fill, challenge detection, and login observation."""

from __future__ import annotations

import re
from typing import Any

from app.modules.execution.adapters.protocol import (
    AdapterError,
    Challenge,
    FillResult,
    FormField,
    FormSnapshot,
)

SKIP_FIELD_NAMES = {"captcha_answer", "mfa_code", "password", "passwd"}
SKIP_FIELD_TYPES = {"hidden", "submit", "button", "image", "reset", "password"}
CHALLENGE_TEXT = re.compile(
    r"\b(captcha|recaptcha|hcaptcha|one[- ]time code|mfa|multi[- ]factor)\b",
    re.IGNORECASE,
)


def css_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def field_locator(page: Any, name: str):
    return page.locator(f'[name="{css_escape(name)}"]')


def _label_for(page: Any, handle: Any, name: str) -> str:
    label = name.replace("_", " ").title() if name else "Field"
    if name:
        named = page.locator(f'label:has([name="{css_escape(name)}"])')
        if named.count():
            text = named.first.inner_text().strip()
            if text:
                return text.split("\n")[0].strip()
    aria = handle.get_attribute("aria-label")
    if aria:
        return aria.strip()
    placeholder = handle.get_attribute("placeholder")
    if placeholder:
        return placeholder.strip()
    return label


def extract_fields(page: Any) -> list[FormField]:
    fields: list[FormField] = []
    handles = page.locator("input, textarea, select").all()
    for handle in handles:
        name = handle.get_attribute("name") or ""
        field_type = (handle.get_attribute("type") or handle.evaluate("el => el.tagName")).lower()
        if field_type == "textarea":
            field_type = "textarea"
        if field_type == "select":
            field_type = "select"
        if not name or name in SKIP_FIELD_NAMES or field_type in SKIP_FIELD_TYPES:
            continue
        required = handle.get_attribute("required") is not None
        fields.append(
            FormField(
                field_key=name,
                label=_label_for(page, handle, name),
                field_type=field_type or "text",
                required=required,
                name=name,
            )
        )
    return fields


def extract_form(page: Any) -> FormSnapshot:
    already = page.locator("[data-already-applied='true']").count() > 0
    challenge = detect_challenge(page)
    fields = [] if already or login_required(page) else extract_fields(page)
    return FormSnapshot(
        page_url=page.url,
        fields=fields,
        challenge_kind=challenge.kind if challenge else None,
        already_applied=already,
    )


def fill_verified_fields(
    page: Any, mappings: list[dict[str, Any]], files: dict[str, str]
) -> FillResult:
    filled: list[str] = []
    selected_cv = None
    for mapping in mappings:
        if mapping.get("status") != "verified":
            continue
        key = str(mapping.get("field_key") or "")
        if not key or key in SKIP_FIELD_NAMES:
            continue
        locator = field_locator(page, key)
        if locator.count() == 0:
            continue
        field_type = (locator.first.get_attribute("type") or "text").lower()
        tag = locator.first.evaluate("el => el.tagName").lower()
        if field_type == "password":
            continue
        if field_type == "file":
            path = files.get(key)
            if path:
                locator.first.set_input_files(path)
                filled.append(key)
                if key == "tailored_cv":
                    selected_cv = path.rsplit("/", 1)[-1]
            continue
        value = mapping.get("mapped_value")
        if value is None or value == "":
            continue
        if tag == "select":
            locator.first.select_option(str(value))
        elif field_type in {"checkbox", "radio"}:
            if str(value).lower() in {"1", "true", "yes", "on"}:
                locator.first.check()
        else:
            locator.first.fill(str(value))
        filled.append(key)
    screenshot = page.screenshot(full_page=True)
    return FillResult(filled_keys=filled, screenshot_png=screenshot, selected_cv_name=selected_cv)


def detect_challenge(page: Any) -> Challenge | None:
    try:
        if page.locator("[data-challenge='captcha']").count():
            return Challenge(kind="captcha", message="A simulated CAPTCHA is present.")
        if page.locator("[data-challenge='mfa']").count():
            return Challenge(kind="mfa", message="A simulated MFA prompt is present.")
        if page.locator("[data-challenge='anti_bot']").count():
            return Challenge(kind="anti_bot", message="An anti-bot control is present.")
    except Exception:
        return None
    body = ""
    try:
        body = page.locator("body").inner_text(timeout=1000)
    except Exception:
        body = ""
    try:
        if page.locator("iframe[src*='captcha'], iframe[src*='recaptcha']").count():
            return Challenge(kind="captcha", message="A CAPTCHA widget is present.")
        if CHALLENGE_TEXT.search(body or ""):
            if page.locator("[data-challenge]").count() or "captcha" in (body or "").lower():
                lowered = (body or "").lower()
                kind = "mfa" if "mfa" in lowered or "one-time" in lowered else "captcha"
                return Challenge(
                    kind=kind,
                    message="A CAPTCHA, MFA, or anti-bot challenge is present.",
                )
    except Exception:
        return None
    return None


def login_required(page: Any) -> bool:
    try:
        if page.locator("[data-signed-in='true']").count():
            return False
        if page.locator("[data-login-form='true']").count():
            return True
        if page.locator("input[type='password']").count():
            return True
    except Exception:
        return False
    return False


def signed_in(page: Any) -> bool:
    try:
        return page.locator("[data-signed-in='true']").count() > 0
    except Exception:
        return False


def require_page(session: Any):
    page = getattr(session, "page", None)
    if page is None:
        raise AdapterError("BROWSER_UNAVAILABLE", "The browser session is not open.")
    return page
