"""User records for reviewer and data-steward sessions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.auth.session import hash_password, verify_password
from app.ingestion.store import IngestStore  # noqa: TC001
from app.ledger.repository import ensure_schema, rows

ROLES = ("reviewer", "data_steward", "data_manager")


def _stamp() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def find_user(store: IngestStore, email: str) -> dict[str, str] | None:
    """Find a user by normalized email.

    Args:
        store: Engine store.
        email: Login email.

    Returns:
        User row, or None.
    """
    ensure_schema(store)
    found = rows(
        store,
        "SELECT * FROM users WHERE lower(email) = lower(?)",
        (email.strip(),),
    )
    return found[0] if found else None


def create_user(
    store: IngestStore,
    email: str,
    password: str,
    role: str = "reviewer",
) -> dict[str, str]:
    """Create or reset a user.

    Args:
        store: Engine store.
        email: Login email.
        password: Plain text password; hashed with argon2 before storage.
        role: reviewer, data_steward, or data_manager.

    Returns:
        Stored user row without the password hash.

    Raises:
        ValueError: If the role is not supported.
    """
    if role not in ROLES:
        raise ValueError(f"role must be one of {ROLES}")
    ensure_schema(store)
    normalized = email.strip().lower()
    if not normalized:
        raise ValueError("email is required")
    existing = find_user(store, normalized)
    user_id = existing["id"] if existing else "user_" + uuid.uuid4().hex[:12]
    stamp = _stamp()
    password_hash = hash_password(password)
    with store.lock, store.connection:
        if store.dialect == "postgres":
            store.connection.execute(
                """INSERT INTO users
                   (id, email, password_hash, role, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (email) DO UPDATE SET
                       password_hash = excluded.password_hash,
                       role = excluded.role,
                       updated_at = excluded.updated_at""",
                (user_id, normalized, password_hash, role, stamp, stamp),
            )
        else:
            store.connection.execute(
                """INSERT OR REPLACE INTO users
                   (id, email, password_hash, role, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (user_id, normalized, password_hash, role, stamp, stamp),
            )
    user = find_user(store, normalized)
    if user is None:
        raise RuntimeError("user was not stored")
    return {key: value for key, value in user.items() if key != "password_hash"}


def authenticate(
    store: IngestStore, email: str, password: str
) -> dict[str, str] | None:
    """Verify email and password.

    Args:
        store: Engine store.
        email: Login email.
        password: Plain text password.

    Returns:
        Safe user row, or None when the password does not match.
    """
    user = find_user(store, email)
    if user is None or not verify_password(user["password_hash"], password):
        return None
    return {key: value for key, value in user.items() if key != "password_hash"}


def list_users(store: IngestStore) -> list[dict[str, str]]:
    """List users without password hashes.

    Args:
        store: Engine store.

    Returns:
        User rows.
    """
    ensure_schema(store)
    return [
        {key: value for key, value in user.items() if key != "password_hash"}
        for user in rows(store, "SELECT * FROM users ORDER BY created_at")
    ]
