"""Universal OCR and document processor service."""

import base64
import io
import json
import logging
import os
import re
from typing import Any

import httpx
import openpyxl
from fastapi import HTTPException, UploadFile, status

from app.config import settings

try:
    import pypdf
except ImportError:
    pypdf = None

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DOC_EXTENSIONS = {
    ".pdf",
    ".txt",
    ".csv",
    ".md",
    ".json",
    ".log",
    ".xlsx",
    ".xls",
}


def get_netra_config() -> tuple[str, str, str]:
    """Retrieve Netra configuration from settings or environment variables.

    Returns:
        Tuple containing (api_key, base_url, model).
    """
    api_key = settings.netra_api_key or os.getenv("NETRA_API_KEY", "")
    base_url = settings.netra_base_url or os.getenv(
        "NETRA_BASE_URL",
        "https://api.netraruntime.com/v1",
    )
    model = settings.netra_model or os.getenv(
        "NETRA_MODEL",
        "deepseek/deepseek-v4.1-flash",
    )
    return api_key, base_url, model


def parse_json_from_response(content: str) -> Any:
    """Clean reasoning tags and markdown to extract valid JSON.

    Args:
        content: Raw response text from the model.

    Returns:
        Parsed JSON object or dictionary containing raw output.
    """
    if not content:
        return {}

    cleaned = content.strip()
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", cleaned).strip()

    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if match:
        cleaned = match.group(1).strip()
    else:
        json_match = re.search(r"\{[\s\S]*\}", cleaned)
        if json_match:
            cleaned = json_match.group(0).strip()

    cleaned = re.sub(r",\s*([\]\}])", r"\1", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {"raw_output": content}


PROMPT_RECEIPT = (
    "Lakukan OCR pada gambar struk / receipt ini dan ekstrak datanya ke format "
    "JSON murni.\n"
    "Gunakan struktur dan nama key persis seperti contoh berikut:\n"
    "{\n"
    '  "Store": "Nama toko (isi null jika tidak ada)",\n'
    '  "the address": "Alamat toko (isi null jika tidak ada)",\n'
    '  "Date": "Tanggal transaksi",\n'
    '  "the order": [\n'
    "    {\n"
    '      "the name of the item": "Nama barang",\n'
    '      "qty": 1,\n'
    '      "price": 10000\n'
    "    }\n"
    "  ],\n"
    '  "subtotal": 10000,\n'
    '  "tax": 1000,\n'
    '  "Total": 11000\n'
    "}\n"
    "PENTING:\n"
    "- Keluarkan HANYA JSON murni tanpa teks pengantar atau penutup.\n"
    "- Jika data tidak ditemukan pada struk, isi nilainya dengan null."
)


def call_netra_vision(
    image_data_url: str,
    prompt: str = PROMPT_RECEIPT,
) -> str:
    """Call Netra Vision API via OpenAI client or httpx.

    Args:
        image_data_url: Base64 data URL of the image.
        prompt: OCR extraction instructions.

    Returns:
        Raw string output from the vision language model.

    Raises:
        HTTPException: If API key is missing or API is unreachable.
    """
    api_key, base_url, model = get_netra_config()

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="NETRA_API_KEY belum disetel pada file .env backend.",
        )

    if OpenAI is not None:
        try:
            client = OpenAI(api_key=api_key, base_url=base_url)
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "image_url",
                                "image_url": {"url": image_data_url},
                            },
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
                temperature=0.0,
            )
            return response.choices[0].message.content or ""
        except Exception as err:
            logger.warning("OpenAI client failed, trying httpx: %s", err)

    if httpx is not None:
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image_url",
                            "image_url": {"url": image_data_url},
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            "temperature": 0.0,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=90.0) as http_client:
            resp = http_client.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            raw_text = data["choices"][0]["message"]["content"]
            return str(raw_text or "")

    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail="Tidak dapat menghubungi Netra API (client tidak tersedia).",
    )


def process_image(
    image_bytes: bytes,
    mime_type: str = "image/jpeg",
) -> dict[str, Any]:
    """Extract receipt OCR data into structured JSON using Netra Vision.

    Args:
        image_bytes: Raw binary bytes of the image.
        mime_type: MIME type string.

    Returns:
        Structured receipt dictionary extracted from the image.
    """
    base64_encoded = base64.b64encode(image_bytes).decode("utf-8")
    image_data_url = f"data:{mime_type};base64,{base64_encoded}"

    raw_content = call_netra_vision(image_data_url, PROMPT_RECEIPT)
    parsed: Any = parse_json_from_response(raw_content)
    if isinstance(parsed, dict):
        return parsed
    return {"raw_output": parsed}


def process_excel(file_bytes: bytes, filename: str) -> dict[str, Any]:
    """Read and extract spreadsheet content from an Excel file.

    Args:
        file_bytes: Raw binary bytes of the Excel file.
        filename: Name of the uploaded file.

    Returns:
        Dictionary containing sheet names, counts, and row data.

    Raises:
        HTTPException: If openpyxl is missing or file reading fails.
    """
    if openpyxl is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Library 'openpyxl' belum terinstall.",
        )

    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(file_bytes),
            data_only=True,
        )
        sheets_data = {}
        text_summaries = []

        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            rows_data = []

            for row in sheet.iter_rows(values_only=True):
                if any(cell is not None for cell in row):
                    cleaned_row = [
                        str(cell) if cell is not None else "" for cell in row
                    ]
                    rows_data.append(cleaned_row)

            sheets_data[sheet_name] = rows_data

            if rows_data:
                table_lines = [f"=== Sheet: {sheet_name} ==="]
                for r in rows_data[:50]:
                    table_lines.append(" | ".join(r))
                if len(rows_data) > 50:
                    table_lines.append(
                        f"... (dan {len(rows_data) - 50} baris lainnya)"
                    )
                text_summaries.append("\n".join(table_lines))

        full_text = (
            "\n\n".join(text_summaries)
            if text_summaries
            else "(File Excel kosong)"
        )

        return {
            "document_type": "EXCEL",
            "sheet_count": len(workbook.sheetnames),
            "sheet_names": workbook.sheetnames,
            "content": full_text,
            "sheets_data": sheets_data,
        }

    except Exception as err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Gagal membaca file Excel '{filename}': {err!s}",
        ) from err


def process_document(file_bytes: bytes, filename: str) -> dict[str, Any]:
    """Extract and return text or table content from documents.

    Args:
        file_bytes: Raw binary bytes of the document.
        filename: Name of the uploaded document.

    Returns:
        Dictionary containing document type and extracted content.

    Raises:
        HTTPException: If parsing fails or format is unsupported.
    """
    ext = os.path.splitext(filename)[1].lower()

    if ext in [".xlsx", ".xls"]:
        return process_excel(file_bytes, filename)

    if ext in [".txt", ".csv", ".md", ".json", ".log"]:
        try:
            text_content = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text_content = file_bytes.decode("latin-1", errors="replace")

        return {
            "document_type": ext.replace(".", "").upper(),
            "content": text_content,
        }

    if ext == ".pdf":
        try:
            full_text = ""
            total_pages = 0
            embedded_images = []

            if fitz is not None:
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                total_pages = len(doc)
                pages_text = []

                for i, page in enumerate(doc):
                    txt = page.get_text() or ""
                    if txt.strip():
                        pages_text.append(
                            f"--- Halaman {i + 1} ---\n{txt.strip()}"
                        )
                    for img_info in page.get_images():
                        try:
                            base_img = doc.extract_image(img_info[0])
                            if "image" in base_img:
                                embedded_images.append(base_img["image"])
                        except Exception as img_err:
                            logger.debug("Failed to extract image: %s", img_err)

                full_text = "\n\n".join(pages_text).strip()

            elif pypdf is not None:
                reader = pypdf.PdfReader(io.BytesIO(file_bytes))
                total_pages = len(reader.pages)
                pages_text = []

                for i, p in enumerate(reader.pages):
                    try:
                        txt = p.extract_text() or ""
                        if txt.strip():
                            pages_text.append(
                                f"--- Halaman {i + 1} ---\n{txt.strip()}"
                            )
                    except Exception as text_err:
                        logger.debug("Failed to read page text: %s", text_err)
                    try:
                        for img in p.images:
                            embedded_images.append(img.data)
                    except Exception as img_err:
                        logger.debug("Failed to read image data: %s", img_err)

                full_text = "\n\n".join(pages_text).strip()

            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Modul PDF belum terinstall di server.",
                )

            if full_text:
                return {
                    "document_type": "PDF",
                    "total_pages": total_pages,
                    "content": full_text,
                }

            if embedded_images:
                scan_ocr = process_image(embedded_images[0], "image/jpeg")
                return {
                    "document_type": "PDF_SCAN",
                    "total_pages": total_pages,
                    "content": (
                        "PDF merupakan dokumen scan gambar. "
                        "Hasil OCR dilampirkan pada 'structured_receipt'."
                    ),
                    "structured_receipt": scan_ocr,
                }

            return {
                "document_type": "PDF",
                "total_pages": total_pages,
                "content": "(PDF kosong atau tidak berisi teks terbaca)",
            }

        except Exception as err:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Gagal memproses file PDF: {err!s}",
            ) from err

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Format dokumen '{ext}' belum didukung. "
            "Gunakan Excel (.xlsx), PDF, TXT, CSV, MD, atau file gambar."
        ),
    )


async def process_uploaded_file(file: UploadFile) -> dict[str, Any]:
    """Read and process uploaded files according to their file type.

    Args:
        file: Uploaded file object from FastAPI.

    Returns:
        Dictionary containing status, file type, filename, and data.

    Raises:
        HTTPException: If file is empty or format is unsupported.
    """
    filename = file.filename or "unknown_file"
    ext = os.path.splitext(filename)[1].lower()
    content_type = file.content_type or ""

    file_bytes = await file.read()
    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File kosong.",
        )

    if ext in IMAGE_EXTENSIONS or content_type.startswith("image/"):
        mime_type = (
            content_type if content_type.startswith("image/") else "image/jpeg"
        )
        extracted_data = process_image(file_bytes, mime_type)
        return {
            "status": "success",
            "file_type": "image",
            "filename": filename,
            "data": extracted_data,
        }

    if ext in DOC_EXTENSIONS or any(
        t in content_type for t in ["pdf", "text", "sheet", "excel"]
    ):
        doc_result = process_document(file_bytes, filename)
        return {
            "status": "success",
            "file_type": "document",
            "filename": filename,
            "data": doc_result,
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Format file '{ext}' tidak dikenali. "
            "Unggah file gambar, Excel, atau dokumen."
        ),
    )
