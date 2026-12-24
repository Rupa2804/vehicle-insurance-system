"""One service serving both the API and the built web app (Render, Docker)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import main

HTML = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
APP_PAGE = "<!doctype html><title>web app</title><div id=\"root\"></div>"
PAGE_PATHS = ["/claims", "/claims/1", "/inspections/1", "/notifications", "/customers", "/login"]


@pytest.fixture
def web_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    index = tmp_path / "index.html"
    index.write_text(APP_PAGE, encoding="utf-8")
    monkeypatch.setattr(main, "_SPA_INDEX", index)
    return index


@pytest.fixture
def browser(client: TestClient) -> TestClient:
    """A client with no token, like a browser opening an address."""
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize("path", PAGE_PATHS)
def test_page_load_gets_the_web_app(web_app, browser, path):
    response = browser.get(path, headers={"Accept": HTML})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.text == APP_PAGE


def test_page_load_keeps_query_string_out_of_the_way(web_app, browser):
    response = browser.get("/claims/1?tab=evidence", headers={"Accept": HTML})
    assert response.status_code == 200
    assert response.text == APP_PAGE


def test_api_calls_are_not_affected(web_app, client, browser):
    # The web app's calls carry a token and ask for JSON.
    response = client.get("/claims/999", headers={"Accept": "application/json"})
    assert response.status_code == 404
    assert response.json() == {"detail": "Claim not found"}
    # A token wins even when HTML is accepted.
    assert client.get("/claims/", headers={"Accept": HTML}).json() == []
    # Without a token and without HTML, it's still an API call.
    assert browser.get("/claims/1").status_code == 401
    # Only reads are page loads.
    assert browser.post("/claims/", headers={"Accept": HTML}, json={}).status_code == 401


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/api/claims/1"])
def test_api_docs_and_api_paths_are_never_the_web_app(web_app, browser, path):
    response = browser.get(path, headers={"Accept": HTML})
    assert response.text != APP_PAGE


def test_without_a_built_web_app_requests_reach_the_api(tmp_path, monkeypatch, browser):
    monkeypatch.setattr(main, "_SPA_INDEX", tmp_path / "missing.html")
    response = browser.get("/claims/1", headers={"Accept": HTML})
    assert response.status_code == 401


def test_api_prefix_reaches_the_same_routes(client, browser):
    assert browser.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/claims/").json() == []
    assert client.get("/api/auth/me").json()["role"] == "ADMIN"
    assert client.get("/api/claims/999").status_code == 404
    assert browser.get("/api/claims/1").status_code == 401
    assert browser.get("/api").json()["message"].endswith("is running")


def test_api_prefix_keeps_record_scope(client):
    from tests.helpers import customer_claim

    claim_id, owner = customer_claim(client, "owner-a@example.com")
    _, other = customer_claim(client, "owner-b@example.com")
    assert client.get(f"/api/claims/{claim_id}", headers=owner).status_code == 200
    assert client.get(f"/api/claims/{claim_id}", headers=other).status_code == 404
