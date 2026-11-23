"""Ingest file upload endpoint calling document processor."""

from typing import Any

from fastapi import APIRouter, File, UploadFile

from app.document_processor import process_uploaded_file

router = APIRouter()


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """Upload and process Cash Report, Bank Mutation, receipt image, or document.

    Args:
        file: Uploaded file multipart.

    Returns:
        Structured JSON extracted from document or receipt image.
    """
    return await process_uploaded_file(file)
