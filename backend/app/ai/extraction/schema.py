from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EXTRACTION_SCHEMA_VERSION = "1.1"

RequirementType = Literal["required", "preferred", "inferred", "unknown"]
RequirementCategory = Literal["technical", "language", "experience", "education", "other"]

UNKNOWN_SENTINELS = {
    "",
    "unknown",
    "n/a",
    "na",
    "none",
    "null",
    "not stated",
    "not specified",
    "unspecified",
    "ambiguous",
}


def _clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    cleaned = value.strip()
    if cleaned.lower() in UNKNOWN_SENTINELS:
        return None
    return cleaned


class ExtractedRequirement(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=255)
    normalized_name: str | None = Field(default=None, max_length=255)
    requirement_type: RequirementType
    category: RequirementCategory
    importance: str | None = Field(default=None, max_length=50)
    evidence_text: str | None = Field(default=None, max_length=2000)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @field_validator("requirement_type", mode="before")
    @classmethod
    def normalize_requirement_type(cls, value: Any) -> Any:
        if isinstance(value, str) and value.strip().lower() == "explicit":
            return "required"
        return value

    @field_validator("name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be empty")
        return cleaned

    @field_validator("normalized_name", "importance", "evidence_text")
    @classmethod
    def clean_optional_strings(cls, value: str | None) -> str | None:
        return _clean_optional_str(value)


class JobExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, max_length=500)
    company_name: str | None = Field(default=None, max_length=255)
    location_text: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=8)
    work_arrangement: str | None = Field(default=None, max_length=50)
    contract_type: str | None = Field(default=None, max_length=50)
    seniority: str | None = Field(default=None, max_length=50)
    salary_min: int | None = Field(default=None, ge=0)
    salary_max: int | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, min_length=3, max_length=3)
    salary_period: str | None = Field(default=None, max_length=20)
    language_requirements: list[str] | None = None
    required_experience: str | None = Field(default=None, max_length=255)
    education_requirements: str | None = None
    responsibilities: list[str] | None = None
    application_requirements: list[str] | None = None
    requirements: list[ExtractedRequirement] = Field(default_factory=list)

    @field_validator("required_experience", "education_requirements", mode="before")
    @classmethod
    def clean_requirement_text(cls, value: Any) -> str | None:
        return _clean_optional_str(value)

    @field_validator("responsibilities", "application_requirements")
    @classmethod
    def clean_optional_lists(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for item in value:
            text = _clean_optional_str(item)
            if text:
                cleaned.append(text)
        return cleaned

    @field_validator(
        "title",
        "company_name",
        "location_text",
        "country",
        "work_arrangement",
        "contract_type",
        "seniority",
        "salary_currency",
        "salary_period",
        mode="before",
    )
    @classmethod
    def clean_optional_strings(cls, value: Any) -> str | None:
        return _clean_optional_str(value)

    @field_validator("country")
    @classmethod
    def uppercase_country(cls, value: str | None) -> str | None:
        return value.upper() if value else None

    @field_validator("salary_currency")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else None

    @field_validator("language_requirements")
    @classmethod
    def clean_languages(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for item in value:
            text = _clean_optional_str(item)
            if text:
                cleaned.append(text)
        return cleaned


def _normalize_requirement(item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    normalized = dict(item)
    name = _clean_optional_str(normalized.get("name"))
    if name:
        normalized["name"] = name
        if not _clean_optional_str(normalized.get("normalized_name")):
            normalized["normalized_name"] = " ".join(name.lower().split())
    return normalized


def normalize_extraction_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Coerce unknown sentinels to null. Does not invent missing job fields."""
    normalized = dict(payload)
    for key in (
        "title",
        "company_name",
        "location_text",
        "country",
        "work_arrangement",
        "contract_type",
        "seniority",
        "salary_currency",
        "salary_period",
        "required_experience",
        "education_requirements",
    ):
        if key in normalized:
            normalized[key] = _clean_optional_str(normalized.get(key))
    if "requirements" in normalized and isinstance(normalized["requirements"], list):
        normalized["requirements"] = [
            _normalize_requirement(item) for item in normalized["requirements"]
        ]
    return normalized
