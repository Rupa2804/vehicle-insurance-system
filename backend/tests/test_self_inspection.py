"""M4: customer self-inspection with a guided photo checklist."""

from fastapi.testclient import TestClient

from fakes import FakeStorage
from helpers import create_surveyor, customer_claim, staff_headers
from workflow_helpers import FINDING, claim_status, upload_photo

ANGLES = ("FRONT", "REAR", "LEFT", "RIGHT", "ODOMETER", "CLOSE_UP")


def test_self_inspection_flow(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "self@example.com")
    officer = staff_headers(client, "self-officer@example.com", "CLAIMS_OFFICER")

    started = client.post(f"/claims/{claim_id}/self-inspection", headers=customer)
    assert started.status_code == 201, started.text
    inspection = started.json()
    assert inspection["inspection_type"] == "SELF"
    assert inspection["status"] == "IN_PROGRESS" and inspection["surveyor_id"] is None
    assert claim_status(client, claim_id) == "INSPECTION_PENDING"
    # Starting again returns the same open inspection.
    again = client.post(f"/claims/{claim_id}/self-inspection", headers=customer)
    assert again.status_code == 200 and again.json()["id"] == inspection["id"]

    inspection_id = inspection["id"]
    for angle in ANGLES[:-1]:
        upload_photo(client, storage, claim_id, customer, angle, inspection_id)
    checklist = client.get(f"/inspections/{inspection_id}/checklist", headers=customer).json()
    assert checklist["complete"] is False
    assert [item["angle"] for item in checklist["items"] if not item["done"]] == ["CLOSE_UP"]
    missing = client.post(f"/inspections/{inspection_id}/submit", headers=customer)
    assert missing.status_code == 400 and "CLOSE_UP" in missing.json()["detail"]

    upload_photo(client, storage, claim_id, customer, "CLOSE_UP", inspection_id)
    upload_photo(client, storage, claim_id, customer, "INTERIOR", inspection_id)
    checklist = client.get(f"/inspections/{inspection_id}/checklist", headers=customer).json()
    assert checklist["complete"] is True
    assert {"angle": "INTERIOR", "required": False} .items() <= checklist["items"][-1].items()

    submitted = client.post(f"/inspections/{inspection_id}/submit", headers=customer)
    assert submitted.status_code == 200 and submitted.json()["status"] == "SUBMITTED"
    assert "SELF_INSPECTION_SUBMITTED" in [
        n["event_type"] for n in client.get("/notifications/", headers=officer).json()
    ]
    # Locked once submitted: no more photos and no deleting the submitted ones.
    body = {"category": "PHOTO", "angle": "FRONT", "filename": "x.jpg",
            "content_type": "image/jpeg", "size_bytes": 10, "inspection_id": inspection_id}
    assert client.post(
        f"/claims/{claim_id}/evidence/upload-url", json=body, headers=customer
    ).status_code == 409
    evidence_id = checklist["items"][0]["evidence_ids"][0]
    assert client.delete(
        f"/claims/{claim_id}/evidence/{evidence_id}", headers=customer
    ).status_code == 409

    # The self-inspection alone never completes or approves anything.
    assert client.patch(
        f"/inspections/{inspection_id}", json={"status": "COMPLETED"}, headers=officer
    ).status_code == 409
    assert claim_status(client, claim_id) == "INSPECTION_PENDING"

    # An officer assigns a surveyor to review it; the surveyor reports.
    surveyor_id = create_surveyor(client, "self-reviewer@example.com")
    surveyor = staff_headers(client, "self-reviewer-login@example.com", "SURVEYOR", surveyor_id)
    assigned = client.post(
        f"/inspections/{inspection_id}/assign", json={"surveyor_id": surveyor_id}, headers=officer
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "SUBMITTED"
    assert client.get(f"/claims/{claim_id}/evidence", headers=surveyor).status_code == 200
    assert client.post(
        f"/inspections/{inspection_id}/findings", json=FINDING, headers=surveyor
    ).status_code == 201
    report = client.post(
        f"/inspections/{inspection_id}/report",
        json={"findings_summary": "Bumper needs replacing", "recommendation": "APPROVE_REPAIR"},
        headers=surveyor,
    )
    assert report.status_code == 200, report.text
    assert report.json()["status"] == "COMPLETED"
    assert claim_status(client, claim_id) == "UNDER_REVIEW"


def test_self_inspection_rules(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "self-rules@example.com")
    _, stranger = customer_claim(client, "self-stranger@example.com")
    officer = staff_headers(client, "self-rules-o@example.com", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, "self-rules-s@example.com")
    surveyor = staff_headers(client, "self-rules-sl@example.com", "SURVEYOR", surveyor_id)

    assert client.post(f"/claims/{claim_id}/self-inspection", headers=stranger).status_code == 404
    assert client.post(f"/claims/{claim_id}/self-inspection", headers=officer).status_code == 403
    inspection_id = client.post(
        f"/claims/{claim_id}/self-inspection", headers=customer
    ).json()["id"]
    assert client.get(f"/inspections/{inspection_id}/checklist", headers=stranger).status_code == 404
    assert client.post(f"/inspections/{inspection_id}/submit", headers=stranger).status_code == 404
    # Unassigned surveyors cannot see it; reviewers are assigned only after submission.
    assert client.get(f"/inspections/{inspection_id}/checklist", headers=surveyor).status_code == 404
    assert client.post(
        f"/inspections/{inspection_id}/assign", json={"surveyor_id": surveyor_id}, headers=officer
    ).status_code == 409
    # Cancelling it returns the claim to review.
    assert client.patch(
        f"/inspections/{inspection_id}", json={"status": "CANCELLED"}, headers=officer
    ).status_code == 200
    assert claim_status(client, claim_id) == "UNDER_REVIEW"
