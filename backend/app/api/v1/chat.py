"""Chat endpoints stub for Tanya Data."""

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


class ChatRequest(BaseModel):
    """Chat message request schema."""

    message: str = Field(
        ...,
        min_length=1,
        description="User question in Bahasa Indonesia",
    )


class GroundingChip(BaseModel):
    """Traceability provenance chip."""

    file_name: str
    sheet: str
    row_range: str
    source_tx_ids: list[str] = Field(default_factory=list)


class ChatResponse(BaseModel):
    """Chat answer response with mandatory grounding."""

    answer: str
    intent: str
    grounding: list[GroundingChip] = Field(default_factory=list)


@router.post("/", response_model=ChatResponse)
async def post_chat_message(payload: ChatRequest) -> ChatResponse:
    """Process user analytical chat query with intent routing and number gate.

    Args:
        payload: ChatRequest with the user query.

    Returns:
        ChatResponse with grounded answer.
    """
    return ChatResponse(
        answer="Tanya Data siap memproses pertanyaan atas file yang diunggah.",
        intent="hitung",
        grounding=[],
    )
