PREPARATION_STATUSES = (
    "not_started",
    "preparing",
    "draft",
    "ready_for_review",
    "ready",
)

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "not_started": {"preparing"},
    "preparing": {"draft", "not_started"},
    "draft": {"preparing", "ready_for_review"},
    "ready_for_review": {"draft", "ready", "preparing"},
    "ready": {"preparing"},
}

FORBIDDEN_STATUSES = {
    "submitted",
    "applied",
    "screening",
    "interview",
    "assessment",
    "offer",
    "rejected",
    "withdrawn",
    "archived",
}


def can_transition(current: str, target: str) -> bool:
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())


def allowed_next_statuses(current: str) -> list[str]:
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    return [status for status in PREPARATION_STATUSES if status in allowed]
