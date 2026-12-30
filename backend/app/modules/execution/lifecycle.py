EXECUTION_STATUSES = (
    "not_started",
    "queued",
    "running",
    "filling",
    "awaiting_user",
    "awaiting_authorization",
    "paused",
    "blocked_challenge",
    "duplicate_blocked",
    "submitting",
    "submitted",
    "submission_unverified",
    "failed",
    "cancelled",
)

POLICY_MODES = (
    "preparation_only",
    "assisted",
    "authorized_automation",
)

TERMINAL_STATUSES = {
    "submitted",
    "submission_unverified",
    "duplicate_blocked",
    "cancelled",
}

ACTIVE_RUN_STATUSES = {"queued", "running"}
TERMINAL_RUN_STATUSES = {"succeeded", "failed"}

STARTABLE_STATUSES = {
    "not_started",
    "failed",
    "awaiting_user",
    "awaiting_authorization",
    "paused",
    "blocked_challenge",
}

SUBMITTABLE_STATUSES = {"awaiting_authorization"}


def can_start(status: str) -> bool:
    return status in STARTABLE_STATUSES


def can_submit(status: str) -> bool:
    return status in SUBMITTABLE_STATUSES
