from app.modules.documents.evidence import EvidenceItem
from app.modules.preparation.cv import build_verified_cv_body
from app.modules.preparation.facts import (
    drop_unverified_skill_sentences,
    sanitize_preparation_body,
    skill_is_verified,
)
from app.modules.preparation.letter import build_verified_letter_body
from app.modules.preparation.lifecycle import can_transition
from app.modules.preparation.questions import build_questions
from app.modules.preparation.render import render_text_pdf
from app.modules.profile.models import CandidatePreferences, CandidateProfile, CandidateSkill


def _p1_like_profile() -> CandidateProfile:
    profile = CandidateProfile(
        full_name="Lea Martin",
        location="Montpellier, France",
        professional_summary=(
            "Junior data engineer after a six-month internship. Builds SQL transforms "
            "and small Python jobs. Has not used Spark in production."
        ),
    )
    profile.preferences = CandidatePreferences(
        salary_min=None, salary_max=None, languages=["French"]
    )
    profile.skills = [
        CandidateSkill(name="Python", normalized_name="python"),
        CandidateSkill(name="SQL", normalized_name="sql"),
        CandidateSkill(name="Airflow", normalized_name="airflow"),
    ]
    profile.experience = []
    profile.education = []
    profile.projects = []
    profile.evidence = []
    return profile


def test_lifecycle_has_no_submission_status() -> None:
    assert can_transition("not_started", "preparing")
    assert can_transition("draft", "ready_for_review")
    assert can_transition("ready_for_review", "ready")
    assert not can_transition("ready", "applied")
    assert not can_transition("draft", "submitted")


def test_pdf_starts_with_magic_bytes() -> None:
    payload = render_text_pdf("Tailored CV", "Lea Martin\nPython, SQL")
    assert payload.startswith(b"%PDF")
    assert b"Skill: Spark" not in payload


def test_absent_skill_claim_is_removed_and_verified_negation_stays() -> None:
    body = (
        "I have experience with Python. I have experience with Spark. "
        "Has not used Spark in production."
    )
    cleaned = drop_unverified_skill_sentences(body, ["Spark"])
    assert "Python" in cleaned
    assert "experience with Spark" not in cleaned
    assert "Has not used Spark in production." in cleaned


def test_summary_mention_does_not_verify_an_absent_skill() -> None:
    profile = _p1_like_profile()
    evidence = [
        EvidenceItem(
            id="profile:summary",
            entity_type="profile",
            label="Professional summary",
            text=profile.professional_summary or "",
        )
    ]
    assert skill_is_verified("Python", profile, evidence) is True
    assert skill_is_verified("Spark", profile, evidence) is False


def test_verified_cv_uses_profile_skills_and_omits_spark_from_the_skill_list() -> None:
    profile = _p1_like_profile()
    body = build_verified_cv_body(
        profile,
        {"requirements": [{"name": "Python"}, {"name": "Spark"}, {"name": "SQL"}]},
    )
    assert "Lea Martin" in body
    assert "Python" in body
    assert "SQL" in body
    skills_line = next(line for line in body.splitlines() if "Python" in line and "," in line)
    assert "Spark" not in skills_line


def test_cover_letter_uses_verified_skills_only() -> None:
    profile = _p1_like_profile()
    body = build_verified_letter_body(profile, {"title": "Data Engineer", "company_name": "Hexa"})
    assert "Python" in body
    assert "has not been submitted" in body
    assert "Skill: Spark" not in body


def test_sanitize_falls_back_when_every_sentence_claimed_an_absent_skill() -> None:
    cleaned = sanitize_preparation_body(
        "I have experience with Spark.",
        forbidden_skills=["Spark"],
        fallback="Lea Martin\nPython, SQL",
    )
    assert cleaned == "Lea Martin\nPython, SQL"


def test_missing_salary_and_start_date_need_user_input() -> None:
    profile = CandidateProfile(full_name="Lea Martin")
    profile.preferences = CandidatePreferences(
        salary_min=None, salary_max=None, languages=["French"]
    )
    profile.skills = [CandidateSkill(name="Python", normalized_name="python")]
    questions = build_questions(profile, {"application_requirements": []})
    statuses = {item["question_key"]: item["status"] for item in questions}
    assert statuses["salary_expectation"] == "needs_user_input"
    assert statuses["start_date"] == "needs_user_input"
