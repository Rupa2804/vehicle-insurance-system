"""M3: evidence requests move the claim to INFO_REQUESTED and back."""

from fastapi.testclient import TestClient

from fakes import JPEG, FakeStorage
from helpers import assigned_surveyor, customer_claim, staff_headers


def _claim_status(client, claim_id):
    return client.get(f"/claims/{claim_id}").json()["status"]


def _upload_for(client, storage, claim_id, headers, request_id, angle):
    response = client.post(
        f"/claims/{claim_id}/evidence/upload-url",
        json={
            "category": "PHOTO", "angle": angle, "filename": f"{angle}.jpg",
            "content_type": "image/jpeg", "size_bytes": len(JPEG),
            "evidence_request_id": request_id,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    path = response.json()["upload_url"].split("/upload/", 1)[1].split("?", 1)[0]
    storage.put(path, JPEG, "image/jpeg")
    evidence_id = response.json()["evidence"]["id"]
    confirm = client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=headers)
    assert confirm.status_code == 200, confirm.text


def test_request_and_fulfil_restores_status(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "req-owner@example.com")
    officer = staff_headers(client, "req-officer@example.com", "CLAIMS_OFFICER")
    client.patch(f"/claims/{claim_id}/status", json={"status": "UNDER_REVIEW"}, headers=officer)

    created = client.post(
        f"/claims/{claim_id}/evidence-requests",
        json={"message": "Please photograph the rear bumper", "required_angles": ["REAR", "CLOSE_UP"]},
        headers=officer,
    )
    assert created.status_code == 201, created.text
    request_id = created.json()["id"]
    assert _claim_status(client, claim_id) == "INFO_REQUESTED"
    # Officers cannot make manual decisions while information is outstanding.
    assert client.patch(
        f"/claims/{claim_id}/status", json={"status": "APPROVED"}, headers=officer
    ).status_code == 409

    inbox = client.get("/notifications/", headers=customer).json()
    assert inbox[0]["event_type"] == "EVIDENCE_REQUESTED"

    # Fulfilling with an angle missing is refused and names what is missing.
    _upload_for(client, storage, claim_id, customer, request_id, "REAR")
    missing = client.post(f"/evidence-requests/{request_id}/fulfil", headers=customer)
    assert missing.status_code == 400 and "CLOSE_UP" in missing.json()["detail"]

    _upload_for(client, storage, claim_id, customer, request_id, "CLOSE_UP")
    done = client.post(f"/evidence-requests/{request_id}/fulfil", headers=customer)
    assert done.status_code == 200 and done.json()["status"] == "FULFILLED"
    assert _claim_status(client, claim_id) == "UNDER_REVIEW"
    assert client.post(
        f"/evidence-requests/{request_id}/fulfil", headers=customer
    ).status_code == 409
    # No new uploads against a closed request.
    response = client.post(
        f"/claims/{claim_id}/evidence/upload-url",
        json={"category": "PHOTO", "filename": "x.jpg", "content_type": "image/jpeg",
              "size_bytes": 10, "evidence_request_id": request_id},
        headers=customer,
    )
    assert response.status_code == 409


def test_status_restored_only_after_last_request(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "req-multi@example.com")
    officer = staff_headers(client, "req-multi-o@example.com", "CLAIMS_OFFICER")
    first = client.post(
        f"/claims/{claim_id}/evidence-requests", json={"message": "Registration document"},
        headers=officer,
    ).json()["id"]
    second = client.post(
        f"/claims/{claim_id}/evidence-requests", json={"message": "Repair quote"},
        headers=officer,
    ).json()["id"]

    assert client.post(f"/evidence-requests/{first}/cancel", headers=officer).status_code == 200
    assert _claim_status(client, claim_id) == "INFO_REQUESTED"
    # A request with no required angles still needs at least one file.
    assert client.post(f"/evidence-requests/{second}/fulfil", headers=customer).status_code == 400
    _upload_for(client, storage, claim_id, customer, second, "OTHER")
    assert client.post(f"/evidence-requests/{second}/fulfil", headers=customer).status_code == 200
    # The claim was SUBMITTED before the first request, and returns there.
    assert _claim_status(client, claim_id) == "SUBMITTED"

    listed = client.get(f"/claims/{claim_id}/evidence-requests", headers=customer).json()
    assert {item["status"] for item in listed} == {"CANCELLED", "FULFILLED"}


def test_request_permissions(client: TestClient) -> None:
    claim_id, customer = customer_claim(client, "req-perm@example.com")
    _, stranger = customer_claim(client, "req-stranger@example.com")
    officer = staff_headers(client, "req-perm-o@example.com", "CLAIMS_OFFICER")
    finance = staff_headers(client, "req-perm-f@example.com", "FINANCE")

    body = {"message": "Need more photos"}
    assert client.post(f"/claims/{claim_id}/evidence-requests", json=body, headers=customer).status_code == 403
    assert client.post(f"/claims/{claim_id}/evidence-requests", json=body, headers=finance).status_code == 403

    # An assigned surveyor can request evidence.
    _, surveyor = assigned_surveyor(client, claim_id, "req-surveyor@example.com")
    created = client.post(f"/claims/{claim_id}/evidence-requests", json=body, headers=surveyor)
    assert created.status_code == 201
    request_id = created.json()["id"]

    assert client.post(f"/evidence-requests/{request_id}/fulfil", headers=stranger).status_code == 404
    assert client.post(f"/evidence-requests/{request_id}/cancel", headers=customer).status_code == 403
    assert client.post(f"/evidence-requests/{request_id}/cancel", headers=officer).status_code == 200
    assert client.post(f"/evidence-requests/999/cancel", headers=officer).status_code == 404

    assert client.post(
        f"/claims/{claim_id}/evidence-requests",
        json={"message": "Old", "due_date": "2020-01-01"},
        headers=officer,
    ).status_code == 400
