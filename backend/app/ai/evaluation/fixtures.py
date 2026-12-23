import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures"


@dataclass(frozen=True)
class EvaluationFixture:
    id: str
    description: str
    output: dict[str, Any]
    expected: dict[str, Any]
    fail_attempts: int = 0
    notes: str | None = None


def load_evaluation_fixtures() -> list[EvaluationFixture]:
    fixtures: list[EvaluationFixture] = []
    for path in sorted(_FIXTURE_DIR.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        fixtures.append(
            EvaluationFixture(
                id=payload["id"],
                description=payload["description"],
                output=payload["output"],
                expected=payload["expected"],
                fail_attempts=int(payload.get("fail_attempts", 0)),
                notes=payload.get("notes"),
            )
        )
    return fixtures


def fixture_by_description(description: str) -> EvaluationFixture | None:
    for fixture in load_evaluation_fixtures():
        if fixture.description == description:
            return fixture
    return None
