"""
TalentForge AI — CandidateRepository
====================================
Manages Candidate records, resumes, and soft deletions.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, with_loader_criteria

from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models import Candidate, Resume
from app.db.models.candidate import CandidateStatus
from app.db.repositories.base import TenantRepository, handle_db_errors


class CandidateRepository(TenantRepository[Candidate]):
    """
    Tenant-scoped repository for Candidate model.
    """

    ALLOWED_FILTER_FIELDS = {"status", "email"}
    ALLOWED_SORT_FIELDS = {
        "created_at",
        "updated_at",
        "match_score",
        "experience_years",
    }
    _NULLABLE_SORT_FIELDS = {"match_score", "experience_years"}

    def __init__(self, db: AsyncSession, company_id: uuid.UUID):
        super().__init__(db, Candidate, company_id)

    @staticmethod
    def _resume_loader_criteria(company_id: uuid.UUID, include_deleted: bool) -> Any:
        """Build cache-safe SQLAlchemy loader criteria without branching inside lambda."""
        if include_deleted:
            return with_loader_criteria(
                Resume,
                lambda cls: cls.company_id == company_id,
                include_aliases=True,
            )
        return with_loader_criteria(
            Resume,
            lambda cls: (cls.company_id == company_id) & (cls.is_deleted.is_(False)),
            include_aliases=True,
        )

    async def get_with_resume(
        self, candidate_id: uuid.UUID, include_deleted: bool = False
    ) -> Optional[Candidate]:
        """Eagerly load candidate along with their active 1-to-1 resume model."""
        query = (
            select(Candidate)
            .options(
                selectinload(Candidate.resume),
                self._resume_loader_criteria(self.company_id, include_deleted),
            )
            .where(
                Candidate.id == candidate_id,
                Candidate.company_id == self.company_id,
            )
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list(
        self,
        skip: int = 0,
        limit: int = 100,
        sort_by: Optional[str] = None,
        descending: bool = False,
        include_deleted: bool = False,
        **filters: Any,
    ) -> Sequence[Candidate]:
        """List candidates scoped by tenant with nulls_last() on nullable DESC sorts."""
        self._validate_query_params(skip, limit, sort_by, filters)

        query = (
            select(Candidate)
            .options(
                selectinload(Candidate.resume),
                self._resume_loader_criteria(self.company_id, include_deleted),
            )
            .where(Candidate.company_id == self.company_id)
        )
        for key, value in filters.items():
            query = query.where(getattr(Candidate, key) == value)

        query = self._apply_soft_delete_filter(query, include_deleted)

        if sort_by:
            sort_attr = getattr(Candidate, sort_by)
            if descending:
                order_expr = (
                    sort_attr.desc().nulls_last()
                    if sort_by in self._NULLABLE_SORT_FIELDS
                    else sort_attr.desc()
                )
            else:
                order_expr = (
                    sort_attr.asc().nulls_last()
                    if sort_by in self._NULLABLE_SORT_FIELDS
                    else sort_attr.asc()
                )
            query = query.order_by(order_expr)
            if sort_by != "created_at":
                query = query.order_by(Candidate.created_at.desc())
            query = query.order_by(Candidate.id.asc())
        else:
            query = query.order_by(Candidate.created_at.desc(), Candidate.id.asc())
        query = query.offset(skip).limit(limit)

        result = await self.db.execute(query)
        return result.scalars().all()

    async def list_ranked(
        self,
        skip: int = 0,
        limit: int = 20,
        status: Optional[CandidateStatus] = None,
        sort_by: str = "match_score",
        descending: bool = True,
        include_deleted: bool = False,
    ) -> Tuple[List[Candidate], int]:
        """
        Return paginated ranked candidates plus total matching count for the tenant.
        Places unscreened (NULL match_score) candidates after scored ones when sorting DESC.
        """
        filters: Dict[str, Any] = {}
        if status is not None:
            filters["status"] = status

        items = list(
            await self.list(
                skip=skip,
                limit=limit,
                sort_by=sort_by,
                descending=descending,
                include_deleted=include_deleted,
                **filters,
            )
        )
        total_query = (
            select(func.count())
            .select_from(Candidate)
            .where(Candidate.company_id == self.company_id)
        )
        if status is not None:
            total_query = total_query.where(Candidate.status == status)
        total_query = self._apply_soft_delete_filter(total_query, include_deleted)
        total = (await self.db.execute(total_query)).scalar() or 0
        return items, int(total)

    async def update_status(
        self,
        candidate_id: uuid.UUID,
        status: CandidateStatus,
        updated_by: Optional[uuid.UUID] = None,
    ) -> Candidate:
        """Update status of an active tenant candidate."""
        db_obj = await self.get(candidate_id, include_deleted=False)
        if not db_obj:
            raise NotFoundError("Candidate", candidate_id)

        async with handle_db_errors():
            db_obj.status = status
            if updated_by is not None:
                db_obj.updated_by = updated_by
            self.db.add(db_obj)
            await self.db.flush()
            await self.db.refresh(db_obj)
            return db_obj

    async def update_screening_result(
        self,
        candidate_id: uuid.UUID,
        match_score: Decimal,
        scorecard_json: Dict[str, Any],
        skills: Optional[List[str]] = None,
        new_status: Optional[CandidateStatus] = None,
        updated_by: Optional[uuid.UUID] = None,
    ) -> Candidate:
        """Persist screening score, advisory scorecard JSON, and optional status transition for active candidate."""
        db_obj = await self.get(candidate_id, include_deleted=False)
        if not db_obj:
            raise NotFoundError("Candidate", candidate_id)

        if match_score < Decimal("0.00") or match_score > Decimal("100.00"):
            raise ValidationFailedError("match_score must be between 0.00 and 100.00.")

        async with handle_db_errors():
            db_obj.match_score = match_score
            db_obj.scorecard_json = scorecard_json
            if skills is not None:
                db_obj.skills = skills
            if new_status is not None:
                db_obj.status = new_status
            if updated_by is not None:
                db_obj.updated_by = updated_by
            self.db.add(db_obj)
            await self.db.flush()
            await self.db.refresh(db_obj)
            return db_obj

    async def delete(self, id: uuid.UUID) -> bool:
        """Logical soft-deletion of candidate profile cascading to linked Resume."""
        db_obj = await self.get(id, include_deleted=False)
        if not db_obj:
            return False

        async with handle_db_errors():
            db_obj.is_deleted = True
            self.db.add(db_obj)

            stmt = (
                update(Resume)
                .where(
                    Resume.candidate_id == id,
                    Resume.company_id == self.company_id,
                    Resume.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            await self.db.execute(stmt)
            await self.db.flush()
            return True
