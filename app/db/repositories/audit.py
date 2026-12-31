"""
TalentForge AI — AuditRepository
================================
Provides append-only compliance auditing log access.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict

from sqlalchemy import select

from app.core.errors import ForeignKeyViolationError, WriteProtectedError
from app.db.models import AuditLog, Company, User
from app.db.repositories.base import TenantRepository

logger = logging.getLogger(__name__)


class AuditRepository(TenantRepository[AuditLog]):
    """
    Tenant-scoped repository for AuditLog model. Strictly append-only.
    """

    ALLOWED_FILTER_FIELDS = {"module", "action", "entity_type", "entity_id", "user_id"}
    ALLOWED_SORT_FIELDS = {"created_at"}

    def __init__(self, db, company_id: uuid.UUID):
        super().__init__(db, AuditLog, company_id)

    async def update(self, record_id: uuid.UUID, obj_in: Dict[str, Any]) -> AuditLog:
        """Audit logs are strictly write-protected."""
        raise WriteProtectedError("AuditLog records are write-protected.")

    async def delete(self, id: uuid.UUID) -> bool:
        """Audit logs are strictly write-protected."""
        raise WriteProtectedError("AuditLog records cannot be deleted.")


async def record_security_audit_event(
    db: Any,
    company_id: uuid.UUID,
    payload: Dict[str, Any],
) -> None:
    """
    Persist a security-block AuditLog event (e.g., PROMPT_INJECTION_BLOCKED) so it
    both remains visible inside uncommitted unit-test transactions and survives
    get_db() rollback when an HTTP 400 security exception propagates.
    """
    try:
        async with db.begin_nested():
            await AuditRepository(db, company_id).create(payload)
    except ForeignKeyViolationError:
        if payload.get("user_id") is not None:
            try:
                async with db.begin_nested():
                    fallback = dict(payload)
                    fallback["user_id"] = None
                    await AuditRepository(db, company_id).create(fallback)
            except Exception as fallback_err:
                logger.warning(
                    "AuditLog savepoint fallback write failed: %s",
                    type(fallback_err).__name__,
                )
    except Exception as audit_err:
        logger.warning("AuditLog savepoint write failed: %s", type(audit_err).__name__)

    if not isinstance(company_id, uuid.UUID):
        return

    try:
        from app.db.session import AsyncSessionLocal

        async with AsyncSessionLocal() as audit_db:
            company_exists = await audit_db.scalar(
                select(Company.id).where(Company.id == company_id)
            )
            if company_exists is None:
                return
            durable_payload = dict(payload)
            uid = durable_payload.get("user_id")
            if isinstance(uid, uuid.UUID):
                user_exists = await audit_db.scalar(
                    select(User.id).where(User.id == uid)
                )
                if user_exists is None:
                    durable_payload["user_id"] = None
            elif uid is not None:
                durable_payload["user_id"] = None
            await AuditRepository(audit_db, company_id).create(durable_payload)
            await audit_db.commit()
    except Exception as durable_err:
        logger.warning(
            "Durable security AuditLog write failed: %s",
            type(durable_err).__name__,
        )
