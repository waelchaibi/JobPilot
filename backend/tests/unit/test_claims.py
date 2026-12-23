from app.ai.drafting.schema import DraftClaim
from app.modules.documents.claims import check_claim, validate_draft_claims
from app.modules.documents.evidence import EvidenceItem

PYTHON = EvidenceItem(id="skill-python", entity_type="skill", label="Python", text="Python")
SQL = EvidenceItem(id="skill-sql", entity_type="skill", label="SQL", text="SQL")


def test_supported_claim_matches_profile_skill() -> None:
    result = check_claim(
        DraftClaim(claim_text="I have experience with Python.", claim_kind="skill"),
        [PYTHON, SQL],
    )
    assert result.validation_status == "supported"
    assert result.evidence_ref_type == "skill"


def test_unsupported_claim_is_flagged_when_profile_lacks_evidence() -> None:
    result = check_claim(
        DraftClaim(claim_text="I have experience with Kubernetes.", claim_kind="skill"),
        [PYTHON, SQL],
    )
    assert result.validation_status == "unsupported"
    assert result.evidence_ref_id is None


def test_cited_unknown_evidence_is_unsupported() -> None:
    result = check_claim(
        DraftClaim(
            claim_text="I have experience with Python.",
            claim_kind="skill",
            cited_evidence_ids=["missing-id"],
        ),
        [PYTHON],
    )
    assert result.validation_status == "unsupported"


def test_body_scan_flags_unsupported_factual_sentence() -> None:
    results = validate_draft_claims(
        [],
        "I have experience with Python. I have experience with Kubernetes.",
        [PYTHON],
    )
    statuses = {item.claim_text: item.validation_status for item in results}
    assert statuses["I have experience with Python."] == "supported"
    assert statuses["I have experience with Kubernetes."] == "unsupported"
