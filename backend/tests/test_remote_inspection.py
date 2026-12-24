"""M4: video inspection requests, scheduling and capacity."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from helpers import create_surveyor, customer_claim, staff_headers
from workflow_helpers import claim_status


def _future(hours: int = 24) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def test_request_then_assign(client: TestClient) -> None:
    claim_id, customer = customer_claim(client, "remote@example.com")
    officer = staff_headers(client, "remote-o@example.com", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, "remote-s@example.com")
    surveyor = staff_headers(client, "remote-sl@example.com", "SURVEYOR", surveyor_id)

    created = client.post(
        f"/claims/{claim_id}/remote-inspection-requests", json={"notes": "Front damage"},
        headers=officer,
    )
    assert created.status_code == 201, created.text
    inspection = created.json()
    assert inspection["inspection_type"] == "REMOTE" and inspection["status"] == "REQUESTED"
    assert claim_status(client, claim_id) == "INSPECTION_PENDING"
    assert "REMOTE_INSPECTION_REQUESTED" in [
        n["event_type"] for n in client.get("/notifications/", headers=customer).json()
    ]
    # One open video inspection per claim.
    assert client.post(
        f"/claims/{claim_id}/remote-inspection-requests", json={}, headers=officer
    ).status_code == 409

    path = f"/inspections/{inspection['id']}/assign"
    assert client.post(path, json={"surveyor_id": surveyor_id}, headers=officer).status_code == 400
    assert client.post(
        path, json={"surveyor_id": surveyor_id, "scheduled_start": "2020-01-01T10:00:00Z"},
        headers=officer,
    ).status_code == 400
    start = _future()
    assigned = client.post(
        path, json={"surveyor_id": surveyor_id, "scheduled_start": start}, headers=officer
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "SCHEDULED"
    assert assigned.json()["surveyor_id"] == surveyor_id
    assert client.get(f"/surveyors/{surveyor_id}").json()["active_claim_count"] == 1
    assert "INSPECTION_ASSIGNED" in [
        n["event_type"] for n in client.get("/notifications/", headers=surveyor).json()
    ]
    assert client.get(f"/inspections/{inspection['id']}", headers=surveyor).status_code == 200

    # Reassigning moves the capacity to the new surveyor.
    other_id = create_surveyor(client, "remote-s2@example.com")
    assert client.post(path, json={"surveyor_id": other_id}, headers=officer).status_code == 200
    assert client.get(f"/surveyors/{surveyor_id}").json()["active_claim_count"] == 0
    assert client.get(f"/surveyors/{other_id}").json()["active_claim_count"] == 1


def test_request_with_surveyor_and_permissions(client: TestClient) -> None:
    claim_id, customer = customer_claim(client, "remote-direct@example.com")
    officer = staff_headers(client, "remote-direct-o@example.com", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, "remote-direct-s@example.com")
    client.patch(f"/surveyors/{surveyor_id}", json={"max_active_inspections": 1})
    surveyor = staff_headers(client, "remote-direct-sl@example.com", "SURVEYOR", surveyor_id)
    path = f"/claims/{claim_id}/remote-inspection-requests"

    assert client.post(path, json={}, headers=customer).status_code == 403
    assert client.post(path, json={}, headers=surveyor).status_code == 403
    assert client.post(path, json={"surveyor_id": surveyor_id}, headers=officer).status_code == 400

    created = client.post(
        path, json={"surveyor_id": surveyor_id, "scheduled_start": _future()}, headers=officer
    )
    assert created.status_code == 201 and created.json()["status"] == "SCHEDULED"
    # The surveyor is now at capacity.
    other_claim, _ = customer_claim(client, "remote-direct-2@example.com")
    assert client.post(
        f"/claims/{other_claim}/remote-inspection-requests",
        json={"surveyor_id": surveyor_id, "scheduled_start": _future()},
        headers=officer,
    ).status_code == 409
    assert client.post(
        f"/inspections/{created.json()['id']}/assign",
        json={"surveyor_id": surveyor_id}, headers=surveyor,
    ).status_code == 403
