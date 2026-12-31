"""
TalentForge AI — Policy RAG API Routes & Multi-Tenant Controller (Subphase 4.6)
==============================================================================
Thin presentation layer exposing HR policy management and grounded Q&A:
- POST   /api/v1/policies/upload       - Upload & index policy document (PDF/DOCX)
- GET    /api/v1/policies              - List tenant policy documents (paginated)
- GET    /api/v1/policies/unanswered   - List unanswered queries for HR review
- GET    /api/v1/policies/{document_id}- Get document detail with chunk list
- DELETE /api/v1/policies/{document_id}- Cascade soft-delete policy document
- POST   /api/v1/policies/chat         - Grounded policy Q&A with citations

Security & Architecture Invariants:
1. Strict thin controller: zero SQL, zero repositories, zero AI provider calls.
2. Tenant scoping: company_id is resolved exclusively from server-side current user context.
3. Centralized rate limiting via SlowAPI (upload 5/min, chat 10/min, public 20/min).
4. Uniform response envelope: SuccessResponse[T] with standard metadata.
5. Endpoint ordering: /unanswered is declared BEFORE /{document_id} to avoid routing collisions.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, Optional

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limiter import ai_limit, auth_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.policy_document import PolicyDocumentStatus
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.policy_rag import (
    PolicyChatRequest,
    PolicyChatResponse,
    PolicyDocumentDetailResponse,
    PolicyDocumentListResponse,
    PolicyDocumentResponse,
    UnansweredQuestionListResponse,
    UnansweredQuestionResponse,
)
from app.services.policy_rag.service import (
    PolicyRAGService,
    get_policy_rag_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Policies"])


@router.post(
    "/upload",
    response_model=SuccessResponse[PolicyDocumentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Upload and index policy document",
    description=(
        "Upload a PDF or DOCX HR policy document. Validates content, extracts text, "
        "chunks semantically, generates embeddings, and persists document and chunks."
    ),
)
@limiter.limit(auth_limit)
async def upload_policy_document(
    request: Request,
    response: Response,
    file: UploadFile = File(..., description="PDF or DOCX document file"),
    category: Optional[str] = Form(None, description="Optional policy category"),
    description: Optional[str] = Form(None, description="Optional policy summary"),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[PolicyDocumentResponse]:
    """Upload and ingest a policy document for the authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None

    file_bytes = await file.read(settings.max_upload_size_bytes + 1)
    doc = await service.ingest_document(
        db=db,
        company_id=company_id,
        file_input=file_bytes,
        filename=file.filename or "policy_document",
        declared_mime=file.content_type,
        category=category,
        description=description,
        user_id=user_id,
    )

    data = PolicyDocumentResponse.model_validate(doc)
    return SuccessResponse(
        data=data,
        message="Policy document uploaded and indexed successfully",
    )


@router.get(
    "",
    response_model=SuccessResponse[PolicyDocumentListResponse],
    summary="List policy documents",
    description="Retrieve paginated list of active policy documents for the authenticated tenant.",
)
@limiter.limit(public_limit)
async def list_policy_documents(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(20, ge=1, le=100, description="Page size limit"),
    category: Optional[str] = Query(None, description="Filter by category"),
    status: Optional[PolicyDocumentStatus] = Query(
        None, description="Filter by status (uploaded, indexed, failed, archived)"
    ),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[PolicyDocumentListResponse]:
    """List policy documents matching criteria for authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    docs, total = await service.list_documents(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        category=category,
        status=status,
    )

    items = [PolicyDocumentResponse.model_validate(d) for d in docs]
    data = PolicyDocumentListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )
    return SuccessResponse(
        data=data,
        message="Policy documents retrieved successfully",
    )


@router.get(
    "/unanswered",
    response_model=SuccessResponse[UnansweredQuestionListResponse],
    summary="List unanswered policy questions",
    description=(
        "Retrieve logged queries where evidence was insufficient or answers could not be found, "
        "flagged for HR compliance review."
    ),
)
@limiter.limit(public_limit)
async def list_unanswered_questions(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0, description="Offset for pagination"),
    limit: int = Query(20, ge=1, le=100, description="Page size limit"),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[UnansweredQuestionListResponse]:
    """List unanswered policy queries flagged for HR review for authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    logs, total = await service.get_unanswered_questions(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
    )

    items = [
        UnansweredQuestionResponse(
            id=log.id,
            query=(
                log.metadata_json.get("query", "")
                if isinstance(log.metadata_json, dict)
                else ""
            ),
            refusal_reason=(
                log.metadata_json.get("refusal_reason")
                if isinstance(log.metadata_json, dict)
                else None
            ),
            created_at=log.created_at,
        )
        for log in logs
    ]
    data = UnansweredQuestionListResponse(
        items=items,
        total=total,
        skip=skip,
        limit=limit,
    )
    return SuccessResponse(
        data=data,
        message="Unanswered policy questions retrieved successfully",
    )


@router.get(
    "/{document_id}",
    response_model=SuccessResponse[PolicyDocumentDetailResponse],
    summary="Get policy document details",
    description="Retrieve full policy document metadata along with all associated indexed semantic chunks.",
)
@limiter.limit(public_limit)
async def get_policy_document(
    request: Request,
    response: Response,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[PolicyDocumentDetailResponse]:
    """Get policy document details and chunk breakdown for authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    doc = await service.get_document(
        db=db,
        company_id=company_id,
        document_id=document_id,
    )

    data = PolicyDocumentDetailResponse.model_validate(doc)
    return SuccessResponse(
        data=data,
        message="Policy document details retrieved successfully",
    )


@router.delete(
    "/{document_id}",
    response_model=SuccessResponse[Dict[str, Any]],
    summary="Delete policy document",
    description="Soft-delete a policy document and cascade soft-delete its associated chunks.",
)
@limiter.limit(public_limit)
async def delete_policy_document(
    request: Request,
    response: Response,
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[Dict[str, Any]]:
    """Soft delete a policy document for authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    await service.delete_document(
        db=db,
        company_id=company_id,
        document_id=document_id,
    )

    return SuccessResponse(
        data={"document_id": str(document_id), "deleted": True},
        message="Policy document deleted successfully",
    )


@router.post(
    "/chat",
    response_model=SuccessResponse[PolicyChatResponse],
    summary="Ask policy question",
    description=(
        "Submit a question against tenant HR policy documents. Returns grounded answer, "
        "verified citations, calibrated confidence score, and review recommendation."
    ),
)
@limiter.limit(ai_limit)
async def chat_policy_rag(
    request: Request,
    response: Response,
    body: PolicyChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PolicyRAGService = Depends(get_policy_rag_service),
) -> SuccessResponse[PolicyChatResponse]:
    """Execute grounded question answering over tenant policy corpus."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None

    result = await service.answer_question(
        db=db,
        company_id=company_id,
        query=body.query,
        user_id=user_id,
        category=body.category,
        document_id=body.document_id,
        query_vector=body.query_vector,
        bypass_cache=body.bypass_cache,
    )

    return SuccessResponse(
        data=result,
        message="Policy question processed successfully",
    )
