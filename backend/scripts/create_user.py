"""Create or reset a reviewer / data steward account."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.auth.users import create_user
from app.engine_settings import settings
from app.ingestion.store import IngestStore
from app.ledger.repository import ensure_schema


def main() -> None:
    """Prompt for an email and password, then upsert the user."""
    parser = argparse.ArgumentParser(description="Create a Lokality user")
    parser.add_argument("--email", required=True, help="Login email")
    parser.add_argument(
        "--role",
        default="reviewer",
        choices=["reviewer", "data_steward", "data_manager"],
    )
    args = parser.parse_args()
    password = getpass.getpass("Password: ")
    if len(password) < 8:
        raise SystemExit("password must be at least 8 characters")
    engine_settings = settings()
    store = IngestStore(engine_settings.db_path)
    ensure_schema(store)
    try:
        user = create_user(store, args.email, password, args.role)
    finally:
        store.close()
    print(f"user {user['email']} ({user['role']}) ready")


if __name__ == "__main__":
    main()
