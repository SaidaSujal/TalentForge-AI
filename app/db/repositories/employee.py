"""
TalentForge AI — EmployeeRepository
===================================
Manages Employee records, manager hierarchies, and soft deletions.
"""

from __future__ import annotations

import uuid
from typing import List, Optional, Sequence, Tuple

from sqlalchemy import func, or_, select

from app.core.errors import ValidationFailedError
from app.db.models import Employee
from app.db.models.employee import EmployeeStatus, ExperienceLevel, WorkMode
from app.db.repositories.base import TenantRepository, handle_db_errors


class EmployeeRepository(TenantRepository[Employee]):
    """
    Tenant-scoped repository for Employee model.
    """

    ALLOWED_FILTER_FIELDS = {
        "status",
        "department",
        "role",
        "manager_id",
        "user_id",
        "work_mode",
        "experience_level",
    }
    ALLOWED_SORT_FIELDS = {
        "created_at",
        "updated_at",
        "last_name",
        "first_name",
        "department",
        "role",
        "hire_date",
    }

    def __init__(self, db, company_id: uuid.UUID):
        super().__init__(db, Employee, company_id)

    async def get_by_email(
        self, email: str, include_deleted: bool = False
    ) -> Optional[Employee]:
        """Fetch an employee record by normalized email scoped to the tenant."""
        query = select(Employee).where(
            func.lower(Employee.email) == email.strip().lower(),
            Employee.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def list_employees(
        self,
        skip: int = 0,
        limit: int = 20,
        department: Optional[str] = None,
        status: Optional[EmployeeStatus] = None,
        work_mode: Optional[WorkMode] = None,
        experience_level: Optional[ExperienceLevel] = None,
        search: Optional[str] = None,
        sort_by: str = "created_at",
        descending: bool = True,
    ) -> Tuple[List[Employee], int]:
        """Return paginated, filtered, sorted active employees for the tenant."""
        if sort_by not in self.ALLOWED_SORT_FIELDS:
            raise ValidationFailedError(f"Unsupported sort field: '{sort_by}'.")
        bounded_limit = min(max(limit, 1), 100)
        bounded_skip = max(skip, 0)

        filters = [
            Employee.company_id == self.company_id,
            Employee.is_deleted.is_(False),
        ]
        if department:
            filters.append(Employee.department == department)
        if status is not None:
            filters.append(Employee.status == status)
        if work_mode is not None:
            filters.append(Employee.work_mode == work_mode)
        if experience_level is not None:
            filters.append(Employee.experience_level == experience_level)
        if search and search.strip():
            escaped = (
                search.strip()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )
            pattern = f"%{escaped}%"
            filters.append(
                or_(
                    Employee.first_name.ilike(pattern, escape="\\"),
                    Employee.last_name.ilike(pattern, escape="\\"),
                    Employee.email.ilike(pattern, escape="\\"),
                    Employee.department.ilike(pattern, escape="\\"),
                    Employee.role.ilike(pattern, escape="\\"),
                )
            )

        count_stmt = select(func.count(Employee.id)).where(*filters)
        total = int((await self.db.execute(count_stmt)).scalar() or 0)

        sort_col = getattr(Employee, sort_by)
        order_expr = sort_col.desc() if descending else sort_col.asc()
        stmt = (
            select(Employee)
            .where(*filters)
            .order_by(order_expr, Employee.id.asc())
            .offset(bounded_skip)
            .limit(bounded_limit)
        )
        rows = list((await self.db.execute(stmt)).scalars().all())
        return rows, total

    async def get_by_user_id(self, user_id: uuid.UUID) -> Optional[Employee]:
        """Fetch the employee record associated with a user ID."""
        query = select(Employee).where(
            Employee.user_id == user_id,
            Employee.company_id == self.company_id,
            Employee.is_deleted.is_(False),
        )
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_subordinates(self, manager_id: uuid.UUID) -> Sequence[Employee]:
        """Retrieve all subordinates reporting to the specified manager."""
        query = select(Employee).where(
            Employee.manager_id == manager_id,
            Employee.company_id == self.company_id,
            Employee.is_deleted.is_(False),
        )
        result = await self.db.execute(query)
        return result.scalars().all()

    async def delete(self, id: uuid.UUID) -> bool:
        """Logical soft-deletion of an employee record."""
        db_obj = await self.get(id)
        if not db_obj:
            return False

        async with handle_db_errors():
            db_obj.is_deleted = True
            self.db.add(db_obj)
            await self.db.flush()
            return True
