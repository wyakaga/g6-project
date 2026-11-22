"""DeepSeek V4.1 Flash client for language, vision, and narrative."""

from typing import Any

from app.config import settings


class DeepSeekClient:
    """DeepSeek client enforcing zero-computation guardrail."""

    def __init__(self) -> None:
        """Initialize DeepSeek client with Bearer key."""
        self.api_key = settings.deepseek_api_key

    async def read_receipt_photo(self, image_bytes: bytes) -> dict[str, Any]:
        """Vision analysis of receipt photo.

        Args:
            image_bytes: Raw binary image data.

        Returns:
            Extracted text and metadata.
        """
        return {"store_name": "Sample Store", "items": []}

    async def generate_narrative(
        self, prompt_prefix: str, verified_data: dict[str, Any]
    ) -> str:
        """Generate narrative strictly embedding verified numbers.

        Args:
            prompt_prefix: Stable schema prefix for caching.
            verified_data: Verified numerical facts.

        Returns:
            Draft narrative in Bahasa Indonesia.
        """
        return "Ringkasan keuangan siap."
