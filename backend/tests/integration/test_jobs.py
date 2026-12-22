from app.modules.jobs.fetch import FetchedPage

ORIGINAL = (
    "Title: Junior Data Engineer\n"
    "Company: Example Analytics\n"
    "Location: Lyon, France\n"
    "We are hiring a junior data engineer. Python and SQL required."
)


def _import(client, **payload):
    return client.post("/api/v1/jobs/import", json=payload)


def test_text_import_preserves_original_description(client) -> None:
    response = _import(
        client,
        text=ORIGINAL,
        title="Junior Data Engineer",
        company_name="Example Analytics",
        location_text="Lyon, France",
        country="fr",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["created"] is True
    job = body["job"]
    assert job["original_description"] == ORIGINAL
    assert job["title"] == "Junior Data Engineer"
    assert job["country"] == "FR"
    assert job["status"] == "new"
    assert job["source_metadata"]["untrusted"] is True
    assert job["source_metadata"]["import_method"] == "text"
    assert job["canonical_url"] is None


def test_duplicate_text_import_does_not_create_another_record(client) -> None:
    first = _import(client, text=ORIGINAL, title="Junior Data Engineer")
    second = _import(client, text=ORIGINAL, title="Different title should not overwrite")
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["job"]["id"] == first.json()["job"]["id"]
    assert second.json()["job"]["original_description"] == ORIGINAL
    assert second.json()["job"]["title"] == "Junior Data Engineer"
    listed = client.get("/api/v1/jobs")
    assert listed.json()["total"] == 1


def test_duplicate_canonical_url_import_does_not_create_another_record(client) -> None:
    first = _import(
        client,
        url="https://Jobs.Example.com/roles/123/?utm_source=newsletter",
        text=ORIGINAL,
        title="Junior Data Engineer",
    )
    second = _import(
        client,
        url="https://jobs.example.com/roles/123",
        text="A later paste must not replace the original description.",
        title="Changed",
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["created"] is False
    assert second.json()["job"]["id"] == first.json()["job"]["id"]
    assert second.json()["job"]["original_description"] == ORIGINAL
    assert second.json()["job"]["canonical_url"] == "https://jobs.example.com/roles/123"
    assert client.get("/api/v1/jobs").json()["total"] == 1


def test_duplicate_source_external_id_does_not_create_another_record(client) -> None:
    first = _import(client, text=ORIGINAL, external_id="src-123", title="Junior Data Engineer")
    second = _import(
        client,
        text="Different pasted text for the same source identifier.",
        external_id="src-123",
        title="Other",
    )
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["job"]["id"] == first.json()["job"]["id"]
    assert client.get("/api/v1/jobs").json()["total"] == 1


def test_list_detail_shortlist_and_dismiss(client) -> None:
    created = _import(
        client,
        text=ORIGINAL,
        title="Junior Data Engineer",
        company_name="Example Analytics",
        location_text="Lyon, France",
        country="FR",
    ).json()["job"]
    job_id = created["id"]

    listed = client.get("/api/v1/jobs", params={"status": "new", "country": "FR", "role": "Data"})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == job_id
    assert "original_description" not in listed.json()["items"][0]

    detail = client.get(f"/api/v1/jobs/{job_id}")
    assert detail.status_code == 200
    assert detail.json()["original_description"] == ORIGINAL

    shortlisted = client.post(f"/api/v1/jobs/{job_id}/shortlist")
    assert shortlisted.status_code == 200
    assert shortlisted.json()["status"] == "shortlisted"

    dismissed = client.post(
        f"/api/v1/jobs/{job_id}/dismiss", json={"reason": "Not a fit for this search."}
    )
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "dismissed"
    assert dismissed.json()["dismiss_reason"] == "Not a fit for this search."

    filtered = client.get("/api/v1/jobs", params={"status": "dismissed"})
    assert filtered.json()["total"] == 1


def test_missing_job_returns_consistent_error(client) -> None:
    response = client.get("/api/v1/jobs/00000000-0000-0000-0000-000000000001")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "JOB_NOT_FOUND"


def test_import_validation_error_shape(client) -> None:
    response = client.post("/api/v1/jobs/import", json={})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_private_url_import_is_rejected(client) -> None:
    response = _import(client, url="http://127.0.0.1/jobs/1")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "URL_NOT_ALLOWED"


def test_url_import_uses_fetched_source_text(client, monkeypatch) -> None:
    def fake_fetch(url: str) -> FetchedPage:
        assert url == "https://jobs.example.com/roles/456"
        return FetchedPage(
            final_url=url,
            content_type="text/html",
            body=(
                "<html><head><title>ML Engineer</title></head>"
                "<body><p>Original fetched description.</p></body></html>"
            ),
            status_code=200,
        )

    monkeypatch.setattr("app.modules.jobs.service.fetch_public_url", fake_fetch)
    response = _import(client, url="https://jobs.example.com/roles/456")
    assert response.status_code == 201
    job = response.json()["job"]
    assert job["title"] == "ML Engineer"
    assert "Original fetched description." in job["original_description"]
    assert job["source_metadata"]["import_method"] == "url"
    assert job["source_metadata"]["untrusted"] is True


def test_patch_updates_permitted_fields_only(client) -> None:
    job_id = _import(client, text=ORIGINAL, title="Junior Data Engineer").json()["job"]["id"]
    patched = client.patch(
        f"/api/v1/jobs/{job_id}",
        json={"company_name": "Example Analytics", "contract_type": "CDI"},
    )
    assert patched.status_code == 200
    assert patched.json()["company_name"] == "Example Analytics"
    assert patched.json()["original_description"] == ORIGINAL

    rejected = client.patch(
        f"/api/v1/jobs/{job_id}",
        json={"original_description": "Invented replacement"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["original_description"] == ORIGINAL


def test_invalid_status_filter_is_rejected(client) -> None:
    response = client.get("/api/v1/jobs", params={"status": "applied"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"
