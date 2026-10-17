"""
TalentForge AI — Schemas Package
================================
Pydantic v2 request/response schemas for input validation and serialization.
"""

from app.schemas.common import ErrorResponse, HealthResponse, SuccessResponse
from app.schemas.policy_rag import (
    PolicyChatCitation,
    PolicyChatRequest,
    PolicyChatResponse,
    PolicyChunkResponse,
    PolicyDocumentDetailResponse,
    PolicyDocumentListResponse,
    PolicyDocumentResponse,
    UnansweredQuestionListResponse,
    UnansweredQuestionResponse,
)

__all__ = [
    "SuccessResponse",
    "ErrorResponse",
    "HealthResponse",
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
