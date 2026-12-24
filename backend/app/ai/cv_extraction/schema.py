from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

CV_SCHEMA_VERSION = "1.1"
FactOrigin = Literal["explicit", "inferred"]


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"unknown", "n/a", "none", "null"}:
        return None
    return text


def _clean_list(value: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for item in value or []:
        text = _clean(item)
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned


class CvFactEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=2000)
    origin: FactOrigin = "explicit"
    evidence_text: str | None = Field(default=None, max_length=2000)

    @field_validator("field", "value", mode="before")
    @classmethod
    def strip_required(cls, value: Any) -> str:
        cleaned = _clean(value)
        if not cleaned:
            raise ValueError("fact field and value are required")
        return cleaned

    @field_validator("evidence_text", mode="before")
    @classmethod
    def clean_evidence(cls, value: Any) -> str | None:
        return _clean(value)


class CvExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=255)
    professional_summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    technical_skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks_and_tools: list[str] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    education: list[dict[str, Any]] = Field(default_factory=list)
    projects: list[dict[str, Any]] = Field(default_factory=list)
    certifications: list[dict[str, Any]] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)
    years_of_experience: str | None = Field(default=None, max_length=100)
    facts: list[CvFactEvidence] = Field(default_factory=list)

    @field_validator(
        "full_name",
        "email",
        "phone",
        "location",
        "professional_summary",
        "years_of_experience",
        mode="before",
    )
    @classmethod
    def clean_optional(cls, value: Any) -> str | None:
        return _clean(value)

    @field_validator(
        "skills",
        "technical_skills",
        "programming_languages",
        "frameworks_and_tools",
        "languages",
    )
    @classmethod
    def clean_lists(cls, value: list[str]) -> list[str]:
        return _clean_list(value)

    def combined_skills(self) -> list[str]:
        return _clean_list(
            [
                *self.skills,
                *self.technical_skills,
                *self.programming_languages,
                *self.frameworks_and_tools,
            ]
        )

    def has_any_fact(self) -> bool:
        return bool(
            self.full_name
            or self.email
            or self.phone
            or self.location
            or self.professional_summary
            or self.combined_skills()
            or self.experience
            or self.education
            or self.projects
            or self.certifications
            or self.languages
            or self.years_of_experience
        )


def classify_cv_extraction(
    result: CvExtractionResult, source_text: str | None = None
) -> str:
    """Classify extraction quality. Empty facts are never succeeded."""
    if not result.has_any_fact():
        return "empty"
    from app.ai.cv_extraction.complete import cv_record_is_incomplete

    has_identity = bool(result.full_name or result.email or result.phone)
    has_skills = bool(result.combined_skills())
    has_history = bool(result.experience or result.education)
    if cv_record_is_incomplete(result, source_text):
        return "partial"
    if has_identity and (has_skills or has_history):
        return "succeeded"
    return "partial"


def normalize_cv_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Fill compatible skill lists without inventing missing facts."""
    normalized = dict(payload)
    raw_skills = normalized.get("skills") if isinstance(normalized.get("skills"), list) else []
    skills = _clean_list(raw_skills)
    technical = _clean_list(
        normalized.get("technical_skills")
        if isinstance(normalized.get("technical_skills"), list)
        else []
    )
    languages_prog = _clean_list(
        normalized.get("programming_languages")
        if isinstance(normalized.get("programming_languages"), list)
        else []
    )
    tools = _clean_list(
        normalized.get("frameworks_and_tools")
        if isinstance(normalized.get("frameworks_and_tools"), list)
        else []
    )
    combined = _clean_list([*skills, *technical, *languages_prog, *tools])
    normalized["skills"] = combined
    if not technical and combined:
        normalized["technical_skills"] = combined
    return normalized
