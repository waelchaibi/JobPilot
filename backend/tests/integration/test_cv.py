from io import BytesIO

CV_TEXT = """Name: Alex Candidate
Location: Paris, France
Summary: Junior engineer focused on Python.
Skills: Python, SQL
Languages: French, English
Experience: Built internal data tools.
Education: Computer science degree.
"""


def test_cv_facts_are_not_authoritative_until_verified(client) -> None:
    uploaded = client.post(
        "/api/v1/documents/upload",
        files={"file": ("cv.txt", BytesIO(CV_TEXT.encode("utf-8")), "text/plain")},
        data={"document_type": "base_cv"},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]

    extracted = client.post(f"/api/v1/profile/cv/{document_id}/extract")
    assert extracted.status_code == 200
    body = extracted.json()
    assert body["status"] == "succeeded"
    assert body["verified"] is False
    assert body["authoritative"] is False
    assert body["extracted_facts"]["full_name"] == "Alex Candidate"
    assert "Python" in body["extracted_facts"]["skills"]

    profile = client.get("/api/v1/profile")
    assert profile.json()["full_name"] is None
    assert profile.json()["skills"] == []

    verified = client.post(
        f"/api/v1/profile/cv/extractions/{body['id']}/verify",
        json={"facts": body["extracted_facts"], "confirm": True},
    )
    assert verified.status_code == 200
    assert verified.json()["verified"] is True
    assert verified.json()["authoritative"] is True

    profile = client.get("/api/v1/profile")
    assert profile.json()["full_name"] == "Alex Candidate"
    assert {item["name"] for item in profile.json()["skills"]} >= {"Python", "SQL"}


def test_cv_verification_requires_confirmation(client) -> None:
    uploaded = client.post(
        "/api/v1/documents/upload",
        files={"file": ("cv.txt", BytesIO(CV_TEXT.encode("utf-8")), "text/plain")},
        data={"document_type": "base_cv"},
    )
    extracted = client.post(f"/api/v1/profile/cv/{uploaded.json()['id']}/extract")
    rejected = client.post(
        f"/api/v1/profile/cv/extractions/{extracted.json()['id']}/verify",
        json={"facts": extracted.json()["extracted_facts"], "confirm": False},
    )
    assert rejected.status_code == 422
    profile = client.get("/api/v1/profile")
    assert profile.json()["full_name"] is None


ORDINARY_FRENCH_CV = """Camille Martin
Lyon, France

Profil
Ingénieure junior.

Compétences
Python, SQL

Expérience
Stage data
"""


def test_ordinary_french_cv_without_labels_stays_unverified(client) -> None:
    uploaded = client.post(
        "/api/v1/documents/upload",
        files={"file": ("cv.txt", BytesIO(ORDINARY_FRENCH_CV.encode("utf-8")), "text/plain")},
        data={"document_type": "base_cv"},
    )
    extracted = client.post(f"/api/v1/profile/cv/{uploaded.json()['id']}/extract")
    assert extracted.status_code == 200
    body = extracted.json()
    assert body["status"] in {"succeeded", "partial"}
    assert body["verified"] is False
    assert body["authoritative"] is False
    assert body["extracted_facts"]["full_name"] == "Camille Martin"
    assert "Python" in body["extracted_facts"]["skills"]
    profile = client.get("/api/v1/profile").json()
    assert profile["full_name"] is None
    assert profile["skills"] == []


def test_verify_does_not_overwrite_manual_profile_facts(client) -> None:
    client.patch("/api/v1/profile", json={"full_name": "Manual Name", "location": "Nantes"})
    uploaded = client.post(
        "/api/v1/documents/upload",
        files={"file": ("cv.txt", BytesIO(CV_TEXT.encode("utf-8")), "text/plain")},
        data={"document_type": "base_cv"},
    )
    extracted = client.post(f"/api/v1/profile/cv/{uploaded.json()['id']}/extract")
    verified = client.post(
        f"/api/v1/profile/cv/extractions/{extracted.json()['id']}/verify",
        json={"facts": extracted.json()["extracted_facts"], "confirm": True},
    )
    assert verified.status_code == 200
    profile = client.get("/api/v1/profile").json()
    assert profile["full_name"] == "Manual Name"
    assert profile["location"] == "Nantes"
    assert {item["name"] for item in profile["skills"]} >= {"Python", "SQL"}
