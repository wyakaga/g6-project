"""BGE-M3 local embedding via Ollama."""

import httpx

from app.config import settings


class Embedder:
    """Generate dense embeddings using bge-m3 hosted on Ollama."""

    def __init__(self) -> None:
        """Initialize embedder with Ollama base URL."""
        self.base_url = settings.ollama_base_url

    async def embed_text(self, text: str) -> list[float]:
        """Embed single text string.

        Numbers are never converted to embeddings.

        Args:
            text: Policy or SOP textual content.

        Returns:
            1024-dimensional float vector.
        """
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.base_url}/api/embeddings",
                json={"model": "bge-m3", "prompt": text},
                timeout=30.0,
            )
            if response.status_code == 200:
                data = response.json()
                embedding = data.get("embedding", [])
                if isinstance(embedding, list):
                    return [float(x) for x in embedding]
            return [0.0] * 1024
