from app.modules.applications.pipeline import (
    APPLICATION_STATUSES,
    allowed_next_statuses,
    can_transition,
)


def test_documented_statuses_are_complete() -> None:
    assert APPLICATION_STATUSES[0] == "shortlisted"
    assert "archived" in APPLICATION_STATUSES
    assert "offer" in APPLICATION_STATUSES


def test_shortlisted_can_move_to_preparing() -> None:
    assert can_transition("shortlisted", "preparing")
    assert allowed_next_statuses("shortlisted")[0] == "preparing"


def test_arbitrary_status_jump_is_rejected() -> None:
    assert not can_transition("shortlisted", "offer")
    assert not can_transition("applied", "shortlisted")
    assert not can_transition("archived", "preparing")


def test_same_status_is_allowed() -> None:
    assert can_transition("interview", "interview")
