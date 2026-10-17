"""
TalentForge AI — Subphase 4.1 Unit Test Suite
==============================================
Comprehensive tests for Document Parser & Ingestion Engine:
- PDF and DOCX text extraction, 1-based page numbers, heading tracking
- SHA-256 hash reproducibility
- Defense-in-depth file validation (magic bytes, MIME, extension, path traversal)
- Zip Bomb & archive security enforcement
- Encrypted PDF, corrupt file, image-only PDF error handling
- In-memory stream position preservation and resource isolation
"""

from __future__ import annotations

import concurrent.futures
import io
import zipfile

import docx
import pytest
from reportlab.pdfgen import canvas

from app.services.policy_rag import (
    ArchiveSecurityError,
    CorruptDocumentError,
    DocumentParserFacade,
    EmptyFileError,
    ExtractedDocument,
    FileTooLargeError,
    FileValidator,
    InvalidFileFormatError,
    SupportedDocumentType,
    UnextractableTextError,
)

# ── Helpers for In-Memory Document Generation ─────────────────────────────────


def create_sample_pdf_bytes(pages: list[str]) -> bytes:
    """Generate in-memory PDF binary bytes using ReportLab."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for page_text in pages:
        c.drawString(100, 700, page_text)
        c.showPage()
    c.save()
    return buf.getvalue()


def create_sample_docx_bytes(
    headings_and_paras: list[tuple[str | None, str]],
    tables: list[list[list[str]]] | None = None,
) -> bytes:
    """Generate in-memory DOCX binary bytes using python-docx."""
    doc = docx.Document()
    for heading, para in headings_and_paras:
        if heading:
            doc.add_heading(heading, level=1)
        if para:
            doc.add_paragraph(para)

    if tables:
        for t_data in tables:
            if not t_data:
                continue
            table = doc.add_table(rows=len(t_data), cols=len(t_data[0]))
            for r_idx, row_data in enumerate(t_data):
                for c_idx, cell_value in enumerate(row_data):
                    table.cell(r_idx, c_idx).text = cell_value

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ── Happy Path Tests ──────────────────────────────────────────────────────────


def test_parse_valid_pdf_success():
    """Verify parsing a valid 2-page PDF document."""
    pdf_bytes = create_sample_pdf_bytes(
        ["HR Policy Page 1 - Code of Conduct", "HR Policy Page 2 - Leave Rules"]
    )
    result = DocumentParserFacade.parse_document(
        pdf_bytes, "company_policy.pdf", "application/pdf"
    )

    assert isinstance(result, ExtractedDocument)
    assert result.document_type == SupportedDocumentType.PDF
    assert result.original_filename == "company_policy.pdf"
    assert result.safe_filename == "company_policy.pdf"
    assert len(result.file_hash) == 64
    assert result.total_pages == 2
    assert len(result.extracted_pages) == 2
    assert result.extracted_pages[0].page_number == 1
    assert result.extracted_pages[1].page_number == 2
    assert "Code of Conduct" in result.full_cleaned_text
    assert "Leave Rules" in result.full_cleaned_text
    assert result.character_count > 0
    assert result.word_count > 0


def test_parse_valid_docx_success():
    """Verify parsing a valid DOCX with headings, paragraphs, and tables."""
    docx_bytes = create_sample_docx_bytes(
        headings_and_paras=[
            ("Leave Policy", "Employees are entitled to 20 days of paid leave."),
            ("Remote Work", "Remote work requires manager approval."),
        ],
        tables=[[["Benefit", "Allowance"], ["Health Insurance", "Full Coverage"]]],
    )
    result = DocumentParserFacade.parse_document(
        docx_bytes,
        "hr_benefits.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

    assert isinstance(result, ExtractedDocument)
    assert result.document_type == SupportedDocumentType.DOCX
    assert result.total_pages is None  # Honest DOCX page count representation
    assert len(result.extracted_pages) >= 3
    assert result.extracted_pages[0].section_title == "Leave Policy"
    assert "paid leave" in result.full_cleaned_text
    assert "Health Insurance" in result.full_cleaned_text


def test_sha256_hash_reproducibility():
    """Verify identical file bytes produce identical SHA-256 digests."""
    pdf_bytes = create_sample_pdf_bytes(["Sample Hash Test Policy"])
    result1 = DocumentParserFacade.parse_document(pdf_bytes, "doc1.pdf")
    result2 = DocumentParserFacade.parse_document(pdf_bytes, "doc2.pdf")

    assert result1.file_hash == result2.file_hash


def test_uppercase_allowed_extension():
    """Verify uppercase extension '.PDF' is parsed correctly."""
    pdf_bytes = create_sample_pdf_bytes(["Uppercase Extension Test"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "UPPERCASE_POLICY.PDF")
    assert result.document_type == SupportedDocumentType.PDF


# ── File Validation & Security Negative Tests ─────────────────────────────────


def test_reject_zero_byte_file():
    """Verify 0-byte upload raises EmptyFileError."""
    with pytest.raises(EmptyFileError):
        DocumentParserFacade.parse_document(b"", "empty.pdf")


def test_reject_oversized_file():
    """Verify file > 10 MB raises FileTooLargeError."""
    oversized_stream = io.BytesIO(b"X" * (10 * 1024 * 1024 + 10))
    with pytest.raises(FileTooLargeError):
        DocumentParserFacade.parse_document(oversized_stream, "giant.pdf")


def test_reject_disallowed_extension():
    """Verify disallowed extensions raise InvalidFileFormatError."""
    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(b"fake bytes", "script.exe")

    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(b"fake bytes", "notes.txt")


def test_reject_dangerous_double_extension():
    """Verify double executable extension raises InvalidFileFormatError."""
    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(b"fake bytes", "policy.pdf.exe")


def test_reject_path_traversal_filename():
    """Verify path traversal sequences in filename are sanitized."""
    pdf_bytes = create_sample_pdf_bytes(["Path Traversal Test"])
    result = DocumentParserFacade.parse_document(
        pdf_bytes, "../../etc/passwd/malicious.pdf"
    )
    assert result.safe_filename == "malicious.pdf"


def test_reject_mime_extension_mismatch():
    """Verify declared MIME mismatch raises InvalidFileFormatError."""
    pdf_bytes = create_sample_pdf_bytes(["MIME Mismatch Test"])
    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(
            pdf_bytes, "valid.pdf", declared_mime="image/png"
        )


def test_reject_pdf_magic_byte_mismatch():
    """Verify text file renamed to .pdf fails %PDF- signature check."""
    fake_pdf_bytes = b"This is plain text pretending to be a PDF file."
    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(fake_pdf_bytes, "fake.pdf")


def test_reject_docx_magic_byte_mismatch():
    """Verify text file renamed to .docx fails PK Zip signature check."""
    fake_docx_bytes = b"This is plain text pretending to be a DOCX file."
    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(fake_docx_bytes, "fake.docx")


def test_reject_generic_zip_renamed_to_docx():
    """Verify generic Zip archive renamed to .docx fails OOXML structure check."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("random_file.txt", "Hello World")
    zip_bytes = buf.getvalue()

    with pytest.raises(InvalidFileFormatError):
        DocumentParserFacade.parse_document(zip_bytes, "generic_archive.docx")


def test_reject_corrupt_pdf():
    """Verify corrupt PDF header raises CorruptDocumentError."""
    corrupt_pdf_bytes = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\nCORRUPT_BYTES"
    with pytest.raises(CorruptDocumentError):
        DocumentParserFacade.parse_document(corrupt_pdf_bytes, "corrupt.pdf")


def test_reject_image_only_pdf():
    """Verify image-only / scanned PDF with 0 extractable text raises UnextractableTextError."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.showPage()  # Empty page with 0 text characters
    c.save()
    empty_pdf_bytes = buf.getvalue()

    with pytest.raises(UnextractableTextError):
        DocumentParserFacade.parse_document(empty_pdf_bytes, "scanned_image.pdf")


def test_reject_docx_zip_bomb():
    """Verify Zip archive violating compression ratio limit raises ArchiveSecurityError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # 12 MB of repeated zeros compresses to ~12 KB (>1000:1 ratio)
        zf.writestr("word/document.xml", "0" * (12 * 1024 * 1024))
        zf.writestr("[Content_Types].xml", "<Types></Types>")

    high_ratio_bytes = buf.getvalue()
    with pytest.raises(ArchiveSecurityError):
        FileValidator.validate_docx_archive(high_ratio_bytes)


def test_reject_docx_zip_path_traversal_entry():
    """Verify Zip archive with path traversal entry raises ArchiveSecurityError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../../etc/passwd", "malicious payload")
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")

    traversal_zip_bytes = buf.getvalue()
    with pytest.raises(ArchiveSecurityError):
        FileValidator.validate_docx_archive(traversal_zip_bytes)


# ── Stream Ownership & Resource Isolation Tests ───────────────────────────────


def test_caller_stream_remains_open_and_position_restored():
    """Verify parser does not close caller streams and restores initial seek position."""
    pdf_bytes = create_sample_pdf_bytes(["Stream Ownership Policy"])
    stream = io.BytesIO(pdf_bytes)
    stream.seek(0)

    result = DocumentParserFacade.parse_document(stream, "stream_test.pdf")
    assert not stream.closed
    assert stream.tell() == 0
    assert result.character_count > 0


def test_concurrent_independent_parses():
    """Verify concurrent thread parsing executes deterministically without cross-request state leaks."""
    pdf1_bytes = create_sample_pdf_bytes(["Thread 1 Document Content"])
    pdf2_bytes = create_sample_pdf_bytes(["Thread 2 Document Content"])

    def _parse(b: bytes, name: str) -> ExtractedDocument:
        return DocumentParserFacade.parse_document(b, name)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        f1 = executor.submit(_parse, pdf1_bytes, "doc1.pdf")
        f2 = executor.submit(_parse, pdf2_bytes, "doc2.pdf")
        res1 = f1.result()
        res2 = f2.result()

    assert "Thread 1" in res1.full_cleaned_text
    assert "Thread 2" in res2.full_cleaned_text
    assert res1.file_hash != res2.file_hash


def test_pydantic_contract_immutability():
    """Verify ExtractedDocument contract is frozen and rejects extra fields or mutations."""
    pdf_bytes = create_sample_pdf_bytes(["Contract Immutability Test"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "immutable.pdf")

    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        result.safe_filename = "modified.pdf"  # Frozen check


# ── Hardened Edge Case & Privacy Audit Tests ───────────────────────────────────


def test_reject_windows_path_traversal_filename():
    """Verify Windows-style backslash path traversal is sanitized."""
    pdf_bytes = create_sample_pdf_bytes(["Windows Path Traversal Test"])
    result = DocumentParserFacade.parse_document(
        pdf_bytes, r"..\..\Windows\System32\policy_doc.pdf"
    )
    assert result.safe_filename == "policy_doc.pdf"


def test_reject_windows_drive_letter_filename():
    """Verify Windows drive letter prefix is stripped."""
    pdf_bytes = create_sample_pdf_bytes(["Windows Drive Prefix Test"])
    result = DocumentParserFacade.parse_document(
        pdf_bytes, r"C:\Users\Admin\policy.pdf"
    )
    assert result.safe_filename == "policy.pdf"


def test_reject_null_byte_filename():
    """Verify null bytes in filename are stripped safely."""
    pdf_bytes = create_sample_pdf_bytes(["Null Byte Filename Test"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "safe\x00_policy.pdf")
    assert result.safe_filename == "safe_policy.pdf"


def test_non_zero_initial_stream_offset_restored():
    """Verify stream with non-zero initial offset restores exact caller offset post-parse."""
    pdf_bytes = create_sample_pdf_bytes(["Offset Stream Policy"])
    prefix = b"HEADER_DATA_"
    combined_buf = io.BytesIO(prefix + pdf_bytes)
    combined_buf.seek(len(prefix))  # Position at offset 12

    result = DocumentParserFacade.parse_document(combined_buf, "offset_stream.pdf")
    assert combined_buf.tell() == len(prefix)
    assert result.character_count > 0


def test_docx_zip_entry_windows_backslash_traversal():
    """Verify Zip entry with Windows backslash path traversal raises ArchiveSecurityError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(r"..\..\malicious.xml", "payload")
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")

    with pytest.raises(ArchiveSecurityError):
        FileValidator.validate_docx_archive(buf.getvalue())


def test_docx_zip_entry_drive_letter_traversal():
    """Verify Zip entry with Windows drive letter prefix raises ArchiveSecurityError."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(r"C:\Windows\System32\payload.xml", "payload")
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")

    with pytest.raises(ArchiveSecurityError):
        FileValidator.validate_docx_archive(buf.getvalue())


def test_log_privacy_sentinel_redaction():
    """Verify contract object repr excludes sensitive text snippets to prevent log leakage."""
    pdf_bytes = create_sample_pdf_bytes(["SECRET_HR_CONFIDENTIAL_SALARY_DATA_SENTINEL"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "secret.pdf")

    repr_str = repr(result)
    assert "SECRET_HR_CONFIDENTIAL_SALARY_DATA_SENTINEL" not in repr_str
    assert repr(result.extracted_pages[0])
    assert "SECRET_HR_CONFIDENTIAL_SALARY_DATA_SENTINEL" not in repr(
        result.extracted_pages[0]
    )


def test_network_isolation_zero_sockets(monkeypatch):
    """Verify 0 socket connection attempts occur during document validation and parsing."""
    import socket

    def _block_socket(*args, **kwargs):
        pytest.fail("Network socket connection attempted during document parsing!")

    monkeypatch.setattr(socket, "socket", _block_socket)

    pdf_bytes = create_sample_pdf_bytes(["Offline Network Isolation Policy"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "offline.pdf")
    assert result.character_count > 0


def test_overlong_filename_truncation():
    """Verify filename > 255 chars is truncated to 255 chars while retaining .pdf extension."""
    pdf_bytes = create_sample_pdf_bytes(["Overlong Filename Test"])
    long_filename = "A" * 300 + ".pdf"
    result = DocumentParserFacade.parse_document(pdf_bytes, long_filename)
    assert len(result.safe_filename) == 255
    assert result.safe_filename.endswith(".pdf")


def test_model_dump_serialization_privacy():
    """Verify model_dump() contains structured text fields for Subphase 4.2 chunking but raw binary bytes are absent."""
    pdf_bytes = create_sample_pdf_bytes(["Serialization Privacy Content"])
    result = DocumentParserFacade.parse_document(pdf_bytes, "privacy.pdf")

    dumped = result.model_dump()
    assert dumped["document_type"] == "pdf"
    assert "full_cleaned_text" in dumped
    assert "Serialization Privacy Content" in dumped["full_cleaned_text"]
    assert "file_hash" in dumped
    assert len(dumped["file_hash"]) == 64
    # Ensure no raw binary bytes payload field exists
    assert "raw_bytes" not in dumped


def test_exact_upload_size_limit_boundary():
    """Verify exact 10 MB limit passes while 10 MB + 1 byte raises FileTooLargeError."""
    # 10 MB boundary check
    exact_10mb = 10 * 1024 * 1024
    FileValidator.validate_size(exact_10mb)  # Should not raise

    with pytest.raises(FileTooLargeError):
        FileValidator.validate_size(exact_10mb + 1)
