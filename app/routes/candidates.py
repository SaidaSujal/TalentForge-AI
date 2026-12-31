"""
TalentForge AI — Candidate & Resume Screening API Routes (Subphase 5.1)
========================================================================
Thin FastAPI presentation controller for Subphase 5.1 Resume Screening & ATS Pipeline:
- POST   /api/v1/candidates/upload-resume     - Bounded upload & parse PDF/DOCX resume
- POST   /api/v1/candidates/screen            - Deterministic + conditional AI screening
- GET    /api/v1/candidates                   - Paginated ranked ATS candidate list
- GET    /api/v1/candidates/{candidate_id}    - Candidate detail, scorecard & resume metadata
- PATCH  /api/v1/candidates/{candidate_id}/status - Manual HR ATS pipeline status update
"""

from __future__ import annotations

import uuid
from typing import Optional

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
from app.db.models.candidate import CandidateStatus
from app.db.session import get_db
from app.schemas.candidate import (
    CandidateDetailResponse,
    CandidateListResponse,
    CandidateScreenRequest,
    CandidateStatusUpdateRequest,
)
from app.schemas.common import SuccessResponse
from app.services.resume_screening.service import (
    ResumeScreeningService,
    get_resume_screening_service,
)

router = APIRouter(tags=["Candidates"])


@router.post(
    "/upload-resume",
    response_model=SuccessResponse[CandidateDetailResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Upload and parse candidate resume",
)
@limiter.limit(auth_limit)
async def upload_resume(
    request: Request,
    response: Response,
    file: UploadFile = File(..., description="PDF or DOCX candidate resume"),
    candidate_id: Optional[uuid.UUID] = Form(None),
    current_user: DemoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: ResumeScreeningService = Depends(get_resume_screening_service),
) -> SuccessResponse[CandidateDetailResponse]:
    """Upload and parse a PDF/DOCX resume for the authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    raw_bytes = await file.read(settings.max_upload_size_bytes + 1)
    result = await service.upload_and_parse_resume(
        db=db,
        company_id=company_id,
        user_id=user_id,
        raw_bytes=raw_bytes,
        filename=file.filename or "resume",
        declared_mime=file.content_type,
        candidate_id=candidate_id,
    )
    return SuccessResponse(
        data=result, message="Resume uploaded and parsed successfully"
    )


@router.post(
    "/screen",
    response_model=SuccessResponse[CandidateDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Screen candidate resume against job requirements",
)
@limiter.limit(ai_limit)
async def screen_candidate(
    request: Request,
    response: Response,
    body: CandidateScreenRequest,
    current_user: DemoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: ResumeScreeningService = Depends(get_resume_screening_service),
) -> SuccessResponse[CandidateDetailResponse]:
    """Run deterministic and conditional AI resume screening for the authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.screen_candidate(
        db=db,
        company_id=company_id,
        user_id=user_id,
        request=body,
    )
    return SuccessResponse(data=result, message="Candidate screened successfully")


@router.get(
    "",
    response_model=SuccessResponse[CandidateListResponse],
    status_code=status.HTTP_200_OK,
    summary="List ranked candidates",
)
@limiter.limit(public_limit)
async def list_candidates(
    request: Request,
    response: Response,
    status_filter: Optional[CandidateStatus] = Query(None, alias="status"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    sort_by: str = Query("match_score"),
    descending: bool = Query(True),
    current_user: DemoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: ResumeScreeningService = Depends(get_resume_screening_service),
) -> SuccessResponse[CandidateListResponse]:
    """List paginated ranked candidates for the authenticated tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.list_candidates(
        db=db,
        company_id=company_id,
        status=status_filter,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(data=result, message="Candidates retrieved successfully")


@router.get(
    "/{candidate_id}",
    response_model=SuccessResponse[CandidateDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Get candidate detail and screening scorecard",
)
@limiter.limit(public_limit)
async def get_candidate(
    request: Request,
    response: Response,
    candidate_id: uuid.UUID,
    current_user: DemoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: ResumeScreeningService = Depends(get_resume_screening_service),
) -> SuccessResponse[CandidateDetailResponse]:
    """Retrieve detailed candidate profile, scorecard, and resume metadata."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.get_candidate_detail(
        db=db,
        company_id=company_id,
        candidate_id=candidate_id,
    )
    return SuccessResponse(
        data=result, message="Candidate details retrieved successfully"
    )


@router.patch(
    "/{candidate_id}/status",
    response_model=SuccessResponse[CandidateDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="Update candidate ATS pipeline status",
)
@limiter.limit(public_limit)
async def update_candidate_status(
    request: Request,
    response: Response,
    candidate_id: uuid.UUID,
    body: CandidateStatusUpdateRequest,
    current_user: DemoUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    service: ResumeScreeningService = Depends(get_resume_screening_service),
) -> SuccessResponse[CandidateDetailResponse]:
    """Manually update candidate ATS pipeline status."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.update_candidate_status(
        db=db,
        company_id=company_id,
        user_id=user_id,
        candidate_id=candidate_id,
        new_status=body.status,
    )
    return SuccessResponse(data=result, message="Candidate status updated successfully")
