"""PDF parser for bank mutations using pymupdf text layer."""

from pathlib import Path
from typing import Any


def parse_pdf_mutation(file_path: Path) -> list[dict[str, Any]]:
    """Extract bank transaction rows from digital PDF text layer.

    Args:
        file_path: Path to the bank mutation PDF.

    Returns:
        List of parsed bank mutation dictionaries.
    """
    return []
