"""Node 7: Chat Intent Router."""

from typing import Literal

ChatIntent = Literal["hitung", "cari", "catat"]


def route_chat_intent(query: str) -> ChatIntent:
    """Route user query via Jev narrow classifier.

    - hitung: parameterized SQL query (no embeddings).
    - cari: vector search over documents with required citations.
    - catat: parse, pass gates, dedupe, and record.

    Args:
        query: User input message.

    Returns:
        ChatIntent literal.
    """
    return "hitung"
