from __future__ import annotations

from typing import Any

from app.modules.execution.adapters.protocol import AdapterError


class PlannedAdapter:
    implemented = False

    def __init__(self, adapter_key: str) -> None:
        self.adapter_key = adapter_key

    def can_handle(self, url: str) -> bool:
        return False

    def _refuse(self) -> None:
        raise AdapterError(
            "ADAPTER_NOT_IMPLEMENTED",
            f"The {self.adapter_key} adapter is planned and disabled.",
        )

    def open_application(self, session: Any, destination_url: str) -> str:
        self._refuse()
        return destination_url

    def extract_form(self, session: Any):
        self._refuse()

    def fill_verified_fields(self, session: Any, mappings: list, files: dict):
        self._refuse()

    def detect_challenge(self, session: Any):
        self._refuse()

    def submit(self, session: Any):
        self._refuse()

    def read_confirmation(self, session: Any):
        self._refuse()

    def already_applied(self, session: Any):
        self._refuse()
