"""Shared steps for the inspection workflow tests."""

from fakes import JPEG, FakeStorage


def upload_photo(client, storage: FakeStorage, claim_id, headers, angle, inspection_id=None):
    body = {
        "category": "PHOTO", "angle": angle, "filename": f"{angle.lower()}.jpg",
        "content_type": "image/jpeg", "size_bytes": len(JPEG),
    }
    if inspection_id is not None:
        body["inspection_id"] = inspection_id
    response = client.post(f"/claims/{claim_id}/evidence/upload-url", json=body, headers=headers)
    assert response.status_code == 201, response.text
    path = response.json()["upload_url"].split("/upload/", 1)[1].split("?", 1)[0]
    storage.put(path, JPEG, "image/jpeg")
    evidence_id = response.json()["evidence"]["id"]
    confirm = client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=headers)
    assert confirm.status_code == 200, confirm.text
    return evidence_id


def claim_status(client, claim_id):
    return client.get(f"/claims/{claim_id}").json()["status"]


FINDING = {
    "component": "Front bumper",
    "damage_type": "Crack",
    "severity": "MODERATE",
    "repair_action": "REPLACE",
    "estimated_cost": "1800.00",
}
