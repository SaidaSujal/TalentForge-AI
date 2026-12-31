"""
TalentForge AI — Attrition Prediction API Routes (Subphase 5.6)
==================================================================
Thin presentation layer exposing tenant-scoped Attrition Assessment and
Retention Strategy workflows:
- POST   /api/v1/attrition/assessments
- POST   /api/v1/attrition/assessments/{assessment_id}/retention-strategy
- GET    /api/v1/attrition/assessments
- GET    /api/v1/attrition/assessments/{assessment_id}
- PATCH  /api/v1/attrition/assessments/{assessment_id}/approval
- PATCH  /api/v1/attrition/strategies/{strategy_id}
- DELETE /api/v1/attrition/assessments/{assessment_id}
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.attrition_assessment import ApprovalStatus, RiskLevel
from app.db.session import get_db
from app.schemas.attrition import (
    AttritionApprovalRequest,
    AttritionAssessmentResponse,
    AttritionAssessRequest,
    AttritionDeleteResponse,
    AttritionListResponse,
    RetentionGenerateRequest,
    RetentionStrategyResponse,
    RetentionStrategyStatusRequest,
)
from app.schemas.common import SuccessResponse
from app.services.attrition import AttritionService, get_attrition_service

router = APIRouter(tags=["Attrition"])


@router.post(
    "/assessments",
    response_model=SuccessResponse[AttritionAssessmentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Run advisory attrition risk assessment",
)
@limiter.limit(ai_limit)
async def create_attrition_assessment(
    request: Request,
    response: Response,
    body: AttritionAssessRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[AttritionAssessmentResponse]:
    """Compute advisory attrition risk and optionally draft retention strategy."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.assess_employee(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Attrition assessment recorded")


@router.post(
    "/assessments/{assessment_id}/retention-strategy",
    response_model=SuccessResponse[RetentionStrategyResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate or refresh retention strategy for an assessment",
)
@limiter.limit(ai_limit)
async def generate_retention_strategy(
    request: Request,
    response: Response,
    assessment_id: uuid.UUID,
    body: RetentionGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[RetentionStrategyResponse]:
    """Generate or refresh the 1:1 advisory retention strategy."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.generate_retention_strategy(
        db=db,
        company_id=company_id,
        assessment_id=assessment_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=result, message="Retention strategy generated")


@router.get(
    "/assessments",
    response_model=SuccessResponse[AttritionListResponse],
    summary="List tenant attrition assessments",
)
@limiter.limit(public_limit)
async def list_attrition_assessments(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    employee_id: Optional[uuid.UUID] = Query(None),
    risk_level: Optional[RiskLevel] = Query(None),
    approval_status: Optional[ApprovalStatus] = Query(None),
    active_only: bool = Query(True),
    sort_by: str = Query("created_at"),
    descending: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[AttritionListResponse]:
    """List active attrition assessments for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    items, total = await service.list_assessments(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        employee_id=employee_id,
        risk_level=risk_level,
        approval_status=approval_status,
        active_only=active_only,
        sort_by=sort_by,
        descending=descending,
    )
    return SuccessResponse(
        data=AttritionListResponse(items=items, total=total, skip=skip, limit=limit),
        message="Attrition assessments retrieved",
    )


@router.get(
    "/assessments/{assessment_id}",
    response_model=SuccessResponse[AttritionAssessmentResponse],
    summary="Get attrition assessment detail",
)
@limiter.limit(public_limit)
async def get_attrition_assessment(
    request: Request,
    response: Response,
    assessment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[AttritionAssessmentResponse]:
    """Fetch one tenant-scoped attrition assessment."""
    company_id = uuid.UUID(str(current_user.company_id))
    item = await service.get_assessment(
        db=db, company_id=company_id, assessment_id=assessment_id
    )
    return SuccessResponse(data=item, message="Attrition assessment retrieved")


@router.patch(
    "/assessments/{assessment_id}/approval",
    response_model=SuccessResponse[AttritionAssessmentResponse],
    summary="Approve or reject an attrition assessment",
)
@limiter.limit(public_limit)
async def update_attrition_approval(
    request: Request,
    response: Response,
    assessment_id: uuid.UUID,
    body: AttritionApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[AttritionAssessmentResponse]:
    """Record human-in-the-loop approval for an attrition assessment."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    item = await service.update_assessment_approval(
        db=db,
        company_id=company_id,
        assessment_id=assessment_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=item, message="Attrition approval updated")


@router.patch(
    "/strategies/{strategy_id}",
    response_model=SuccessResponse[RetentionStrategyResponse],
    summary="Update retention strategy lifecycle status",
)
@limiter.limit(public_limit)
async def update_retention_strategy_status(
    request: Request,
    response: Response,
    strategy_id: uuid.UUID,
    body: RetentionStrategyStatusRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[RetentionStrategyResponse]:
    """Update retention strategy lifecycle status or human approval."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    item = await service.update_strategy_status(
        db=db,
        company_id=company_id,
        strategy_id=strategy_id,
        payload=body,
        user_id=user_id,
    )
    return SuccessResponse(data=item, message="Retention strategy updated")


@router.delete(
    "/assessments/{assessment_id}",
    response_model=SuccessResponse[AttritionDeleteResponse],
    summary="Soft-delete an attrition assessment",
)
@limiter.limit(public_limit)
async def delete_attrition_assessment(
    request: Request,
    response: Response,
    assessment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: AttritionService = Depends(get_attrition_service),
) -> SuccessResponse[AttritionDeleteResponse]:
    """Soft-delete an attrition assessment and linked strategy."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.delete_assessment(
        db=db,
        company_id=company_id,
        assessment_id=assessment_id,
        user_id=user_id,
    )
    return SuccessResponse(data=result, message="Attrition assessment deleted")
