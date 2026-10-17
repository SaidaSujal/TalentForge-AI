"""
TalentForge AI — Policy RAG Subsystem
=====================================
Enterprise Retrieval-Augmented Generation infrastructure for HR policy documents.
Subphase 4.1: Document Parser & Ingestion Engine.
"""

from app.services.policy_rag.chunker import PolicyChunker
from app.services.policy_rag.citation import CitationEngine
from app.services.policy_rag.contracts import (
    ChunkingConfig,
    ChunkingMetrics,
    ChunkingResult,
    ChunkPayload,
    ChunkSourceMetadata,
    Citation,
    CitationSource,
    ExtractedDocument,
    ExtractedPage,
    FileValidationResult,
    PolicyChatCitation,
    PolicyChatRequest,
    PolicyChatResponse,
    RefusalReason,
    RetrievalConfig,
    RetrievedChunk,
    RetrievedContext,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import (
    ArchiveSecurityError,
    ChunkingError,
    CitationProvenanceError,
    CorruptDocumentError,
    DocumentParserError,
    EmptyFileError,
    EmptyQueryError,
    EncryptedDocumentError,
    FabricatedCitationError,
    FileTooLargeError,
    InsufficientEvidenceError,
    InvalidFileFormatError,
    InvalidVectorDimensionError,
    MalformedPolicyResponseError,
    OversizedChunkError,
    PathologicalContentError,
    PolicyRAGServiceError,
    QueryTooLongError,
    RetrievalError,
    UnextractableTextError,
)
from app.services.policy_rag.parser import (
    DocumentParserFacade,
    DOCXParser,
    PDFParser,
)
from app.services.policy_rag.reembedding import (
    PolicyReembeddingService,
    ReembeddingProgress,
)
from app.services.policy_rag.retrieval import PolicyRetrievalEngine
from app.services.policy_rag.service import PolicyRAGService
from app.services.policy_rag.validator import FileValidator

__all__ = [
    "SupportedDocumentType",
    "ExtractedPage",
    "ExtractedDocument",
    "FileValidationResult",
    "ChunkingConfig",
    "ChunkSourceMetadata",
    "ChunkPayload",
    "ChunkingMetrics",
    "ChunkingResult",
    "CitationSource",
    "Citation",
    "RetrievalConfig",
    "RetrievedChunk",
    "RetrievedContext",
    "RefusalReason",
    "PolicyChatRequest",
    "PolicyChatCitation",
    "PolicyChatResponse",
    "DocumentParserError",
    "InvalidFileFormatError",
    "FileTooLargeError",
    "EmptyFileError",
    "EncryptedDocumentError",
    "CorruptDocumentError",
    "UnextractableTextError",
    "ArchiveSecurityError",
    "ChunkingError",
    "OversizedChunkError",
    "PathologicalContentError",
    "RetrievalError",
    "EmptyQueryError",
    "QueryTooLongError",
    "InsufficientEvidenceError",
    "InvalidVectorDimensionError",
    "CitationProvenanceError",
    "PolicyRAGServiceError",
    "MalformedPolicyResponseError",
    "FabricatedCitationError",
    "FileValidator",
    "PDFParser",
    "DOCXParser",
    "DocumentParserFacade",
    "PolicyChunker",
    "CitationEngine",
    "PolicyRetrievalEngine",
    "PolicyRAGService",
    "PolicyReembeddingService",
    "ReembeddingProgress",
]
