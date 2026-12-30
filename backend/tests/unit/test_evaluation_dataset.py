from app.evaluation import SYNTHETIC_JOB_LABEL
from app.evaluation.catalog import JOBS, PROFILES, catalog_manifest
from app.evaluation.pdf import extract_pdf_text, profile_lines, render_cv_pdf


def test_catalog_has_eight_consistent_synthetic_profiles() -> None:
    assert len(PROFILES) >= 8
    keys = [item["profile_key"] for item in PROFILES]
    assert keys == ["P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8"]
    families = {item["role_family"] for item in PROFILES}
    assert "junior_data_engineer" in families
    assert "junior_ai_rag_engineer" in families
    assert "junior_data_scientist" in families
    assert "junior_python_backend" in families
    assert "mid_data_engineer" in families
    assert "senior_ml_engineer" in families
    assert "junior_java_backend" in families
    assert "junior_cloud_devops" in families
    assert any(item.get("career_transition") for item in PROFILES)
    incomplete = [
        item
        for item in PROFILES
        if not item["education"] or item["education"][0].get("end_date") is None
    ]
    assert incomplete
    assert {item["cv_language"] for item in PROFILES} >= {"en", "fr"}
    layouts = {item["cv_layout"] for item in PROFILES}
    assert layouts >= {"one_page", "two_page", "two_column", "line_break"}
    manifest = catalog_manifest()
    assert manifest["p0"]["included_in_synthetic_dataset"] is False
    assert "P0" not in keys


def test_jobs_are_labelled_synthetic_and_cover_required_dimensions() -> None:
    tags = {tag for job in JOBS for tag in job["coverage_tags"]}
    for required in [
        "junior",
        "graduate",
        "internship",
        "mid",
        "senior",
        "staff",
        "france",
        "montpellier",
        "eu_remote",
        "worldwide_remote",
        "unspecified_remote",
        "missing_salary",
        "incomplete_requirements",
        "cdd",
        "alternance",
    ]:
        assert required in tags
    for job in JOBS:
        assert job["synthetic"] is True
        assert job["not_a_real_opportunity"] is True
        assert SYNTHETIC_JOB_LABEL in job["original_description"]
        assert "not a real job opportunity" in job["fixture_label"].lower()


def test_generated_cv_matches_structured_profile() -> None:
    profile = PROFILES[0]
    pdf = render_cv_pdf(profile)
    assert pdf.startswith(b"%PDF")
    text = extract_pdf_text(pdf)
    assert profile["full_name"] in text
    for skill in profile["skills"]:
        assert skill["name"] in text
    for line in profile_lines(profile):
        if line.startswith("Name:"):
            assert profile["full_name"] in text
