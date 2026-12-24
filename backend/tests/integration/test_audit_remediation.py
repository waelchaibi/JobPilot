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
