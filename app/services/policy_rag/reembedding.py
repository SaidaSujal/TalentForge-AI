"""
TalentForge AI — Policy Chunk Re-embedding Service (Subphase 4.8 / Blocker Recovery)
=====================================================================================
Safe, repeatable, tenant-scoped re-embedding workflow for migrating policy chunks
from legacy 1024-dimension models to NVIDIA Nemotron-3 2048-dimension embeddings.

Guarantees:
1. Multi-tenant isolation: strictly filters and updates within company_id scope.
2. Bounded batch processing: processes chunks in configurable batches (default 20).
3. Resumable progress: skips chunks already embedded with target_model and target_dimensions.
4. Protection against vector space mixing: records metadata_json verification tags on every chunk.
5. Fail-closed validation: no chunk is marked indexed or ready while its embedding is absent/incompatible.
6. Honest rollback strategy: acknowledges vector spaces cannot be mathematically converted and resets to NULL.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ValidationFailedError
from app.db.models.policy_chunk import PolicyChunk
from app.db.models.policy_document import PolicyDocument, PolicyDocumentStatus
from app.db.repositories.ai_cache import AICacheRepository
from app.services.ai.contracts import BaseAIClient
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine

logger = logging.getLogger(__name__)


@dataclass
class ReembeddingProgress:
    """Detailed telemetry and execution tracking for chunk re-embedding runs."""

    company_id: uuid.UUID
    target_model: str
    target_dimensions: int
    total_chunks: int = 0
    processed_chunks: int = 0
    reembedded_chunks: int = 0
    skipped_chunks: int = 0
    failed_chunks: int = 0
    batch_count: int = 0
    errors: List[str] = field(default_factory=list)
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None

    @property
    def is_success(self) -> bool:
        return self.failed_chunks == 0 and len(self.errors) == 0


class PolicyReembeddingService:
    """
    Tenant-isolated service executing safe, idempotent re-embedding of policy chunks.
    """

    def __init__(
        self,
        ai_engine: Optional[AIEngine] = None,
        ai_client: Optional[BaseAIClient] = None,
    ) -> None:
        self._ai_engine = ai_engine or default_ai_engine
        self._ai_client = ai_client

    def _validate_vector(self, vector: Sequence[float], expected_dim: int) -> None:
        """Verify vector matches exact target dimensions and contains finite numbers."""
        if not isinstance(vector, (list, tuple)):
            raise ValidationFailedError(
                "Embedding vector must be a list or tuple of floats."
            )
        if len(vector) != expected_dim:
            raise ValidationFailedError(
                f"Embedding vector dimension mismatch: expected {expected_dim}, got {len(vector)}."
            )
        for idx, val in enumerate(vector):
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValidationFailedError(
                    f"Vector contains non-finite value at index {idx}: {val!r}."
                )

    async def reembed_tenant_chunks(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        target_model: str = "nvidia/nemotron-3.5-embed-1b",
        target_dimensions: int = 2048,
        batch_size: int = 20,
        max_chunks: Optional[int] = None,
        force_all: bool = False,
    ) -> ReembeddingProgress:
        """
        Execute safe batch re-embedding for all active policy chunks belonging to a tenant.

        Workflow:
        1. Select active chunks belonging to active documents for tenant company_id.
        2. Identify chunks requiring migration (skip already converted chunks for resumability).
        3. Batch chunks, generate embeddings via AIEngine, and validate dimensions.
        4. Tag chunks with model provenance metadata to prevent mixing vector spaces.
        5. Flush changes per batch and update completed document statuses.
        """
        if not isinstance(company_id, uuid.UUID):
            raise ValidationFailedError("company_id must be a valid UUID.")
        if batch_size < 1 or batch_size > 100:
            raise ValidationFailedError("batch_size must be between 1 and 100.")

        progress = ReembeddingProgress(
            company_id=company_id,
            target_model=target_model,
            target_dimensions=target_dimensions,
        )

        # 1. Fetch active chunks for tenant
        stmt = (
            select(PolicyChunk)
            .join(PolicyDocument, PolicyChunk.document_id == PolicyDocument.id)
            .where(
                PolicyChunk.company_id == company_id,
                PolicyDocument.company_id == company_id,
                PolicyChunk.is_deleted.is_(False),
                PolicyDocument.is_deleted.is_(False),
            )
            .order_by(PolicyChunk.document_id, PolicyChunk.chunk_index)
        )
        result = await db.execute(stmt)
        chunks = list(result.scalars().all())
        progress.total_chunks = len(chunks)

        if not chunks:
            progress.completed_at = datetime.now(timezone.utc)
            return progress

        # 2. Filter candidates needing re-embedding (resumable progress)
        chunks_to_process: List[PolicyChunk] = []
        for chunk in chunks:
            if force_all:
                chunks_to_process.append(chunk)
                continue

            metadata = chunk.metadata_json or {}
            model_tag = metadata.get("embedding_model")
            dim_tag = metadata.get("embedding_dimensions")

            # Check if chunk already has target embedding
            if (
                chunk.embedding is not None
                and len(chunk.embedding) == target_dimensions
                and model_tag == target_model
                and dim_tag == target_dimensions
            ):
                progress.skipped_chunks += 1
            else:
                chunks_to_process.append(chunk)

        if max_chunks is not None and max_chunks > 0:
            chunks_to_process = chunks_to_process[:max_chunks]

        # 3. Process in bounded batches
        documents_touched: set[uuid.UUID] = set()
        for i in range(0, len(chunks_to_process), batch_size):
            batch = chunks_to_process[i : i + batch_size]
            progress.batch_count += 1

            for chunk in batch:
                progress.processed_chunks += 1
                try:
                    # Generate embedding with target model
                    if self._ai_client:
                        try:
                            resp = await self._ai_client.generate_embeddings(
                                model_id=target_model,
                                text=chunk.content,
                                input_type="passage",
                                dimensions=target_dimensions,
                            )
                        except TypeError:
                            resp = await self._ai_client.generate_embeddings(
                                model_id=target_model,
                                text=chunk.content,
                                input_type="passage",
                            )
                        vector = resp.embedding
                    else:
                        try:
                            resp = await self._ai_engine.generate_embeddings(
                                text=chunk.content,
                                company_id=company_id,
                                task_type="embedding",
                                input_type="passage",
                                dimensions=target_dimensions,
                            )
                        except TypeError:
                            resp = await self._ai_engine.generate_embeddings(
                                text=chunk.content,
                                company_id=company_id,
                                task_type="embedding",
                                input_type="passage",
                            )
                        vector = resp.embedding

                    # Strict dimension validation
                    self._validate_vector(vector, target_dimensions)

                    # Update chunk with vector and immutable metadata provenance
                    chunk.embedding = list(vector)
                    updated_meta = dict(chunk.metadata_json or {})
                    updated_meta.update(
                        {
                            "embedding_model": target_model,
                            "embedding_dimensions": target_dimensions,
                            "reembedded_at": datetime.now(timezone.utc).isoformat(),
                        }
                    )
                    chunk.metadata_json = updated_meta
                    progress.reembedded_chunks += 1
                    documents_touched.add(chunk.document_id)

                except Exception as exc:
                    logger.error(
                        "Re-embedding chunk %s failed: %s", chunk.id, exc, exc_info=True
                    )
                    progress.failed_chunks += 1
                    progress.errors.append(f"Chunk {chunk.id}: {str(exc)}")
                    # Leave chunk.embedding as None / unready so it cannot be matched incorrectly
                    chunk.embedding = None

            # Commit batch to database
            await db.flush()

        # 4. Verify completed documents and mark INDEXED if all chunks ready
        for doc_id in documents_touched:
            doc_chunks_stmt = select(PolicyChunk).where(
                PolicyChunk.document_id == doc_id,
                PolicyChunk.company_id == company_id,
                PolicyChunk.is_deleted.is_(False),
            )
            doc_res = await db.execute(doc_chunks_stmt)
            doc_chunks = list(doc_res.scalars().all())

            all_ready = all(
                c.embedding is not None
                and len(c.embedding) == target_dimensions
                and (c.metadata_json or {}).get("embedding_model") == target_model
                for c in doc_chunks
            )
            if all_ready and doc_chunks:
                doc_stmt = (
                    update(PolicyDocument)
                    .where(
                        PolicyDocument.id == doc_id,
                        PolicyDocument.company_id == company_id,
                    )
                    .values(
                        status=PolicyDocumentStatus.INDEXED,
                        indexed_at=datetime.now(timezone.utc),
                    )
                )
                await db.execute(doc_stmt)

        await db.flush()
        if documents_touched:
            try:
                async with db.begin_nested():
                    await AICacheRepository(db, company_id).invalidate_task_cache(
                        "policy_reasoning"
                    )
            except Exception as cache_err:
                logger.warning(
                    "Failed to invalidate policy_reasoning cache after re-embedding: %s",
                    cache_err,
                )
        progress.completed_at = datetime.now(timezone.utc)
        return progress

    async def verify_tenant_vector_space_consistency(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        expected_model: str,
        expected_dimensions: int,
    ) -> Tuple[bool, Dict[str, Any]]:
        """
        Scan all tenant chunks and verify zero mixing of incompatible vector spaces.
        """
        stmt = select(PolicyChunk).where(
            PolicyChunk.company_id == company_id,
            PolicyChunk.is_deleted.is_(False),
        )
        res = await db.execute(stmt)
        chunks = list(res.scalars().all())

        inconsistent_chunks = []
        for c in chunks:
            if c.embedding is None:
                inconsistent_chunks.append(
                    {"chunk_id": str(c.id), "reason": "embedding_is_null"}
                )
                continue
            if len(c.embedding) != expected_dimensions:
                inconsistent_chunks.append(
                    {
                        "chunk_id": str(c.id),
                        "reason": f"dimension_mismatch_{len(c.embedding)}_vs_{expected_dimensions}",
                    }
                )
                continue
            meta = c.metadata_json or {}
            if meta.get("embedding_model") != expected_model:
                inconsistent_chunks.append(
                    {
                        "chunk_id": str(c.id),
                        "reason": f"model_tag_mismatch_{meta.get('embedding_model')}",
                    }
                )

        is_consistent = len(inconsistent_chunks) == 0
        return is_consistent, {
            "total_chunks": len(chunks),
            "inconsistent_count": len(inconsistent_chunks),
            "inconsistencies": inconsistent_chunks,
        }

    async def rollback_tenant_embeddings(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
    ) -> int:
        """
        Recovery rollback: nullify embeddings for a tenant, acknowledging that
        embeddings from one vector space cannot simply be converted into another.
        """
        stmt = (
            update(PolicyChunk)
            .where(
                PolicyChunk.company_id == company_id,
                PolicyChunk.is_deleted.is_(False),
            )
            .values(embedding=None)
        )
        result = await db.execute(stmt)
        await db.flush()
        return result.rowcount
