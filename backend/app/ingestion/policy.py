from __future__ import annotations

import html
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePosixPath

import pymupdf

from app.llm.client import LlmClient, LlmError, image_part, traced_complete

LETTER_HEADING_RE = re.compile(r"^([A-H])\.\s+(\S.{0,60})$")
QA_HEADER = ("no", "pertanyaan", "jawaban")
MAX_CHUNK_CHARS = 1500
IMAGE_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
}

PAGE_PROMPT = (
    'Ini halaman {page} dari dokumen "{title}". Halaman ini berisi gambar atau tangkapan layar. '
    "Jelaskan isi SETIAP gambar dalam bahasa Indonesia, untuk dibaca orang yang tidak melihat gambarnya: "
    "nama kolom tabel, isi pilihan dropdown, contoh angka, alur diagram, dan teks di dalam gambar. "
    "Jangan menyalin paragraf teks biasa di luar gambar, jangan mengarang. "
    "Tulis sebagai daftar poin, satu kelompok poin per gambar."
)
IMAGE_PROMPT = (
    'Gambar ini ada di dokumen "{title}". Jelaskan isinya dalam bahasa Indonesia secara lengkap dan faktual: '
    "teks, tabel, angka, dan alur yang terlihat. Jangan mengarang. Tulis sebagai daftar poin."
)


@dataclass
class PolicyMarkdown:
    title: str
    markdown: str
    images_found: int = 0
    images_described: int = 0
    text_lines: int = 0
    errors: list[str] = field(default_factory=list)


def docx_paragraphs(path: str) -> list[str]:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8")
    paragraphs = []
    for block in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.DOTALL):
        text = html.unescape(
            "".join(re.findall(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", block, flags=re.DOTALL))
        )
        text = " ".join(text.split())
        if text:
            paragraphs.append(text)
    return paragraphs


def docx_images(path: str) -> list[tuple[str, bytes]]:
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.startswith("word/media/")]
        return [
            (n, archive.read(n))
            for n in sorted(names)
            if PurePosixPath(n).suffix.lower() in IMAGE_MIME
        ]


def pdf_lines(path: str) -> list[str]:
    with pymupdf.open(path) as pdf:
        text = "\n".join(page.get_text() for page in pdf)
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def is_qa_document(lines: list[str]) -> bool:
    lowered = [line.lower() for line in lines[:10]]
    return all(word in lowered for word in QA_HEADER)


def qa_chunks(lines: list[str]) -> list[tuple[str | None, str]]:
    start = max(i for i, line in enumerate(lines[:10]) if line.lower() in QA_HEADER) + 1
    body = lines[start:]
    chunks: list[tuple[str | None, str]] = []
    section: str | None = None
    i = 0
    while i < len(body):
        line = body[i]
        if line.isdigit() and i + 1 < len(body):
            question = body[i + 1]
            answer_parts = []
            j = i + 2
            while j < len(body) and not body[j].isdigit():
                next_is_number = j + 1 < len(body) and body[j + 1].isdigit()
                if answer_parts and next_is_number and len(body[j]) <= 60:
                    break
                answer_parts.append(body[j])
                j += 1
            chunks.append(
                (section, f"Pertanyaan: {question}\nJawaban: {' '.join(answer_parts)}")
            )
            i = j
            continue
        section = line
        i += 1
    return chunks


def describe(
    llm: LlmClient, px, name: str, prompt: str, image: bytes, mime: str
) -> str:
    messages = [
        {
            "role": "user",
            "content": [{"type": "text", "text": prompt}, image_part(image, mime)],
        }
    ]
    text = ""
    for max_tokens in (6000, 16000):
        result = traced_complete(px, name, llm, messages, max_tokens=max_tokens)
        text = result.text.strip()
        if text and not result.truncated:
            return text
    if text:
        return text + "\n\n(deskripsi terpotong)"
    raise LlmError("empty description")


def quote(text: str) -> str:
    return "\n".join("> " + line if line.strip() else ">" for line in text.splitlines())


def lines_to_markdown(lines: list[str]) -> list[str]:
    out = []
    for line in lines:
        out.append(f"## {line}" if LETTER_HEADING_RE.match(line) else line)
    return out


def pdf_to_markdown(
    path: str, fallback_title: str, llm: LlmClient | None, px
) -> PolicyMarkdown:
    with pymupdf.open(path) as pdf:
        pages = []
        for number, page in enumerate(pdf, start=1):
            lines = [
                " ".join(l.split()) for l in page.get_text().splitlines() if l.strip()
            ]
            images = len(page.get_images(full=True))
            png = page.get_pixmap(dpi=110).tobytes("png") if images else None
            pages.append((number, lines, images, png))

    all_lines = [line for _, lines, _, _ in pages for line in lines]
    title = all_lines[0] if all_lines else fallback_title
    doc = PolicyMarkdown(title=title, markdown="", text_lines=len(all_lines))
    parts = [f"# {title}"]
    first = True
    for number, lines, images, png in pages:
        if first and lines and lines[0] == title:
            lines = lines[1:]
        first = False
        parts.append("\n".join(lines_to_markdown(lines)))
        if not images:
            continue
        doc.images_found += images
        if llm is None:
            parts.append(
                f"> **Gambar halaman {number}:** belum dideskripsikan (LLM tidak aktif)."
            )
            continue
        try:
            text = describe(
                llm,
                px,
                "describe_page",
                PAGE_PROMPT.format(page=number, title=title),
                png,
                "image/png",
            )
            parts.append(f"> **Gambar halaman {number}:**\n{quote(text)}")
            doc.images_described += images
        except Exception as error:
            doc.errors.append(f"page {number}: {type(error).__name__}: {error}")
            parts.append(f"> **Gambar halaman {number}:** gagal dideskripsikan.")
    doc.markdown = "\n\n".join(p for p in parts if p.strip()) + "\n"
    return doc


def docx_to_markdown(
    path: str, fallback_title: str, llm: LlmClient | None, px
) -> PolicyMarkdown:
    paragraphs = docx_paragraphs(path)
    if is_qa_document(paragraphs):
        title = fallback_title
        parts = [f"# {title}"]
        current = None
        for number, (section, text) in enumerate(qa_chunks(paragraphs), start=1):
            if section and section != current:
                parts.append(f"## {section}")
                current = section
            question, answer = text.split("\nJawaban: ", 1)
            parts.append(
                f"### Pertanyaan {number}\n\n**{question}**\n\nJawaban: {answer}"
            )
    else:
        title = paragraphs[0] if paragraphs else fallback_title
        parts = [f"# {title}", "\n".join(lines_to_markdown(paragraphs[1:]))]

    doc = PolicyMarkdown(title=title, markdown="", text_lines=len(paragraphs))
    images = docx_images(path)
    doc.images_found = len(images)
    if images:
        parts.append("## Gambar dalam dokumen")
    for name, data in images:
        label = PurePosixPath(name).name
        if llm is None:
            parts.append(
                f"> **Gambar {label}:** belum dideskripsikan (LLM tidak aktif)."
            )
            continue
        try:
            text = describe(
                llm,
                px,
                "describe_image",
                IMAGE_PROMPT.format(title=title),
                data,
                IMAGE_MIME[PurePosixPath(name).suffix.lower()],
            )
            parts.append(f"> **Gambar {label}:**\n{quote(text)}")
            doc.images_described += 1
        except Exception as error:
            doc.errors.append(f"{label}: {type(error).__name__}: {error}")
    doc.markdown = "\n\n".join(p for p in parts if p.strip()) + "\n"
    return doc


def markdown_chunks(markdown: str) -> list[tuple[str | None, str]]:
    sections: list[tuple[str | None, list[str]]] = [(None, [])]
    h2: str | None = None
    for line in markdown.splitlines():
        if line.startswith("# "):
            continue
        if line.startswith("## "):
            h2 = line[3:].strip()
            sections.append((h2, []))
        elif line.startswith("### "):
            sections.append(
                (f"{h2} / {line[4:].strip()}" if h2 else line[4:].strip(), [])
            )
        else:
            sections[-1][1].append(line)

    chunks: list[tuple[str | None, str]] = []
    for heading, body in sections:
        buffer = ""
        for line in body:
            if not line.strip():
                if buffer and not buffer.endswith("\n"):
                    buffer += "\n"
                continue
            if buffer and len(buffer) + len(line) + 1 > MAX_CHUNK_CHARS:
                chunks.append((heading, buffer.strip()))
                buffer = ""
            buffer = (
                f"{buffer} {line}"
                if buffer and not buffer.endswith("\n")
                else buffer + line
            )
        if buffer.strip():
            chunks.append((heading, buffer.strip()))
    return chunks
