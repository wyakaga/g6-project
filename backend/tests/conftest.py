"""Pytest fixtures and configuration."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    """Provide a test client bound to the FastAPI app with lifespan context.

    Yields:
        TestClient instance.
    """
    with TestClient(app) as test_client:
        yield test_client
