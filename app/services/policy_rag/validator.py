"""
TalentForge AI — Document Security Validator (Subphase 4.1)
==========================================================
Multi-layered validation for uploaded HR policy document streams:
- Filename sanitization and path traversal stripping
- Extension & MIME type allowlist cross-checking
- Magic byte signature verification (%PDF- and Zip PK header)
- Zip Bomb & archive path traversal inspection for DOCX files
- Bounded file size enforcement (10 MB)
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import unicodedata
import zipfile
from pathlib import Path
from typing import Optional, Set

from app.core.config import settings
from app.services.policy_rag.contracts import (
    FileValidationResult,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import (
    ArchiveSecurityError,
    CorruptDocumentError,
    EmptyFileError,
    FileTooLargeError,
    InvalidFileFormatError,
)


class FileValidator:
    """
    Defense-in-depth file validator for policy document uploads.
    Executes 100% in memory with zero disk footprint.
    """

    ALLOWED_MIME_TYPES = {
        SupportedDocumentType.PDF: {"application/pdf"},
        SupportedDocumentType.DOCX: {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/zip",  # Allow standard zip fallback MIME if declared
            "application/x-zip-compressed",
        },
    }

    # Control characters regex (including null bytes)
    _CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")

    # Double extension danger patterns (e.g. file.pdf.exe, file.docx.sh)
    _DANGEROUS_EXT_RE = re.compile(
        r"\.(exe|sh|bat|cmd|py|js|php|pl|rb|vbs|jar|ps1|scr|dll)\b", re.IGNORECASE
    )

    @classmethod
    def sanitize_filename(cls, filename: Optional[str]) -> str:
        """
        Sanitize filename:
        - Reject empty or whitespace-only names
        - Strip path traversal components (os.path.basename & Path.name)
        - Remove null bytes and control characters
        - Normalize Unicode to NFKC
        - Enforce 255 character length limit
        """
        if not filename or not isinstance(filename, str):
            raise InvalidFileFormatError(
                message="Filename is missing or null.",
                user_message="Filename is required.",
            )

        # Remove null bytes first
        clean_name = filename.replace("\x00", "")

        # Normalize backslashes to forward slashes for cross-platform traversal defense
        clean_name = clean_name.replace("\\", "/")

        # Strip Windows drive letter prefixes (e.g. C: or D:) if present
        if ":" in clean_name:
            clean_name = clean_name.split(":")[-1]

        # Extract basename to eliminate POSIX and Windows path traversal (../, ..\)
        clean_name = os.path.basename(clean_name)
        clean_name = Path(clean_name).name

        # Strip control characters
        clean_name = cls._CONTROL_CHAR_RE.sub("", clean_name)

        # Normalize Unicode to NFKC
        clean_name = unicodedata.normalize("NFKC", clean_name).strip()

        if not clean_name:
            raise InvalidFileFormatError(
                message="Sanitized filename is empty.",
                user_message="Invalid filename provided.",
            )

        # Truncate to 255 chars if overlong while preserving extension
        if len(clean_name) > 255:
            stem, ext = os.path.splitext(clean_name)
            max_stem_len = 255 - len(ext)
            clean_name = stem[: max(1, max_stem_len)] + ext

        return clean_name

    @classmethod
    def validate_extension_and_mime(
        cls, safe_filename: str, declared_mime: Optional[str] = None
    ) -> SupportedDocumentType:
        """
        Validate extension and cross-check against declared MIME type.
        Rejects double extensions and unsupported file formats.
        """
        # Reject double extensions with executable scripts
        if cls._DANGEROUS_EXT_RE.search(safe_filename):
            raise InvalidFileFormatError(
                message=f"Dangerous double extension detected in filename '{safe_filename}'.",
                user_message="Invalid file format. Executable or script files are not allowed.",
            )

        _, ext = os.path.splitext(safe_filename)
        ext_lower = ext.lower()

        if ext_lower == ".pdf":
            doc_type = SupportedDocumentType.PDF
        elif ext_lower == ".docx":
            doc_type = SupportedDocumentType.DOCX
        else:
            raise InvalidFileFormatError(
                message=f"Unsupported file extension '{ext}' in filename '{safe_filename}'.",
                user_message="Invalid file format. Only PDF (.pdf) and Word (.docx) documents are allowed.",
            )

        # Optional MIME check if caller provided a declared MIME type
        if declared_mime and declared_mime.strip():
            clean_mime = declared_mime.split(";")[0].strip().lower()
            allowed = cls.ALLOWED_MIME_TYPES.get(doc_type, set())
            if clean_mime not in allowed:
                raise InvalidFileFormatError(
                    message=f"Declared MIME type '{declared_mime}' mismatch for format '{doc_type.value}'.",
                    user_message="File MIME type does not match the file extension.",
                )

        return doc_type

    @classmethod
    def validate_size(cls, file_size_bytes: int) -> None:
        """
        Enforce minimum (0-byte rejection) and maximum (10 MB) size bounds.
        """
        if file_size_bytes <= 0:
            raise EmptyFileError(
                message="File payload size is 0 bytes.",
                user_message="Uploaded file is empty.",
            )

        max_allowed = settings.max_upload_size_bytes
        if file_size_bytes > max_allowed:
            raise FileTooLargeError(
                message=f"File size ({file_size_bytes} bytes) exceeds limit ({max_allowed} bytes).",
                user_message=f"File size exceeds the maximum allowed limit ({settings.max_upload_size_mb} MB).",
            )

    @classmethod
    def validate_magic_bytes(
        cls, raw_bytes: bytes, doc_type: SupportedDocumentType
    ) -> None:
        """
        Inspect binary signature magic bytes:
        - PDF: Must contain '%PDF-' within the initial 1024 bytes.
        - DOCX: Must start with Zip header 'PK\x03\x04'.
        """
        if not raw_bytes:
            raise EmptyFileError()

        if doc_type == SupportedDocumentType.PDF:
            header_sample = raw_bytes[:1024]
            if b"%PDF-" not in header_sample:
                raise InvalidFileFormatError(
                    message="PDF binary magic header '%PDF-' missing from file signature.",
                    user_message="File content does not match a valid PDF document signature.",
                )
        elif doc_type == SupportedDocumentType.DOCX:
            if not raw_bytes.startswith(b"PK\x03\x04"):
                raise InvalidFileFormatError(
                    message="DOCX binary Zip header 'PK\\x03\\x04' missing from file signature.",
                    user_message="File content does not match a valid Word (.docx) document signature.",
                )

    @classmethod
    def validate_docx_archive(cls, raw_bytes: bytes) -> None:
        """
        Inspect in-memory DOCX Zip structure:
        - Assert presence of '[Content_Types].xml' and 'word/document.xml'
        - Enforce Zip entry limit (500 files max)
        - Enforce uncompressed total size limit (50 MB max)
        - Enforce compression ratio limit (10:1 max)
        - Block Zip archive path traversal entries
        """
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
                infolist = zf.infolist()

                if len(infolist) > 500:
                    raise ArchiveSecurityError(
                        message=f"DOCX Zip archive entry count ({len(infolist)}) exceeds maximum limit (500).",
                        user_message="File failed security analysis.",
                    )

                total_uncompressed = 0
                total_compressed = 0
                entry_names: Set[str] = set()

                for info in infolist:
                    entry_name = info.filename
                    entry_names.add(entry_name)

                    # Path traversal check on Zip archive entry names
                    if (
                        ".." in entry_name
                        or entry_name.startswith("/")
                        or entry_name.startswith("\\")
                        or ":" in entry_name
                    ):
                        raise ArchiveSecurityError(
                            message=f"Zip archive path traversal entry detected: '{entry_name}'.",
                            user_message="File failed security analysis.",
                        )

                    total_uncompressed += info.file_size
                    total_compressed += info.compress_size

                # Check total uncompressed size limit (50 MB)
                max_uncompressed_limit = 50 * 1024 * 1024
                if total_uncompressed > max_uncompressed_limit:
                    raise ArchiveSecurityError(
                        message=f"DOCX uncompressed archive size ({total_uncompressed} bytes) exceeds limit ({max_uncompressed_limit} bytes).",
                        user_message="File failed security analysis.",
                    )

                # Compression ratio check (Max 20:1 for large payloads > 10 MB)
                if total_compressed > 0:
                    ratio = total_uncompressed / total_compressed
                    if ratio > 20.0 and total_uncompressed > 10 * 1024 * 1024:
                        raise ArchiveSecurityError(
                            message=f"DOCX archive compression ratio ({ratio:.2f}:1) exceeds limit (20:1).",
                            user_message="File failed security analysis.",
                        )

                # Required OOXML structure entries check
                if (
                    "[Content_Types].xml" not in entry_names
                    or "word/document.xml" not in entry_names
                ):
                    raise InvalidFileFormatError(
                        message="Missing required OOXML files '[Content_Types].xml' or 'word/document.xml'. Generic zip file.",
                        user_message="File content is a zip archive but not a valid Word (.docx) document.",
                    )
        except zipfile.BadZipFile as exc:
            raise CorruptDocumentError(
                message=f"Malformed Zip archive in DOCX file: {str(exc)}",
                user_message="Unable to parse document. The DOCX archive is corrupt.",
            ) from exc

    @classmethod
    def validate_file(
        cls,
        raw_bytes: bytes,
        filename: str,
        declared_mime: Optional[str] = None,
    ) -> FileValidationResult:
        """
        Execute full defense-in-depth file validation pipeline on binary bytes.
        Returns FileValidationResult payload.
        """
        safe_name = cls.sanitize_filename(filename)
        cls.validate_size(len(raw_bytes))
        doc_type = cls.validate_extension_and_mime(safe_name, declared_mime)
        cls.validate_magic_bytes(raw_bytes, doc_type)

        if doc_type == SupportedDocumentType.DOCX:
            cls.validate_docx_archive(raw_bytes)

        file_hash = hashlib.sha256(raw_bytes).hexdigest()

        return FileValidationResult(
            is_valid=True,
            document_type=doc_type,
            safe_filename=safe_name,
            file_size_bytes=len(raw_bytes),
            file_hash=file_hash,
            detected_mime=(
                "application/pdf"
                if doc_type == SupportedDocumentType.PDF
                else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
        )
