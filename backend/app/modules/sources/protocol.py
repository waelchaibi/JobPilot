from datetime import datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field


class ConnectorError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class NormalizedJobListing(BaseModel):
    source_name: str
    external_id: str | None = None
    url: str | None = None
    title: str | None = None
    company_name: str | None = None
    location_text: str | None = None
    country: str | None = None
    work_arrangement: str | None = None
    contract_type: str | None = None
    seniority: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    description: str | None = None
    published_at: datetime | None = None
    fetched_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConnectorFetchResult(BaseModel):
    listings: list[NormalizedJobListing]
    pages_fetched: int = 0
    errors: list[str] = Field(default_factory=list)
    raw_items_seen: int = 0
    filter_stats: dict[str, int] = Field(default_factory=dict)


class JobSourceConnector(Protocol):
    source_name: str
    source_type: str
    connector_key: str

    def fetch_jobs(self, configuration: dict[str, Any]) -> ConnectorFetchResult: ...

    def fetch_job_details(
        self, external_id: str, configuration: dict[str, Any]
    ) -> NormalizedJobListing | None: ...
