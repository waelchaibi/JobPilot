from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.modules.preparation.lifecycle import PREPARATION_STATUSES


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PreparationQuestionRead(BaseModel):
    question_key: str
    question_text: str
    status: str
    answer_text: str | None = None
    source_evidence_ref: str | None = None


class PreparationAnswerWrite(BaseModel):
    question_key: str = Field(min_length=1, max_length=100)
    answer_text: str = Field(min_length=1, max_length=4000)


class PreparationAnswersPatch(BaseModel):
    answers: list[PreparationAnswerWrite]


class PreparationDocumentSummary(BaseModel):
    id: UUID
    document_type: str
    title: str
    version: int
    mime_type: str
    body_text: str | None = None
    approval_status: str
    unsupported_claim_count: int = 0


class PreparationClaimRead(BaseModel):
    claim_text: str
    claim_kind: str
    validation_status: str


class PreparationRunAccepted(BaseModel):
    run_id: UUID
    preparation_id: UUID
    job_id: UUID
    status: str
    submitted_externally: bool = False


class PreparationRunRead(ORMModel):
    id: UUID
    preparation_id: UUID
    candidate_id: UUID
    job_id: UUID
    status: str
    trigger_type: str
    prompt_name: str
    prompt_version: str
    schema_version: str
    provider: str | None
    model_name: str | None
    model_version: str | None
    usage_metadata: dict[str, Any]
    evidence_snapshot: list[Any]
    output_document_ids: list[Any]
    submitted_externally: bool
    error_code: str | None
    error_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime


class PreparationVersionRead(BaseModel):
    version: int
    tailored_cv: PreparationDocumentSummary | None = None
    cover_letter: PreparationDocumentSummary | None = None
    analysis: dict[str, Any] = Field(default_factory=dict)
    questions: list[PreparationQuestionRead] = Field(default_factory=list)
    created_at: datetime | None = None


class PreparationRead(BaseModel):
    id: UUID
    candidate_id: UUID
    job_id: UUID
    application_id: UUID | None
    status: str
    current_version: int
    profile_snapshot_hash: str | None
    job_snapshot_hash: str | None
    submitted_externally: bool = False
    allowed_next_statuses: list[str] = Field(default_factory=list)
    disclaimer: str
    job: dict[str, Any]
    analysis: dict[str, Any] = Field(default_factory=dict)
    questions: list[PreparationQuestionRead] = Field(default_factory=list)
    tailored_cv: PreparationDocumentSummary | None = None
    cover_letter: PreparationDocumentSummary | None = None
    claims: list[PreparationClaimRead] = Field(default_factory=list)
    versions: list[int] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PreparationListItem(BaseModel):
    id: UUID
    job_id: UUID
    status: str
    current_version: int
    title: str | None = None
    company_name: str | None = None
    submitted_externally: bool = False
    updated_at: datetime


class PreparationCollection(BaseModel):
    items: list[PreparationListItem]
    total: int
    skip: int
    limit: int


class PreparationCompareRead(BaseModel):
    master_cv: dict[str, Any] | None
    tailored_cv: dict[str, Any] | None
    master_unchanged: bool
    submitted_externally: bool = False


def validate_status_filter(status: str | None) -> str | None:
    if status is None:
        return None
    if status not in PREPARATION_STATUSES:
        raise ValueError("Unknown preparation status filter.")
    return status
