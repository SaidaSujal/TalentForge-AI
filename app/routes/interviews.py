"""
TalentForge AI — Interview Kit API Routes (Subphase 5.8)
========================================================
Thin presentation layer exposing tenant-scoped InterviewKit workflows
under /api/v1/interviews:
- POST   /api/v1/interviews/kits
- POST   /api/v1/interviews/kits/{kit_id}/revise
- GET    /api/v1/interviews/kits
- GET    /api/v1/interviews/kits/{kit_id}
- GET    /api/v1/interviews/kits/{kit_id}/versions
- PATCH  /api/v1/interviews/kits/{kit_id}
- PATCH  /api/v1/interviews/kits/{kit_id}/approval
- DELETE /api/v1/interviews/kits/{kit_id}
- GET    /api/v1/interviews/kits/{kit_id}/export/pdf
"""

from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.employee import ExperienceLevel
from app.db.models.interview_kit import ApprovalStatus
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.interview_kit import (
    InterviewKitApprovalRequest,
    InterviewKitCreateRequest,
    InterviewKitDeleteResponse,
    InterviewKitListResponse,
    InterviewKitResponse,
    InterviewKitReviseRequest,
    InterviewKitUpdateRequest,
)
from app.services.interview_kit import InterviewKitService, get_interview_kit_service

router = APIRouter(tags=["Interviews"])


@router.post(
    "/kits",
    response_model=SuccessResponse[InterviewKitResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create advisory interview kit",
)
@limiter.limit(ai_limit)
async def create_interview_kit(
    request: Request,
    response: Response,
    body: InterviewKitCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitResponse]:
    """Create version 1 of an advisory interview kit."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.create_interview_kit(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Interview kit created")


@router.post(
    "/kits/{kit_id}/revise",
    response_model=SuccessResponse[InterviewKitResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create linear revision of an existing interview kit",
)
@limiter.limit(ai_limit)
async def revise_interview_kit(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    body: InterviewKitReviseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitResponse]:
    """Create next linear revision linked via previous_version_id."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.revise_interview_kit(
        db=db, company_id=company_id, kit_id=kit_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Interview kit revised")


@router.get(
    "/kits",
    response_model=SuccessResponse[InterviewKitListResponse],
    summary="List tenant interview kits and reusable templates",
)
@limiter.limit(public_limit)
async def list_interview_kits(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    job_role: Optional[str] = Query(None, max_length=150),
    department: Optional[str] = Query(None, max_length=100),
    experience_level: Optional[ExperienceLevel] = Query(None),
    approval_status: Optional[ApprovalStatus] = Query(None),
    is_template: Optional[bool] = Query(None),
    skill_query: Optional[str] = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitListResponse]:
    """List tenant-scoped interview kits and templates."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.list_interview_kits(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        job_role=job_role,
        department=department,
        experience_level=experience_level,
        approval_status=approval_status,
        is_template=is_template,
        skill_query=skill_query,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(data=result)


@router.get(
    "/kits/{kit_id}",
    response_model=SuccessResponse[InterviewKitResponse],
    summary="Get a single interview kit",
)
@limiter.limit(public_limit)
async def get_interview_kit(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitResponse]:
    """Fetch a tenant-scoped interview kit by ID."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.get_interview_kit(
        db=db, company_id=company_id, kit_id=kit_id
    )
    return SuccessResponse(data=result)


@router.get(
    "/kits/{kit_id}/versions",
    response_model=SuccessResponse[List[InterviewKitResponse]],
    summary="Get linear version history for an interview kit",
)
@limiter.limit(public_limit)
async def get_kit_versions(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[List[InterviewKitResponse]]:
    """Return ordered revision history for an interview kit."""
    company_id = uuid.UUID(str(current_user.company_id))
    result = await service.get_kit_versions(db=db, company_id=company_id, kit_id=kit_id)
    return SuccessResponse(data=result)


@router.patch(
    "/kits/{kit_id}",
    response_model=SuccessResponse[InterviewKitResponse],
    summary="Update draft metadata on a PENDING interview kit",
)
@limiter.limit(public_limit)
async def update_interview_kit(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    body: InterviewKitUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitResponse]:
    """Update draft metadata while kit is PENDING."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.update_interview_kit(
        db=db, company_id=company_id, kit_id=kit_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Interview kit updated")


@router.patch(
    "/kits/{kit_id}/approval",
    response_model=SuccessResponse[InterviewKitResponse],
    summary="Approve or reject a PENDING interview kit",
)
@limiter.limit(public_limit)
async def review_interview_kit(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    body: InterviewKitApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitResponse]:
    """Record human-in-the-loop approval or rejection."""
    company_id = uuid.UUID(str(current_user.company_id))
    reviewer_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.review_interview_kit(
        db=db,
        company_id=company_id,
        kit_id=kit_id,
        payload=body,
        reviewer_id=reviewer_id,
    )
    return SuccessResponse(data=result, message="Interview kit review recorded")


@router.delete(
    "/kits/{kit_id}",
    response_model=SuccessResponse[InterviewKitDeleteResponse],
    summary="Soft-delete an interview kit",
)
@limiter.limit(public_limit)
async def delete_interview_kit(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> SuccessResponse[InterviewKitDeleteResponse]:
    """Soft-delete a tenant-scoped interview kit."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.delete_interview_kit(
        db=db, company_id=company_id, kit_id=kit_id, user_id=user_id
    )
    return SuccessResponse(data=result, message="Interview kit deleted")


@router.get(
    "/kits/{kit_id}/export/pdf",
    summary="Export interview kit as in-memory PDF",
)
@limiter.limit(public_limit)
async def export_interview_kit_pdf(
    request: Request,
    response: Response,
    kit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: InterviewKitService = Depends(get_interview_kit_service),
) -> Response:
    """Stream an in-memory ReportLab PDF for PENDING (draft) or APPROVED kits."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    pdf_bytes, filename = await service.export_interview_kit_pdf(
        db=db, company_id=company_id, kit_id=kit_id, user_id=user_id
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )
