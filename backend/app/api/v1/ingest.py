"""Ingest file upload endpoint stub."""

from typing import Any

from fastapi import APIRouter, File, UploadFile

router = APIRouter()


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
) -> dict[str, Any]:
    """Upload Cash Report or Bank Mutation file.

    Args:
        file: Uploaded file multipart.

    Returns:
        Parsed intake summary and job ID.
    """
    return {
        "filename": file.filename,
        "status": "QUEUED",
        "rows_detected": 0,
    }
