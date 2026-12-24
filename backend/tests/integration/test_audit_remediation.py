from io import BytesIO
from pathlib import Path

OWNER_CV = Path(__file__).resolve().parents[1] / "fixtures" / "owner_cv_structure.txt"


def test_verify_maps_education_keys_and_keeps_language_levels(client) -> None:
    uploaded = client.post(
        "/api/v1/documents/upload",
        files={
            "file": (
                "cv.txt",
                BytesIO(OWNER_CV.read_bytes()),
                "text/plain",
            )
        },
        data={"document_type": "base_cv"},
    )
    assert uploaded.status_code == 201
    extracted = client.post(f"/api/v1/profile/cv/{uploaded.json()['id']}/extract")
    assert extracted.status_code == 200
    body = extracted.json()
    assert body["status"] in {"succeeded", "partial"}
    assert body["verified"] is False
    profile_before = client.get("/api/v1/profile").json()
    assert profile_before["education"] == []
    assert profile_before["full_name"] is None

    facts = body["extracted_facts"]
    # Simulate a client that still sends the model keys and split languages.
    facts["education"] = [
        {
            "title": item.get("degree") or item.get("title"),
            "school": item.get("institution") or item.get("school"),
            "duration": item.get("duration"),
        }
        for item in facts["education"]
    ]
    facts["languages"] = ["Français", "Niveau C2", "Anglais", "Niveau C1"]
    verified = client.post(
        f"/api/v1/profile/cv/extractions/{body['id']}/verify",
        json={"facts": facts, "confirm": True, "overwrite_existing": True},
    )
    assert verified.status_code == 200
    profile = client.get("/api/v1/profile").json()
    schools = {item["institution"] for item in profile["education"]}
    degrees = {item["degree"] for item in profile["education"]}
    assert schools >= {"Ecole Ipssi Montpellier", "ESPRIT"}
    assert any(name and "IPEIEM" in name for name in schools)
    assert all(item["degree"] and item["institution"] for item in profile["education"])
    assert None not in degrees
    assert profile["preferences"]["languages"] == [
        "Français (Niveau C2)",
        "Anglais (Niveau C1)",
    ]
    assert any(item["start_date"] for item in profile["experience"])
    assert any(
        "RAG" in (item["name"] or "") or "RAG" in (item["description"] or "")
        for item in profile["projects"]
    )


def test_unverified_requirement_is_not_listed_as_missing(client) -> None:
    client.put(
        "/api/v1/profile",
        json={"full_name": "Alex Martin", "location": "Montpellier, France"},
    )
    skill = client.post("/api/v1/profile/skills", json={"name": "Python"})
    assert skill.status_code == 201
    imported = client.post(
        "/api/v1/jobs/import",
        json={
            "text": (
                "Stage Data IA in Montpellier, France. Python is required. "
                "Appétence pour la data is required."
            ),
            "title": "Stage Data IA",
            "company_name": "Example Studio",
            "location_text": "Montpellier, France",
            "country": "FR",
        },
    )
    assert imported.status_code == 201
    job_id = imported.json()["job"]["id"]
    analyzed = client.post(f"/api/v1/jobs/{job_id}/analyze")
    assert analyzed.status_code == 202
    accepted = client.post("/api/v1/matches/recalculate", json={"job_id": job_id})
    assert accepted.status_code == 202
    listed = client.get("/api/v1/matches").json()
    current = next(item for item in listed["items"] if item["job_id"] == job_id)
    detail = client.get(f"/api/v1/matches/{current['id']}").json()
    statuses = {
        item["original_wording"]: item.get("skill_status")
        for item in detail["requirement_matches"]
    }
    assert statuses["Python"] == "verified_match"
    appetence = next(
        name for name in statuses if "appétence" in name.lower() or "appetence" in name.lower()
    )
    assert statuses[appetence] == "unverified_potential_match"
    appetence_match = next(
        item for item in detail["requirement_matches"] if item["original_wording"] == appetence
    )
    assert appetence_match["verification_status"] == "unverified_potential_match"
    assert appetence not in detail["missing_required_skills"]
    assert detail["score_breakdown"]["technical_skills"] == 100.0
    assert detail["compatibility_status"] == "scored"


def test_kubernetes_has_one_confirmed_missing_status(client) -> None:
    client.put(
        "/api/v1/profile",
        json={"full_name": "Alex Martin", "location": "Montpellier, France"},
    )
    skill = client.post("/api/v1/profile/skills", json={"name": "Python"})
    assert skill.status_code == 201
    imported = client.post(
        "/api/v1/jobs/import",
        json={
            "text": (
                "Stage Data IA in Montpellier, France. Python is required. "
                "Kubernetes is required."
            ),
            "title": "Stage Python Kubernetes",
            "company_name": "Example Kubernetes",
            "location_text": "Montpellier, France",
            "country": "FR",
        },
    )
    assert imported.status_code == 201
    job_id = imported.json()["job"]["id"]
    analyzed = client.post(f"/api/v1/jobs/{job_id}/analyze")
    assert analyzed.status_code == 202
    accepted = client.post("/api/v1/matches/recalculate", json={"job_id": job_id})
    assert accepted.status_code == 202
    listed = client.get("/api/v1/matches").json()
    current = next(item for item in listed["items"] if item["job_id"] == job_id)
    detail = client.get(f"/api/v1/matches/{current['id']}").json()
    kubernetes = next(
        item for item in detail["requirement_matches"] if item["original_wording"] == "Kubernetes"
    )
    assert kubernetes["relationship"] == "unrelated"
    assert kubernetes["skill_status"] == "confirmed_missing"
    assert kubernetes["verification_status"] == "confirmed_missing"
    assert "Kubernetes" in detail["missing_required_skills"]
    assert detail["score_breakdown"]["technical_skills"] == 50.0
    assert any("Kubernetes" in item and "confirmed missing" in item for item in detail["gaps"])
    assert not any(
        "Kubernetes" in item and "not a confirmed" in item for item in detail["unknowns"]
    )


def test_location_only_match_is_insufficient_evidence(client) -> None:
    client.put(
        "/api/v1/profile",
        json={
            "full_name": "Alex Martin",
            "location": "Montpellier, France",
            "preferences": {"target_countries": ["FR"]},
        },
    )
    skill = client.post("/api/v1/profile/skills", json={"name": "Python"})
    assert skill.status_code == 201
    imported = client.post(
        "/api/v1/jobs/import",
        json={
            "text": (
                "Senior AI Engineer in Montpellier, France. "
                "The team builds internal products for clients."
            ),
            "title": "Senior AI Engineer",
            "company_name": "Example Location",
            "location_text": "Montpellier, France",
            "country": "FR",
        },
    )
    job_id = imported.json()["job"]["id"]
    client.post(f"/api/v1/jobs/{job_id}/analyze")
    client.post("/api/v1/matches/recalculate", json={"job_id": job_id})
    listed = client.get("/api/v1/matches").json()
    current = next(item for item in listed["items"] if item["job_id"] == job_id)
    detail = client.get(f"/api/v1/matches/{current['id']}").json()
    assert detail["score_breakdown"]["technical_skills"] is None
    assert detail["score_breakdown"]["location_contract"] == 100.0
    assert detail["overall_score"] is None
    assert detail["compatibility_status"] == "insufficient_evidence"
    assert current["overall_score"] is None
    assert current["compatibility_status"] == "insufficient_evidence"
    assert detail["recommendation"] == "insufficient_evidence"
    assert current["recommendation"] == "insufficient_evidence"
    assert detail["recommendation"] not in {"prioritize", "consider", "low_priority"}
