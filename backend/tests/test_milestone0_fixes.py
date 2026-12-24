"""Milestone 0: regression tests for the defects found in the Stage 1 audit."""

from fastapi.testclient import TestClient

from helpers import (
    approve_claim,
    create_accident,
    create_claim_graph,
    create_policy,
    create_surveyor,
    create_vehicle,
    customer_with_login,
    file_claim,
)


def _approve(client: TestClient, claim_id: int) -> None:
    approve_claim(client, claim_id)


def _inspection(client: TestClient, claim_id: int, surveyor_id: int):
    return client.post(
        "/inspections/",
        json={
            "claim_id": claim_id,
            "surveyor_id": surveyor_id,
            "inspection_date": "2025-03-01T10:00:00",
        },
    )


# 1. Surveyor capacity is released when an inspection ends ------------------


def test_completing_inspection_frees_surveyor(client: TestClient) -> None:
    graph = create_claim_graph(client)
    surveyor_id = create_surveyor(client, "capacity@example.com")
    assert client.patch(
        f"/surveyors/{surveyor_id}", json={"max_active_inspections": 1}
    ).status_code == 200

    first = _inspection(client, graph["claim_id"], surveyor_id)
    assert first.status_code == 201, first.text
    assert _inspection(client, graph["claim_id"], surveyor_id).status_code == 409

    done = client.patch(
        f"/inspections/{first.json()['id']}", json={"status": "COMPLETED"}
    )
    assert done.status_code == 200, done.text
    surveyor = client.get(f"/surveyors/{surveyor_id}").json()
    assert surveyor["active_claim_count"] == 0
    assert surveyor["availability_status"] == "AVAILABLE"
    assert _inspection(client, graph["claim_id"], surveyor_id).status_code == 201


def test_busy_surveyor_with_capacity_can_take_more_work(client: TestClient) -> None:
    graph = create_claim_graph(client)
    surveyor_id = create_surveyor(client, "busy@example.com")
    assert _inspection(client, graph["claim_id"], surveyor_id).status_code == 201
    assert client.get(f"/surveyors/{surveyor_id}").json()["availability_status"] == "BUSY"
    assert _inspection(client, graph["claim_id"], surveyor_id).status_code == 201
    assert client.get(f"/surveyors/{surveyor_id}").json()["active_claim_count"] == 2


def test_unavailable_surveyor_cannot_be_assigned(client: TestClient) -> None:
    graph = create_claim_graph(client)
    surveyor_id = create_surveyor(client, "leave@example.com")
    client.patch(f"/surveyors/{surveyor_id}", json={"availability_status": "ON_LEAVE"})
    assert _inspection(client, graph["claim_id"], surveyor_id).status_code == 409


def test_inspection_status_transitions_are_enforced(client: TestClient) -> None:
    graph = create_claim_graph(client)
    surveyor_id = create_surveyor(client, "transitions@example.com")
    inspection_id = _inspection(client, graph["claim_id"], surveyor_id).json()["id"]
    path = f"/inspections/{inspection_id}"
    assert client.patch(path, json={"status": "DONE"}).status_code == 422
    assert client.patch(path, json={"status": "COMPLETED"}).status_code == 200
    assert client.patch(path, json={"status": "IN_PROGRESS"}).status_code == 409
    assert client.patch(path, json={"surveyor_id": surveyor_id}).status_code == 409


# 2. Claim ownership does not follow a vehicle transfer ----------------------


def test_claim_visibility_survives_vehicle_transfer(client: TestClient) -> None:
    owner_id, owner_headers = customer_with_login(client, "first-owner@example.com")
    buyer_id, buyer_headers = customer_with_login(client, "buyer@example.com")
    vehicle_id = create_vehicle(client, owner_id)
    policy_id = create_policy(client, owner_id, vehicle_id)
    accident_id = create_accident(client, owner_id, vehicle_id)
    claim = file_claim(client, policy_id, vehicle_id, accident_id, headers=owner_headers)
    assert claim.status_code == 201, claim.text
    claim_id = claim.json()["id"]
    assert claim.json()["customer_id"] == owner_id

    transfer = client.patch(f"/vehicles/{vehicle_id}", json={"customer_id": buyer_id})
    assert transfer.status_code == 200, transfer.text

    assert client.get(f"/claims/{claim_id}", headers=owner_headers).status_code == 200
    assert client.get(f"/claims/{claim_id}", headers=buyer_headers).status_code == 404
    assert client.get("/claims/", headers=buyer_headers).json() == []


# 3. Coverage is verified when a claim is filed ------------------------------


def test_claim_coverage_checks(client: TestClient) -> None:
    graph = create_claim_graph(client)
    over_limit = file_claim(
        client, graph["policy_id"], graph["vehicle_id"], graph["accident_id"], "60000.00"
    )
    assert over_limit.status_code == 400
    assert "coverage limit" in over_limit.json()["detail"]

    late_accident = client.post(
        "/accidents/",
        json={
            "vehicle_id": graph["vehicle_id"],
            "customer_id": graph["customer_id"],
            "accident_date": "2027-06-01",
            "location": "Ring Road",
            "accident_type": "COLLISION",
        },
    ).json()["id"]
    outside = file_claim(client, graph["policy_id"], graph["vehicle_id"], late_accident)
    assert outside.status_code == 400
    assert "policy period" in outside.json()["detail"]

    client.patch(f"/policies/{graph['policy_id']}", json={"status": "cancelled"})
    inactive = file_claim(client, graph["policy_id"], graph["vehicle_id"], graph["accident_id"])
    assert inactive.status_code == 400
    assert "not active" in inactive.json()["detail"]


# 4-5. Settlement figures come from the policy; payments are capped ----------


def test_settlement_defaults_from_policy_and_payments_are_capped(
    client: TestClient,
) -> None:
    graph = create_claim_graph(client)
    claim_id = graph["claim_id"]
    assessment = client.post(
        "/damage-assessments/",
        json={
            "claim_id": claim_id,
            "component": "Door",
            "damage_type": "Dent",
            "severity": "MODERATE",
            "estimated_cost": "3500.00",
        },
    ).json()
    assert client.post(
        f"/damage-assessments/{assessment['id']}/approve", json={"approved_cost": "3000.00"}
    ).status_code == 200
    _approve(client, claim_id)

    assert client.post(
        "/settlements/", json={"claim_id": claim_id, "deductible": "100.00"}
    ).status_code == 400
    assert client.post(
        "/settlements/", json={"claim_id": claim_id, "coverage_limit": "60000.00"}
    ).status_code == 400
    assert client.post(
        "/settlements/", json={"claim_id": claim_id, "approved_amount": "4000.00"}
    ).status_code == 400

    created = client.post("/settlements/", json={"claim_id": claim_id})
    assert created.status_code == 201, created.text
    settlement = created.json()
    assert settlement["approved_amount"] == "3000.00"
    assert settlement["deductible"] == "500.00"
    assert settlement["final_amount"] == "2500.00"
    assert settlement["status"] == "PENDING"
    settlement_id = settlement["id"]

    assert client.put(
        f"/settlements/{settlement_id}", json={"claim_id": claim_id, "status": "PAID"}
    ).status_code == 409

    def pay(amount: str, reference: str):
        return client.post(
            "/payments/",
            json={
                "settlement_id": settlement_id,
                "amount": amount,
                "payment_method": "BANK_TRANSFER",
                "transaction_reference": reference,
            },
        )

    assert pay("3000.00", "OVER").status_code == 400
    first = pay("2000.00", "PART-1")
    assert first.status_code == 201
    assert client.post(f"/payments/{first.json()['id']}/process").status_code == 200
    assert pay("600.00", "TOO-MUCH").status_code == 400
    second = pay("500.00", "PART-2")
    assert second.status_code == 201
    assert client.post(f"/payments/{second.json()['id']}/process").status_code == 200

    assert client.get(f"/settlements/{settlement_id}").json()["status"] == "PAID"
    assert client.get(f"/claims/{claim_id}").json()["status"] == "SETTLED"
    assert pay("1.00", "AFTER-PAID").status_code == 409

    assert client.post(f"/payments/{second.json()['id']}/refund").status_code == 200
    assert client.get(f"/settlements/{settlement_id}").json()["status"] == "PROCESSING"
    assert client.get(f"/claims/{claim_id}").json()["status"] == "APPROVED"


# 6-7. Decided claims and approved assessments are locked --------------------


def test_decided_claim_and_approved_assessment_are_locked(client: TestClient) -> None:
    graph = create_claim_graph(client)
    claim_id = graph["claim_id"]
    assessment = client.post(
        "/damage-assessments/",
        json={
            "claim_id": claim_id,
            "component": "Hood",
            "damage_type": "Scratch",
            "severity": "LOW",
            "estimated_cost": "800.00",
        },
    ).json()
    assert client.post(
        f"/damage-assessments/{assessment['id']}/approve", json={"approved_cost": "700.00"}
    ).status_code == 200
    assert client.patch(
        f"/damage-assessments/{assessment['id']}", json={"estimated_cost": "100.00"}
    ).status_code == 409

    _approve(client, claim_id)
    assert client.patch(
        f"/claims/{claim_id}", json={"claimed_amount": "9000.00"}
    ).status_code == 409
