"""Settings adapter that maps g6 configuration onto the migrated engine."""

from __future__ import annotations

import base64
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    """Settings required by the close-the-books engine and API."""

    phoenix_endpoint: str = ""
    phoenix_project: str = "close-the-books"
    phoenix_batch: bool = True
    phoenix_user: str = ""
    phoenix_password: str = ""
    db_path: str = "postgresql://lokality:lokality@localhost:5432/lokality"
    checkpoints_path: str = "data/checkpoints.db"
    packets_dir: str = "data/packets"
    spans_path: str = "data/spans.db"
    uploads_dir: str = "data/uploads"
    wiki_dir: str = ""
    ui_password: str = "admin"
    manager_password: str = ""
    auth_disabled: bool = False
    secret: str = ""
    session_hours: int = 168
    llm_price_in: float | None = None
    llm_price_out: float | None = None
    chat_daily_tokens: int = 100_000
    chat_weekly_tokens: int = 600_000
    environment: str = "development"


def _float_or_none(value: str | None) -> float | None:
    try:
        return float(value) if value not in (None, "") else None
    except ValueError:
        return None


def settings() -> Settings:
    """Build engine settings from environment variables and g6 settings.

    Returns:
        Immutable engine settings.
    """
    from app.config import settings as g6

    return Settings(
        phoenix_endpoint=os.environ.get("PHOENIX_ENDPOINT") or g6.phoenix_endpoint,
        phoenix_project=os.environ.get("PHOENIX_PROJECT") or g6.phoenix_project,
        phoenix_batch=(
            os.environ.get("PHOENIX_BATCH", "1") != "0"
            if "PHOENIX_BATCH" in os.environ
            else g6.phoenix_batch
        ),
        phoenix_user=os.environ.get("PHOENIX_USER") or g6.phoenix_user,
        phoenix_password=os.environ.get("PHOENIX_PASSWORD") or g6.phoenix_password,
        db_path=os.environ.get("CTB_DB") or g6.sync_database_url,
        checkpoints_path=os.environ.get("CTB_CHECKPOINTS") or g6.checkpoints_path,
        packets_dir=os.environ.get("CTB_PACKETS") or g6.packets_dir,
        spans_path=os.environ.get("CTB_SPANS") or g6.spans_path,
        uploads_dir=os.environ.get("CTB_UPLOADS") or g6.uploads_dir,
        wiki_dir=os.environ.get("CTB_WIKI_DIR") or g6.wiki_dir,
        ui_password=os.environ.get("CTB_UI_PASSWORD") or g6.ui_password,
        manager_password=os.environ.get("CTB_MANAGER_PASSWORD") or g6.manager_password,
        auth_disabled=(
            os.environ.get("CTB_AUTH_DISABLED", "0") == "1"
            if "CTB_AUTH_DISABLED" in os.environ
            else g6.auth_disabled
        ),
        secret=os.environ.get("CTB_SECRET") or g6.secret_key,
        session_hours=int(os.environ.get("CTB_SESSION_HOURS") or g6.session_hours),
        llm_price_in=_float_or_none(os.environ.get("LLM_PRICE_IN_USD_PER_MTOK"))
        if os.environ.get("LLM_PRICE_IN_USD_PER_MTOK") is not None
        else g6.llm_price_in,
        llm_price_out=_float_or_none(os.environ.get("LLM_PRICE_OUT_USD_PER_MTOK"))
        if os.environ.get("LLM_PRICE_OUT_USD_PER_MTOK") is not None
        else g6.llm_price_out,
        chat_daily_tokens=int(
            os.environ.get("CTB_CHAT_DAILY_TOKENS") or g6.chat_daily_tokens
        ),
        chat_weekly_tokens=int(
            os.environ.get("CTB_CHAT_WEEKLY_TOKENS") or g6.chat_weekly_tokens
        ),
        environment=os.environ.get("ENVIRONMENT") or g6.environment,
    )


def app_secret(engine_settings: Settings) -> bytes:
    """Return the secret used to sign sessions and encrypt saved API keys.

    Args:
        engine_settings: Engine settings carrying the configured secret.

    Returns:
        The secret bytes, generated and stored in data/.ui_secret on first use.
    """
    if engine_settings.secret:
        return engine_settings.secret.encode()
    path = os.path.join(os.path.dirname(engine_settings.db_path) or ".", ".ui_secret")
    if os.path.exists(path):
        with open(path, "rb") as handle:
            return handle.read()
    value = base64.urlsafe_b64encode(os.urandom(32))
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(value)
    return value


def phoenix_headers(engine_settings: Settings) -> dict[str, str]:
    """Build headers for the Phoenix OTLP exporter.

    Args:
        engine_settings: Engine settings.

    Returns:
        HTTP headers for the OTLP exporter.
    """
    headers = {
        "x-project-name": engine_settings.phoenix_project,
        "User-Agent": "close-the-books/0.1",
    }
    if engine_settings.phoenix_user and engine_settings.phoenix_password:
        credentials = (
            f"{engine_settings.phoenix_user}:{engine_settings.phoenix_password}"
        )
        token = base64.b64encode(credentials.encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    return headers
