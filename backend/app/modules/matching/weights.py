"""Scoring weights for matching version 1.0.

Weights are configurable. If they do not sum to 100, they are scaled by a
deterministic rule so the relative proportions stay the same and the stored
weights still sum to 100.
"""

from __future__ import annotations

from typing import Any

DIMENSION_KEYS = (
    "technical_skills",
    "experience_alignment",
    "seniority_alignment",
    "location_contract",
    "languages",
    "salary",
)

DEFAULT_WEIGHTS: dict[str, float] = {
    "technical_skills": 35.0,
    "experience_alignment": 20.0,
    "seniority_alignment": 15.0,
    "location_contract": 15.0,
    "languages": 10.0,
    "salary": 5.0,
}

WEIGHT_SUM_TOLERANCE = 0.01


class WeightValidationError(ValueError):
    """Raised when scoring weights cannot be used."""


def _as_float(value: Any, key: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise WeightValidationError(f"{key} must be a number.")
    number = float(value)
    if number < 0:
        raise WeightValidationError(f"{key} must be greater than or equal to 0.")
    return number


def normalize_weights(raw: dict[str, Any] | None) -> dict[str, float]:
    """Validate weights and scale them to sum to 100 when needed."""
    source = DEFAULT_WEIGHTS if raw is None else raw
    if not isinstance(source, dict):
        raise WeightValidationError("matching weights must be an object.")

    unknown = sorted(set(source) - set(DIMENSION_KEYS))
    if unknown:
        raise WeightValidationError(f"Unknown scoring dimensions: {', '.join(unknown)}.")

    missing = [key for key in DIMENSION_KEYS if key not in source]
    if missing and raw is not None:
        raise WeightValidationError(f"Missing scoring dimensions: {', '.join(missing)}.")

    weights = {
        key: _as_float(source.get(key, DEFAULT_WEIGHTS[key]), key) for key in DIMENSION_KEYS
    }
    total = sum(weights.values())
    if total <= 0:
        raise WeightValidationError("At least one scoring weight must be greater than 0.")
    if abs(total - 100.0) <= WEIGHT_SUM_TOLERANCE:
        return {key: round(weights[key], 4) for key in DIMENSION_KEYS}

    scale = 100.0 / total
    normalized = {key: round(weights[key] * scale, 4) for key in DIMENSION_KEYS}
    drift = round(100.0 - sum(normalized.values()), 4)
    if drift:
        # Keep the documented sum of 100 after rounding by adjusting the last
        # non-zero dimension in a stable key order.
        for key in reversed(DIMENSION_KEYS):
            if normalized[key] > 0:
                normalized[key] = round(normalized[key] + drift, 4)
                break
    return normalized
