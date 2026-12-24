"""Request helpers shared by the API tests."""

from fastapi.testclient import TestClient


def create_customer(client: TestClient, email: str = "owner@example.com") -> int:
    response = client.post(
        "/customers/",
        json={
            "name": "Vehicle Owner",
            "email": email,
            "phone": "1234567890",
            "address": "1 Main Street",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_vehicle(client: TestClient, customer_id: int, suffix: str = "123") -> int:
    response = client.post(
        "/vehicles/",
        json={
            "customer_id": customer_id,
            "registration_number": f"ABC-{suffix}",
            "vin": f"VIN-123456{suffix}",
            "make": "Example",
            "model": "Model One",
            "manufacture_year": 2022,
            "vehicle_type": "CAR",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_policy(
    client: TestClient, customer_id: int, vehicle_id: int, suffix: str = "123"
) -> int:
    response = client.post(
        "/policies/",
        json={
            "customer_id": customer_id,
            "vehicle_id": vehicle_id,
            "policy_number": f"POL-{suffix}",
            "policy_type": "COMPREHENSIVE",
            "start_date": "2025-01-01",
            "end_date": "2026-12-31",
            "premium": "1200.00",
            "coverage_limit": "50000.00",
            "deductible": "500.00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_accident(
    client: TestClient, customer_id: int, vehicle_id: int
) -> int:
    response = client.post(
        "/accidents/",
        json={
            "vehicle_id": vehicle_id,
            "customer_id": customer_id,
            "accident_date": "2025-02-01",
            "accident_time": "10:30:00",
            "location": "Main Street",
            "accident_type": "COLLISION",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def create_claim_graph(client: TestClient) -> dict[str, int]:
    customer_id = create_customer(client)
    vehicle_id = create_vehicle(client, customer_id)
    policy_id = create_policy(client, customer_id, vehicle_id)
    accident_id = create_accident(client, customer_id, vehicle_id)
    response = client.post(
        "/claims/",
        json={
            "policy_id": policy_id,
            "vehicle_id": vehicle_id,
            "accident_id": accident_id,
            "claim_type": "COLLISION",
            "claimed_amount": "5000.00",
        },
    )
    assert response.status_code == 201, response.text
    return {
        "customer_id": customer_id,
        "vehicle_id": vehicle_id,
        "policy_id": policy_id,
        "accident_id": accident_id,
        "claim_id": response.json()["id"],
    }


def login_headers(
    client: TestClient, email: str, password: str, role: str
) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        json={"email": email, "password": password, "role": role},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}



DEFAULT_PASSWORD = "TestPassword123!"


def staff_headers(
    client: TestClient,
    email: str,
    role: str,
    surveyor_id: int | None = None,
) -> dict[str, str]:
    """Create a staff account through the admin API and sign it in."""
    payload: dict[str, object] = {
        "email": email,
        "password": DEFAULT_PASSWORD,
        "role": role,
    }
    if surveyor_id is not None:
        payload["surveyor_id"] = surveyor_id
    response = client.post("/auth/users", json=payload)
    assert response.status_code == 201, response.text
    return login_headers(client, email, DEFAULT_PASSWORD, role)


def customer_with_login(
    client: TestClient, email: str
) -> tuple[int, dict[str, str]]:
    """Create a customer profile with a linked login; return id and headers."""
    response = client.post(
        "/customers/",
        json={
            "name": "Claim Customer",
            "email": email,
            "phone": "1234567890",
            "address": "1 Main Street",
            "initial_password": DEFAULT_PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"], login_headers(
        client, email, DEFAULT_PASSWORD, "CUSTOMER"
    )


def create_surveyor(
    client: TestClient, email: str, **extra: object
) -> int:
    response = client.post(
        "/surveyors/",
        json={"name": "Surveyor", "email": email, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def file_claim(
    client: TestClient,
    policy_id: int,
    vehicle_id: int,
    accident_id: int,
    amount: str = "5000.00",
    headers: dict[str, str] | None = None,
):
    return client.post(
        "/claims/",
        json={
            "policy_id": policy_id,
            "vehicle_id": vehicle_id,
            "accident_id": accident_id,
            "claim_type": "COLLISION",
            "claimed_amount": amount,
        },
        headers=headers,
    )


def customer_claim(client: TestClient, email: str) -> tuple[int, dict[str, str]]:
    """A claim filed by a customer who can sign in; return claim id and headers."""
    customer_id, headers = customer_with_login(client, email)
    suffix = str(customer_id).zfill(3)
    vehicle_id = create_vehicle(client, customer_id, suffix)
    policy_id = create_policy(client, customer_id, vehicle_id, suffix)
    accident_id = create_accident(client, customer_id, vehicle_id)
    response = file_claim(client, policy_id, vehicle_id, accident_id, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"], headers


def assigned_surveyor(
    client: TestClient, claim_id: int, email: str
) -> tuple[int, dict[str, str]]:
    """Create a surveyor with a login and a physical inspection on the claim."""
    surveyor_id = create_surveyor(client, email)
    response = client.post(
        "/inspections/",
        json={
            "claim_id": claim_id,
            "surveyor_id": surveyor_id,
            "inspection_date": "2025-03-01T10:00:00",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"], staff_headers(
        client, f"login-{email}", "SURVEYOR", surveyor_id=surveyor_id
    )


def prepare_for_approval(
    client: TestClient, claim_id: int, approved_cost: str = "4500.00"
) -> None:
    """Do the professional review a claim needs before approval.

    A surveyor completes an inspection and, unless one already exists, a
    damage assessment is approved. The claim ends in UNDER_REVIEW.
    """
    surveyor_id = create_surveyor(client, f"approval-{claim_id}@example.com")
    inspection = client.post(
        "/inspections/",
        json={
            "claim_id": claim_id,
            "surveyor_id": surveyor_id,
            "inspection_date": "2025-03-01T10:00:00",
        },
    )
    assert inspection.status_code == 201, inspection.text
    done = client.patch(
        f"/inspections/{inspection.json()['id']}", json={"status": "COMPLETED"}
    )
    assert done.status_code == 200, done.text
    assessments = client.get(f"/damage-assessments/claim/{claim_id}").json()
    if not any(item["approved_cost"] is not None for item in assessments):
        assessment = client.post(
            "/damage-assessments/",
            json={
                "claim_id": claim_id,
                "component": "Body panel",
                "damage_type": "Dent",
                "severity": "MODERATE",
                "estimated_cost": approved_cost,
            },
        )
        assert assessment.status_code == 201, assessment.text
        approved = client.post(
            f"/damage-assessments/{assessment.json()['id']}/approve",
            json={"approved_cost": approved_cost},
        )
        assert approved.status_code == 200, approved.text


def approve_claim(
    client: TestClient, claim_id: int, headers: dict[str, str] | None = None
) -> None:
    prepare_for_approval(client, claim_id)
    response = client.patch(
        f"/claims/{claim_id}/status", json={"status": "APPROVED"}, headers=headers
    )
    assert response.status_code == 200, response.text
