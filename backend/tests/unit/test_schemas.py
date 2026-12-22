import pytest
from pydantic import ValidationError

from app.modules.profile.schemas import (
    EvidenceWrite,
    PreferencesWrite,
    SkillWrite,
    normalize_skill_name,
)


def test_normalize_skill_name() -> None:
    assert normalize_skill_name("  Machine   Learning ") == "machine learning"


def test_preferences_reject_inverted_salary_range() -> None:
    with pytest.raises(ValidationError):
        PreferencesWrite(salary_min=80000, salary_max=40000)


def test_skill_rejects_blank_name() -> None:
    with pytest.raises(ValidationError):
        SkillWrite(name="   ")


def test_skill_rejects_unknown_proficiency() -> None:
    with pytest.raises(ValidationError):
        SkillWrite(name="Python", proficiency="wizard")


def test_evidence_rejects_unknown_type() -> None:
    with pytest.raises(ValidationError):
        EvidenceWrite(evidence_type="invented", title="Example")
