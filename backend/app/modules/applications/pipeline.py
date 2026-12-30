APPLICATION_STATUSES = (
    "shortlisted",
    "preparing",
    "ready_for_review",
    "applied",
    "screening",
    "interview",
    "assessment",
    "offer",
    "rejected",
    "withdrawn",
    "archived",
)

TERMINAL_STATUSES = {"rejected", "withdrawn", "archived"}
CLOSED_FOR_REMINDERS = TERMINAL_STATUSES | {"offer"}

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "shortlisted": {"preparing", "withdrawn", "archived"},
    "preparing": {"ready_for_review", "shortlisted", "withdrawn", "archived"},
    "ready_for_review": {"applied", "preparing", "withdrawn", "archived"},
    "applied": {"screening", "interview", "assessment", "offer", "rejected", "withdrawn"},
    "screening": {"interview", "assessment", "offer", "rejected", "withdrawn"},
    "interview": {"screening", "assessment", "offer", "rejected", "withdrawn"},
    "assessment": {"interview", "offer", "rejected", "withdrawn"},
    "offer": {"rejected", "withdrawn", "archived"},
    "rejected": {"archived"},
    "withdrawn": {"archived"},
    "archived": set(),
}

CANDIDATE_EVENT_TYPES = {
    "note",
    "recruiter_reply",
    "interview",
    "assessment",
    "outcome",
    "other",
}

SYSTEM_EVENT_TYPES = {
    "created",
    "status_change",
    "follow_up_scheduled",
    "reminder_due",
    "interview_prep",
    "execution_submitted",
}


def allowed_next_statuses(current: str) -> list[str]:
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    return [status for status in APPLICATION_STATUSES if status in allowed]


def can_transition(current: str, target: str) -> bool:
    if current == target:
        return True
    return target in ALLOWED_TRANSITIONS.get(current, set())
