from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from app.modules.matching.engine import SCORE_DISCLAIMER
from app.modules.matching.weights import WeightValidationError, normalize_weights

RECOMMENDATIONS = {"prioritize", "consider", "low_priority"}
MATCH_SORT_FIELDS = {"overall_score", "coverage", "created_at", "title"}


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ScoreBreakdown(BaseModel):
    technical_skills: float | None = None
    experience_alignment: float | None = None
    seniority_alignment: float | None = None
    location_contract: float | None = None
    languages: float | None = None
    salary: float | None = None


class EvidenceRefRead(BaseModel):
    entity_type: str
    entity_id: str | None = None
    label: str
    detail: str | None = None


class MatchSettingsRead(BaseModel):
    scoring_version: str
    weights: dict[str, float]
    default_weights: dict[str, float]
    score_disclaimer: str = SCORE_DISCLAIMER
    score_is_hiring_probability: bool = False
    semantic_matching: str = (
        "Scoring version 2.0 classifies each requirement as equivalent, strongly "
        "related, partially related, unrelated, or uncertain. Exact names and "
        "aliases are checked first. Different expressions with the same meaning "
        "are compared with a local multilingual embedding model. Related concepts "
        "never receive a full skill match."
    )


class MatchSettingsWrite(BaseModel):
    weights: dict[str, float]

    @model_validator(mode="after")
    def validate_weights(self) -> "MatchSettingsWrite":
        try:
            self.weights = normalize_weights(self.weights)
        except WeightValidationError as exc:
            raise ValueError(str(exc)) from exc
        return self


class MatchRecalculateRequest(BaseModel):
    job_id: UUID | None = None


class MatchRunAccepted(BaseModel):
    run_id: UUID
    job_id: UUID | None
    status: str
    scoring_version: str


class MatchRunRead(ORMModel):
    id: UUID
    job_id: UUID | None
    status: str
    trigger_type: str
    scoring_version: str
    started_at: datetime | None
    completed_at: datetime | None
    matches_created: int
    error_code: str | None
    error_summary: str | None
    created_at: datetime


class MatchListItem(BaseModel):
    id: UUID
    job_id: UUID
    candidate_id: UUID
    title: str | None
    company_name: str | None
    location_text: str | None
    country: str | None
    job_status: str
    overall_score: float | None
    coverage: float
    recommendation: str
    scoring_version: str
    score_disclaimer: str
    score_is_hiring_probability: bool = False
    compatibility_status: str = "scored"
    confidence: float | None = None
    skill_evidence_coverage: float | None = None
    created_at: datetime


class MatchRead(MatchListItem):
    score_breakdown: ScoreBreakdown
    strengths: list[str]
    gaps: list[str]
    unknowns: list[str]
    concerns: list[str]
    missing_required_skills: list[str] = []
    missing_preferred_skills: list[str] = []
    requirement_matches: list[dict] = []
    evidence_refs: list[EvidenceRefRead]
    profile_snapshot_version: str
    job_snapshot_version: str
    weights_snapshot: dict[str, float]
    match_run_id: UUID | None = None


class MatchCollectionPage(BaseModel):
    items: list[MatchListItem]
    total: int
    skip: int
    limit: int
    score_disclaimer: str = SCORE_DISCLAIMER
    score_is_hiring_probability: bool = False


class MatchHistoryPage(BaseModel):
    items: list[MatchRead]
    total: int
    job_id: UUID


class JobMatchSummary(BaseModel):
    match_id: UUID | None = None
    overall_score: float | None = None
    coverage: float | None = None
    recommendation: str | None = None
