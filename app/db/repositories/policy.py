"""
TalentForge AI — Policy Document & Chunk Repositories (Subphase 4.3)
===================================================================
Authoritative asynchronous, tenant-isolated data access layer for PolicyDocument
and PolicyChunk entities, including pgvector cosine similarity search engine,
bulk chunk persistence with strict vector validation, document status lifecycle
management, and cascade soft-deletion.
"""

from __future__ import annotations

import hashlib
import math
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.errors import NotFoundError, ValidationFailedError
from app.db.models.policy_chunk import PolicyChunk
from app.db.models.policy_document import PolicyDocument, PolicyDocumentStatus
from app.db.repositories.base import TenantRepository, handle_db_errors


class PolicyDocumentRepository(TenantRepository[PolicyDocument]):
    """
    Tenant-scoped repository for PolicyDocument metadata and lifecycle management.
    """

    ALLOWED_FILTER_FIELDS: Set[str] = {
        "category",
        "status",
        "mime_type",
        "document_hash",
    }
    ALLOWED_SORT_FIELDS: Set[str] = {
        "created_at",
        "updated_at",
        "name",
        "file_size",
        "chunk_count",
        "indexed_at",
    }

    def __init__(self, db: AsyncSession, company_id: uuid.UUID) -> None:
        super().__init__(db, PolicyDocument, company_id)

    async def get_by_hash(
        self, document_hash: str, include_deleted: bool = False
    ) -> Optional[PolicyDocument]:
        """
        Retrieve active or soft-deleted policy document by SHA-256 content hash scoped to tenant.
        """
        if not document_hash or not isinstance(document_hash, str):
            raise ValidationFailedError("document_hash must be a non-empty string.")

        query = select(self.model).where(
            self.model.document_hash == document_hash,
            self.model.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_by_name(
        self, name: str, include_deleted: bool = False
    ) -> Optional[PolicyDocument]:
        """
        Retrieve active or soft-deleted policy document by name scoped to tenant.
        """
        if not name or not isinstance(name, str):
            raise ValidationFailedError("name must be a non-empty string.")

        query = select(self.model).where(
            self.model.name == name,
            self.model.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_with_chunks(
        self, document_id: uuid.UUID, include_deleted: bool = False
    ) -> Optional[PolicyDocument]:
        """
        Eagerly load a policy document and its associated chunks scoped to tenant.
        """
        query = (
            select(self.model)
            .options(selectinload(self.model.chunks))
            .where(
                self.model.id == document_id,
                self.model.company_id == self.company_id,
            )
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        result = await self.db.execute(query)
        doc = result.scalar_one_or_none()
        if doc is not None and doc.chunks:
            doc.chunks.sort(key=lambda c: (c.chunk_index, str(c.id)))
        return doc

    async def update_status(
        self,
        document_id: uuid.UUID,
        status: PolicyDocumentStatus,
        chunk_count: Optional[int] = None,
        error_message: Optional[str] = None,
        indexed_at: Optional[datetime] = None,
    ) -> PolicyDocument:
        """
        Update processing status, chunk count, error details, and indexing timestamp.
        """
        doc = await self.get(document_id, include_deleted=True)
        if not doc:
            raise NotFoundError(self.model.__name__, document_id)

        async with handle_db_errors():
            doc.status = status
            if chunk_count is not None:
                if chunk_count < 0:
                    raise ValidationFailedError("chunk_count must be non-negative.")
                doc.chunk_count = chunk_count
            if error_message is not None:
                doc.error_message = error_message
            if indexed_at is not None:
                doc.indexed_at = indexed_at
            elif status == PolicyDocumentStatus.INDEXED and doc.indexed_at is None:
                doc.indexed_at = datetime.now(timezone.utc)

            self.db.add(doc)
            await self.db.flush()
            await self.db.refresh(doc)
            return doc

    async def delete(self, id: uuid.UUID) -> bool:
        """
        Logically soft-delete policy document AND cascade soft-delete to all associated chunks.
        """
        doc = await self.get(id, include_deleted=False)
        if not doc:
            return False

        async with handle_db_errors():
            doc.is_deleted = True
            self.db.add(doc)

            # Cascade soft-delete to all child chunks belonging to this document and tenant
            stmt = (
                update(PolicyChunk)
                .where(
                    PolicyChunk.document_id == id,
                    PolicyChunk.company_id == self.company_id,
                    PolicyChunk.is_deleted.is_(False),
                )
                .values(is_deleted=True)
            )
            await self.db.execute(stmt)
            await self.db.flush()
            return True

    async def get_corpus_version(self) -> str:
        """
        Compute a deterministic tenant corpus fingerprint from active indexed documents
        so query caches automatically invalidate on document upload or deletion.
        """
        stmt = select(
            func.count(self.model.id),
            func.coalesce(func.sum(self.model.chunk_count), 0),
            func.max(self.model.updated_at),
            func.max(self.model.indexed_at),
        ).where(
            self.model.company_id == self.company_id,
            self.model.is_deleted.is_(False),
            self.model.status == PolicyDocumentStatus.INDEXED,
        )
        row = (await self.db.execute(stmt)).one()
        doc_count = int(row[0] or 0)
        chunk_sum = int(row[1] or 0)
        max_updated = row[2].isoformat() if row[2] is not None else "none"
        max_indexed = row[3].isoformat() if row[3] is not None else "none"
        raw = f"{self.company_id}:{doc_count}:{chunk_sum}:{max_updated}:{max_indexed}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class PolicyChunkRepository(TenantRepository[PolicyChunk]):
    """
    Tenant-scoped repository for PolicyChunk persistence and pgvector similarity search.
    """

    ALLOWED_FILTER_FIELDS: Set[str] = {"document_id", "section_title", "page_number"}
    ALLOWED_SORT_FIELDS: Set[str] = {"chunk_index", "created_at", "page_number"}

    def __init__(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        expected_dimension: Optional[int] = None,
    ) -> None:
        super().__init__(db, PolicyChunk, company_id)
        self.expected_dimension = expected_dimension

    def _validate_vector(
        self, vector: Sequence[float], param_name: str = "embedding"
    ) -> None:
        """
        Validate vector is a sequence of finite floats matching expected dimensions.
        """
        if not isinstance(vector, (list, tuple)):
            raise ValidationFailedError(
                f"{param_name} must be a list or tuple of floats."
            )
        expected = self.expected_dimension or getattr(
            settings, "ai_embedding_dimensions", 2048
        )
        if len(vector) != expected:
            raise ValidationFailedError(
                f"{param_name} dimension must be exactly {expected}, got {len(vector)}."
            )
        for idx, val in enumerate(vector):
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValidationFailedError(
                    f"{param_name}[{idx}] must be a finite float, got {val!r}."
                )

    async def bulk_create_chunks(
        self,
        document_id: uuid.UUID,
        chunks_data: Sequence[Dict[str, Any]],
    ) -> List[PolicyChunk]:
        """
        Bulk insert policy chunks for an existing tenant document with vector validation.
        """
        doc_query = (
            select(func.count())
            .select_from(PolicyDocument)
            .where(
                PolicyDocument.id == document_id,
                PolicyDocument.company_id == self.company_id,
                PolicyDocument.is_deleted.is_(False),
            )
        )
        doc_exists = (await self.db.execute(doc_query)).scalar() or 0
        if doc_exists == 0:
            raise NotFoundError("PolicyDocument", document_id)

        if not chunks_data:
            return []

        chunks: List[PolicyChunk] = []
        for item in chunks_data:
            self._validate_payload(item)

            embedding = item.get("embedding")
            if embedding is None:
                expected_dim = self.expected_dimension or getattr(
                    settings, "ai_embedding_dimensions", 2048
                )
                raise ValidationFailedError(
                    f"Each chunk must include a {expected_dim}-dimension 'embedding' vector."
                )
            self._validate_vector(embedding, "embedding")

            chunk_obj = PolicyChunk(
                company_id=self.company_id,
                document_id=document_id,
                chunk_index=item["chunk_index"],
                section_title=item.get("section_title"),
                page_number=item.get("page_number"),
                token_count=item.get("token_count"),
                content=item["content"],
                embedding=list(embedding),
                metadata_json=item.get("metadata_json", {}),
                is_deleted=False,
            )
            chunks.append(chunk_obj)

        async with handle_db_errors():
            self.db.add_all(chunks)
            await self.db.flush()
            return chunks

    async def get_chunks_by_document(
        self,
        document_id: uuid.UUID,
        include_deleted: bool = False,
    ) -> List[PolicyChunk]:
        """
        Retrieve ordered list of chunks for a document deterministically sorted by chunk_index ASC, id ASC.
        """
        query = select(self.model).where(
            self.model.document_id == document_id,
            self.model.company_id == self.company_id,
        )
        query = self._apply_soft_delete_filter(query, include_deleted)
        query = query.order_by(self.model.chunk_index.asc(), self.model.id.asc())
        result = await self.db.execute(query)
        return list(result.scalars().all())

    async def delete_chunks_by_document(self, document_id: uuid.UUID) -> int:
        """
        Soft-delete all chunks belonging to a document.
        """
        stmt = (
            update(self.model)
            .where(
                self.model.document_id == document_id,
                self.model.company_id == self.company_id,
                self.model.is_deleted.is_(False),
            )
            .values(is_deleted=True)
        )
        async with handle_db_errors():
            result = await self.db.execute(stmt)
            await self.db.flush()
            return result.rowcount

    async def soft_delete_chunk(self, chunk_id: uuid.UUID) -> bool:
        """
        Soft-delete a single chunk by ID scoped to tenant.
        """
        chunk = await self.get(chunk_id, include_deleted=False)
        if not chunk:
            return False
        async with handle_db_errors():
            chunk.is_deleted = True
            self.db.add(chunk)
            await self.db.flush()
            return True

    async def delete(self, id: uuid.UUID) -> bool:
        """
        Alias to soft_delete_chunk enforcing TenantRepository deletion contract.
        """
        return await self.soft_delete_chunk(id)

    async def search_similar_chunks(
        self,
        query_vector: Sequence[float],
        top_k: int = 5,
        similarity_threshold: float = 0.65,
        category: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
    ) -> List[Tuple[PolicyChunk, float]]:
        """
        Execute pgvector cosine similarity search with dual-tenant isolation,
        threshold filtering, and deterministic tie-breaking.

        Returns:
            List of (PolicyChunk, similarity_score) tuples ordered by similarity DESC.
        """
        self._validate_vector(query_vector, "query_vector")
        if top_k < 1 or top_k > 50:
            raise ValidationFailedError("Parameter 'top_k' must be between 1 and 50.")
        if similarity_threshold < 0.0 or similarity_threshold > 1.0:
            raise ValidationFailedError(
                "Parameter 'similarity_threshold' must be between 0.0 and 1.0."
            )

        cosine_dist = self.model.embedding.cosine_distance(list(query_vector))
        similarity = (1.0 - cosine_dist).label("similarity_score")

        stmt = (
            select(self.model, similarity)
            .join(PolicyDocument, self.model.document_id == PolicyDocument.id)
            .where(
                self.model.company_id == self.company_id,
                PolicyDocument.company_id == self.company_id,
                self.model.is_deleted.is_(False),
                PolicyDocument.is_deleted.is_(False),
                PolicyDocument.status == PolicyDocumentStatus.INDEXED,
                (1.0 - cosine_dist) >= similarity_threshold,
            )
        )

        if category:
            stmt = stmt.where(PolicyDocument.category == category)
        if document_id:
            stmt = stmt.where(self.model.document_id == document_id)

        stmt = stmt.order_by(
            cosine_dist.asc(),
            func.coalesce(PolicyDocument.indexed_at, PolicyDocument.created_at).desc(),
            self.model.id.asc(),
        ).limit(top_k)

        result = await self.db.execute(stmt)
        rows = result.all()
        return [(row[0], float(row[1])) for row in rows]

    async def search_lexical_chunks(
        self,
        query_text: str,
        top_k: int = 5,
        category: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
    ) -> List[Tuple[PolicyChunk, float]]:
        """
        Bounded PostgreSQL full-text and exact-code lexical fallback search with
        strict dual-tenant isolation, invoked only when dense vector search finds no hits.
        """
        if not query_text or not isinstance(query_text, str) or not query_text.strip():
            return []
        if top_k < 1 or top_k > 50:
            raise ValidationFailedError("Parameter 'top_k' must be between 1 and 50.")

        clean_q = query_text.strip()
        ts_vector = func.to_tsvector("english", self.model.content)
        ts_query = func.plainto_tsquery("english", clean_q)
        rank_expr = func.ts_rank_cd(ts_vector, ts_query)

        # Extract policy codes/acronyms (e.g., POL-402, FMLA, PTO-2026) for exact match
        code_tokens = re.findall(
            r"\b[A-Za-z0-9]+-[A-Za-z0-9-]+\b|\b[A-Z]{2,}[0-9]*\b", clean_q
        )[:5]
        match_predicates = [ts_vector.op("@@")(ts_query)]
        for token in code_tokens:
            escaped = (
                token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            match_predicates.append(
                self.model.content.ilike(f"%{escaped}%", escape="\\")
            )

        stmt = (
            select(self.model, rank_expr.label("lex_rank"))
            .join(PolicyDocument, self.model.document_id == PolicyDocument.id)
            .where(
                self.model.company_id == self.company_id,
                PolicyDocument.company_id == self.company_id,
                self.model.is_deleted.is_(False),
                PolicyDocument.is_deleted.is_(False),
                PolicyDocument.status == PolicyDocumentStatus.INDEXED,
                or_(*match_predicates),
            )
        )

        if category:
            stmt = stmt.where(PolicyDocument.category == category)
        if document_id:
            stmt = stmt.where(self.model.document_id == document_id)

        stmt = stmt.order_by(rank_expr.desc(), self.model.id.asc()).limit(top_k)

        result = await self.db.execute(stmt)
        rows = result.all()
        if not rows:
            return []

        # Deterministic score in [0.65, 0.85] based on query-term coverage & exact code match
        query_terms = {
            t.lower() for t in re.findall(r"[A-Za-z0-9_-]{2,}", clean_q) if len(t) >= 2
        }
        scored: List[Tuple[PolicyChunk, float]] = []
        for chunk, lex_rank in rows:
            content_lower = (chunk.content or "").lower()
            term_hits = (
                sum(1 for t in query_terms if t in content_lower) / len(query_terms)
                if query_terms
                else 0.0
            )
            code_hit = any(tok.lower() in content_lower for tok in code_tokens)
            if term_hits == 0.0 and not code_hit and float(lex_rank or 0.0) <= 0.0:
                continue
            bounded_score = min(
                0.85,
                0.65 + (0.15 * term_hits) + (0.05 if code_hit else 0.0),
            )
            scored.append((chunk, round(bounded_score, 4)))

        scored.sort(key=lambda pair: (-pair[1], str(pair[0].id)))
        return scored[:top_k]
