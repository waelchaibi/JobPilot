from pydantic import BaseModel, ConfigDict, Field

INTERVIEW_PREP_SCHEMA_VERSION = "1.0"


class InterviewPrepResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    technical_topics: list[str] = Field(default_factory=list)
    project_questions: list[str] = Field(default_factory=list)
    behavioural_questions: list[str] = Field(default_factory=list)
    system_design_scenarios: list[str] = Field(default_factory=list)
    questions_for_employer: list[str] = Field(default_factory=list)
    preparation_checklist: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "These prompts are preparation material. "
        "They are not the interviewer's actual questions."
    )
    knows_interviewer_questions: bool = False
