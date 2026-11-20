"""Fixtures partilhadas: base SQLite temporária, cliente HTTP e chaves de teste."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from failureforensics.api.app import create_app  # noqa: E402
from failureforensics.config import Settings  # noqa: E402

TEST_TOKENS = {
    "viewer": "test-viewer-key",
    "analyst": "test-analyst-key",
    "admin": "test-admin-key",
}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_url=f"sqlite:///{(tmp_path / 'ff.db').as_posix()}",
        semantic_map_path=str(ROOT / "config" / "semantic_map.yaml"),
        token_viewer=TEST_TOKENS["viewer"],
        token_analyst=TEST_TOKENS["analyst"],
        token_admin=TEST_TOKENS["admin"],
        summary_mode="off",
    )


@pytest.fixture
def client(settings: Settings) -> TestClient:
    app = create_app(settings)
    return TestClient(app)


def auth(role: str = "analyst", actor: str | None = None) -> dict[str, str]:
    headers = {"X-API-Key": TEST_TOKENS[role]}
    if actor:
        headers["X-Actor"] = actor
    return headers
