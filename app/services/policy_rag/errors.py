"""
TalentForge AI — Document Parser Exceptions (Subphase 4.1)
==========================================================
Domain exceptions for PDF and DOCX document validation and extraction.
Subclasses FileValidationError from app/core/errors.py.
"""

from __future__ import annotations

from app.core.errors import FileValidationError, TalentForgeError


class DocumentParserError(FileValidationError):
    """Base exception for Subphase 4.1 document parsing errors."""

    def __init__(
        self,
        message: str,
        user_message: str = "Document parsing failed. Please check the file.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class InvalidFileFormatError(DocumentParserError):
    """Raised when file signature, extension, or MIME type is invalid or mismatched."""

    def __init__(
        self,
        message: str = "Invalid file format or header signature.",
        user_message: str = "Invalid file format. Only PDF (.pdf) and Word (.docx) documents are allowed.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class FileTooLargeError(DocumentParserError):
    """Raised when uploaded file size exceeds configured limits."""

    def __init__(
        self,
        message: str = "File size exceeds limit.",
        user_message: str = "File size exceeds the maximum allowed limit (10 MB).",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class EmptyFileError(DocumentParserError):
    """Raised when uploaded file has 0 bytes."""

    def __init__(
        self,
        message: str = "Uploaded file has 0 bytes.",
        user_message: str = "Uploaded file is empty.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class EncryptedDocumentError(DocumentParserError):
    """Raised when PDF or DOCX is password-protected or encrypted."""

    def __init__(
        self,
        message: str = "Document is encrypted or password-protected.",
        user_message: str = "Encrypted or password-protected files are not supported.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class CorruptDocumentError(DocumentParserError):
    """Raised when document binary structure is malformed or unparseable."""

    def __init__(
        self,
        message: str = "Document structure is malformed.",
        user_message: str = "Unable to parse document. The file may be corrupt.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class UnextractableTextError(DocumentParserError):
    """Raised when document contains no extractable text (e.g. scanned image-only PDF)."""

    def __init__(
        self,
        message: str = "No extractable text found in document.",
        user_message: str = "No readable text found in document. Scanned or image-only PDFs are not supported.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class ArchiveSecurityError(DocumentParserError):
    """Raised when DOCX archive violates security limits (Zip Bomb, path traversal)."""

    def __init__(
        self,
        message: str = "DOCX archive security check failed.",
        user_message: str = "File failed security inspection.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class ChunkingError(DocumentParserError):
    """Base exception for Subphase 4.2 semantic chunking errors."""

    def __init__(
        self,
        message: str = "Document semantic chunking failed.",
        user_message: str = "Unable to segment policy document into chunks.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class OversizedChunkError(ChunkingError):
    """Raised when a structural unit cannot be reduced below the hard maximum character limit."""

    def __init__(
        self,
        message: str = "Chunk character length exceeds hard maximum allowed limit.",
        user_message: str = "Document section could not be safely segmented into standard chunks.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class PathologicalContentError(ChunkingError):
    """Raised when text violates DoS safety bounds (e.g. unbroken strings or excessive chunks)."""

    def __init__(
        self,
        message: str = "Document content violates semantic chunking safety limits.",
        user_message: str = "Document formatting violates processing limits.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


# ─── Subphase 4.4 Retrieval & Citation Exceptions ─────────────────────────────


class RetrievalError(TalentForgeError):
    """Base exception for Subphase 4.4 policy context retrieval errors."""

    def __init__(
        self,
        message: str = "Policy context retrieval failed.",
        user_message: str = "Unable to retrieve policy context. Please try again.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class EmptyQueryError(RetrievalError):
    """Raised when retrieval query is empty, whitespace, or below minimum length."""

    def __init__(
        self,
        message: str = "Query must be a non-empty string.",
        user_message: str = "Please enter a valid question or policy query.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)
        self.status_code = 400


class QueryTooLongError(RetrievalError):
    """Raised when retrieval query exceeds maximum permitted character bounds."""

    def __init__(
        self,
        message: str = "Query exceeds maximum permitted character length.",
        user_message: str = "Query is too long. Please shorten your question.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)
        self.status_code = 400


class InsufficientEvidenceError(RetrievalError):
    """Raised when no retrieved policy chunks satisfy the similarity threshold."""

    def __init__(
        self,
        message: str = "No relevant policy context found satisfying similarity threshold.",
        user_message: str = "This information was not found in the uploaded policies. Please contact HR directly.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class InvalidVectorDimensionError(RetrievalError):
    """Raised when query vector dimension does not match configured pgvector dimensions."""

    def __init__(
        self,
        message: str = "Query vector dimension does not match configured dimensions.",
        user_message: str = "Vector retrieval configuration error.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)
        self.status_code = 400


class CitationProvenanceError(RetrievalError):
    """Raised when citation provenance verification fails (forged/unretrieved chunk citation)."""

    def __init__(
        self,
        message: str = "Citation provenance verification failed.",
        user_message: str = "Invalid citation reference detected.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


# ─── Subphase 4.5 Policy RAG Service Exceptions ──────────────────────────────


class PolicyRAGServiceError(TalentForgeError):
    """Base exception for Subphase 4.5 Policy RAG service operations."""

    def __init__(
        self,
        message: str = "Policy RAG service operation failed.",
        user_message: str = "Unable to process policy inquiry. Please try again.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class MalformedPolicyResponseError(PolicyRAGServiceError):
    """Raised when AI policy reasoning produces an unparseable or schema-violating payload."""

    def __init__(
        self,
        message: str = "AI policy reasoning returned a malformed or unparseable response.",
        user_message: str = "Unable to generate a valid policy answer. Please contact HR directly.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)


class FabricatedCitationError(PolicyRAGServiceError):
    """Raised when model cites unretrieved or forged evidence that violates provenance integrity."""

    def __init__(
        self,
        message: str = "AI generated citations that do not originate from retrieved evidence.",
        user_message: str = "Citation verification failed for policy answer.",
    ) -> None:
        super().__init__(message=message, user_message=user_message)
