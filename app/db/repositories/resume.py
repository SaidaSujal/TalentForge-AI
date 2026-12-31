"""
TalentForge AI — ResumeRepository (Subphase 5.1)
================================================
Tenant-scoped repository for Resume persistence, hash lookups,
1-to-1 candidate upsert (respecting uq_resumes_candidate), and soft deletion.
"""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional, Set

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models.candidate import Candidate
from app.db.models.resume import Resume
from app.db.repositories.base import TenantRepository, handle_db_errors


class ResumeRepository(TenantRepository[Resume]):
    """
    Tenant-scoped repository for Resume model.
    Enforces company_id isolation and 1-to-1 candidate uniqueness via upsert_for_candidate.
    """

    ALLOWED_FILTER_FIELDS: Set[str] = {"candidate_id", "resume_hash", "mime_type"}
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "file_size",
        "file_name",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, Resume, company_id)

    async def get_by_candidate_id(
        self, candidate_id: uuid.UUID, include_deleted: bool = False
    ) -> Optional[Resume]:
        """Retrieve resume record for a candidate scoped by tenant company_id."""
        query = select(self.model).where(
            self.model.candidate_id == candidate_id,
            self.model.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_hash(
        self, resume_hash: str, include_deleted: bool = False
    ) -> Optional[Resume]:
        """Retrieve most recent resume matching SHA-256 content hash scoped to tenant."""
        if not resume_hash or not isinstance(resume_hash, str):
            raise ValidationFailedError("resume_hash must be a non-empty string.")

        query = select(self.model).where(
            self.model.resume_hash == resume_hash,
            self.model.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        query = query.order_by(self.model.created_at.desc(), self.model.id.asc()).limit(
            1
        )
        result = await self.db.execute(query)
        return result.scalars().first()

    async def upsert_for_candidate(
        self, candidate_id: uuid.UUID, payload: Dict[str, Any]
    ) -> Resume:
        """
        Insert or update the 1-to-1 Resume row for an active tenant Candidate.
        Queries including soft-deleted Resume rows to avoid uq_resumes_candidate (23505) conflicts,
        reactivating (is_deleted=False) if an existing row is found.
        """
        cand_query = select(Candidate).where(
            Candidate.id == candidate_id,
            Candidate.company_id == self.company_id,
            Candidate.is_deleted.is_(False),
        )
        cand_res = await self.db.execute(cand_query)
        candidate = cand_res.scalar_one_or_none()
        if not candidate:
            raise NotFoundError("Candidate", candidate_id)

        clean_payload = dict(payload)
        if "candidate_id" in clean_payload:
            if clean_payload["candidate_id"] != candidate_id:
                raise ValidationFailedError(
                    "Payload candidate_id does not match target candidate_id."
                )
            clean_payload.pop("candidate_id")

        self._validate_payload(clean_payload)

        # Look up any existing Resume row (including soft-deleted) for (company_id, candidate_id)
        existing = await self.get_by_candidate_id(candidate_id, include_deleted=True)
        async with handle_db_errors():
            if existing is not None:
                for field, value in clean_payload.items():
                    if field == "created_by":
                        continue
                    setattr(existing, field, value)
                existing.is_deleted = False
                self.db.add(existing)
                await self.db.flush()
                await self.db.refresh(existing)
                return existing

            db_obj = Resume(
                **clean_payload,
                candidate_id=candidate_id,
                company_id=self.company_id,
                is_deleted=False,
            )
            self.db.add(db_obj)
            await self.db.flush()
            await self.db.refresh(db_obj)
            return db_obj

    async def delete(self, id: uuid.UUID) -> bool:
        """Logical soft-deletion of a resume record scoped to tenant."""
        db_obj = await self.get(id, include_deleted=False)
        if not db_obj:
            return False

        async with handle_db_errors():
            db_obj.is_deleted = True
            self.db.add(db_obj)
            await self.db.flush()
            return True
