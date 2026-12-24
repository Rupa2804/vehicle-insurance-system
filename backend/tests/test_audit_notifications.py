"""M2: claim audit history, customer timeline filtering and notifications."""

from fastapi.testclient import TestClient

from helpers import (
    approve_claim,
    create_accident,
    create_policy,
    create_vehicle,
    customer_with_login,
    file_claim,
    staff_headers,
)


def _customer_claim(client: TestClient):
    customer_id, customer = customer_with_login(client, "timeline@example.com")
    vehicle_id = create_vehicle(client, customer_id)
    policy_id = create_policy(client, customer_id, vehicle_id)
    accident_id = create_accident(client, customer_id, vehicle_id)
    response = file_claim(client, policy_id, vehicle_id, accident_id, headers=customer)
    assert response.status_code == 201, response.text
    return response.json()["id"], customer


def test_claim_events_and_notifications(client: TestClient) -> None:
    officer = staff_headers(client, "officer-n@example.com", "CLAIMS_OFFICER")
    claim_id, customer = _customer_claim(client)

    inbox = client.get("/notifications/", headers=officer).json()
    assert [item["event_type"] for item in inbox] == ["CLAIM_SUBMITTED"]
    assert client.get("/notifications/unread-count", headers=officer).json() == {"unread": 1}
    # The customer filed the claim, so they get no notification about it.
    assert client.get("/notifications/", headers=customer).json() == []

    assert client.patch(
        f"/claims/{claim_id}", json={"priority": "HIGH"}, headers=officer
    ).status_code == 200
    for status in ("UNDER_REVIEW", "REJECTED"):
        response = client.patch(
            f"/claims/{claim_id}/status",
            json={"status": status, "reason": "Damage predates the policy"},
            headers=officer,
        )
        assert response.status_code == 200, response.text

    officer_view = client.get(f"/claims/{claim_id}/timeline", headers=officer).json()
    assert [event["event_type"] for event in officer_view] == [
        "CLAIM_REJECTED",
        "CLAIM_STATUS_CHANGED",
        "CLAIM_UPDATED",
        "CLAIM_SUBMITTED",
    ]
    assert officer_view[0]["actor_role"] == "CLAIMS_OFFICER"
    assert officer_view[0]["details"]["reason"] == "Damage predates the policy"

    customer_view = client.get(f"/claims/{claim_id}/timeline", headers=customer).json()
    assert "CLAIM_UPDATED" not in [event["event_type"] for event in customer_view]
    customer_inbox = client.get("/notifications/", headers=customer).json()
    assert customer_inbox[0]["event_type"] == "CLAIM_REJECTED"
    assert "Damage predates the policy" in customer_inbox[0]["body"]


def test_notification_ownership_and_read_state(client: TestClient) -> None:
    officer = staff_headers(client, "officer-read@example.com", "CLAIMS_OFFICER")
    other = staff_headers(client, "officer-other@example.com", "CLAIMS_OFFICER")
    _customer_claim(client)

    mine = client.get("/notifications/", headers=officer).json()[0]
    assert client.post(
        f"/notifications/{mine['id']}/read", headers=other
    ).status_code == 404
    read = client.post(f"/notifications/{mine['id']}/read", headers=officer)
    assert read.status_code == 200 and read.json()["read_at"] is not None
    assert client.get("/notifications/?unread_only=true", headers=officer).json() == []

    assert client.get("/notifications/unread-count", headers=other).json() == {"unread": 1}
    assert client.post("/notifications/read-all", headers=other).json() == {"unread": 0}
    assert client.get("/notifications/unread-count", headers=other).json() == {"unread": 0}


def test_timeline_scope(client: TestClient) -> None:
    claim_id, _customer = _customer_claim(client)
    _other_id, stranger = customer_with_login(client, "stranger@example.com")
    finance = staff_headers(client, "finance-t@example.com", "FINANCE")
    surveyor_id = client.post(
        "/surveyors/", json={"name": "S", "email": "s-timeline@example.com"}
    ).json()["id"]
    surveyor = staff_headers(client, "surveyor-t@example.com", "SURVEYOR", surveyor_id)

    assert client.get(f"/claims/{claim_id}/timeline", headers=stranger).status_code == 404
    assert client.get(f"/claims/{claim_id}/timeline", headers=finance).status_code == 404
    assert client.get(f"/claims/{claim_id}/timeline", headers=surveyor).status_code == 404
    assert client.get("/claims/999/timeline").status_code == 404


def test_payment_completion_notifies_customer(client: TestClient) -> None:
    claim_id, customer = _customer_claim(client)
    approve_claim(client, claim_id)
    settlement = client.post(
        "/settlements/", json={"claim_id": claim_id, "approved_amount": "1500.00"}
    ).json()
    payment = client.post(
        "/payments/",
        json={
            "settlement_id": settlement["id"],
            "amount": settlement["final_amount"],
            "payment_method": "BANK_TRANSFER",
            "transaction_reference": "N-1",
        },
    ).json()
    client.post(f"/payments/{payment['id']}/process")

    events = [item["event_type"] for item in client.get("/notifications/", headers=customer).json()]
    assert "SETTLEMENT_INITIATED" in events
    assert "PAYMENT_COMPLETED" in events
    assert events[0] == "CLAIM_STATUS_CHANGED"
    assert client.get(f"/claims/{claim_id}", headers=customer).json()["status"] == "SETTLED"
