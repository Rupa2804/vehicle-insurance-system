"""M5: video inspection sessions and LiveKit tokens."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from jose import jwt

from app.config.settings import settings
from helpers import create_surveyor, customer_claim, staff_headers

SECRET = "test-livekit-secret-not-real-0000000000"


@pytest.fixture
def livekit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LIVEKIT_URL", "wss://livekit.test")
    monkeypatch.setattr(settings, "LIVEKIT_API_KEY", "APItest")
    monkeypatch.setattr(settings, "LIVEKIT_API_SECRET", SECRET)


def _setup(client, email, start_in=timedelta(minutes=5)):
    claim_id, customer = customer_claim(client, email)
    officer = staff_headers(client, f"o-{email}", "CLAIMS_OFFICER")
    surveyor_id = create_surveyor(client, f"s-{email}")
    surveyor = staff_headers(client, f"sl-{email}", "SURVEYOR", surveyor_id)
    start = (datetime.now(timezone.utc) + start_in).isoformat()
    inspection_id = client.post(
        f"/claims/{claim_id}/remote-inspection-requests",
        json={"surveyor_id": surveyor_id, "scheduled_start": start},
        headers=officer,
    ).json()["id"]
    return claim_id, customer, officer, surveyor, inspection_id


def test_schedule_join_and_end(client: TestClient, livekit) -> None:
    claim_id, customer, officer, surveyor, inspection_id = _setup(client, "video@example.com")
    created = client.post(f"/inspections/{inspection_id}/video-sessions", json={}, headers=surveyor)
    assert created.status_code == 201, created.text
    session = created.json()
    assert session["status"] == "SCHEDULED" and session["recording_enabled"] is False
    assert session["room_name"].startswith(f"insp-{inspection_id}-")
    assert client.post(
        f"/inspections/{inspection_id}/video-sessions", json={}, headers=officer
    ).status_code == 409
    assert "VIDEO_SESSION_SCHEDULED" in [
        n["event_type"] for n in client.get("/notifications/", headers=customer).json()
    ]
    assert len(client.get(f"/inspections/{inspection_id}/video-sessions", headers=customer).json()) == 1

    token_path = f"/video-sessions/{session['id']}/token"
    issued = client.post(token_path, headers=customer)
    assert issued.status_code == 200, issued.text
    body = issued.json()
    assert body["server_url"] == "wss://livekit.test" and body["recording"] is False
    assert SECRET not in issued.text
    grants = jwt.decode(body["token"], SECRET, algorithms=["HS256"], options={"verify_aud": False})
    assert grants["iss"] == "APItest"
    assert grants["video"]["room"] == session["room_name"]
    assert grants["video"]["roomJoin"] is True
    assert grants["video"]["roomAdmin"] is False and grants["video"]["roomRecord"] is False
    assert grants["exp"] - grants["nbf"] <= settings.VIDEO_TOKEN_TTL_SECONDS + 10

    surveyor_token = client.post(token_path, headers=surveyor).json()["token"]
    assert jwt.get_unverified_claims(surveyor_token)["video"]["roomAdmin"] is True
    assert client.get(f"/inspections/{inspection_id}", headers=officer).json()["status"] == "IN_PROGRESS"

    # Only the two participants: not officers, not admins, not other customers.
    assert client.post(token_path, headers=officer).status_code == 403
    assert client.post(token_path).status_code == 403
    _, stranger = customer_claim(client, "video-stranger@example.com")
    assert client.post(token_path, headers=stranger).status_code == 404
    other_surveyor = staff_headers(
        client, "video-other-sl@example.com", "SURVEYOR",
        create_surveyor(client, "video-other-s@example.com"),
    )
    assert client.post(token_path, headers=other_surveyor).status_code == 404

    ended = client.post(f"/video-sessions/{session['id']}/end", headers=surveyor)
    assert ended.status_code == 200 and ended.json()["status"] == "ENDED"
    assert client.post(token_path, headers=customer).status_code == 409
    assert client.post(f"/video-sessions/{session['id']}/end", headers=surveyor).status_code == 409


def test_join_window_and_cancel(client: TestClient, livekit) -> None:
    _, customer, officer, surveyor, inspection_id = _setup(
        client, "video-late@example.com", start_in=timedelta(hours=3)
    )
    session = client.post(
        f"/inspections/{inspection_id}/video-sessions", json={}, headers=officer
    ).json()
    early = client.post(f"/video-sessions/{session['id']}/token", headers=customer)
    assert early.status_code == 409 and "opens" in early.json()["detail"]
    assert client.post(f"/video-sessions/{session['id']}/cancel", headers=customer).status_code == 403
    cancelled = client.post(f"/video-sessions/{session['id']}/cancel", headers=officer)
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "CANCELLED"
    # A new session can be scheduled after cancelling.
    assert client.post(
        f"/inspections/{inspection_id}/video-sessions", json={}, headers=surveyor
    ).status_code == 201


def test_video_rules(client: TestClient, monkeypatch) -> None:
    claim_id, customer, officer, surveyor, inspection_id = _setup(client, "video-rules@example.com")
    # Not configured: scheduling works, joining reports 503 without leaking anything.
    monkeypatch.setattr(settings, "LIVEKIT_API_SECRET", "")
    session = client.post(
        f"/inspections/{inspection_id}/video-sessions", json={}, headers=surveyor
    ).json()
    assert client.post(f"/video-sessions/{session['id']}/token", headers=customer).status_code == 503
    assert client.post(
        f"/inspections/{inspection_id}/video-sessions", json={}, headers=customer
    ).status_code == 403

    # Only video inspections get sessions.
    self_id = client.post(f"/claims/{claim_id}/self-inspection", headers=customer).json()["id"]
    assert client.post(
        f"/inspections/{self_id}/video-sessions", json={}, headers=officer
    ).status_code == 409
