"""Evaluation metric definitions.

Precision, recall, and accuracy are computed only when labelled ground truth
exists. Unknown and insufficient-evidence outcomes stay distinct from incorrect
matches.
"""

from __future__ import annotations

from typing import Any

METRIC_DEFINITIONS: dict[str, dict[str, Any]] = {
    "cv_skill_recall": {
        "requires_ground_truth": True,
        "definition": (
            "Share of ground-truth skill names recovered in the extracted CV skill lists, "
            "after case-folding. Computed only against the labelled synthetic profile."
        ),
    },
    "cv_skill_precision": {
        "requires_ground_truth": True,
        "definition": (
            "Share of extracted CV skill names that appear in the ground-truth skill list. "
            "Computed only against the labelled synthetic profile."
        ),
    },
    "cv_name_match": {
        "requires_ground_truth": True,
        "definition": "1 if the extracted full name equals the ground-truth name, else 0.",
    },
    "requirement_recall": {
        "requires_ground_truth": True,
        "definition": (
            "Share of ground-truth job requirement names recovered by extraction, "
            "after case-folding. Incomplete listings with an empty ground-truth list "
            "are excluded from this metric."
        ),
    },
    "requirement_precision": {
        "requires_ground_truth": True,
        "definition": (
            "Share of extracted requirement names that appear in the job ground-truth list."
        ),
    },
    "labelled_status_accuracy": {
        "requires_ground_truth": True,
        "definition": (
            "Share of labelled profile-job-requirement probes whose observed skill_status "
            "equals the expected status. Unlabelled pairs are not scored."
        ),
    },
    "verified_match_count": {
        "requires_ground_truth": False,
        "definition": "Count of requirement matches with skill_status verified_match.",
    },
    "related_partial_count": {
        "requires_ground_truth": False,
        "definition": "Count of requirement matches with skill_status related_partial.",
    },
    "confirmed_missing_count": {
        "requires_ground_truth": False,
        "definition": "Count of requirement matches with skill_status confirmed_missing.",
    },
    "unverified_potential_count": {
        "requires_ground_truth": False,
        "definition": (
            "Count of requirement matches with skill_status unverified_potential_match. "
            "These are unknown, not incorrect matches."
        ),
    },
    "insufficient_evidence_count": {
        "requires_ground_truth": False,
        "definition": (
            "Count of requirement matches with skill_status insufficient_evidence, plus "
            "matches whose compatibility_status is insufficient_evidence. Distinct from "
            "confirmed missing skills and from incorrect matches."
        ),
    },
    "recommendation_distribution": {
        "requires_ground_truth": False,
        "definition": "Counts of recommendation labels produced by the existing matching engine.",
    },
}


def _fold(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _set(values: list[str]) -> set[str]:
    return {_fold(item) for item in values if item and item.strip()}


def safe_ratio(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 4)


def skill_recall_precision(
    extracted: list[str], ground_truth: list[str]
) -> dict[str, float | None]:
    extracted_set = _set(extracted)
    truth = _set(ground_truth)
    overlap = extracted_set & truth
    return {
        "cv_skill_recall": safe_ratio(len(overlap), len(truth)),
        "cv_skill_precision": safe_ratio(len(overlap), len(extracted_set)),
    }


def requirement_recall_precision(
    extracted: list[str], ground_truth: list[str]
) -> dict[str, float | None]:
    if not ground_truth:
        return {"requirement_recall": None, "requirement_precision": None, "excluded": True}
    extracted_set = _set(extracted)
    truth = _set(ground_truth)
    overlap = extracted_set & truth
    return {
        "requirement_recall": safe_ratio(len(overlap), len(truth)),
        "requirement_precision": safe_ratio(len(overlap), len(extracted_set)),
        "excluded": False,
    }


def status_bucket(
    requirement_matches: list[dict[str, Any]], compatibility_status: str | None
) -> dict[str, int]:
    counts = {
        "verified_match_count": 0,
        "related_partial_count": 0,
        "confirmed_missing_count": 0,
        "unverified_potential_count": 0,
        "insufficient_evidence_count": 0,
    }
    mapping = {
        "verified_match": "verified_match_count",
        "related_partial": "related_partial_count",
        "confirmed_missing": "confirmed_missing_count",
        "unverified_potential_match": "unverified_potential_count",
        "insufficient_evidence": "insufficient_evidence_count",
    }
    for item in requirement_matches:
        key = mapping.get(str(item.get("skill_status") or ""))
        if key:
            counts[key] += 1
    if compatibility_status == "insufficient_evidence":
        counts["insufficient_evidence_count"] += 1
    return counts


def labelled_status_accuracy(rows: list[dict[str, Any]]) -> dict[str, Any]:
    scored = [
        row
        for row in rows
        if row.get("expected_skill_status") and row.get("observed_skill_status")
    ]
    if not scored:
        return {"labelled_status_accuracy": None, "labelled_probe_count": 0}
    correct = sum(
        1 for row in scored if row["observed_skill_status"] == row["expected_skill_status"]
    )
    return {
        "labelled_status_accuracy": safe_ratio(correct, len(scored)),
        "labelled_probe_count": len(scored),
        "labelled_probe_correct": correct,
    }
