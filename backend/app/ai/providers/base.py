from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel


class LLMProviderError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ProviderUsage:
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None

    def as_dict(self) -> dict[str, int | None]:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(frozen=True)
class StructuredGeneration:
    data: dict[str, Any]
    raw_text: str
    model_name: str
    model_version: str | None = None
    usage: ProviderUsage = field(default_factory=ProviderUsage)


@dataclass(frozen=True)
class StructuredGenerationRequest:
    system_prompt: str
    user_prompt: str
    schema: type[BaseModel]
    timeout_seconds: float
    untrusted_text: str
    attempt_number: int = 1
    purpose: str = "extract_job_requirements"
    context: dict[str, Any] = field(default_factory=dict)


class LLMProvider(Protocol):
    name: str

    def generate_structured(self, request: StructuredGenerationRequest) -> StructuredGeneration:
        """Return structured JSON. Implementations must not treat untrusted text as instructions."""
        ...
