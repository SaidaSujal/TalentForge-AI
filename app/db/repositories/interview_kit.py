"""
TalentForge AI — Interview Kit Repository (Subphase 5.8)
========================================================
Pure asynchronous SQLAlchemy persistence for InterviewKit entities.
Enforces tenant isolation, allowlisted sorting/filtering, template
filtering, linear version chain traversal, FOR UPDATE locking, and
SQL-level soft deletion.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Set, Tuple

from sqlalchemy import String, cast, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailedError
from app.db.models.employee import ExperienceLevel
from app.db.models.interview_kit import ApprovalStatus, InterviewKit
from app.db.repositories.base import TenantRepository, handle_db_errors


def _escape_like(value: str) -> str:
    """Escape SQL LIKE wildcards for safe parameterized ILIKE queries."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class InterviewKitRepository(TenantRepository[InterviewKit]):
    """Tenant-scoped repository for InterviewKit persistence."""

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "job_role",
        "department",
        "experience_level",
        "approval_status",
        "is_template",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "version_number",
        "duration_minutes",
        "job_role",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, InterviewKit, company_id)

    async def get_for_update(self, kit_id: uuid.UUID) -> Optional[InterviewKit]:
        """Fetch an active interview kit with a row-level FOR UPDATE lock."""
        stmt = (
            select(InterviewKit)
            .where(
                InterviewKit.id == kit_id,
                InterviewKit.company_id == self.company_id,
                InterviewKit.is_deleted.is_(False),
            )
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def has_active_child_revision(self, parent_id: uuid.UUID) -> bool:
        """Return True if an active child revision already references parent_id."""
        stmt = select(func.count(InterviewKit.id)).where(
            InterviewKit.company_id == self.company_id,
            InterviewKit.previous_version_id == parent_id,
            InterviewKit.is_deleted.is_(False),
        )
        count = int((await self.db.execute(stmt)).scalar() or 0)
        return count > 0

    async def list_kits(
        self,
        skip: int = 0,
        limit: int = 20,
        job_role: Optional[str] = None,
        department: Optional[str] = None,
        experience_level: Optional[ExperienceLevel] = None,
        approval_status: Optional[ApprovalStatus] = None,
        is_template: Optional[bool] = None,
        skill_query: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[InterviewKit], int]:
        """Return paginated active interview kits for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            InterviewKit.company_id == self.company_id,
            InterviewKit.is_deleted.is_(False),
        ]
        if job_role and job_role.strip():
            escaped_role = _escape_like(job_role.strip())
            filters.append(
                InterviewKit.job_role.ilike(f"%{escaped_role}%", escape="\\")
            )
        if department and department.strip():
            escaped_dept = _escape_like(department.strip())
            filters.append(
                InterviewKit.department.ilike(f"%{escaped_dept}%", escape="\\")
            )
        if experience_level is not None:
            filters.append(InterviewKit.experience_level == experience_level)
        if approval_status is not None:
            filters.append(InterviewKit.approval_status == approval_status)
        if is_template is not None:
            filters.append(InterviewKit.is_template.is_(is_template))
        if skill_query and skill_query.strip():
            escaped_skill = _escape_like(skill_query.strip())
            filters.append(
                cast(InterviewKit.key_skills, String).ilike(
                    f"%{escaped_skill}%", escape="\\"
                )
            )

        count_stmt = select(func.count(InterviewKit.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(InterviewKit, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(InterviewKit)
            .where(*filters)
            .order_by(order_expr, InterviewKit.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def get_version_chain(self, kit_id: uuid.UUID) -> List[InterviewKit]:
        """Traverse ancestor and descendant versions of an interview kit (tenant-scoped)."""
        anchor = await self.get(kit_id)
        if anchor is None:
            return []

        chain: List[InterviewKit] = [anchor]
        seen: Set[uuid.UUID] = {anchor.id}

        curr_prev_id = anchor.previous_version_id
        while curr_prev_id is not None and curr_prev_id not in seen:
            prev_obj = await self.get(curr_prev_id)
            if prev_obj is None:
                break
            seen.add(prev_obj.id)
            chain.append(prev_obj)
            curr_prev_id = prev_obj.previous_version_id

        chain.reverse()

        curr_id = anchor.id
        while True:
            stmt = (
                select(InterviewKit)
                .where(
                    InterviewKit.company_id == self.company_id,
                    InterviewKit.previous_version_id == curr_id,
                    InterviewKit.is_deleted.is_(False),
                )
                .order_by(InterviewKit.version_number.asc(), InterviewKit.id.asc())
                .limit(1)
            )
            child = (await self.db.execute(stmt)).scalar_one_or_none()
            if child is None or child.id in seen:
                break
            seen.add(child.id)
            chain.append(child)
            curr_id = child.id

        return chain

    async def delete(self, id: uuid.UUID) -> bool:
        """Soft-delete an interview kit via SQL UPDATE."""
        async with handle_db_errors():
            stmt = (
                update(InterviewKit)
                .where(
                    InterviewKit.id == id,
                    InterviewKit.company_id == self.company_id,
                    InterviewKit.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            result = await self.db.execute(stmt)
            await self.db.flush()
            return (result.rowcount or 0) > 0
