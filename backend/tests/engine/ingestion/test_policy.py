from __future__ import annotations

from app.ingestion.nodes.embed_policy import embed_policy
from app.ingestion.nodes.intake import normalize
from app.ingestion.nodes.parse_policy import parse_policy
from app.ingestion.policy import (
    MAX_CHUNK_CHARS,
    docx_paragraphs,
    docx_to_markdown,
    markdown_chunks,
    pdf_to_markdown,
)
from app.llm.client import LlmResult

from .conftest import (
    QA_PARAGRAPHS,
    SOP_LINES,
    FakeLlm,
    runtime_for,
    write_docx,
    write_pdf_with_image,
    write_scanned_pdf,
    write_text_pdf,
)


def test_docx_paragraphs_ignore_other_w_t_tags(tmp_path):
    path = write_docx(tmp_path / "Q&A.docx", ["BRI & BNI", "Rp1.000 < Rp2.000"])
    assert docx_paragraphs(str(path)) == ["BRI & BNI", "Rp1.000 < Rp2.000"]


def test_pdf_markdown_headings_without_llm(px, tmp_path):
    pdf = write_text_pdf(tmp_path / "Draft SOP.pdf", SOP_LINES)
    doc = pdf_to_markdown(str(pdf), "Draft SOP", None, px)
    assert doc.title == "DRAFT SOP PENCATATAN UANG KELUAR"
    assert doc.markdown.startswith("# DRAFT SOP PENCATATAN UANG KELUAR\n")
    assert "## A. Tujuan" in doc.markdown and "## C. Kategori" in doc.markdown
    assert doc.images_found == 0


def test_pdf_images_are_described_inline(px, tmp_path, llm):
    pdf = write_pdf_with_image(tmp_path / "Draft SOP.pdf", SOP_LINES)
    doc = pdf_to_markdown(str(pdf), "Draft SOP", llm, px)
    assert (doc.images_found, doc.images_described) == (1, 1)
    assert (
        "> **Gambar halaman 1:**\n> - gambar contoh: kolom KATEGORI berisi Bahan Baku"
        in doc.markdown
    )
    content = llm.calls[0][0]["content"]
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_truncated_description_is_retried(px, tmp_path):
    class Truncating:
        model = "fake"

        def __init__(self):
            self.budgets = []

        def complete(self, messages, *, max_tokens=2000, json_mode=False):
            self.budgets.append(max_tokens)
            return LlmResult(
                text="sebagian", model="fake", truncated=len(self.budgets) == 1
            )

    llm = Truncating()
    pdf = write_pdf_with_image(tmp_path / "Draft SOP.pdf", SOP_LINES)
    doc = pdf_to_markdown(str(pdf), "Draft SOP", llm, px)
    assert llm.budgets == [6000, 16000]
    assert doc.images_described == 1 and "terpotong" not in doc.markdown


def test_empty_description_counts_as_failure(px, tmp_path):
    pdf = write_pdf_with_image(tmp_path / "Draft SOP.pdf", SOP_LINES)
    doc = pdf_to_markdown(str(pdf), "Draft SOP", FakeLlm(reply=lambda m: ""), px)
    assert (doc.images_found, doc.images_described) == (1, 0)
    assert doc.errors and "gagal dideskripsikan" in doc.markdown


def test_qa_docx_markdown_one_heading_per_question(px, tmp_path):
    docx = write_docx(tmp_path / "Q&A Contoh.docx", QA_PARAGRAPHS)
    doc = docx_to_markdown(str(docx), "Q&A Contoh", None, px)
    assert doc.title == "Q&A Contoh"
    assert "## Rekening dan Sumber Data" in doc.markdown
    assert "### Pertanyaan 3" in doc.markdown
    sections = [section for section, _ in markdown_chunks(doc.markdown)]
    assert sections == [
        "Rekening dan Sumber Data / Pertanyaan 1",
        "Rekening dan Sumber Data / Pertanyaan 2",
        "Kategori / Pertanyaan 3",
    ]


def test_markdown_chunks_split_long_sections():
    markdown = "# Judul\n\n## A. Prosedur\n" + "\n".join(
        f"Langkah {i} " + "x" * 100 for i in range(40)
    )
    chunks = markdown_chunks(markdown)
    assert len(chunks) > 1
    assert all(len(text) <= MAX_CHUNK_CHARS for _, text in chunks)
    assert {section for section, _ in chunks} == {"A. Prosedur"}


def test_nodes_produce_markdown_chunks_and_embeddings(px, tmp_path, llm, embedder):
    sop = write_pdf_with_image(
        tmp_path / "Draft SOP Pencatatan Uang Keluar.pdf", SOP_LINES
    )
    qa = write_docx(tmp_path / "Q&A Contoh.docx", QA_PARAGRAPHS)
    documents = [normalize({"source": "upload", "path": str(p)}) for p in (sop, qa)]
    runtime = runtime_for(px, llm=llm, embedder=embedder)
    parsed = parse_policy({"documents": documents}, runtime)
    assert parsed["issues"] == []
    assert [d["images_described"] for d in parsed["policy_documents"]] == [1, 0]
    embedded = embed_policy({"policy_chunks": parsed["policy_chunks"]}, runtime)[
        "policy_chunks"
    ]
    assert len(embedded) == len(parsed["policy_chunks"])
    assert all(
        len(c["embedding"]) == 256 and c["embed_model"] == "hashing-256"
        for c in embedded
    )


def test_node_flags_undescribed_images_scans_and_broken_files(px, tmp_path):
    with_image = write_pdf_with_image(tmp_path / "SOP Gambar.pdf", SOP_LINES)
    scanned = write_scanned_pdf(tmp_path / "SOP Scan.pdf")
    broken = tmp_path / "Q&A Rusak.docx"
    broken.write_bytes(b"not a zip")
    documents = [
        normalize({"source": "upload", "path": str(p)})
        for p in (with_image, scanned, broken)
    ]
    out = parse_policy({"documents": documents}, runtime_for(px))
    assert sorted(i["code"] for i in out["issues"]) == [
        "images_not_described",
        "policy_empty",
        "policy_unreadable",
    ]


def test_embed_policy_without_embedder_reports_issue(px):
    chunk = {
        "id": "d:1",
        "doc_id": "d",
        "title": "T",
        "section": None,
        "order": 1,
        "text": "x",
    }
    out = embed_policy({"policy_chunks": [chunk]}, runtime_for(px))
    assert [i["code"] for i in out["issues"]] == ["embedding_off"]
