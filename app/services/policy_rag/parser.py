"""
TalentForge AI — Document Parser Facade & Extractor Engine (Subphase 4.1)
========================================================================
In-memory text parsing and extraction for PDF and DOCX documents.
- PDF parsing via PyPDF2 with 1-based page numbers and metadata stripping
- DOCX parsing via python-docx with section titles and document order tracking
- Unified DocumentParserFacade entrypoint handling bytes or BinaryIO streams
- 100% offline, zero disk IO, zero AI tokens
"""

from __future__ import annotations

import io
from typing import BinaryIO, List, Optional, Union

import docx
import PyPDF2
import PyPDF2.errors

from app.core.config import settings
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.policy_rag.contracts import (
    ExtractedDocument,
    ExtractedPage,
    FileValidationResult,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import (
    CorruptDocumentError,
    DocumentParserError,
    EncryptedDocumentError,
    FileTooLargeError,
    InvalidFileFormatError,
    UnextractableTextError,
)
from app.services.policy_rag.validator import FileValidator


class PDFParser:
    """
    In-memory text extraction engine for PDF documents using PyPDF2.
    """

    MAX_PAGE_LIMIT = 500

    @classmethod
    def parse(
        cls,
        raw_bytes: bytes,
        validation: FileValidationResult,
    ) -> ExtractedDocument:
        """
        Extract text from PDF pages, omitting PDF metadata.
        """
        try:
            reader = PyPDF2.PdfReader(io.BytesIO(raw_bytes))

            # Encrypted PDF check
            if reader.is_encrypted:
                raise EncryptedDocumentError(
                    message="PDF file is encrypted or password protected.",
                    user_message="Encrypted or password-protected PDF files are not supported.",
                )

            total_pages = len(reader.pages)
            if total_pages > cls.MAX_PAGE_LIMIT:
                raise DocumentParserError(
                    message=f"PDF page count ({total_pages}) exceeds maximum allowed limit ({cls.MAX_PAGE_LIMIT}).",
                    user_message=f"Document exceeds maximum page limit ({cls.MAX_PAGE_LIMIT} pages).",
                )

            extracted_pages: List[ExtractedPage] = []
            full_text_parts: List[str] = []
            empty_page_count = 0
            warnings: List[str] = []

            for idx, page in enumerate(reader.pages):
                page_num = idx + 1
                try:
                    raw_page_text = page.extract_text() or ""
                except Exception as exc:
                    warnings.append(
                        f"Page {page_num}: Text extraction warning - {type(exc).__name__}"
                    )
                    raw_page_text = ""

                cleaned_page_text = TextCleaner.clean_text(raw_page_text)

                if not cleaned_page_text:
                    empty_page_count += 1
                else:
                    full_text_parts.append(cleaned_page_text)

                page_unit = ExtractedPage(
                    page_number=page_num,
                    section_title=None,
                    logical_order_index=idx,
                    cleaned_text=cleaned_page_text,
                    character_count=len(cleaned_page_text),
                    warnings=[],
                )
                extracted_pages.append(page_unit)

            full_cleaned_text = "\n\n".join(full_text_parts).strip()
            total_char_count = len(full_cleaned_text)

            # Reject scanned / image-only PDFs containing 0 extractable text
            if total_char_count == 0:
                raise UnextractableTextError(
                    message="PDF document contains 0 extractable text characters across all pages.",
                    user_message="No readable text found in PDF. Scanned or image-only PDFs are not supported.",
                )

            word_count = len(full_cleaned_text.split())

            return ExtractedDocument(
                document_type=SupportedDocumentType.PDF,
                original_filename=validation.safe_filename,
                safe_filename=validation.safe_filename,
                file_hash=validation.file_hash,
                file_size_bytes=validation.file_size_bytes,
                total_pages=total_pages,
                extracted_pages=extracted_pages,
                full_cleaned_text=full_cleaned_text,
                character_count=total_char_count,
                word_count=word_count,
                empty_page_count=empty_page_count,
                warnings=warnings,
            )
        except (PyPDF2.errors.PdfReadError, TypeError, ValueError) as exc:
            if isinstance(exc, DocumentParserError):
                raise
            raise CorruptDocumentError(
                message=f"PyPDF2 read failure: {str(exc)}",
                user_message="Unable to parse PDF document. The file structure is corrupt.",
            ) from exc
        except Exception as exc:
            if isinstance(exc, DocumentParserError):
                raise
            raise CorruptDocumentError(
                message=f"Unexpected PDF extraction error: {type(exc).__name__} - {str(exc)}",
                user_message="Unable to parse PDF document.",
            ) from exc


class DOCXParser:
    """
    In-memory text extraction engine for Word (.docx) documents using python-docx.
    """

    @classmethod
    def parse(
        cls,
        raw_bytes: bytes,
        validation: FileValidationResult,
    ) -> ExtractedDocument:
        """
        Extract text from DOCX paragraphs, headings, and tables in document order.
        Assigns page_number=None while capturing section_title and logical_order_index.
        """
        try:
            doc = docx.Document(io.BytesIO(raw_bytes))
            extracted_pages: List[ExtractedPage] = []
            full_text_parts: List[str] = []
            current_section: Optional[str] = None
            empty_count = 0
            order_idx = 0

            # 1. Paragraphs & Headings in document order
            for p in doc.paragraphs:
                text_content = p.text or ""
                style_name = p.style.name if p.style else ""

                # Heading detection
                if style_name.startswith("Heading") or style_name in (
                    "Title",
                    "Subtitle",
                ):
                    cleaned_heading = TextCleaner.clean_text(text_content)
                    if cleaned_heading:
                        current_section = cleaned_heading

                cleaned_p_text = TextCleaner.clean_text(text_content)
                if not cleaned_p_text:
                    empty_count += 1
                    continue

                full_text_parts.append(cleaned_p_text)
                extracted_pages.append(
                    ExtractedPage(
                        page_number=None,
                        section_title=current_section,
                        logical_order_index=order_idx,
                        cleaned_text=cleaned_p_text,
                        character_count=len(cleaned_p_text),
                        warnings=[],
                    )
                )
                order_idx += 1

            # 2. Table Cells in document order
            for table in doc.tables:
                for row in table.rows:
                    row_cells = [
                        TextCleaner.clean_text(cell.text or "") for cell in row.cells
                    ]
                    clean_row = " | ".join(c for c in row_cells if c)
                    if clean_row:
                        full_text_parts.append(clean_row)
                        extracted_pages.append(
                            ExtractedPage(
                                page_number=None,
                                section_title=current_section,
                                logical_order_index=order_idx,
                                cleaned_text=clean_row,
                                character_count=len(clean_row),
                                warnings=[],
                            )
                        )
                        order_idx += 1

            full_cleaned_text = "\n\n".join(full_text_parts).strip()
            total_char_count = len(full_cleaned_text)

            if total_char_count == 0:
                raise UnextractableTextError(
                    message="DOCX document contains 0 extractable text characters.",
                    user_message="No readable text found in DOCX document.",
                )

            word_count = len(full_cleaned_text.split())

            return ExtractedDocument(
                document_type=SupportedDocumentType.DOCX,
                original_filename=validation.safe_filename,
                safe_filename=validation.safe_filename,
                file_hash=validation.file_hash,
                file_size_bytes=validation.file_size_bytes,
                total_pages=None,  # Honest DOCX representation
                extracted_pages=extracted_pages,
                full_cleaned_text=full_cleaned_text,
                character_count=total_char_count,
                word_count=word_count,
                empty_page_count=empty_count,
                warnings=[],
            )
        except Exception as exc:
            if isinstance(exc, DocumentParserError):
                raise
            raise CorruptDocumentError(
                message=f"DOCX read failure: {type(exc).__name__} - {str(exc)}",
                user_message="Unable to parse DOCX document. File structure may be corrupt.",
            ) from exc


class DocumentParserFacade:
    """
    Unified entrypoint for document validation and extraction.
    Handles bytes or seekable BinaryIO streams safely in memory.
    """

    @classmethod
    def _read_input(cls, file_input: Union[bytes, BinaryIO]) -> bytes:
        """
        Extract bounded binary bytes from bytes payload or BinaryIO stream.
        Preserves stream seek position for caller-owned streams.
        """
        if isinstance(file_input, (bytes, bytearray, memoryview)):
            return bytes(file_input)

        if hasattr(file_input, "read"):
            stream = file_input
            initial_pos = None
            if hasattr(stream, "seekable") and stream.seekable():
                try:
                    initial_pos = stream.tell()
                except Exception:
                    initial_pos = 0

            max_allowed = settings.max_upload_size_bytes
            raw_bytes = stream.read(max_allowed + 1)

            # Restore stream position if seekable
            if (
                initial_pos is not None
                and hasattr(stream, "seek")
                and callable(stream.seek)
            ):
                try:
                    stream.seek(initial_pos)
                except Exception:
                    pass

            if len(raw_bytes) > max_allowed:
                raise FileTooLargeError(
                    message=f"Input stream size exceeds maximum limit ({max_allowed} bytes).",
                    user_message=f"File size exceeds the maximum allowed limit ({settings.max_upload_size_mb} MB).",
                )

            return raw_bytes

        raise TypeError(
            f"Parser input must be bytes or seekable BinaryIO stream, received: {type(file_input).__name__}"
        )

    @classmethod
    def parse_document(
        cls,
        file_input: Union[bytes, BinaryIO],
        filename: str,
        declared_mime: Optional[str] = None,
    ) -> ExtractedDocument:
        """
        Validate and extract structured text from a PDF or DOCX file input.
        Returns immutable ExtractedDocument payload.
        """
        raw_bytes = cls._read_input(file_input)

        # 1. Defense-in-depth file validation
        validation = FileValidator.validate_file(raw_bytes, filename, declared_mime)

        # 2. Format-specific extraction dispatch
        if validation.document_type == SupportedDocumentType.PDF:
            return PDFParser.parse(raw_bytes, validation)
        elif validation.document_type == SupportedDocumentType.DOCX:
            return DOCXParser.parse(raw_bytes, validation)

        raise InvalidFileFormatError(
            message=f"Unsupported document type '{validation.document_type}'.",
            user_message="Only PDF (.pdf) and Word (.docx) files are supported.",
        )
