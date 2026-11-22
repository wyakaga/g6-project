"""Excel (xlsx) workbook intake using openpyxl."""

from pathlib import Path
from typing import Any


def parse_xlsx_file(file_path: Path) -> list[dict[str, Any]]:
    """Parse cash report xlsx workbook into raw row dictionaries.

    Args:
        file_path: Absolute or relative path to the xlsx file.

    Returns:
        List of raw row dictionaries.
    """
    return []
