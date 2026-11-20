from conftest import TEST_TOKENS, auth
from fastapi.testclient import TestClient

from failureforensics.api.auth import resolve_role
from failureforensics.config import Settings


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_import_requires_api_key(client: TestClient) -> None:
    response = client.post("/traces/import", json={"format": "simple", "traces": []})
    assert response.status_code == 401


def test_viewer_cannot_import(client: TestClient) -> None:
    response = client.post(
        "/traces/import",
        json={"format": "simple", "traces": []},
        headers=auth("viewer"),
    )
    assert response.status_code == 403


def test_resolve_role_matches_only_exact_tokens() -> None:
    assert resolve_role(TEST_TOKENS["admin"], TEST_TOKENS) == "admin"
    assert resolve_role("wrong", TEST_TOKENS) is None
    assert resolve_role(None, TEST_TOKENS) is None


def test_settings_read_env_prefix_only(monkeypatch) -> None:
    monkeypatch.setenv("FF_SUMMARY_MODE", "mock")
    monkeypatch.setenv("FF_TOKEN_ADMIN", "rotated-admin")
    cfg = Settings()
    assert cfg.summary_mode == "mock"
    assert cfg.role_tokens()["admin"] == "rotated-admin"
    assert cfg.uses_demo_tokens() is False


def test_demo_tokens_are_detected() -> None:
    assert Settings().uses_demo_tokens() is True
