from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class FormField:
    field_key: str
    label: str
    field_type: str
    required: bool
    name: str


@dataclass
class FormSnapshot:
    page_url: str
    fields: list[FormField] = field(default_factory=list)
    challenge_kind: str | None = None
    already_applied: bool = False


@dataclass
class FillResult:
    filled_keys: list[str] = field(default_factory=list)
    screenshot_png: bytes | None = None
    selected_cv_name: str | None = None


@dataclass
class Challenge:
    kind: str
    message: str


@dataclass
class SubmitAttempt:
    clicked: bool
    final_url: str


@dataclass
class ConfirmationEvidence:
    confirmation_id: str
    final_url: str
    screenshot_png: bytes | None = None
    reliable: bool = True


@dataclass
class DuplicateEvidence:
    message: str
    final_url: str
    screenshot_png: bytes | None = None


class AdapterError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ApplicationPortalAdapter(Protocol):
    adapter_key: str
    implemented: bool

    def can_handle(self, url: str) -> bool: ...

    def open_application(self, session: Any, destination_url: str) -> str: ...

    def extract_form(self, session: Any) -> FormSnapshot: ...

    def fill_verified_fields(
        self, session: Any, mappings: list[dict[str, Any]], files: dict[str, str]
    ) -> FillResult: ...

    def detect_challenge(self, session: Any) -> Challenge | None: ...

    def submit(self, session: Any) -> SubmitAttempt: ...

    def read_confirmation(self, session: Any) -> ConfirmationEvidence | None: ...

    def already_applied(self, session: Any) -> DuplicateEvidence | None: ...
