def test_empty_profile_bootstrap(client) -> None:
    response = client.get("/api/v1/profile")
    assert response.status_code == 200
    body = response.json()
    assert body["full_name"] is None
    assert body["email"] is None
    assert body["phone"] is None
    assert body["location"] is None
    assert body["professional_summary"] is None
    assert body["skills"] == []
    assert body["evidence"] == []
    assert body["experience"] == []
    assert body["education"] == []
    assert body["projects"] == []
    assert body["preferences"]["target_roles"] == []
    assert body["id"]
    assert body["created_at"]
    assert body["updated_at"]


def test_create_retrieve_and_update_profile(client) -> None:
    created = client.put(
        "/api/v1/profile",
        json={
            "full_name": "Alex Martin",
            "email": "alex.martin@example.com",
            "phone": None,
            "location": "Lyon, France",
            "professional_summary": "Owner-provided summary.",
            "preferences": {
                "target_roles": ["Data Engineer"],
                "target_countries": ["FR"],
                "contract_types": ["CDI"],
                "work_arrangements": ["hybrid"],
                "seniority_levels": ["junior"],
                "salary_min": 35000,
                "salary_max": 45000,
                "salary_currency": "eur",
                "languages": ["French", "English"],
                "matching_weights": None,
            },
            "experience": [
                {
                    "company": "Example Co",
                    "job_title": "Intern",
                    "location": "Lyon",
                    "start_date": "2024-01-01",
                    "end_date": "2024-06-01",
                    "description": "Owner-provided internship.",
                }
            ],
            "education": [
                {
                    "institution": "Example University",
                    "degree": "MSc",
                    "field_of_study": "Computer Science",
                    "start_date": "2022-09-01",
                    "end_date": "2024-06-30",
                    "description": None,
                }
            ],
            "projects": [
                {
                    "name": "Example project",
                    "description": "Owner-provided project.",
                    "technologies": ["Python"],
                    "url": None,
                    "outcomes": None,
                }
            ],
        },
    )
    assert created.status_code == 200
    created_body = created.json()
    assert created_body["full_name"] == "Alex Martin"
    assert created_body["preferences"]["salary_currency"] == "EUR"
    assert created_body["experience"][0]["company"] == "Example Co"

    retrieved = client.get("/api/v1/profile")
    assert retrieved.status_code == 200
    assert retrieved.json()["email"] == "alex.martin@example.com"
    assert retrieved.json()["education"][0]["institution"] == "Example University"

    updated = client.patch(
        "/api/v1/profile",
        json={"location": "Paris, France", "professional_summary": "Updated summary."},
    )
    assert updated.status_code == 200
    updated_body = updated.json()
    assert updated_body["location"] == "Paris, France"
    assert updated_body["full_name"] == "Alex Martin"
    assert updated_body["professional_summary"] == "Updated summary."


def test_profile_validation_error_shape(client) -> None:
    response = client.put("/api/v1/profile", json={"email": "not-an-email"})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "VALIDATION_ERROR"


def test_skills_create_update_and_delete(client) -> None:
    created = client.post(
        "/api/v1/profile/skills",
        json={"name": "Python", "proficiency": "intermediate", "experience_level": None},
    )
    assert created.status_code == 201
    skill_id = created.json()["id"]
    assert created.json()["normalized_name"] == "python"

    listed = client.get("/api/v1/profile/skills")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    patched = client.patch(
        f"/api/v1/profile/skills/{skill_id}",
        json={"proficiency": "advanced"},
    )
    assert patched.status_code == 200
    assert patched.json()["proficiency"] == "advanced"

    missing = client.patch(
        "/api/v1/profile/skills/00000000-0000-0000-0000-000000000001",
        json={"proficiency": "beginner"},
    )
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "SKILL_NOT_FOUND"

    deleted = client.delete(f"/api/v1/profile/skills/{skill_id}")
    assert deleted.status_code == 204
    assert client.get("/api/v1/profile/skills").json()["total"] == 0


def test_add_evidence(client) -> None:
    skill = client.post("/api/v1/profile/skills", json={"name": "SQL"}).json()
    created = client.post(
        "/api/v1/profile/evidence",
        json={
            "skill_id": skill["id"],
            "evidence_type": "project",
            "title": "Owner-provided evidence",
            "description": "Confirmed by the candidate.",
            "verified_by_candidate": True,
        },
    )
    assert created.status_code == 201
    listed = client.get("/api/v1/profile/evidence")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["title"] == "Owner-provided evidence"
