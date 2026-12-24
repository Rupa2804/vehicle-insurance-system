"""M4: claims officer decisions require professional review."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from fakes import FakeStorage
from helpers import create_surveyor, customer_claim, staff_headers
from workflow_helpers import FINDING, claim_status


def test_full_review_to_approval(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "decide@example.com")
    officer = staff_headers(client, "decide-o@example.com", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, "decide-s@example.com")
    surveyor = staff_headers(client, "decide-sl@example.com", "SURVEYOR", surveyor_id)
    status_path = f"/claims/{claim_id}/status"

    assert client.patch(status_path, json={"status": "UNDER_REVIEW"}, headers=officer).status_code == 200
    gate = client.patch(status_path, json={"status": "APPROVED"}, headers=officer)
    assert gate.status_code == 409 and "inspection" in gate.json()["detail"]

    start = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    inspection_id = client.post(
        f"/claims/{claim_id}/remote-inspection-requests",
        json={"surveyor_id": surveyor_id, "scheduled_start": start}, headers=officer,
    ).json()["id"]
    # No decisions while the inspection is open.
    assert client.patch(
        status_path, json={"status": "REJECTED", "reason": "x"}, headers=officer
    ).status_code == 409

    client.post(f"/inspections/{inspection_id}/findings", json=FINDING, headers=surveyor)
    client.post(
        f"/inspections/{inspection_id}/report",
        json={"findings_summary": "Bumper", "recommendation": "APPROVE_REPAIR"}, headers=surveyor,
    )
    assert claim_status(client, claim_id) == "UNDER_REVIEW"

    gate = client.patch(status_path, json={"status": "APPROVED"}, headers=officer)
    assert gate.status_code == 409 and "assessment" in gate.json()["detail"]

    assessment = client.get(f"/damage-assessments/claim/{claim_id}", headers=officer).json()[0]
    assert assessment["approved_cost"] is None
    assert client.post(
        f"/damage-assessments/{assessment['id']}/approve",
        json={"approved_cost": "1700.00"}, headers=officer,
    ).status_code == 200

    approved = client.patch(status_path, json={"status": "APPROVED"}, headers=officer)
    assert approved.status_code == 200, approved.text
    timeline = [e["event_type"] for e in client.get(f"/claims/{claim_id}/timeline", headers=customer).json()]
    assert timeline[0] == "CLAIM_APPROVED"
    assert "INSPECTION_COMPLETED" in timeline


def test_rejection_needs_reason(client: TestClient) -> None:
    claim_id, customer = customer_claim(client, "reject@example.com")
    officer = staff_headers(client, "reject-o@example.com", "CLAIMS_OFFICER")
    path = f"/claims/{claim_id}/status"
    client.patch(path, json={"status": "UNDER_REVIEW"}, headers=officer)
    assert client.patch(path, json={"status": "REJECTED"}, headers=officer).status_code == 400
    assert client.patch(
        path, json={"status": "REJECTED", "reason": "   "}, headers=officer
    ).status_code == 400
    assert client.patch(
        path, json={"status": "REJECTED", "reason": "Policy lapsed"}, headers=officer
    ).status_code == 200
