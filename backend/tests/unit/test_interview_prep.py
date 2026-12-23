from app.ai.interview.schema import InterviewPrepResult
from app.ai.interview.service import prepare_interview_pack
from app.ai.providers.fixture_provider import FixtureProvider


def test_fixture_interview_pack_does_not_claim_interviewer_questions() -> None:
    pack, metadata = prepare_interview_pack(
        FixtureProvider(),
        job_description="Junior Data Engineer. Required: Python, SQL.",
        evidence_block="Python ETL project",
        context={
            "job_title": "Junior Data Engineer",
            "company_name": "Northwind",
            "requirements": [{"name": "Python"}, {"name": "SQL"}],
            "evidence": [
                {
                    "id": "project-1",
                    "entity_type": "project",
                    "label": "Python ETL project",
                    "text": "Used Python and SQL.",
                }
            ],
        },
    )
    assert metadata["provider"] == "fixture"
    assert pack.knows_interviewer_questions is False
    assert "not the interviewer's actual questions" in pack.disclaimer
    assert "Python" in pack.technical_topics
    InterviewPrepResult.model_validate(pack.model_dump())
