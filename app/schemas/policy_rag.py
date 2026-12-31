"""
TalentForge AI — Policy RAG API Schemas (Subphase 4.6)
======================================================
Pydantic v2 schemas for policy document management and Q&A endpoints:
- Document upload and metadata responses
- Document listing with pagination metadata
- Document detail with associated chunk representations
- Unanswered policy question responses for HR compliance review
- Re-exports chat inquiry and citation response models
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.services.policy_rag.contracts import (
    PolicyChatCitation,
    PolicyChatRequest,
    PolicyChatResponse,
)


class PolicyDocumentResponse(BaseModel):
    """
    Public representation of a tenant's policy document metadata.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique document UUID")
    name: str = Field(..., description="Document display name")
    file_name: str = Field(..., description="Sanitized original filename")
    file_size: int = Field(..., ge=0, description="File size in bytes")
    mime_type: str = Field(
        ..., description="Detected MIME type (application/pdf or docx)"
    )
    category: Optional[str] = Field(None, description="Policy category classification")
    description: Optional[str] = Field(None, description="Optional document summary")
    status: str = Field(
        ..., description="Indexing lifecycle status (uploaded, indexed, failed)"
    )
    chunk_count: int = Field(..., ge=0, description="Number of semantic chunks indexed")
    indexed_at: Optional[datetime] = Field(
        None, description="UTC timestamp of completed indexing"
    )
    created_at: datetime = Field(..., description="UTC creation timestamp")
    updated_at: datetime = Field(..., description="UTC last update timestamp")


class PolicyDocumentListResponse(BaseModel):
    """
    Paginated collection of tenant policy documents.
    """

    items: List[PolicyDocumentResponse] = Field(
        default_factory=list,
        description="List of policy documents matching filter criteria",
    )
    total: int = Field(..., ge=0, description="Total matching documents count")
    skip: int = Field(0, ge=0, description="Pagination offset applied")
    limit: int = Field(20, ge=1, le=100, description="Maximum items per page")


class PolicyChunkResponse(BaseModel):
    """
    Detailed representation of an individual policy chunk.
    """

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID = Field(..., description="Unique chunk UUID")
    chunk_index: int = Field(
        ..., ge=0, description="0-based sequence position in document"
    )
    section_title: Optional[str] = Field(
        None, description="Detected section title if available"
    )
    page_number: Optional[int] = Field(
        None, ge=1, description="Origin page number for PDF"
    )
    token_count: Optional[int] = Field(
        None, ge=0, description="Approximate token count"
    )
    content: str = Field(..., repr=False, description="Raw text content of the chunk")


class PolicyDocumentDetailResponse(PolicyDocumentResponse):
    """
    Comprehensive document detail representation including child chunks.
    """

    chunks: List[PolicyChunkResponse] = Field(
        default_factory=list, description="Ordered chunks belonging to this document"
    )


class UnansweredQuestionResponse(BaseModel):
    """
    Representation of an unanswered query logged for HR review.
    """

    id: uuid.UUID = Field(..., description="Unique audit log entry UUID")
    query: str = Field(..., repr=False, description="Question submitted by user")
    refusal_reason: Optional[str] = Field(
        None, description="Reason why question could not be answered"
    )
    created_at: datetime = Field(..., description="Timestamp when inquiry occurred")


class UnansweredQuestionListResponse(BaseModel):
    """
    Paginated collection of unanswered queries for HR administrative review.
    """

    items: List[UnansweredQuestionResponse] = Field(
        default_factory=list, description="List of unanswered queries"
    )
    total: int = Field(..., ge=0, description="Total unanswered queries count")
    skip: int = Field(0, ge=0, description="Pagination offset applied")
    limit: int = Field(20, ge=1, le=100, description="Maximum items per page")


__all__ = [
    "PolicyDocumentResponse",
    "PolicyDocumentListResponse",
    "PolicyChunkResponse",
    "PolicyDocumentDetailResponse",
    "UnansweredQuestionResponse",
    "UnansweredQuestionListResponse",
    "PolicyChatRequest",
    "PolicyChatCitation",
    "PolicyChatResponse",
]
