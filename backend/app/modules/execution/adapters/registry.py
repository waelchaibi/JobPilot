from __future__ import annotations

from app.modules.execution.adapters.planned import PlannedAdapter
from app.modules.execution.adapters.protocol import AdapterError
from app.modules.execution.adapters.synthetic import SyntheticLocalAdapter

PLANNED_ADAPTER_KEYS = (
    "greenhouse",
    "lever",
    "workday",
    "smartrecruiters",
    "linkedin_easy_apply",
    "generic_career_page",
)

_SYNTHETIC = SyntheticLocalAdapter()
_PLANNED = {key: PlannedAdapter(key) for key in PLANNED_ADAPTER_KEYS}


def planned_adapter(adapter_key: str) -> PlannedAdapter:
    return _PLANNED[adapter_key]


def list_adapters() -> list[dict[str, object]]:
    rows = [{"adapter_key": _SYNTHETIC.adapter_key, "implemented": True, "enabled": True}]
    rows.extend(
        {"adapter_key": key, "implemented": False, "enabled": False} for key in PLANNED_ADAPTER_KEYS
    )
    return rows


def adapter_for_url(url: str):
    if _SYNTHETIC.can_handle(url):
        return _SYNTHETIC
    lowered = url.lower()
    for key in PLANNED_ADAPTER_KEYS:
        token = key.replace("_", "")
        if key.replace("_", ".") in lowered or token in lowered.replace("-", ""):
            raise AdapterError(
                "ADAPTER_NOT_IMPLEMENTED",
                f"The {key} adapter is planned and disabled.",
            )
    raise AdapterError(
        "DESTINATION_NOT_ALLOWED",
        "Execution can open only the synthetic local portal.",
    )
