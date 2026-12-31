"""
TalentForge AI — Job Description Generator API Routes (Subphase 5.3)
=====================================================================
Thin presentation layer exposing tenant-scoped JD management:
- POST   /api/v1/jobs/generate   - Generate or reuse ATS-friendly JD
- GET    /api/v1/jobs            - List tenant job descriptions (paginated)
- GET    /api/v1/jobs/{job_id}   - Get single job description
- DELETE /api/v1/jobs/{job_id}   - Soft-delete job description
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limiter import ai_limit, limiter, public_limit
from app.core.security import DemoUser, get_current_user
from app.db.models.employee import ExperienceLevel
from app.db.models.job_description import EmploymentType
from app.db.session import get_db
from app.schemas.common import SuccessResponse
from app.schemas.job_description import (
    JDDeleteResponse,
    JDGenerateRequest,
    JDListResponse,
    JDResponse,
)
from app.services.jd_generator.service import (
    JDGeneratorService,
    get_jd_generator_service,
)

router = APIRouter(tags=["Jobs"])


@router.post(
    "/generate",
    response_model=SuccessResponse[JDResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Generate or reuse a job description",
)
@limiter.limit(ai_limit)
async def generate_job_description(
    request: Request,
    response: Response,
    body: JDGenerateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: JDGeneratorService = Depends(get_jd_generator_service),
) -> SuccessResponse[JDResponse]:
    """Generate an advisory ATS-friendly job description for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    user_id = uuid.UUID(str(current_user.id)) if current_user.id else None
    result = await service.generate_jd(
        db=db, company_id=company_id, payload=body, user_id=user_id
    )
    return SuccessResponse(data=result, message="Job description ready")


@router.get(
    "",
    response_model=SuccessResponse[JDListResponse],
    summary="List tenant job descriptions",
)
@limiter.limit(public_limit)
async def list_job_descriptions(
    request: Request,
    response: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    department: Optional[str] = Query(None, max_length=100),
    experience_level: Optional[ExperienceLevel] = Query(None),
    employment_type: Optional[EmploymentType] = Query(None),
    search: Optional[str] = Query(None, max_length=100),
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: JDGeneratorService = Depends(get_jd_generator_service),
) -> SuccessResponse[JDListResponse]:
    """List active job descriptions for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    items, total = await service.list_jds(
        db=db,
        company_id=company_id,
        skip=skip,
        limit=limit,
        department=department,
        experience_level=experience_level,
        employment_type=employment_type,
        search=search,
    )
    data = JDListResponse(
        items=[JDResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )
    return SuccessResponse(data=data, message="Job descriptions retrieved successfully")


@router.get(
    "/{job_id}",
    response_model=SuccessResponse[JDResponse],
    summary="Get job description details",
)
@limiter.limit(public_limit)
async def get_job_description(
    request: Request,
    response: Response,
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: JDGeneratorService = Depends(get_jd_generator_service),
) -> SuccessResponse[JDResponse]:
    """Retrieve a single active job description for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    doc = await service.get_jd(db=db, company_id=company_id, job_id=job_id)
    return SuccessResponse(
        data=JDResponse.model_validate(doc),
        message="Job description retrieved successfully",
    )


@router.delete(
    "/{job_id}",
    response_model=SuccessResponse[JDDeleteResponse],
    summary="Delete job description",
)
@limiter.limit(public_limit)
async def delete_job_description(
    request: Request,
    response: Response,
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: DemoUser = Depends(get_current_user),
    service: JDGeneratorService = Depends(get_jd_generator_service),
) -> SuccessResponse[JDDeleteResponse]:
    """Soft-delete a job description for the current tenant."""
    company_id = uuid.UUID(str(current_user.company_id))
    await service.delete_jd(db=db, company_id=company_id, job_id=job_id)
    return SuccessResponse(
        data=JDDeleteResponse(job_id=job_id, deleted=True),
        message="Job description deleted successfully",
    )
