from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

CV_SCHEMA_VERSION = "1.0"


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"unknown", "n/a", "none", "null"}:
        return None
    return text


class CvExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str | None = Field(default=None, max_length=255)
    location: str | None = Field(default=None, max_length=255)
    professional_summary: str | None = None
    skills: list[str] = Field(default_factory=list)
    experience: list[dict[str, Any]] = Field(default_factory=list)
    education: list[dict[str, Any]] = Field(default_factory=list)
    languages: list[str] = Field(default_factory=list)

    @field_validator("full_name", "location", "professional_summary", mode="before")
    @classmethod
    def clean_optional(cls, value: Any) -> str | None:
        return _clean(value)

    @field_validator("skills", "languages")
    @classmethod
    def clean_lists(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            text = _clean(item)
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned
