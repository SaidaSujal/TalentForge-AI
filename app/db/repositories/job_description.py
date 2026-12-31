"""
TalentForge AI — JobDescriptionRepository (Subphase 5.1 & 5.3)
==============================================================
Tenant-scoped repository for JobDescription lookup, jd_hash reuse,
filtered listing, and logical soft deletion.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Set, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailedError
from app.db.models.employee import ExperienceLevel
from app.db.models.job_description import EmploymentType, JobDescription
from app.db.repositories.base import TenantRepository, handle_db_errors


class JobDescriptionRepository(TenantRepository[JobDescription]):
    """
    Tenant-scoped repository for JobDescription CRUD, jd_hash lookup, and soft deletion.
    """

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "department",
        "experience_level",
        "employment_type",
        "jd_hash",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "title",
        "department",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, JobDescription, company_id)

    async def get_by_jd_hash(self, jd_hash: str) -> Optional[JobDescription]:
        """
        Return the most recent active (non-deleted) JobDescription matching jd_hash
        for the current tenant. Uses .first() because ix_job_descriptions_company_jd_hash
        is non-unique.
        """
        if not jd_hash or not isinstance(jd_hash, str):
            raise ValidationFailedError("jd_hash must be a non-empty string.")
        stmt = (
            select(self.model)
            .where(
                self.model.company_id == self.company_id,
                self.model.jd_hash == jd_hash,
                self.model.is_deleted.is_(False),
            )
            .order_by(self.model.created_at.desc(), self.model.id.desc())
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def list_descriptions(
        self,
        skip: int = 0,
        limit: int = 20,
        department: Optional[str] = None,
        experience_level: Optional[ExperienceLevel] = None,
        employment_type: Optional[EmploymentType] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[JobDescription], int]:
        """List active tenant job descriptions with safe filtering, pagination, and count."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: {sort_by}")

        conditions = [
            self.model.company_id == self.company_id,
            self.model.is_deleted.is_(False),
        ]
        if department:
            conditions.append(self.model.department == department)
        if experience_level is not None:
            conditions.append(self.model.experience_level == experience_level)
        if employment_type is not None:
            conditions.append(self.model.employment_type == employment_type)
        if search and search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            conditions.append(self.model.title.ilike(f"%{escaped}%", escape="\\"))

        sort_col = getattr(self.model, sort_by)
        order_clause = sort_col.desc() if descending else sort_col.asc()

        stmt = (
            select(self.model)
            .where(*conditions)
            .order_by(order_clause, self.model.id.desc())
            .offset(skip)
            .limit(limit)
        )
        count_stmt = select(func.count(self.model.id)).where(*conditions)

        items = list((await self.db.execute(stmt)).scalars().all())
        total = int((await self.db.execute(count_stmt)).scalar() or 0)
        return items, total

    async def delete(self, id: uuid.UUID) -> bool:
        """Logical soft-deletion of a job description record scoped to tenant."""
        db_obj = await self.get(id, include_deleted=False)
        if not db_obj:
            return False

        async with handle_db_errors():
            db_obj.is_deleted = True
            self.db.add(db_obj)
            await self.db.flush()
            return True
