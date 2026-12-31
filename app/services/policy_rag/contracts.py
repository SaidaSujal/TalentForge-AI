"""
TalentForge AI — Document Parser Data Contracts (Subphase 4.1)
=============================================================
Provider-independent, immutable Pydantic v2 schemas for document parsing and validation outputs.
"""

from __future__ import annotations

import enum
import math
import uuid
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.config import settings


class SupportedDocumentType(str, enum.Enum):
    """Allowlisted document formats for HR policy ingestion."""

    PDF = "pdf"
    DOCX = "docx"


class ExtractedPage(BaseModel):
    """
    Extracted text unit corresponding to a PDF page or DOCX logical section/paragraph block.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    page_number: Optional[int] = Field(
        None, description="1-based page number for PDF, None for DOCX"
    )
    section_title: Optional[str] = Field(
        None, description="Heading title or section header if detected"
    )
    logical_order_index: int = Field(
        ..., description="0-indexed position order of the text unit"
    )
    cleaned_text: str = Field(
        ..., repr=False, description="Cleaned, normalized text content"
    )
    character_count: int = Field(..., description="Cleaned character count")
    warnings: List[str] = Field(
        default_factory=list, description="Unit-level parsing warnings"
    )


class ExtractedDocument(BaseModel):
    """
    Complete extracted document representation. Immutable output contract from DocumentParserFacade.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_type: SupportedDocumentType = Field(
        ..., description="Detected document format"
    )
    original_filename: str = Field(
        ..., description="Original filename provided by client"
    )
    safe_filename: str = Field(
        ..., description="Sanitized filename stripped of path traversal"
    )
    file_hash: str = Field(
        ..., description="SHA-256 hexadecimal digest of original binary bytes"
    )
    file_size_bytes: int = Field(..., description="Binary size in bytes")
    total_pages: Optional[int] = Field(
        None, description="Total page count for PDF, None for DOCX"
    )
    extracted_pages: List[ExtractedPage] = Field(
        ..., description="Ordered list of extracted text units"
    )
    full_cleaned_text: str = Field(
        ..., repr=False, description="Aggregated cleaned text across full document"
    )
    character_count: int = Field(
        ..., description="Total character count of cleaned text"
    )
    word_count: int = Field(..., description="Approximate word count")
    empty_page_count: int = Field(
        0, description="Count of pages/sections with zero text"
    )
    warnings: List[str] = Field(
        default_factory=list, description="Document-level parsing warnings"
    )
    parser_version: str = Field("1.0", description="Parser version identifier")


class FileValidationResult(BaseModel):
    """
    Validation summary produced prior to parsing.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    is_valid: bool = Field(..., description="True if validation passed")
    document_type: SupportedDocumentType = Field(
        ..., description="Validated document format"
    )
    safe_filename: str = Field(
        ..., description="Sanitized filename without path traversal"
    )
    file_size_bytes: int = Field(..., description="Binary size in bytes")
    file_hash: str = Field(
        ..., description="SHA-256 hexadecimal digest of original binary bytes"
    )
    detected_mime: str = Field(..., description="Allowed MIME type classification")
    warnings: List[str] = Field(default_factory=list, description="Validation warnings")


class ChunkingConfig(BaseModel):
    """
    Configuration governing semantic text chunking bounds and overlap window sizes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    target_min_chars: int = Field(
        500, ge=100, le=1000, description="Preferred minimum chunk character length"
    )
    target_max_chars: int = Field(
        800, ge=300, le=2000, description="Preferred maximum chunk character length"
    )
    hard_max_chars: int = Field(
        1000,
        ge=500,
        le=4000,
        description="Strict ceiling before forced character split",
    )
    overlap_chars: int = Field(
        100,
        ge=0,
        le=300,
        description="Target character overlap between sequential chunks",
    )
    min_overlap_chars: int = Field(
        50, ge=0, le=150, description="Minimum acceptable overlap window"
    )
    max_overlap_chars: int = Field(
        150, ge=50, le=400, description="Maximum allowed overlap window"
    )
    chunker_version: str = Field("1.0.0", description="Chunking engine logic version")


class ChunkSourceMetadata(BaseModel):
    """
    Citation-ready metadata detailing the exact document and page/section origin of a text chunk.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_type: SupportedDocumentType = Field(
        ..., description="Supported format (PDF or DOCX)"
    )
    safe_filename: str = Field(..., description="Sanitized source filename")
    file_hash: str = Field(..., description="SHA-256 binary hash of source document")
    page_number: Optional[int] = Field(
        None, description="1-based origin page number for PDF, None for DOCX"
    )
    start_page_number: Optional[int] = Field(
        None, description="Start page number if chunk spans multi-page PDF range"
    )
    end_page_number: Optional[int] = Field(
        None, description="End page number if chunk spans multi-page PDF range"
    )
    section_title: Optional[str] = Field(
        None, description="Heading context or section title"
    )
    logical_order_index: int = Field(
        ..., description="Source extraction unit logical sequence position"
    )


class ChunkPayload(BaseModel):
    """
    Immutable data contract representing a single citation-ready policy chunk.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: str = Field(
        ..., description="Deterministic hexadecimal SHA-256 digest of chunk identity"
    )
    chunk_index: int = Field(
        ..., description="0-based position index of the chunk within the document"
    )
    content: str = Field(
        ..., repr=False, description="Cleaned, normalized text content of the chunk"
    )
    character_count: int = Field(..., description="Cleaned character count of content")
    word_count: int = Field(..., description="Approximate word count")
    estimated_token_count: int = Field(
        ..., description="Local token estimate (math.ceil(char_count / 4.0))"
    )
    overlap_character_count: int = Field(
        0, description="Character count of overlap prepended from preceding chunk"
    )
    source_metadata: ChunkSourceMetadata = Field(
        ..., description="Citation source page and section metadata"
    )
    warnings: List[str] = Field(
        default_factory=list, description="Chunk-level processing warnings"
    )


class ChunkingMetrics(BaseModel):
    """
    Aggregate metrics summarizing text processing and chunk generation across a document.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_input_characters: int = Field(
        ..., description="Total input text character count across document"
    )
    total_output_chunks: int = Field(..., description="Total number of chunks produced")
    total_chunk_characters: int = Field(
        ..., description="Total stored chunk characters including overlap"
    )
    total_overlap_characters: int = Field(
        ..., description="Total character count of overlap across all chunks"
    )
    estimated_total_tokens: int = Field(
        ..., description="Estimated total token count across all chunks"
    )
    average_chunk_size: float = Field(
        ..., description="Mean character length per chunk"
    )
    min_chunk_size: int = Field(..., description="Minimum chunk character length")
    max_chunk_size: int = Field(..., description="Maximum chunk character length")
    content_coverage_ratio: float = Field(
        ..., description="Ratio of unique source text preserved in chunks (target: 1.0)"
    )


class ChunkingResult(BaseModel):
    """
    Immutable document-level chunking output payload.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    file_hash: str = Field(..., description="SHA-256 hash of original document binary")
    safe_filename: str = Field(..., description="Sanitized source document filename")
    chunks: List[ChunkPayload] = Field(
        ..., description="Ordered list of generated policy chunks"
    )
    metrics: ChunkingMetrics = Field(
        ..., description="Aggregate chunking processing metrics"
    )
    chunker_version: str = Field(
        "1.0.0", description="Chunking engine logic version identifier"
    )
    warnings: List[str] = Field(
        default_factory=list, description="Document-level chunking warnings"
    )


# ─── Subphase 4.4 Retrieval & Citation Contracts ─────────────────────────────


class CitationSource(BaseModel):
    """
    Citation source metadata identifying the document, chunk, page, and section.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    document_id: uuid.UUID = Field(..., description="Parent policy document UUID")
    document_name: str = Field(..., description="Display name of policy document")
    document_category: str = Field(..., description="Document category classification")
    chunk_id: uuid.UUID = Field(..., description="Target policy chunk UUID")
    chunk_index: int = Field(
        ..., ge=0, description="0-based sequence position of chunk in document"
    )
    page_number: Optional[int] = Field(
        None, ge=1, description="Origin page number for PDF, None for DOCX"
    )
    section_title: Optional[str] = Field(
        None, description="Section header or title if detected"
    )


class Citation(BaseModel):
    """
    Individual citation reference object mapping directly to a retrieved policy chunk.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_index: int = Field(
        ..., ge=1, description="1-based citation index reference ([1], [2], etc.)"
    )
    source: CitationSource = Field(..., description="Underlying source provenance")
    similarity_score: float = Field(
        ..., ge=0.0, le=1.0, description="Cosine similarity score (1.0 - distance)"
    )
    citation_reference: str = Field(
        ..., description="Formatted reference string (e.g. '[1] Policy Name (Page 4)')"
    )
    content_preview: str = Field(
        ..., repr=False, description="Brief snippet preview for citation validation"
    )


class RetrievalConfig(BaseModel):
    """
    Configuration parameters governing context retrieval and bounding.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    default_top_k: int = Field(
        5, ge=1, le=50, description="Maximum number of chunks to retrieve"
    )
    similarity_threshold: float = Field(
        0.65,
        ge=0.0,
        le=1.0,
        description="Minimum cosine similarity cutoff threshold",
    )
    max_context_tokens: int = Field(
        1500,
        ge=100,
        le=8000,
        description="Ceiling on accumulated context tokens for LLM protection",
    )
    near_duplicate_threshold: float = Field(
        0.95,
        ge=0.5,
        le=1.0,
        description="Text similarity threshold for suppressing duplicate chunks",
    )
    min_query_length: int = Field(
        1, ge=1, le=50, description="Minimum acceptable query character length"
    )
    max_query_length: int = Field(
        1000,
        ge=50,
        le=5000,
        description="Maximum permitted query character length",
    )


class RetrievedChunk(BaseModel):
    """
    Structured retrieved chunk with similarity score, provenance, and citation.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    chunk_id: uuid.UUID = Field(..., description="Policy chunk UUID")
    document_id: uuid.UUID = Field(..., description="Parent policy document UUID")
    document_name: str = Field(..., description="Document display name")
    document_category: str = Field(..., description="Document category")
    chunk_index: int = Field(..., ge=0, description="Chunk position index")
    page_number: Optional[int] = Field(None, ge=1, description="Origin page number")
    section_title: Optional[str] = Field(None, description="Section header")
    content: str = Field(
        ..., repr=False, description="Cleaned text content of the chunk"
    )
    similarity_score: float = Field(
        ..., ge=0.0, le=1.0, description="Cosine similarity score"
    )
    estimated_tokens: int = Field(
        ..., ge=0, description="Local estimated token count of chunk content"
    )
    citation: Citation = Field(..., description="Associated Citation object")


class RetrievedContext(BaseModel):
    """
    Immutable aggregate result contract produced by PolicyRetrievalEngine.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(..., repr=False, description="Normalized search query string")
    chunks: List[RetrievedChunk] = Field(
        ..., description="Ordered list of accepted retrieved chunks"
    )
    formatted_context: str = Field(
        ..., repr=False, description="Delimited context string for LLM consumption"
    )
    citations: List[Citation] = Field(
        ..., description="Ordered list of citations corresponding to chunks"
    )
    total_chunks: int = Field(
        ..., ge=0, description="Number of chunks included in context"
    )
    total_tokens: int = Field(
        ..., ge=0, description="Total estimated tokens across formatted context"
    )
    has_sufficient_evidence: bool = Field(
        ..., description="True if at least one chunk satisfied similarity threshold"
    )
    warnings: List[str] = Field(
        default_factory=list, description="Retrieval-level processing warnings"
    )


# ─── Subphase 4.5 Policy Chatbot Contracts ───────────────────────────────────


class RefusalReason(str, enum.Enum):
    """Enumeration of refusal causes when context cannot satisfy inquiry."""

    NO_DOCUMENTS_FOUND = "NO_DOCUMENTS_FOUND"
    INSUFFICIENT_SIMILARITY = "INSUFFICIENT_SIMILARITY"
    EMPTY_RETRIEVAL = "EMPTY_RETRIEVAL"
    PROMPT_INJECTION_DETECTED = "PROMPT_INJECTION_DETECTED"
    UNSUPPORTED_QUERY = "UNSUPPORTED_QUERY"


class PolicyChatRequest(BaseModel):
    """
    Contract payload for policy chatbot inquiry requests.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        repr=False,
        description="User question string",
    )
    category: Optional[str] = Field(
        None, description="Optional document category filter"
    )
    document_id: Optional[uuid.UUID] = Field(
        None, description="Optional specific policy document filter"
    )
    query_vector: Optional[List[float]] = Field(
        None,
        description=(
            "Optional caller-supplied float embedding matching configured "
            "embedding dimensions (2048-dim)"
        ),
    )

    @field_validator("query_vector")
    @classmethod
    def _validate_query_vector(cls, v: Optional[List[float]]) -> Optional[List[float]]:
        if v is None:
            return None
        expected_dim = getattr(settings, "ai_embedding_dimensions", 2048)
        if len(v) != expected_dim:
            raise ValueError(
                f"query_vector must contain exactly {expected_dim} floats (got {len(v)})."
            )
        for idx, val in enumerate(v):
            if (
                not isinstance(val, (int, float))
                or isinstance(val, bool)
                or not math.isfinite(val)
            ):
                raise ValueError(
                    f"query_vector must contain only finite floats (invalid element at index {idx})."
                )
        return [float(val) for val in v]

    bypass_cache: bool = Field(
        False, description="If True, bypasses cache and forces fresh execution"
    )
    top_k: Optional[int] = Field(
        None, ge=1, le=50, description="Override maximum chunks to retrieve"
    )
    similarity_threshold: Optional[float] = Field(
        None, ge=0.0, le=1.0, description="Override minimum similarity cutoff"
    )
    user_id: Optional[uuid.UUID] = Field(
        None, description="Optional requesting user UUID"
    )
    request_id: Optional[str] = Field(
        None, description="Optional correlation ID for telemetry tracking"
    )


class PolicyChatCitation(BaseModel):
    """
    Verified citation referencing an accepted retrieved policy chunk with full provenance.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    citation_index: int = Field(
        ..., ge=1, description="1-based citation index reference ([1], [2], etc.)"
    )
    document_id: uuid.UUID = Field(..., description="Parent policy document UUID")
    document_name: str = Field(..., description="Document display name")
    document_category: str = Field(..., description="Document category")
    chunk_id: uuid.UUID = Field(..., description="Target policy chunk UUID")
    chunk_index: int = Field(
        ..., ge=0, description="0-based sequence position of chunk in document"
    )
    page_number: Optional[int] = Field(
        None, ge=1, description="Origin page number for PDF, None for DOCX"
    )
    section_title: Optional[str] = Field(
        None, description="Section header or title if detected"
    )
    similarity_score: float = Field(
        ..., ge=0.0, le=1.0, description="Cosine similarity score (1.0 - distance)"
    )
    citation_reference: str = Field(
        ...,
        description="Standardized reference string (e.g. '[1] Policy Name (Page 4)')",
    )
    content_preview: str = Field(
        ..., repr=False, description="Brief snippet preview for citation validation"
    )


class PolicyChatResponse(BaseModel):
    """
    Immutable aggregate response payload for HR policy chatbot queries.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    query: str = Field(..., description="Normalized user query string")
    answer: str = Field(
        ..., repr=False, description="Grounded answer text generated from context"
    )
    confidence_score: float = Field(
        ..., ge=0.0, le=1.0, description="Evidence-bounded calibrated confidence score"
    )
    citations: List[PolicyChatCitation] = Field(
        default_factory=list, description="Ordered list of verified citations"
    )
    needs_hr_review: bool = Field(
        default=False, description="True if answer requires human HR review"
    )
    unanswered: bool = Field(
        default=False, description="True if query could not be answered from policies"
    )
    execution_mode: str = Field(
        ..., description="Execution mode (CACHE_HIT, PROVIDER_CALL, LOCAL_REFUSAL)"
    )
    model_used: Optional[str] = Field(
        None, description="Model identifier used for inference (None for local)"
    )
    prompt_tokens: int = Field(
        default=0, ge=0, description="Prompt tokens consumed by provider"
    )
    completion_tokens: int = Field(
        default=0, ge=0, description="Completion tokens consumed by provider"
    )
    total_tokens: int = Field(
        default=0, ge=0, description="Total tokens consumed by provider"
    )
    latency_ms: float = Field(
        default=0.0, ge=0.0, description="Total execution latency in milliseconds"
    )
    cached: bool = Field(
        default=False, description="True if response was served from cache"
    )
    refusal_reason: Optional[RefusalReason] = Field(
        None, description="Refusal cause code if inquiry was refused"
    )
    warning_messages: List[str] = Field(
        default_factory=list, description="Service-level warnings or notices"
    )
