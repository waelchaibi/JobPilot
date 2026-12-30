from pydantic import BaseModel, ConfigDict, Field

from app.ai.drafting.schema import DraftClaim

PREPARATION_SCHEMA_VERSION = "1.0"


class TailoredCvResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    claims: list[DraftClaim] = Field(default_factory=list)


class CoverLetterResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1)
    claims: list[DraftClaim] = Field(default_factory=list)
