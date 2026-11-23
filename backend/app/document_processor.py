import base64
import io
import json
import os
import re
import sys
from typing import Any, Dict

from fastapi import FastAPI, File, HTTPException, UploadFile, status

from app.config import settings


# ============================================================
# KONFIGURASI NETRA RUNTIME API (DIBACA DARI ENVIRONMENT / .ENV)
# ============================================================
def get_netra_config() -> tuple[str, str, str]:
    """Mengambil konfigurasi Netra dari Pydantic Settings atau environment variable."""
    api_key = settings.netra_api_key or os.getenv("NETRA_API_KEY", "")
    base_url = (
        settings.netra_base_url
        or os.getenv("NETRA_BASE_URL", "https://api.netraruntime.com/v1")
    )
    model = (
        settings.netra_model
        or os.getenv("NETRA_MODEL", "deepseek/deepseek-v4.1-flash")
    )
    return api_key, base_url, model


# Coba import openpyxl
try:
    import openpyxl
except ImportError:
    openpyxl = None

# Coba import pypdf dan fitz (PyMuPDF)
try:
    import pypdf
except ImportError:
    pypdf = None

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

# Coba import OpenAI SDK
try:
    from openai import OpenAI
except ImportError:
    OpenAI = None

# Coba import httpx untuk fallback
try:
    import httpx
except ImportError:
    httpx = None

app = FastAPI(
    title="Universal OCR & Document Processor",
    description="API untuk menerima Gambar (struk/nota), Dokumen (PDF/TXT), dan Spreadsheet Excel (.xlsx/.xls)",
)


# ============================================================
# HELPER: PARSING JSON DARI OUTPUT MODEL
# ============================================================
def parse_json_from_response(content: str) -> Any:
    """Membersihkan reasoning tags (<think>...</think>) dan markdown agar menjadi JSON valid."""
    if not content:
        return {}

    cleaned = content.strip()
    # 1. Hapus tag reasoning
    cleaned = re.sub(r"<think>[\s\S]*?</think>", "", cleaned).strip()

    # 2. Coba ekstrak dari blok ```json ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if match:
        cleaned = match.group(1).strip()
    else:
        # 3. Cari kurung kurawal terluar { ... }
        json_match = re.search(r"\{[\s\S]*\}", cleaned)
        if json_match:
            cleaned = json_match.group(0).strip()

    # 4. Hapus trailing commas
    cleaned = re.sub(r",\s*([\]\}])", r"\1", cleaned)

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {"raw_output": content}


# ============================================================
# PROMPT RECEIPT & PEMANGGILAN NETRA VISION
# ============================================================
PROMPT_RECEIPT = (
    "Lakukan OCR pada gambar struk / receipt ini dan ekstrak datanya ke format JSON murni.\n"
    "Gunakan struktur dan nama key persis seperti contoh berikut:\n"
    "{\n"
    '  "Store": "Nama toko (isi null jika tidak ada)",\n'
    '  "the address": "Alamat toko (isi null jika tidak ada)",\n'
    '  "Date": "Tanggal transaksi",\n'
    '  "the order": [\n'
    '    {\n'
    '      "the name of the item": "Nama barang",\n'
    '      "qty": 1,\n'
    '      "price": 10000\n'
    '    }\n'
    '  ],\n'
    '  "subtotal": 10000,\n'
    '  "tax": 1000,\n'
    '  "Total": 11000\n'
    "}\n"
    "PENTING:\n"
    "- Keluarkan HANYA JSON murni tanpa teks pengantar atau penutup.\n"
    "- Jika data tidak ditemukan pada struk, isi nilainya dengan null."
)


def call_netra_vision(image_data_url: str, prompt: str = PROMPT_RECEIPT) -> str:
    """Memanggil Netra Vision API melalui OpenAI SDK atau httpx."""
    api_key, base_url, model = get_netra_config()

    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="NETRA_API_KEY belum disetel. Tambahkan NETRA_API_KEY pada file .env backend.",
        )

    # Opsi 1: Gunakan OpenAI client jika tersedia
    if OpenAI is not None:
        try:
            client = OpenAI(api_key=api_key, base_url=base_url)
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "image_url", "image_url": {"url": image_data_url}},
                            {"type": "text", "text": prompt},
                        ],
                    }
                ],
                temperature=0.0,
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            print(f"[Warning] OpenAI client gagal, mencoba via httpx: {e}")

    # Opsi 2: Fallback langsung menggunakan HTTP POST (httpx)
    if httpx is not None:
        payload = {
            "model": model,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": image_data_url}},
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
        with httpx.Client(timeout=90.0) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    raise HTTPException(
        status_code=500,
        detail="Tidak dapat menghubungi Netra API (baik OpenAI client maupun httpx tidak tersedia).",
    )


# ============================================================
# PROSESOR GAMBAR (Format JSON Struk)
# ============================================================
def process_image(image_bytes: bytes, mime_type: str = "image/jpeg") -> Dict[str, Any]:
    """Ekstraksi OCR gambar struk dengan Netra Vision ke format JSON."""
    base64_encoded = base64.b64encode(image_bytes).decode("utf-8")
    image_data_url = f"data:{mime_type};base64,{base64_encoded}"

    raw_content = call_netra_vision(image_data_url, PROMPT_RECEIPT)
    return parse_json_from_response(raw_content)


# ============================================================
# PROSESOR EXCEL (.xlsx / .xls)
# ============================================================
def process_excel(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Membaca dan mengekstrak isi file spreadsheet Excel (.xlsx)."""
    if openpyxl is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Library 'openpyxl' belum terinstall.",
        )

    try:
        workbook = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=True)
        sheets_data = {}
        text_summaries = []

        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            rows_data = []

            for row in sheet.iter_rows(values_only=True):
                if any(cell is not None for cell in row):
                    cleaned_row = [str(cell) if cell is not None else "" for cell in row]
                    rows_data.append(cleaned_row)

            sheets_data[sheet_name] = rows_data

            if rows_data:
                table_lines = [f"=== Sheet: {sheet_name} ==="]
                for r in rows_data[:50]:
                    table_lines.append(" | ".join(r))
                if len(rows_data) > 50:
                    table_lines.append(f"... (dan {len(rows_data) - 50} baris lainnya)")
                text_summaries.append("\n".join(table_lines))

        full_text = "\n\n".join(text_summaries) if text_summaries else "(File Excel kosong)"

        return {
            "document_type": "EXCEL",
            "sheet_count": len(workbook.sheetnames),
            "sheet_names": workbook.sheetnames,
            "content": full_text,
            "sheets_data": sheets_data,
        }

    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Gagal membaca file Excel '{filename}': {str(e)}",
        )


# ============================================================
# PROSESOR DOKUMEN (PDF, TXT, CSV, dsb)
# ============================================================
def process_document(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """Mengekstrak dan menampilkan isi dokumen (PDF, TXT, CSV, EXCEL, dsb)."""
    ext = os.path.splitext(filename)[1].lower()

    # 1. Dokumen Excel (.xlsx / .xls)
    if ext in [".xlsx", ".xls"]:
        return process_excel(file_bytes, filename)

    # 2. Dokumen Teks Biasa (.txt, .csv, .md, .json)
    if ext in [".txt", ".csv", ".md", ".json", ".log"]:
        try:
            text_content = file_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text_content = file_bytes.decode("latin-1", errors="replace")

        return {
            "document_type": ext.replace(".", "").upper(),
            "content": text_content,
        }

    # 3. Dokumen PDF
    if ext == ".pdf":
        try:
            full_text = ""
            total_pages = 0
            embedded_images = []

            # Prioritas 1: Gunakan PyMuPDF (fitz)
            if fitz is not None:
                doc = fitz.open(stream=file_bytes, filetype="pdf")
                total_pages = len(doc)
                pages_text = []

                for i, page in enumerate(doc):
                    txt = page.get_text() or ""
                    if txt.strip():
                        pages_text.append(f"--- Halaman {i+1} ---\n{txt.strip()}")
                    for img_info in page.get_images():
                        try:
                            base_img = doc.extract_image(img_info[0])
                            if "image" in base_img:
                                embedded_images.append(base_img["image"])
                        except Exception:
                            pass

                full_text = "\n\n".join(pages_text).strip()

            # Prioritas 2: Gunakan pypdf jika fitz tidak ada
            elif pypdf is not None:
                reader = pypdf.PdfReader(io.BytesIO(file_bytes))
                total_pages = len(reader.pages)
                pages_text = []

                for i, p in enumerate(reader.pages):
                    try:
                        txt = p.extract_text() or ""
                        if txt.strip():
                            pages_text.append(f"--- Halaman {i+1} ---\n{txt.strip()}")
                    except Exception:
                        pass
                    try:
                        for img in p.images:
                            embedded_images.append(img.data)
                    except Exception:
                        pass

                full_text = "\n\n".join(pages_text).strip()

            else:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Modul PDF (pymupdf atau pypdf) belum terinstall di server.",
                )

            # Jika PDF memiliki teks digital
            if full_text:
                return {
                    "document_type": "PDF",
                    "total_pages": total_pages,
                    "content": full_text,
                }

            # Jika PDF hasil scan gambar, kirim gambar ke Netra Vision
            if embedded_images:
                scan_ocr = process_image(embedded_images[0], "image/jpeg")
                return {
                    "document_type": "PDF_SCAN",
                    "total_pages": total_pages,
                    "content": "PDF merupakan dokumen scan gambar. Hasil OCR dilampirkan pada 'structured_receipt'.",
                    "structured_receipt": scan_ocr,
                }

            return {
                "document_type": "PDF",
                "total_pages": total_pages,
                "content": "(PDF kosong atau tidak berisi teks yang dapat dibaca)",
            }

        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Gagal memproses file PDF: {str(e)}",
            )

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Format dokumen '{ext}' belum didukung. Gunakan Excel (.xlsx), PDF, TXT, CSV, MD, atau file gambar.",
    )


# ============================================================
# FUNGSI SENTRAL PEMROSESAN FILE (DIPAKAI OLEH ENDPOINT & INGEST)
# ============================================================
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
DOC_EXTENSIONS = {".pdf", ".txt", ".csv", ".md", ".json", ".log", ".xlsx", ".xls"}


async def process_uploaded_file(file: UploadFile) -> Dict[str, Any]:
    """Membaca UploadFile dan memprosesnya sesuai tipe (gambar / excel / dokumen)."""
    filename = file.filename or "unknown_file"
    ext = os.path.splitext(filename)[1].lower()
    content_type = file.content_type or ""

    file_bytes = await file.read()
    if len(file_bytes) == 0:
        raise HTTPException(status_code=400, detail="File kosong.")

    # 1. Kategori: GAMBAR
    if ext in IMAGE_EXTENSIONS or content_type.startswith("image/"):
        mime_type = content_type if content_type.startswith("image/") else "image/jpeg"
        extracted_data = process_image(file_bytes, mime_type)
        return {
            "status": "success",
            "file_type": "image",
            "filename": filename,
            "data": extracted_data,
        }

    # 2. Kategori: DOKUMEN & EXCEL
    elif ext in DOC_EXTENSIONS or any(
        t in content_type for t in ["pdf", "text", "sheet", "excel"]
    ):
        doc_result = process_document(file_bytes, filename)
        return {
            "status": "success",
            "file_type": "document",
            "filename": filename,
            "data": doc_result,
        }

    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Format file '{ext}' tidak dikenali. Unggah file gambar (JPG/PNG/WEBP), Excel (.xlsx), atau dokumen (PDF/TXT/CSV).",
        )


@app.post("/upload", tags=["Universal OCR & Document"])
async def upload_file(file: UploadFile = File(...)):
    """Endpoint upload serbaguna."""
    return await process_uploaded_file(file)


# ============================================================
# CLI RUNNER
# ============================================================
if __name__ == "__main__":
    if len(sys.argv) > 1:
        path = sys.argv[1]
        if not os.path.exists(path):
            print(f"File tidak ditemukan: {path}")
            sys.exit(1)

        filename = os.path.basename(path)
        ext = os.path.splitext(filename)[1].lower()

        with open(path, "rb") as f:
            data = f.read()

        if ext in IMAGE_EXTENSIONS:
            print(f"\n[MEMPROSES GAMBAR]: {filename}...")
            res = process_image(data)
            print("\nHASIL STRUK (JSON):")
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(f"\n[MEMPROSES DOKUMEN]: {filename}...")
            res = process_document(data, filename)
            print("\nHASIL DOKUMEN:")
            print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print("Menjalankan FastAPI server di http://127.0.0.1:8003/docs ...")
        import uvicorn

        uvicorn.run("app.document_processor:app", host="127.0.0.1", port=8003, reload=True)
