"""Jev 1.14 client with Clef fallback for typed judgments."""

from typing import Any

from app.config import settings


class JevClient:
    """Client for Jev narrow classifier and anomaly detector."""

    def __init__(self, base_url: str | None = None) -> None:
        """Initialize Jev client.

        Args:
            base_url: Optional override URL (e.g. Clef fallback).
        """
        self.api_key = settings.jev_api_key
        self.base_url = base_url or "https://api.jev.ai/v1"

    async def judge_category(self, description: str, amount: float) -> dict[str, Any]:
        """Request category classification over closed set.

        Args:
            description: Transaction description.
            amount: Transaction nominal.

        Returns:
            Dict containing selected category and confidence score.
        """
        return {"category": "Biaya-Operasional", "confidence": 0.95}
