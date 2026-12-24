"""M4: surveyor findings and reports create draft assessments only."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from fakes import FakeStorage
from helpers import create_surveyor, customer_claim, staff_headers
from workflow_helpers import FINDING, claim_status, upload_photo


def _scheduled(client, email):
    claim_id, customer = customer_claim(client, email)
    officer = staff_headers(client, f"o-{email}", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, f"s-{email}")
    surveyor = staff_headers(client, f"sl-{email}", "SURVEYOR", surveyor_id)
    start = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    inspection = client.post(
        f"/claims/{claim_id}/remote-inspection-requests",
        json={"surveyor_id": surveyor_id, "scheduled_start": start},
        headers=officer,
    ).json()
    return claim_id, customer, officer, surveyor_id, surveyor, inspection["id"]


def test_findings_and_report(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer, officer, surveyor_id, surveyor, inspection_id = _scheduled(
        client, "report@example.com"
    )
    base = f"/inspections/{inspection_id}/findings"
    assert client.post(base, json=FINDING, headers=officer).status_code == 403
    assert client.post(base, json={**FINDING, "severity": "HUGE"}, headers=surveyor).status_code == 422

    evidence_id = upload_photo(client, storage, claim_id, customer, "FRONT")
    first = client.post(base, json={**FINDING, "evidence_id": evidence_id}, headers=surveyor)
    assert first.status_code == 201, first.text
    assert client.get(f"/inspections/{inspection_id}", headers=surveyor).json()["status"] == "IN_PROGRESS"
    second = client.post(
        base, json={**FINDING, "component": "Headlamp", "repair_action": "REPAIR",
                    "estimated_cost": "450.50"}, headers=surveyor,
    ).json()
    third = client.post(base, json={**FINDING, "component": "Mirror"}, headers=surveyor).json()
    assert client.patch(
        f"{base}/{second['id']}", json={"notes": "Lens only"}, headers=surveyor
    ).json()["notes"] == "Lens only"
    assert client.delete(f"{base}/{third['id']}", headers=surveyor).status_code == 200
    assert client.post(base, json={**FINDING, "evidence_id": 999}, headers=surveyor).status_code == 404
    assert len(client.get(base, headers=officer).json()) == 2
    assert client.get(base, headers=customer).status_code == 403

    # Another inspection's finding id cannot be reached through this inspection.
    _, _, _, _, other_surveyor, other_inspection = _scheduled(client, "report-other@example.com")
    other = client.post(
        f"/inspections/{other_inspection}/findings", json=FINDING, headers=other_surveyor
    ).json()
    assert client.patch(
        f"{base}/{other['id']}", json={"notes": "x"}, headers=surveyor
    ).status_code == 404
    assert client.patch(
        f"/inspections/{other_inspection}/findings/{other['id']}", json={"notes": "x"},
        headers=surveyor,
    ).status_code == 404

    report = client.post(
        f"/inspections/{inspection_id}/report",
        json={"findings_summary": "Front end damage", "recommendation": "APPROVE_REPAIR"},
        headers=surveyor,
    )
    assert report.status_code == 200, report.text
    body = report.json()
    assert body["status"] == "COMPLETED" and body["estimated_cost"] == "2250.50"
    assert body["completed_at"] is not None
    assert client.get(f"/surveyors/{surveyor_id}").json()["active_claim_count"] == 0

    assessments = client.get(f"/damage-assessments/claim/{claim_id}", headers=officer).json()
    assert len(assessments) == 2
    assert all(item["approved_cost"] is None for item in assessments)
    assert claim_status(client, claim_id) == "UNDER_REVIEW"
    # Reporting is final, and findings are locked afterwards.
    assert client.post(
        f"/inspections/{inspection_id}/report",
        json={"findings_summary": "Again", "recommendation": "TOTAL_LOSS"}, headers=surveyor,
    ).status_code == 409
    assert client.post(base, json=FINDING, headers=surveyor).status_code == 409
    # Surveyors still cannot decide the claim.
    assert client.patch(
        f"/claims/{claim_id}/status", json={"status": "APPROVED"}, headers=surveyor
    ).status_code == 403


def test_report_needs_findings_and_physical_referral(client: TestClient) -> None:
    claim_id, customer, officer, _, surveyor, inspection_id = _scheduled(
        client, "referral@example.com"
    )
    path = f"/inspections/{inspection_id}/report"
    assert client.post(
        path, json={"findings_summary": "Nothing", "recommendation": "APPROVE_REPAIR"},
        headers=surveyor,
    ).status_code == 400
    referred = client.post(
        path, json={"findings_summary": "Underbody not visible on video",
                    "recommendation": "PHYSICAL_REQUIRED"},
        headers=surveyor,
    )
    assert referred.status_code == 200 and referred.json()["status"] == "REFERRED"

    inspections = client.get(f"/inspections/claim/{claim_id}", headers=officer).json()
    follow_up = [item for item in inspections if item["inspection_type"] == "PHYSICAL"]
    assert len(follow_up) == 1 and follow_up[0]["status"] == "REQUESTED"
    assert follow_up[0]["surveyor_id"] is None
    # The physical inspection is still open, so the claim stays pending.
    assert claim_status(client, claim_id) == "INSPECTION_PENDING"
    assert "INSPECTION_REFERRED" in [
        n["event_type"] for n in client.get("/notifications/", headers=customer).json()
    ]
