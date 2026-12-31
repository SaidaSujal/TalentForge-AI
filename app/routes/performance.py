"""
TalentForge AI — Performance Reviews API Routes (Subphase 5.5)
================================================================
Thin presentation layer exposing tenant-scoped Performance Review management:
- POST   /api/v1/performance/generate
- POST   /api/v1/performance/{review_id}/revisions
- GET    /api/v1/performance
- GET    /api/v1/performance/{review_id}
- GET    /api/v1/performance/{review_id}/versions
- PATCH  /api/v1/performance/{review_id}
- PATCH  /api/v1/performance/{review_id}/approval
- DELETE /api/v1/performance/{review_id}
"""

from __future__ import annotations

import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.performance_review import ApprovalStatus, ReviewStatus
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.performance import (
    PerformanceApprovalRequest,
    PerformanceDeleteResponse,
    PerformanceGenerateRequest,
    PerformanceListResponse,
    PerformanceReviewResponse,
    PerformanceRevisionRequest,
    PerformanceUpdateRequest,
)
from app.services.performance import PerformanceService, get_performance_service

router = APIRouter(tags=["Performance"])


@router.post(
    "/generate",
    response_model=SuccessResponse[PerformanceReviewResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate an advisory performance review",
)
@limiter.limit(ai_limit)
async def generate_performance_review(
    request: Request,
    response: Response,
    body: PerformanceGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceReviewResponse]:
    """Generate version 1 of an advisory performance review."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    review = await service.generate_review(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=review, message="Performance review generated")


@router.post(
    "/{review_id}/revisions",
    response_model=SuccessResponse[PerformanceReviewResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a linear revision linked via previous_version_id",
)
@limiter.limit(ai_limit)
async def create_performance_revision(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    body: PerformanceRevisionRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceReviewResponse]:
    """Create the next linear revision of a performance review."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    review = await service.create_revision(
        db=db,
        company_id=company_id,
        review_id=review_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=review, message="Performance review revision created")


@router.get(
    "",
    response_model=SuccessResponse[PerformanceListResponse],
    summary="List tenant performance reviews",
)
@limiter.limit(public_limit)
async def list_performance_reviews(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    employee_id: Optional[uuid.UUID] = Query(None),
    manager_id: Optional[uuid.UUID] = Query(None),
    status_filter: Optional[ReviewStatus] = Query(None, alias="status"),
    approval_status: Optional[ApprovalStatus] = Query(None),
    review_period: Optional[str] = Query(None, max_length=100),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceListResponse]:
    """List active performance reviews for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    items, total = await service.list_reviews(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        employee_id=employee_id,
        manager_id=manager_id,
        status=status_filter,
        approval_status=approval_status,
        review_period=review_period,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(
        data=PerformanceListResponse(items=items, total=total, skip=skip, limit=limit),
        message="Performance reviews retrieved",
    )


@router.get(
    "/{review_id}",
    response_model=SuccessResponse[PerformanceReviewResponse],
    summary="Get a single performance review",
)
@limiter.limit(public_limit)
async def get_performance_review(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceReviewResponse]:
    """Retrieve a single active performance review for the tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    review = await service.get_review(db=db, company_id=company_id, review_id=review_id)
    return SuccessResponse(data=review, message="Performance review retrieved")


@router.get(
    "/{review_id}/versions",
    response_model=SuccessResponse[List[PerformanceReviewResponse]],
    summary="Get linear version history for a performance review",
)
@limiter.limit(public_limit)
async def get_performance_versions(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[List[PerformanceReviewResponse]]:
    """Retrieve the ordered linear revision history for a performance review."""
    company_id = uuid.UUID(str(current_user.company_id))
    versions = await service.get_version_history(
        db=db, company_id=company_id, review_id=review_id
    )
    return SuccessResponse(
        data=versions, message="Performance review version history retrieved"
    )


@router.patch(
    "/{review_id}",
    response_model=SuccessResponse[PerformanceReviewResponse],
    summary="Update a draft or under-review performance review",
)
@limiter.limit(public_limit)
async def update_performance_review(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    body: PerformanceUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceReviewResponse]:
    """Update an editable performance review scoped to the tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    review = await service.update_review(
        db=db,
        company_id=company_id,
        review_id=review_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=review, message="Performance review updated")


@router.patch(
    "/{review_id}/approval",
    response_model=SuccessResponse[PerformanceReviewResponse],
    summary="Approve or reject an advisory performance review",
)
@limiter.limit(public_limit)
async def approve_performance_review(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    body: PerformanceApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceReviewResponse]:
    """Apply human approval/rejection and optional sign-off completion."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    review = await service.update_approval(
        db=db,
        company_id=company_id,
        review_id=review_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=review, message="Performance approval updated")


@router.delete(
    "/{review_id}",
    response_model=SuccessResponse[PerformanceDeleteResponse],
    summary="Soft-delete a performance review",
)
@limiter.limit(public_limit)
async def delete_performance_review(
    request: Request,
    response: Response,
    review_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: PerformanceService = Depends(get_performance_service),
) -> SuccessResponse[PerformanceDeleteResponse]:
    """Soft-delete an active performance review scoped to the tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    deleted = await service.delete_review(
        db=db, company_id=company_id, review_id=review_id, user_id=user_id
    )
    return SuccessResponse(
        data=PerformanceDeleteResponse(deleted=deleted, review_id=review_id),
        message="Performance review deleted",
    )
