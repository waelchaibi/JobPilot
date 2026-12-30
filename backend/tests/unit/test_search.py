from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

from app.modules.search.dedup import same_vacancy_records
from app.modules.search.filters import is_senior_listing, job_matches_query, role_matches_text
from app.modules.search.locations import infer_country, location_matches
from app.modules.search.normalize import (
    description_similarity,
    listing_fingerprint,
    normalize_listing,
    plain_text,
)
from app.modules.search.ranking import compatibility_score, junior_priority, sort_key
from app.modules.sources.connectors.fixture import FixtureSuccessConnector
from app.modules.sources.protocol import NormalizedJobListing


def _job(**overrides):
    values = {
        "id": uuid4(),
        "title": "Junior AI Engineer",
        "company_name": "Example",
        "location_text": "Paris, France",
        "country": "FR",
        "work_arrangement": "hybrid",
        "contract_type": "cdi",
        "seniority": "junior",
        "salary_max": 45000,
        "published_at": datetime.now(UTC),
        "original_description": "Python required. Junior AI Engineer in Paris.",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_role_match_ignores_optional_junior_token() -> None:
    assert role_matches_text("Data Engineer", "Junior Data Engineer")
    assert not role_matches_text("Engineering Manager", "Junior Data Engineer")


def test_role_match_does_not_treat_ai_as_a_substring() -> None:
    assert role_matches_text("Junior AI Engineer in Paris", "AI Engineer")
    assert role_matches_text("Machine learning engineer", "AI Engineer")
    assert not role_matches_text("Email marketing manager", "AI Engineer")
    assert not role_matches_text("Junior Data Engineer", "AI Engineer")


def test_search_filters_keep_unknown_values_and_honor_exclusions() -> None:
    query = {
        "role": "AI Engineer",
        "locations": ["France", "Luxembourg"],
        "keywords": ["Python"],
        "exclusions": ["internship"],
        "work_arrangements": ["hybrid"],
        "contract_types": ["cdi"],
        "salary_min": 40000,
        "experience_levels": ["Junior", "Graduate"],
    }
    assert job_matches_query(_job(), query)
    assert job_matches_query(_job(seniority=None, work_arrangement=None, contract_type=None), query)
    assert job_matches_query(_job(title="Senior AI Engineer", seniority="senior"), query)
    assert not job_matches_query(_job(original_description="Python internship for students"), query)
    assert not job_matches_query(
        _job(title="Office manager", original_description="Reception"), query
    )
    assert not job_matches_query(
        _job(
            title="Software Engineer Fullstack",
            original_description="The team builds AI products and needs an engineer in Paris.",
        ),
        query,
    )


def test_junior_priority_changes_order_without_changing_scores() -> None:
    junior = _job(title="Junior AI Engineer", seniority="junior")
    senior = _job(title="Senior AI Engineer", seniority="senior")
    query = {"experience_levels": ["Junior"], "prioritize_junior": True}
    assert junior_priority(junior, query) is True
    assert junior_priority(senior, query) is False
    ranked = sorted(
        [(junior, 70.0), (senior, 90.0)],
        key=lambda item: sort_key(item[0], item[1], query),
    )
    assert ranked[0][0] is junior
    assert ranked[0][1] == 70.0
    assert ranked[1][1] == 90.0
    unspecified = _job(title="AI Engineer", seniority=None)
    assert is_senior_listing(senior) is True
    assert is_senior_listing(junior) is False
    assert is_senior_listing(_job(title="Internal Tools AI Engineer", seniority=None)) is False
    assert junior_priority(_job(title="Internal Tools AI Engineer", seniority=None), query) is False
    ordered = sorted(
        [(senior, 100.0), (unspecified, 40.0), (junior, 20.0)],
        key=lambda item: sort_key(item[0], item[1], query),
    )
    assert [item[0].title for item in ordered] == [
        "Junior AI Engineer",
        "AI Engineer",
        "Senior AI Engineer",
    ]
    assert compatibility_score(SimpleNamespace(overall_score=None, score_breakdown={}), []) is None
    assert (
        compatibility_score(
            SimpleNamespace(overall_score=None, score_breakdown={"technical_skills": None}),
            [SimpleNamespace(category="technical")],
        )
        is None
    )
    junior_unscored = _job(title="Stage Data IA", seniority="junior")
    senior_scored = _job(title="Senior AI Engineer", seniority="senior")
    ranked_unscored = sorted(
        [(junior_unscored, None), (senior_scored, 90.0)],
        key=lambda item: sort_key(item[0], item[1], query),
    )
    assert ranked_unscored[0][0] is senior_scored
    assert (
        compatibility_score(
            SimpleNamespace(overall_score=64.0, score_breakdown={"technical_skills": 64.0}),
            [SimpleNamespace(category="technical")],
        )
        == 64.0
    )


def test_location_matching_accepts_countries_cities_and_remote_europe() -> None:
    assert infer_country("Paris, France") == "FR"
    assert infer_country("Luxembourg") == "LU"
    assert location_matches(
        requested=["France", "Luxembourg"],
        location_text="Paris",
        country="FR",
    )
    assert location_matches(
        requested=["France"],
        location_text="Europe",
        country=None,
        work_arrangement="remote",
    )
    assert not location_matches(
        requested=["Luxembourg"],
        location_text="Berlin, Germany",
        country="DE",
    )
    assert not location_matches(
        requested=["France", "Luxembourg"],
        location_text="US Only",
        country=None,
        work_arrangement="remote",
    )
    assert not location_matches(
        requested=["France", "Luxembourg"],
        location_text="Canada, UK, USA",
        country=None,
        work_arrangement="remote",
    )
    assert not location_matches(
        requested=["France", "Luxembourg"],
        location_text="North America",
        country=None,
        work_arrangement="remote",
    )
    assert not location_matches(
        requested=["France", "Luxembourg"],
        location_text="Remote",
        country=None,
        work_arrangement="remote",
    )
    assert not location_matches(
        requested=["France"],
        location_text="Canada, Europe, USA",
        country=None,
        work_arrangement="remote",
    )
    assert location_matches(
        requested=["France"],
        location_text="Europe",
        country=None,
        work_arrangement="remote",
    )
    assert location_matches(
        requested=["France", "Luxembourg"],
        location_text="Austria, Belgium, France, Luxembourg",
        country=None,
        work_arrangement="remote",
    )


def test_normalization_and_fingerprint_do_not_invent_fields() -> None:
    listing = NormalizedJobListing(
        source_name="fixture_success",
        external_id="1",
        url="https://jobs.example.test/1",
        title="  Junior AI Engineer  ",
        company_name="Fixture Intelligence",
        location_text="Paris, France",
        description="<p>Python required.</p>",
        fetched_at=datetime.now(UTC),
    )
    assert listing_fingerprint(listing)
    assert "Python required." in plain_text(listing.description)
    similar = description_similarity(
        "Python required for this role", "Python required for this role"
    )
    assert similar == 1
    assert listing.salary_min is None
    zero_pay = normalize_listing(
        NormalizedJobListing(
            source_name="remoteok",
            external_id="zero",
            url="https://jobs.example.test/zero",
            title="AI Engineer",
            salary_min=0,
            salary_max=0,
            description="Python required.",
            fetched_at=datetime.now(UTC),
        )
    )
    assert zero_pay.salary_min is None
    assert zero_pay.salary_max is None


def test_normalize_clips_fields_to_column_limits() -> None:
    listing = NormalizedJobListing(
        source_name="himalayas",
        external_id="x" * 300,
        url="https://jobs.example.test/" + ("a" * 2100),
        title="t" * 600,
        company_name="c" * 300,
        location_text=", ".join(f"Country {index}" for index in range(40)),
        country="FRA",
        seniority="s" * 80,
        contract_type="k" * 80,
        description="Python required.",
        fetched_at=datetime.now(UTC),
    )
    normalized = normalize_listing(listing)
    assert normalized.external_id is not None and len(normalized.external_id) == 255
    assert normalized.url is not None and len(normalized.url) == 2048
    assert normalized.title is not None and len(normalized.title) == 500
    assert normalized.company_name is not None and len(normalized.company_name) == 255
    assert normalized.location_text is not None and len(normalized.location_text) <= 255
    assert normalized.seniority is not None and len(normalized.seniority) == 50
    assert normalized.contract_type is not None and len(normalized.contract_type) == 50
    assert normalized.country == "FRA"
    assert normalized.salary_min is None
    multi = normalize_listing(
        NormalizedJobListing(
            source_name="himalayas",
            external_id="multi",
            url="https://jobs.example.test/multi",
            title="AI Engineer",
            location_text="France, Luxembourg, Germany",
            description="Python required.",
            fetched_at=datetime.now(UTC),
        )
    )
    assert multi.country is None


def test_same_vacancy_merges_cross_source_copies_but_not_other_cities() -> None:
    description = "Python required for this forward deployed engineering role in Europe."
    assert same_vacancy_records(
        company_a="Tailscale",
        title_a="Senior Forward-Deployed Engineer",
        location_a="Canada, UK, USA",
        description_a=description,
        company_b="Tailscale",
        title_b="Senior Forward-Deployed Engineer",
        location_b="Austria, Belgium, France, Luxembourg",
        description_b=description,
    )
    assert not same_vacancy_records(
        company_a="Tailscale",
        title_a="Senior Forward-Deployed Engineer",
        location_a="Paris, France",
        description_a=description,
        company_b="Tailscale",
        title_b="Senior Forward-Deployed Engineer",
        location_b="Luxembourg",
        description_b=description,
    )
    assert not same_vacancy_records(
        company_a="Tailscale",
        title_a="Senior Forward-Deployed Engineer",
        location_a="Paris, France",
        description_a=description,
        company_b="Tailscale",
        title_b="Enterprise Account Executive",
        location_b="Paris, France",
        description_b=description,
    )


def test_fixture_search_listings_include_a_duplicate_only_when_searching() -> None:
    connector = FixtureSuccessConnector()
    default = connector.fetch_jobs({})
    searched = connector.fetch_jobs({"search": {"role": "AI Engineer"}})
    assert len(default.listings) == 2
    assert len(searched.listings) == 5
    titles = [item.title for item in searched.listings]
    assert titles.count("Junior AI Engineer") == 2
