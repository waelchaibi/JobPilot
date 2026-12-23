from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

DOCUMENT_TYPES = {"base_cv", "tailored_cv", "cover_letter", "portfolio", "other"}
UPLOAD_DOCUMENT_TYPES = {"base_cv", "portfolio", "other"}
APPROVAL_STATUSES = {"uploaded", "draft", "approved", "rejected"}
CLAIM_STATUSES = {"supported", "unsupported"}


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class DocumentClaimRead(ORMModel):
    id: UUID
    document_id: UUID
    claim_text: str
    claim_kind: str
    evidence_id: UUID | None
    evidence_ref_type: str | None
    evidence_ref_id: UUID | None
    validation_status: str
    created_at: datetime


class DocumentRead(ORMModel):
    id: UUID
    candidate_id: UUID
    job_id: UUID | None
    family_id: UUID
    document_type: str
    title: str
    mime_type: str
    original_filename: str | None
    size_bytes: int
    version: int
    generated_by_ai: bool
    approval_status: str
    body_text: str | None = None
    extracted_text: str | None = None
    generation_run_id: UUID | None
    created_at: datetime
    claims: list[DocumentClaimRead] = Field(default_factory=list)
    unsupported_claim_count: int = 0
    submitted_externally: bool = False


class DocumentListItem(ORMModel):
    id: UUID
    candidate_id: UUID
    job_id: UUID | None
    family_id: UUID
    document_type: str
    title: str
    mime_type: str
    original_filename: str | None
    size_bytes: int
    version: int
    generated_by_ai: bool
    approval_status: str
    generation_run_id: UUID | None
    created_at: datetime
    unsupported_claim_count: int = 0
    submitted_externally: bool = False


class DocumentCollection(BaseModel):
    items: list[DocumentListItem]
    total: int
    skip: int
    limit: int


class DocumentGenerateRequest(BaseModel):
    job_id: UUID
    include_cover_letter: bool = True


class DocumentGenerateAccepted(BaseModel):
    run_id: UUID
    job_id: UUID
    status: str
    submitted_externally: bool = False


class GenerationRunRead(ORMModel):
    id: UUID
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


class DocumentApproveRequest(BaseModel):
    acknowledge_unsupported_claims: bool = False


class DocumentRejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=1000)

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class EvidenceItemRead(BaseModel):
    id: str
    entity_type: str
    label: str
    text: str
    evidence_id: str | None = None


class EvidenceRetrievalRead(BaseModel):
    job_id: UUID | None
    items: list[EvidenceItemRead]
    requirement_map: list[dict[str, Any]]
    uploaded_documents_are_untrusted: bool = True
