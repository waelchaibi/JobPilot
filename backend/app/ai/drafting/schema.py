from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DRAFT_SCHEMA_VERSION = "1.0"

ClaimKind = Literal[
    "skill",
    "experience",
    "education",
    "project",
    "result",
    "qualification",
    "language",
    "date",
    "title",
    "other",
]


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_text: str = Field(min_length=1, max_length=1000)
    claim_kind: ClaimKind = "other"
    cited_evidence_ids: list[str] = Field(default_factory=list)


class ApplicationDraftResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cv_title: str = Field(min_length=1, max_length=255)
    cv_body: str = Field(min_length=1)
    cover_letter_title: str = Field(min_length=1, max_length=255)
    cover_letter_body: str = Field(min_length=1)
    cv_suggestions: list[str] = Field(default_factory=list)
    claims: list[DraftClaim] = Field(default_factory=list)
