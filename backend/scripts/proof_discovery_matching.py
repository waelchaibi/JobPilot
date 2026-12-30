#!/usr/bin/env python3
"""Live checks for discovery/matching reliability proof items."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from app.modules.matching.engine import (
    CandidateSnapshot,
    EducationFact,
    ExperienceFact,
    JobSnapshot,
    PreferenceFact,
    RequirementFact,
    score_experience,
)
from app.modules.matching.relations import classify_pair
from app.modules.search.market import build_market_report


def main() -> None:
    print("=== Proof: PyTorch vs PySpark ===")
    rel, method, conf, sim = classify_pair("PyTorch", "PySpark")
    print(f"relationship={rel} method={method} confidence={conf} similarity={sim}")
    assert rel != "strongly_related", rel

    print("\n=== Proof: BS degree with empty education rows ===")
    candidate = CandidateSnapshot(
        id="proof-candidate",
        location="Montpellier",
        skills=(),
        experience=(ExperienceFact("e1", "Co", "AI & ML Engineer", None),),
        education=(EducationFact("ed1", None, None, None, None),),
        projects=(),
        evidence=(),
        preferences=PreferenceFact(),
    )
    job = JobSnapshot(
        id="proof-job",
        title="Junior ML Engineer",
        country="FR",
        location_text="Remote",
        work_arrangement="remote",
        contract_type="contractor",
        seniority="junior",
        salary_min=None,
        salary_max=None,
        salary_currency=None,
        salary_period=None,
        language_requirements=(),
        requirements=(
            RequirementFact(
                "BS in a quantitative discipline",
                "bs in a quantitative discipline",
                "required",
                "education",
            ),
        ),
        description_hash="proof",
    )
    dim = score_experience(candidate, job)
    print(f"experience_dimension_score={dim.score}")
    print(f"strengths={dim.strengths}")
    print(f"unknowns={dim.unknowns}")
    assert dim.score is None
    assert not dim.strengths

    print("\n=== Proof: rate-limited source reported as reused ===")
    with patch("app.modules.search.market.get_or_create_profile") as mock_profile:
        mock_profile.return_value = MagicMock(skills=[])
        payload = build_market_report(
            MagicMock(),
            query={"role": "Data Scientist"},
            jobs=[],
            source_rows=[
                {"status": "reused", "error_code": "RATE_LIMITED", "name": "Remotive"},
                {"status": "succeeded", "error_code": None, "name": "Jobicy"},
            ],
            discovered_count=0,
            duplicate_count=0,
        )
    print(f"sources_fresh={payload['coverage']['sources_fresh']}")
    print(f"sources_reused={payload['coverage']['sources_reused']}")
    assert payload["coverage"]["sources_reused"] == 1
    assert payload["coverage"]["sources_fresh"] == 1

    print("\nAll proof checks passed.")


if __name__ == "__main__":
    main()