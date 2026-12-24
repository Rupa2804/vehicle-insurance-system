"""M3: evidence upload, confirmation, viewing and deletion."""

from fastapi.testclient import TestClient

from fakes import JPEG, PDF, PNG, FakeStorage
from helpers import assigned_surveyor, customer_claim, staff_headers


def _start(client, claim_id, headers, **overrides):
    body = {
        "category": "PHOTO",
        "angle": "FRONT",
        "filename": "front.jpg",
        "content_type": "image/jpeg",
        "size_bytes": len(JPEG),
        **overrides,
    }
    return client.post(f"/claims/{claim_id}/evidence/upload-url", json=body, headers=headers)


def _upload(client, storage: FakeStorage, claim_id, headers, data=JPEG, **overrides):
    response = _start(client, claim_id, headers, size_bytes=len(data), **overrides)
    assert response.status_code == 201, response.text
    ticket = response.json()
    path = ticket["upload_url"].split("/upload/", 1)[1].split("?", 1)[0]
    storage.put(path, data, overrides.get("content_type", "image/jpeg"))
    return ticket["evidence"]["id"], path


def test_upload_confirm_list_and_signed_url(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "ev-owner@example.com")
    officer = staff_headers(client, "ev-officer@example.com", "CLAIMS_OFFICER")

    ticket = _start(client, claim_id, customer).json()
    assert ticket["method"] == "PUT" and ticket["expires_in"] == 600
    assert ticket["evidence"]["status"] == "PENDING_UPLOAD"
    path = ticket["upload_url"].split("/upload/", 1)[1].split("?", 1)[0]
    assert path.startswith(f"claims/{claim_id}/") and path.endswith(".jpg")
    assert "front.jpg" not in path  # the stored name never comes from the user
    evidence_id = ticket["evidence"]["id"]

    # Confirming before the file exists fails, and pending files are not listed.
    assert client.post(
        f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer
    ).status_code == 400
    assert client.get(f"/claims/{claim_id}/evidence", headers=officer).json() == []

    storage.put(path, JPEG, "image/jpeg")
    confirmed = client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer)
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["status"] == "UPLOADED"
    # Confirming twice is harmless.
    assert client.post(
        f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer
    ).json()["status"] == "UPLOADED"

    listed = client.get(f"/claims/{claim_id}/evidence", headers=officer).json()
    assert [item["id"] for item in listed] == [evidence_id]
    assert "storage_path" not in listed[0]
    signed = client.get(f"/claims/{claim_id}/evidence/{evidence_id}/url", headers=officer).json()
    assert signed["expires_in"] == 300 and path in signed["url"]

    inbox = client.get("/notifications/", headers=officer).json()
    assert "EVIDENCE_UPLOADED" in [item["event_type"] for item in inbox]


def test_upload_validation(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "ev-valid@example.com")
    assert _start(client, claim_id, customer, content_type="image/gif").status_code == 400
    assert _start(client, claim_id, customer, content_type="application/pdf").status_code == 400
    assert _start(client, claim_id, customer, size_bytes=11 * 1024 * 1024).status_code == 400
    assert _start(client, claim_id, customer, category="VIDEO", content_type="video/mp4",
                  size_bytes=101 * 1024 * 1024).status_code == 400
    assert _start(client, claim_id, customer, category="AUDIO").status_code == 422

    # Content that does not match its declared type is rejected and removed.
    evidence_id, path = _upload(client, storage, claim_id, customer, data=PNG)
    response = client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer)
    assert response.status_code == 400
    assert path in storage.deleted

    # Size mismatch.
    response = _start(client, claim_id, customer, size_bytes=len(JPEG) + 1)
    path = response.json()["upload_url"].split("/upload/", 1)[1].split("?", 1)[0]
    storage.put(path, JPEG, "image/jpeg")
    assert client.post(
        f"/claims/{claim_id}/evidence/{response.json()['evidence']['id']}/confirm",
        headers=customer,
    ).status_code == 400

    # A real PDF document is accepted.
    evidence_id, _ = _upload(
        client, storage, claim_id, customer, data=PDF,
        category="DOCUMENT", angle=None, filename="estimate.pdf", content_type="application/pdf",
    )
    assert client.post(
        f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer
    ).status_code == 200
    url = client.get(f"/claims/{claim_id}/evidence/{evidence_id}/url", headers=customer).json()["url"]
    assert "download=estimate.pdf" in url


def test_evidence_scope_and_roles(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "ev-scope@example.com")
    other_claim, stranger = customer_claim(client, "ev-stranger@example.com")
    evidence_id, _ = _upload(client, storage, claim_id, customer)
    client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer)

    # Another customer cannot see or touch it, even through their own claim id.
    assert client.get(f"/claims/{claim_id}/evidence", headers=stranger).status_code == 404
    assert client.get(
        f"/claims/{claim_id}/evidence/{evidence_id}/url", headers=stranger
    ).status_code == 404
    assert client.get(
        f"/claims/{other_claim}/evidence/{evidence_id}/url", headers=stranger
    ).status_code == 404
    assert _start(client, claim_id, stranger).status_code == 404

    # Finance has no access to evidence; officers can view but not upload.
    finance = staff_headers(client, "ev-finance@example.com", "FINANCE")
    officer = staff_headers(client, "ev-off@example.com", "CLAIMS_OFFICER")
    assert client.get(f"/claims/{claim_id}/evidence", headers=finance).status_code == 403
    assert _start(client, claim_id, officer).status_code == 403

    # A surveyor sees evidence only once assigned to the claim.
    _, surveyor = assigned_surveyor(client, claim_id, "ev-surveyor@example.com")
    assert client.get(f"/claims/{claim_id}/evidence", headers=surveyor).status_code == 200
    assert client.get(f"/claims/{other_claim}/evidence", headers=surveyor).status_code == 404


def test_delete_and_limits(client: TestClient, storage: FakeStorage, monkeypatch) -> None:
    from app.config.settings import settings

    claim_id, customer = customer_claim(client, "ev-del@example.com")
    _, surveyor = assigned_surveyor(client, claim_id, "ev-del-s@example.com")
    evidence_id, _ = _upload(client, storage, claim_id, customer)
    client.post(f"/claims/{claim_id}/evidence/{evidence_id}/confirm", headers=customer)

    # Only the uploader may delete; deletion is a soft delete recorded internally.
    assert client.delete(
        f"/claims/{claim_id}/evidence/{evidence_id}", headers=surveyor
    ).status_code == 404
    deleted = client.delete(f"/claims/{claim_id}/evidence/{evidence_id}", headers=customer)
    assert deleted.status_code == 200 and deleted.json()["status"] == "DELETED"
    assert client.get(f"/claims/{claim_id}/evidence", headers=customer).json() == []
    assert client.get(
        f"/claims/{claim_id}/evidence/{evidence_id}/url", headers=customer
    ).status_code == 404
    timeline = client.get(f"/claims/{claim_id}/timeline", headers=customer).json()
    assert "EVIDENCE_DELETED" not in [event["event_type"] for event in timeline]

    monkeypatch.setattr(settings, "EVIDENCE_MAX_FILES_PER_CLAIM", 1)
    assert _start(client, claim_id, customer).status_code == 201
    assert _start(client, claim_id, customer).status_code == 409

    storage.fail = True
    monkeypatch.setattr(settings, "EVIDENCE_MAX_FILES_PER_CLAIM", 60)
    assert _start(client, claim_id, customer).status_code == 409


def test_no_evidence_on_closed_claims(client: TestClient, storage: FakeStorage) -> None:
    claim_id, customer = customer_claim(client, "ev-closed@example.com")
    officer = staff_headers(client, "ev-closed-o@example.com", "CLAIMS_OFFICER")
    for status in ("UNDER_REVIEW", "REJECTED"):
        client.patch(
            f"/claims/{claim_id}/status",
            json={"status": status, "reason": "Not covered"},
            headers=officer,
        )
    assert _start(client, claim_id, customer).status_code == 409


def test_storage_not_configured_returns_503(client: TestClient, monkeypatch) -> None:
    import app.main as main
    from app.config.settings import settings
    from app.services.storage_service import get_storage

    # Blank the keys, so a developer's own .env doesn't count as configured.
    monkeypatch.setattr(settings, "SUPABASE_URL", "")
    monkeypatch.setattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "")
    claim_id, customer = customer_claim(client, "ev-503@example.com")
    main.app.dependency_overrides.pop(get_storage)
    assert _start(client, claim_id, customer).status_code == 503
