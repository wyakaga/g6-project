"""Pytest fixtures and configuration."""

import os
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

_TEST_DB = Path(__file__).parent / "test_ctb.db"
_TEST_DB.unlink(missing_ok=True)
os.environ.setdefault("CTB_DB", str(_TEST_DB))
os.environ.setdefault("CTB_AUTH_DISABLED", "1")

from app.main import app  # noqa: E402


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provide a test client bound to the FastAPI app with lifespan context.

    Yields:
        TestClient instance.
    """
    with TestClient(app) as test_client:
        yield test_client
