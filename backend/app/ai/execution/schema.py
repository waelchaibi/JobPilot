from pydantic import BaseModel, ConfigDict, Field

EXECUTION_SCHEMA_VERSION = "1.0"


class FormFieldClassification(BaseModel):
    model_config = ConfigDict(extra="forbid")

    canonical_key: str | None = Field(default=None, max_length=100)
