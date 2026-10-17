"""
TalentForge AI — Context Retrieval Engine (Subphase 4.4)
=========================================================
Authoritative orchestration engine for HR policy context retrieval.
- Normalizes and validates input queries.
- Executes prompt injection defense via PromptGuard.
- Resolves 1024-dimension query vector embeddings via provider-independent ModelRouter.
- Executes pgvector similarity search via PolicyChunkRepository.
- Enforces similarity threshold cutoff (>= 0.65) and bounded top-k (1–50).
- Suppresses near-duplicate chunks from identical documents.
- Enforces strict token-budget limits (default 1500 tokens).
- Builds deterministic, verified Citation objects via CitationEngine.
- Formats structured context with explicit untrusted data markers ([UNTRUSTED DATA]).
- Emits immutable RetrievedContext payload.
"""

from __future__ import annotations

import logging
import math
import uuid
from typing import Dict, List, Optional, Sequence, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import PromptInjectionViolationError, ValidationFailedError
from app.db.models.policy_chunk import PolicyChunk
from app.db.models.policy_document import PolicyDocument
from app.db.repositories.policy import PolicyChunkRepository
from app.services.ai.contracts import BaseAIClient
from app.services.ai.errors import AIDimensionMismatchError
from app.services.ai.orchestrator import AIEngine
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.policy_rag.citation import CitationEngine
from app.services.policy_rag.contracts import (
    RetrievalConfig,
    RetrievedChunk,
    RetrievedContext,
)
from app.services.policy_rag.errors import (
    CitationProvenanceError,
    EmptyQueryError,
    InvalidVectorDimensionError,
    QueryTooLongError,
    RetrievalError,
)

logger = logging.getLogger(__name__)


class PolicyRetrievalEngine:
    """
    Orchestration engine for HR policy context retrieval.
    Coordinates input validation, injection protection, query vector resolution,
    pgvector similarity search, threshold filtering, near-duplicate reduction,
    token budgeting, citation mapping, and structured context string assembly.
    """

    def __init__(
        self,
        ai_client: Optional[BaseAIClient] = None,
        ai_engine: Optional[AIEngine] = None,
        expected_dimensions: Optional[int] = None,
    ) -> None:
        """
        Initialize the retrieval engine. Supports dependency injection of an AI client adapter
        or AIEngine orchestrator for zero-network unit testing and provider flexibility.
        """
        self._ai_client = ai_client
        self._ai_engine = ai_engine or default_ai_engine
        self._expected_dimensions = expected_dimensions

    async def retrieve_context(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        query: str,
        query_vector: Optional[Sequence[float]] = None,
        category: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
        config: Optional[RetrievalConfig] = None,
    ) -> RetrievedContext:
        """
        Execute the complete context retrieval pipeline for a tenant query.

        Workflow:
        1. Validate company_id and query string.
        2. Clean query via TextCleaner.clean_text().
        3. Scan query for prompt injection via PromptGuard.scan_for_injection().
        4. Resolve query vector (1024 floats) via provided vector or AI client.
        5. Execute PolicyChunkRepository.search_similar_chunks().
        6. Filter results against similarity_threshold (default 0.65).
        7. If 0 chunks qualify, return empty RetrievedContext(has_sufficient_evidence=False).
        8. Suppress near-duplicate chunks from identical documents.
        9. Enforce max_context_tokens budget limit.
        10. Build Citation objects via CitationEngine.build_citations().
        11. Construct delimited context string with explicit untrusted data markers.
        12. Return immutable RetrievedContext payload.
        """
        if config is None:
            config = RetrievalConfig()

        if not isinstance(company_id, uuid.UUID):
            raise ValidationFailedError("Parameter 'company_id' must be a valid UUID.")

        # 1. Validate & Normalize Query String
        if not isinstance(query, str) or not query.strip():
            raise EmptyQueryError("Query must be a non-empty string.")

        clean_query = TextCleaner.clean_text(query).strip()
        if len(clean_query) < config.min_query_length:
            raise EmptyQueryError(
                f"Query length ({len(clean_query)}) is below minimum required length ({config.min_query_length})."
            )
        if len(clean_query) > config.max_query_length:
            raise QueryTooLongError(
                f"Query length ({len(clean_query)}) exceeds maximum permitted limit ({config.max_query_length})."
            )

        # 2. Prompt Injection Defense on User Query
        if PromptGuard.scan_injection(clean_query):
            logger.warning(
                "Prompt injection attempt detected in retrieval query: '%s'",
                clean_query,
            )
            raise PromptInjectionViolationError(
                "Potential prompt injection detected in query."
            )

        # 3. Resolve Query Vector (Provided vs Generated via AIEngine)
        vector = await self._resolve_query_vector(
            clean_query, query_vector, company_id=company_id
        )

        # 4. Execute pgvector Similarity Search
        try:
            chunk_repo = PolicyChunkRepository(db, company_id)
            raw_chunks = await chunk_repo.search_similar_chunks(
                query_vector=vector,
                top_k=config.default_top_k,
                similarity_threshold=config.similarity_threshold,
                category=category,
                document_id=document_id,
            )
        except Exception as exc:
            logger.error("pgvector search failed for tenant %s: %s", company_id, exc)
            if isinstance(exc, (ValidationFailedError, RetrievalError)):
                raise
            raise RetrievalError(f"Database vector search failed: {exc}") from exc

        # 5. Handle Empty Results / Insufficient Evidence
        if not raw_chunks:
            return RetrievedContext(
                query=clean_query,
                chunks=[],
                formatted_context="",
                citations=[],
                total_chunks=0,
                total_tokens=0,
                has_sufficient_evidence=False,
                warnings=["No policy chunks met the similarity threshold."],
            )

        # 6. Suppress Near-Duplicates
        deduped_chunks = self._suppress_near_duplicates(
            raw_chunks, threshold=config.near_duplicate_threshold
        )

        # 7. Apply Token Budget Limit
        budgeted_chunks = self._apply_token_budget(
            deduped_chunks, max_tokens=config.max_context_tokens
        )

        if not budgeted_chunks:
            return RetrievedContext(
                query=clean_query,
                chunks=[],
                formatted_context="",
                citations=[],
                total_chunks=0,
                total_tokens=0,
                has_sufficient_evidence=False,
                warnings=["Context token budget excluded all retrieved chunks."],
            )

        # 8. Resolve Document Metadata (Single Batch Query)
        doc_ids = {chunk.document_id for chunk, _ in budgeted_chunks}
        doc_meta_map: Dict[uuid.UUID, Tuple[str, str]] = {}
        if doc_ids:
            stmt = select(
                PolicyDocument.id, PolicyDocument.name, PolicyDocument.category
            ).where(
                PolicyDocument.id.in_(doc_ids),
                PolicyDocument.company_id == company_id,
            )
            doc_rows = (await db.execute(stmt)).all()
            for row in doc_rows:
                doc_meta_map[row[0]] = (str(row[1]), str(row[2]))

        # 9. Build Citations & Verify Provenance
        citations = CitationEngine.build_citations(
            budgeted_chunks, doc_metadata=doc_meta_map
        )
        valid_chunk_ids = {chunk.id for chunk, _ in budgeted_chunks}
        if not CitationEngine.validate_citation_provenance(citations, valid_chunk_ids):
            raise CitationProvenanceError(
                "Citation provenance validation failed for retrieved chunks."
            )

        # 10. Assemble RetrievedChunk Models
        retrieved_chunks: List[RetrievedChunk] = []
        total_tokens = 0

        for (chunk, score), citation in zip(budgeted_chunks, citations):
            doc_name, doc_cat = doc_meta_map.get(
                chunk.document_id, ("Policy Document", "General")
            )
            estimated_tokens = (
                chunk.token_count
                if (chunk.token_count and chunk.token_count > 0)
                else math.ceil(len(chunk.content) / 4.0)
            )
            total_tokens += estimated_tokens

            rc = RetrievedChunk(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_name=doc_name,
                document_category=doc_cat,
                chunk_index=chunk.chunk_index,
                page_number=chunk.page_number,
                section_title=chunk.section_title,
                content=chunk.content,
                similarity_score=max(0.0, min(1.0, float(score))),
                estimated_tokens=estimated_tokens,
                citation=citation,
            )
            retrieved_chunks.append(rc)

        # 11. Construct Formatted Context String
        formatted_context = self._format_context_string(retrieved_chunks)

        warnings: List[str] = []
        if len(raw_chunks) > len(budgeted_chunks):
            pruned_count = len(raw_chunks) - len(budgeted_chunks)
            warnings.append(
                f"{pruned_count} chunk(s) pruned due to near-duplicate suppression or context token budget."
            )

        return RetrievedContext(
            query=clean_query,
            chunks=retrieved_chunks,
            formatted_context=formatted_context,
            citations=citations,
            total_chunks=len(retrieved_chunks),
            total_tokens=total_tokens,
            has_sufficient_evidence=True,
            warnings=warnings,
        )

    async def _resolve_query_vector(
        self,
        query: str,
        query_vector: Optional[Sequence[float]],
        company_id: Optional[uuid.UUID] = None,
    ) -> Sequence[float]:
        """
        Validate caller-provided vector or generate float embedding via AIEngine.
        """
        expected_dim = self._expected_dimensions or getattr(
            settings, "ai_embedding_dimensions", 1024
        )
        if query_vector is not None:
            if not isinstance(query_vector, (list, tuple)):
                raise InvalidVectorDimensionError(
                    "Query vector must be a sequence of floats."
                )
            if len(query_vector) != expected_dim:
                raise InvalidVectorDimensionError(
                    f"Query vector dimension must be exactly {expected_dim}, got {len(query_vector)}."
                )
            for idx, val in enumerate(query_vector):
                if not isinstance(val, (int, float)) or not math.isfinite(val):
                    raise ValidationFailedError(
                        f"Query vector contains non-finite value at index {idx}: {val!r}"
                    )
            return list(query_vector)

        # Route query embedding request through centralized AIEngine abstraction
        effective_company_id = company_id or uuid.UUID(
            "00000000-0000-0000-0000-000000000000"
        )
        try:
            try:
                embed_resp = await self._ai_engine.generate_embeddings(
                    text=query,
                    company_id=effective_company_id,
                    task_type="embedding",
                    client=self._ai_client,
                    input_type="query",
                )
            except TypeError:
                embed_resp = await self._ai_engine.generate_embeddings(
                    text=query,
                    company_id=effective_company_id,
                    task_type="embedding",
                    client=self._ai_client,
                )
            vector = embed_resp.embedding
        except AIDimensionMismatchError as dim_err:
            logger.error("Dimension mismatch in retrieval embedding: %s", dim_err)
            raise InvalidVectorDimensionError(
                f"Generated vector dimension must be exactly {expected_dim}, got {dim_err.actual_dimension}."
            ) from dim_err
        except (InvalidVectorDimensionError, ValidationFailedError):
            raise
        except Exception as exc:
            logger.error("Embedding generation failed via AIEngine: %s", exc)
            raise RetrievalError(f"Embedding generation failed: {exc}") from exc

        if not isinstance(vector, (list, tuple)) or len(vector) != expected_dim:
            dim_got = len(vector) if isinstance(vector, (list, tuple)) else type(vector)
            raise InvalidVectorDimensionError(
                f"Generated vector dimension must be exactly {expected_dim}, got {dim_got}."
            )
        for idx, val in enumerate(vector):
            if not isinstance(val, (int, float)) or not math.isfinite(val):
                raise ValidationFailedError(
                    f"Generated vector contains non-finite value at index {idx}: {val!r}"
                )

        return list(vector)

    def _suppress_near_duplicates(
        self,
        chunks: Sequence[Tuple[PolicyChunk, float]],
        threshold: float = 0.95,
    ) -> List[Tuple[PolicyChunk, float]]:
        """
        Deduplicate chunks from the same document that exhibit near-identical text content.
        """
        if len(chunks) <= 1:
            return list(chunks)

        accepted: List[Tuple[PolicyChunk, float]] = []
        for candidate_chunk, candidate_score in chunks:
            candidate_words = set(candidate_chunk.content.lower().split())
            is_duplicate = False

            for accepted_chunk, _ in accepted:
                if candidate_chunk.document_id == accepted_chunk.document_id:
                    accepted_words = set(accepted_chunk.content.lower().split())
                    if candidate_words and accepted_words:
                        intersection = len(candidate_words.intersection(accepted_words))
                        union = len(candidate_words.union(accepted_words))
                        similarity = (
                            float(intersection) / float(union) if union > 0 else 0.0
                        )
                        if similarity >= threshold:
                            is_duplicate = True
                            break

            if not is_duplicate:
                accepted.append((candidate_chunk, candidate_score))

        return accepted

    def _apply_token_budget(
        self,
        chunks: Sequence[Tuple[PolicyChunk, float]],
        max_tokens: int = 1500,
    ) -> List[Tuple[PolicyChunk, float]]:
        """
        Select highest-ranked chunks while keeping total accumulated tokens within max_tokens.
        """
        budgeted: List[Tuple[PolicyChunk, float]] = []
        accumulated_tokens = 0

        for chunk, score in chunks:
            chunk_tokens = (
                chunk.token_count
                if (chunk.token_count and chunk.token_count > 0)
                else math.ceil(len(chunk.content) / 4.0)
            )
            # Accept chunk if it fits in budget or if it is the very first chunk
            if accumulated_tokens + chunk_tokens <= max_tokens or not budgeted:
                budgeted.append((chunk, score))
                accumulated_tokens += chunk_tokens
            else:
                break

        return budgeted

    def _format_context_string(
        self,
        retrieved_chunks: Sequence[RetrievedChunk],
    ) -> str:
        """
        Assemble the structured context string formatted with clear safety delimiters:
        [CONTEXT START]
        --- Document: {doc_name}, Page: {page}, Section: {section}, Citation: [{idx}] ---
        [UNTRUSTED DATA]
        {chunk_content}
        [/UNTRUSTED DATA]
        --- End Chunk ---
        [CONTEXT END]
        """
        if not retrieved_chunks:
            return ""

        parts: List[str] = ["[CONTEXT START]"]
        for rc in retrieved_chunks:
            header_parts = [f"Document: {rc.document_name}"]
            if rc.page_number is not None:
                header_parts.append(f"Page: {rc.page_number}")
            if rc.section_title:
                header_parts.append(f"Section: {rc.section_title}")
            header_parts.append(f"Citation: [{rc.citation.citation_index}]")
            header = ", ".join(header_parts)

            parts.append(f"--- {header} ---")
            parts.append("[UNTRUSTED DATA]")
            parts.append(rc.content.strip())
            parts.append("[/UNTRUSTED DATA]")
            parts.append("--- End Chunk ---")

        parts.append("[CONTEXT END]")
        return "\n".join(parts)
