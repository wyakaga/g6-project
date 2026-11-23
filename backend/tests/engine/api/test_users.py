from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.v1.ctb.app import create_app
from app.auth.users import create_user
from app.engine_settings import Settings


def test_user_login_with_argon2(tmp_path: Path) -> None:
    settings = Settings(
        db_path=str(tmp_path / "users.db"),
        spans_path=str(tmp_path / "spans.db"),
        packets_dir=str(tmp_path / "packets"),
        uploads_dir=str(tmp_path / "uploads"),
        checkpoints_path=str(tmp_path / "checkpoints.db"),
        auth_disabled=False,
        secret="test",
    )
    app = create_app(settings)
    with TestClient(app) as client:
        user = create_user(
            client.app.state.ctx.store, "pic@example.com", "rahasia123", "reviewer"
        )
        assert user["role"] == "reviewer"

        denied = client.post(
            "/api/auth/login",
            json={"email": "pic@example.com", "password": "salah"},
        )
        assert denied.status_code == 401

        accepted = client.post(
            "/api/auth/login",
            json={"email": "pic@example.com", "password": "rahasia123"},
        )
        assert accepted.status_code == 200
        assert accepted.json()["role"] == "reviewer"
        assert client.get("/api/auth/me").json()["role"] == "reviewer"
