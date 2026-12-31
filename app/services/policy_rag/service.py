"""
TalentForge AI — Grounded Policy Chatbot Service (Subphase 4.5)
===============================================================
Authoritative domain service orchestrating grounded HR policy question answering.
- Enforces strict API-call minimization and deterministic cost protection.
- Checks repeatable tenant query cache in AICacheRepository before retrieval.
- Retrieves context via PolicyRetrievalEngine (pgvector cosine search, >= 0.65 cutoff).
- Executes Local Safe Refusal without calling any reasoning LLM when evidence is insufficient.
- Employs strict untrusted data boundaries ([UNTRUSTED DATA]) in prompt assembly.
- Invokes exactly ONE policy-reasoning model call via AIEngine with task alias 'policy_reasoning'.
- Validates structured output via AIStructuredValidator against PolicyReasoningOutput.
- Validates citation provenance against physical chunks to eliminate hallucinated sources.
- Calibrates output confidence bounded by evidence similarity (C_final = min(C_model, S_max)).
- Persists only valid, non-refusal repeatable answers in AICacheRepository with tenant scoping.
- Zero direct provider SDK imports or hardcoded model IDs in service business logic.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, BinaryIO, Dict, List, Optional, Sequence, Set, Tuple, Union

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    ForeignKeyViolationError,
    NotFoundError,
    PromptInjectionViolationError,
    RecordAlreadyExistsError,
    TalentForgeError,
    ValidationFailedError,
)
from app.db.models.audit_log import AuditLog
from app.db.models.policy_document import PolicyDocument, PolicyDocumentStatus
from app.db.repositories.ai_cache import AICacheRepository
from app.db.repositories.ai_history import AIHistoryRepository
from app.db.repositories.audit import AuditRepository, record_security_audit_event
from app.db.repositories.policy import (
    PolicyChunkRepository,
    PolicyDocumentRepository,
)
from app.services.ai.contracts import BaseAIClient
from app.services.ai.model_router import model_router
from app.services.ai.orchestrator import (
    AIEngine,
    EngineResult,
    ExecutionMode,
)
from app.services.ai.orchestrator import ai_engine as default_ai_engine
from app.services.ai.preprocessing.cleaner import TextCleaner
from app.services.ai.prompts.guard import PromptGuard
from app.services.ai.validation.contracts import ValidationStatus
from app.services.policy_rag.chunker import PolicyChunker
from app.services.policy_rag.citation import CitationEngine
from app.services.policy_rag.contracts import (
    PolicyChatCitation,
    PolicyChatResponse,
    RefusalReason,
    RetrievalConfig,
    RetrievedContext,
    SupportedDocumentType,
)
from app.services.policy_rag.errors import (
    EmptyQueryError,
    FabricatedCitationError,
    MalformedPolicyResponseError,
    PolicyRAGServiceError,
    QueryTooLongError,
    UnextractableTextError,
)
from app.services.policy_rag.parser import DocumentParserFacade
from app.services.policy_rag.retrieval import PolicyRetrievalEngine

logger = logging.getLogger(__name__)


async def _record_audit_safe(
    db: AsyncSession,
    company_id: uuid.UUID,
    payload: Dict[str, Any],
) -> None:
    """Persist an AuditLog entry inside a savepoint with user_id=None FK fallback."""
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
                    "AuditLog fallback write failed: %s",
                    type(fallback_err).__name__,
                )
    except Exception as audit_err:
        logger.warning("AuditLog write failed: %s", audit_err)


def _sanitize_audit_query(query: str) -> str:
    """Redact potential credentials or contact PII in logged queries while preserving HR reviewability."""
    sanitized = re.sub(r"nvapi-[A-Za-z0-9_\-]+", "nvapi-[REDACTED]", query)
    sanitized = re.sub(r"sk-[A-Za-z0-9_\-]+", "sk-[REDACTED]", sanitized)
    sanitized = re.sub(
        r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
        "[REDACTED_EMAIL]",
        sanitized,
    )
    sanitized = re.sub(
        r"\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b", "[REDACTED_PHONE]", sanitized
    )
    return sanitized[:255]


class PolicyRAGService:
    """
    Production domain orchestrator for grounded HR policy chatbot Q&A.
    """

    # Safe refusal standard text
    SAFE_REFUSAL_MESSAGE: str = (
        "This information was not found in the uploaded policies. Please contact HR directly."
    )

    # Keywords indicating model self-reported inability to find answer in context
    _REFUSAL_INDICATORS: Set[str] = {
        "contact hr",
        "contact human resources",
        "not found in the uploaded",
        "not mentioned in the provided",
        "not found in the provided",
        "cannot find",
        "unable to find",
        "not specified in the context",
        "no information provided",
    }

    def __init__(
        self,
        ai_engine: Optional[AIEngine] = None,
        retrieval_engine: Optional[PolicyRetrievalEngine] = None,
        ai_client: Optional[BaseAIClient] = None,
    ) -> None:
        """
        Initialize the PolicyRAGService with injectable dependencies for testing.
        """
        self._ai_engine: AIEngine = ai_engine or default_ai_engine
        self._ai_client: Optional[BaseAIClient] = ai_client
        self._retrieval_engine: PolicyRetrievalEngine = (
            retrieval_engine or PolicyRetrievalEngine(ai_client=self._ai_client)
        )

    async def answer_question(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        query: str,
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
        category: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
        query_vector: Optional[Sequence[float]] = None,
        bypass_cache: bool = False,
        config: Optional[RetrievalConfig] = None,
    ) -> PolicyChatResponse:
        """
        Coordinate the 13-step grounded policy question answering workflow.

        Decision Order:
        1. Validate request (company_id, query type).
        2. Normalize & clean question (TextCleaner).
        3. Prompt-injection check (PromptGuard fail-closed).
        4. Resolve tenant context & routing model identity.
        5. Check repeatable query cache BEFORE any external AI/retrieval call.
        6. Retrieve evidence via PolicyRetrievalEngine (pgvector cosine search).
        7. Insufficient-evidence decision: Safe refusal if score < 0.65 (0 reasoning calls).
        8. Assemble minimal grounded prompt with untrusted data markers ([UNTRUSTED DATA]).
        9. Call exactly ONE policy_reasoning model through AIEngine.
        10. Validate structured JSON output via AIStructuredValidator.
        11. Validate citation provenance against physically retrieved chunk UUIDs.
        12. Calibrate confidence bounded by evidence (C_final = min(C_model, S_max)).
        13. Cache valid repeatable response & return PolicyChatResponse.
        """
        start_time = time.perf_counter()
        cfg = config or RetrievalConfig()

        # ─── 1. Validate Request ─────────────────────────────────────────────
        if not isinstance(company_id, uuid.UUID):
            raise ValidationFailedError("Parameter 'company_id' must be a valid UUID.")

        if not isinstance(query, str) or not query.strip():
            raise EmptyQueryError("Query must be a non-empty string.")

        # ─── 2. Normalize & Clean Question ───────────────────────────────────
        clean_query = TextCleaner.clean_text(query).strip()
        if len(clean_query) < cfg.min_query_length:
            raise EmptyQueryError(
                f"Query length ({len(clean_query)}) is below minimum required length ({cfg.min_query_length})."
            )
        if len(clean_query) > cfg.max_query_length:
            raise QueryTooLongError(
                f"Query length ({len(clean_query)}) exceeds maximum allowed limit ({cfg.max_query_length})."
            )

        # ─── 3. Prompt-Injection Check ───────────────────────────────────────
        if PromptGuard.scan_injection(clean_query):
            logger.warning(
                "Prompt injection attempt blocked for tenant %s: '%s'",
                company_id,
                clean_query[:50],
            )
            # Persist durable + savepoint audit log event
            await record_security_audit_event(
                db,
                company_id,
                {
                    "user_id": user_id,
                    "module": "policy_rag",
                    "action": "PROMPT_INJECTION_BLOCKED",
                    "entity_type": "policy_question",
                    "entity_id": "policy_reasoning",
                    "metadata_json": {
                        "query_snippet": _sanitize_audit_query(clean_query)[:50],
                        "reason": "PROMPT_INJECTION_DETECTED",
                    },
                },
            )

            raise PromptInjectionViolationError(
                "Potential prompt injection detected in query."
            )

        # ─── 4. Resolve Model & Routing Identity ─────────────────────────────
        alias, model_id, provider_config = model_router.resolve_route(
            "policy_reasoning"
        )

        # ─── 5. Check Repeatable Query Cache (BEFORE any external AI call) ───
        doc_repo = PolicyDocumentRepository(db, company_id)
        corpus_version = await doc_repo.get_corpus_version()
        cache_key = self._build_query_cache_key(
            company_id=company_id,
            task_type="policy_reasoning",
            model_id=model_id,
            clean_query=clean_query,
            category=category,
            document_id=document_id,
            corpus_version=corpus_version,
            query_vector=query_vector,
        )

        if not bypass_cache:
            cached_resp = await self._check_query_cache(
                db=db,
                company_id=company_id,
                cache_key=cache_key,
                query=clean_query,
                start_time=start_time,
                user_id=user_id,
                request_id=request_id,
                model_id=model_id,
                provider_name=provider_config.provider_name,
            )
            if cached_resp is not None:
                return cached_resp

        # ─── 6. Retrieve Evidence via Subphase 4.4 Engine ────────────────────
        try:
            retrieved_context: RetrievedContext = (
                await self._retrieval_engine.retrieve_context(
                    db=db,
                    company_id=company_id,
                    query=clean_query,
                    query_vector=query_vector,
                    category=category,
                    document_id=document_id,
                    config=cfg,
                )
            )
        except (TalentForgeError, ValidationFailedError):
            raise
        except Exception as exc:
            logger.error("Context retrieval failed for tenant %s: %s", company_id, exc)
            raise PolicyRAGServiceError(f"Context retrieval failed: {exc}") from exc

        # ─── 7. Insufficient-Evidence Decision (Safe Refusal Without LLM) ────
        if (
            not retrieved_context.has_sufficient_evidence
            or not retrieved_context.chunks
        ):
            elapsed_ms = (time.perf_counter() - start_time) * 1000.0
            await self._record_unanswered_audit_log(
                db=db,
                company_id=company_id,
                query=clean_query,
                refusal_reason=RefusalReason.INSUFFICIENT_SIMILARITY,
                user_id=user_id,
            )
            return self._build_safe_refusal_response(
                query=clean_query,
                reason=RefusalReason.INSUFFICIENT_SIMILARITY,
                latency_ms=elapsed_ms,
                warnings=retrieved_context.warnings
                or ["No policy chunks satisfied similarity threshold cutoff."],
            )

        # ─── 8. Build Minimal Grounded Prompt with Delimited Context ─────────
        clean_context = retrieved_context.formatted_context.strip()
        # Strip outer [CONTEXT START] and [CONTEXT END] tags if present to prevent redundant nesting
        if clean_context.startswith("[CONTEXT START]\n"):
            clean_context = clean_context[len("[CONTEXT START]\n") :]
        if clean_context.endswith("\n[CONTEXT END]"):
            clean_context = clean_context[: -len("\n[CONTEXT END]")]

        prompt_vars = {
            "query": clean_query,
            "context": clean_context,
        }

        # ─── 9. Call Exactly ONE Policy-Reasoning Model via AIEngine ─────────
        try:
            engine_result: EngineResult = await self._ai_engine.execute(
                db=db,
                company_id=company_id,
                task_type="policy_reasoning",
                module="policy_rag",
                prompt_variables=prompt_vars,
                user_id=user_id,
                request_id=request_id,
                bypass_cache=bypass_cache,
            )
        except Exception as exc:
            logger.error("AIEngine execution failed for policy_reasoning: %s", exc)
            if isinstance(exc, (TalentForgeError, ValidationFailedError)):
                raise
            raise PolicyRAGServiceError(f"AI policy reasoning failed: {exc}") from exc

        # ─── 10. Validate Structured JSON Output ─────────────────────────────
        if (
            engine_result.structured_result is not None
            and engine_result.structured_result.validation_status
            == ValidationStatus.INVALID_FAILED
        ) or engine_result.validated_data is None:
            logger.warning(
                "Policy reasoning generated invalid structured output for tenant %s.",
                company_id,
            )
            raise MalformedPolicyResponseError(
                "AI policy reasoning returned an invalid or unparseable structured response."
            )

        validated_data = engine_result.validated_data
        raw_answer = str(getattr(validated_data, "answer", "")).strip()
        if not raw_answer:
            raise MalformedPolicyResponseError(
                "AI policy reasoning returned an empty answer."
            )

        model_confidence = float(getattr(validated_data, "confidence_score", 0.0))
        llm_citations = list(getattr(validated_data, "citations", []))
        requires_hr_review = bool(getattr(validated_data, "requires_hr_review", False))

        # ─── 11. Validate Citations Against Actual Retrieved Provenance ──────
        mapped_citations, has_forgery, cit_warnings = self._verify_and_map_citations(
            llm_citations=llm_citations,
            retrieved_context=retrieved_context,
        )

        warning_messages = list(retrieved_context.warnings) + cit_warnings

        if has_forgery:
            requires_hr_review = True
            logger.warning(
                "Model generated unverified citation references that violated provenance."
            )

        # If model provided citations but none were valid retrieved chunks, flag review and damp
        if llm_citations and not mapped_citations:
            logger.warning(
                "All model-provided citations were unverified. Dampening confidence."
            )
            requires_hr_review = True
            model_confidence = 0.0

        # ─── 12. Calibrate Confidence Bounded by Evidence ────────────────────
        calibrated_confidence = self._calibrate_confidence(
            model_confidence=model_confidence,
            citations=mapped_citations,
            retrieved_context=retrieved_context,
        )

        if calibrated_confidence < 0.65:
            requires_hr_review = True

        # Check if the generated answer itself indicates refusal
        is_unanswered = self._is_refusal_answer(raw_answer)
        if is_unanswered:
            requires_hr_review = True
            await self._record_unanswered_audit_log(
                db=db,
                company_id=company_id,
                query=clean_query,
                refusal_reason=RefusalReason.UNSUPPORTED_QUERY,
                user_id=user_id,
            )

        elapsed_ms = (time.perf_counter() - start_time) * 1000.0

        response = PolicyChatResponse(
            query=clean_query,
            answer=raw_answer,
            confidence_score=calibrated_confidence,
            citations=mapped_citations,
            needs_hr_review=requires_hr_review,
            unanswered=is_unanswered,
            execution_mode=engine_result.execution_mode.value,
            model_used=engine_result.model_used,
            prompt_tokens=engine_result.prompt_tokens,
            completion_tokens=engine_result.completion_tokens,
            total_tokens=engine_result.total_tokens,
            latency_ms=elapsed_ms,
            cached=False,
            refusal_reason=(RefusalReason.UNSUPPORTED_QUERY if is_unanswered else None),
            warning_messages=warning_messages,
        )

        # ─── 13. Cache Valid Repeatable Answer in AICacheRepository ──────────
        # CRITICAL SAFETY INVARIANT: Only cache valid, non-refusal, non-forged answers!
        if (
            not is_unanswered
            and not has_forgery
            and calibrated_confidence >= 0.65
            and engine_result.structured_result is not None
            and engine_result.structured_result.validation_status
            == ValidationStatus.VALID
        ):
            await self._save_query_cache(
                db=db,
                company_id=company_id,
                cache_key=cache_key,
                prompt_hash=hashlib.sha256(clean_query.encode("utf-8")).hexdigest(),
                model_id=engine_result.model_used,
                provider_name=engine_result.provider,
                response=response,
                token_count=engine_result.completion_tokens,
            )

        return response

    def _build_query_cache_key(
        self,
        company_id: uuid.UUID,
        task_type: str,
        model_id: str,
        clean_query: str,
        category: Optional[str] = None,
        document_id: Optional[uuid.UUID] = None,
        corpus_version: str = "default",
        query_vector: Optional[Sequence[float]] = None,
    ) -> str:
        """
        Generate a deterministic SHA-256 cache key enforcing tenant isolation,
        task routing, model mapping, category filtering, corpus version, vector scope,
        and canonical query.
        """
        category_str = category.strip().lower() if category else "all"
        doc_id_str = str(document_id) if document_id else "all"
        canonical_query = " ".join(clean_query.strip().lower().split())
        if query_vector is None:
            vector_scope = "auto"
        else:
            vec_serialized = ",".join(
                repr(float(v)) if isinstance(v, (int, float)) else repr(v)
                for v in query_vector
            )
            vector_scope = hashlib.sha256(vec_serialized.encode("utf-8")).hexdigest()
        raw = (
            f"{company_id}::{task_type}::{model_id}::{category_str}::"
            f"{doc_id_str}::{corpus_version}::{vector_scope}::{canonical_query}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    async def _check_query_cache(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        cache_key: str,
        query: str,
        start_time: float,
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
        model_id: Optional[str] = None,
        provider_name: Optional[str] = None,
    ) -> Optional[PolicyChatResponse]:
        """
        Check AICacheRepository for an existing active cached response.
        If found, logs CACHE_HIT telemetry to AIHistoryRepository and returns response.
        """
        try:
            cache_repo = AICacheRepository(db, company_id)
            cache_entry = await cache_repo.get_active_cache(cache_key)
            if cache_entry and cache_entry.response_text:
                data = json.loads(cache_entry.response_text)
                elapsed_ms = (time.perf_counter() - start_time) * 1000.0

                data["cached"] = True
                data["execution_mode"] = ExecutionMode.CACHE_HIT.value
                data["latency_ms"] = elapsed_ms
                data["total_tokens"] = 0
                data["prompt_tokens"] = 0
                data["completion_tokens"] = 0

                # Log CACHE_HIT telemetry to AIHistoryRepository inside savepoint
                hist_payload: Dict[str, Any] = {
                    "user_id": user_id,
                    "request_id": request_id,
                    "module": "policy_rag",
                    "task_type": "policy_reasoning",
                    "provider": provider_name or cache_entry.provider,
                    "model_used": model_id or cache_entry.model_used,
                    "prompt_template_name": "policy_reasoning_query_cache",
                    "prompt_hash": cache_entry.prompt_hash,
                    "input_summary": f"Query: {_sanitize_audit_query(query)[:50]}",
                    "input_metadata_json": {
                        "cache_key": cache_key,
                        "execution_mode": "CACHE_HIT",
                    },
                    "response_text": data.get("answer", ""),
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "latency_ms": max(0, int(round(elapsed_ms))),
                    "estimated_cost": Decimal("0.000000"),
                    "cache_hit": True,
                }
                try:
                    async with db.begin_nested():
                        await AIHistoryRepository(db, company_id).create(hist_payload)
                except ForeignKeyViolationError:
                    if user_id is not None:
                        try:
                            async with db.begin_nested():
                                fallback_hist = dict(hist_payload)
                                fallback_hist["user_id"] = None
                                await AIHistoryRepository(db, company_id).create(
                                    fallback_hist
                                )
                        except Exception as fallback_err:
                            logger.warning(
                                "Cache-hit AIHistory fallback write failed: %s",
                                type(fallback_err).__name__,
                            )
                except Exception as hist_err:
                    logger.warning(
                        "Failed to persist cache hit telemetry: %s", hist_err
                    )

                return PolicyChatResponse.model_validate(data)
        except Exception as err:
            logger.warning(
                "Query cache check failed for key %s: %s", cache_key[:8], err
            )
        return None

    def _build_safe_refusal_response(
        self,
        query: str,
        reason: RefusalReason = RefusalReason.INSUFFICIENT_SIMILARITY,
        latency_ms: float = 0.0,
        warnings: Optional[List[str]] = None,
    ) -> PolicyChatResponse:
        """
        Construct a deterministic safe refusal response without calling an external reasoning model.
        """
        return PolicyChatResponse(
            query=query,
            answer=self.SAFE_REFUSAL_MESSAGE,
            confidence_score=0.0,
            citations=[],
            needs_hr_review=True,
            unanswered=True,
            execution_mode="LOCAL_REFUSAL",
            model_used=None,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            latency_ms=latency_ms,
            cached=False,
            refusal_reason=reason,
            warning_messages=warnings
            or ["Inquiry terminated locally: insufficient policy evidence."],
        )

    def _verify_and_map_citations(
        self,
        llm_citations: Sequence[str],
        retrieved_context: RetrievedContext,
    ) -> Tuple[List[PolicyChatCitation], bool, List[str]]:
        """
        Inspect citations produced by the reasoning model and verify that every citation
        corresponds to an accepted physical chunk in retrieved_context.
        """
        valid_retrieved_map: Dict[int, Any] = {
            c.citation_index: c for c in retrieved_context.citations
        }
        valid_chunk_ids: Set[uuid.UUID] = {
            rc.chunk_id for rc in retrieved_context.chunks
        }

        # Verify provenance of underlying retrieved citations
        if not CitationEngine.validate_citation_provenance(
            retrieved_context.citations, valid_chunk_ids
        ):
            raise FabricatedCitationError(
                "Retrieved context failed internal provenance verification."
            )

        mapped_citations: List[PolicyChatCitation] = []
        warnings: List[str] = []
        has_forgery = False

        for cit_str in llm_citations:
            idx = self._extract_citation_index(str(cit_str))
            if idx is not None and idx in valid_retrieved_map:
                ret_cit = valid_retrieved_map[idx]
                citation_obj = PolicyChatCitation(
                    citation_index=ret_cit.citation_index,
                    document_id=ret_cit.source.document_id,
                    document_name=ret_cit.source.document_name,
                    document_category=ret_cit.source.document_category,
                    chunk_id=ret_cit.source.chunk_id,
                    chunk_index=ret_cit.source.chunk_index,
                    page_number=ret_cit.source.page_number,
                    section_title=ret_cit.source.section_title,
                    similarity_score=ret_cit.similarity_score,
                    citation_reference=ret_cit.citation_reference,
                    content_preview=ret_cit.content_preview,
                )
                mapped_citations.append(citation_obj)
            else:
                has_forgery = True
                warnings.append(
                    f"Model cited unverified reference '{cit_str}' which was excluded."
                )

        # Deduplicate citations by chunk_id while preserving order
        seen_chunks: Set[uuid.UUID] = set()
        deduped_citations: List[PolicyChatCitation] = []
        for cit in mapped_citations:
            if cit.chunk_id not in seen_chunks:
                seen_chunks.add(cit.chunk_id)
                deduped_citations.append(cit)

        # Re-number citation indices sequentially if deduplication shifted positions
        final_citations: List[PolicyChatCitation] = []
        for seq_idx, cit in enumerate(deduped_citations, start=1):
            if cit.citation_index != seq_idx:
                final_citations.append(
                    PolicyChatCitation(
                        citation_index=seq_idx,
                        document_id=cit.document_id,
                        document_name=cit.document_name,
                        document_category=cit.document_category,
                        chunk_id=cit.chunk_id,
                        chunk_index=cit.chunk_index,
                        page_number=cit.page_number,
                        section_title=cit.section_title,
                        similarity_score=cit.similarity_score,
                        citation_reference=cit.citation_reference,
                        content_preview=cit.content_preview,
                    )
                )
            else:
                final_citations.append(cit)

        return final_citations, has_forgery, warnings

    def _calibrate_confidence(
        self,
        model_confidence: float,
        citations: Sequence[PolicyChatCitation],
        retrieved_context: RetrievedContext,
    ) -> float:
        """
        Calibrate output confidence bounded by physical evidence similarity:
        C_final = min(C_model, S_max).
        """
        if not math.isfinite(model_confidence):
            model_confidence = 0.0

        clamped_model = max(0.0, min(1.0, float(model_confidence)))

        if (
            not retrieved_context.chunks
            or not retrieved_context.has_sufficient_evidence
        ):
            return 0.0

        if citations:
            s_max = max(c.similarity_score for c in citations)
        else:
            s_max = max(rc.similarity_score for rc in retrieved_context.chunks)

        bounded = min(clamped_model, s_max)
        return max(0.0, min(1.0, round(bounded, 4)))

    def _is_refusal_answer(self, answer_text: str) -> bool:
        """
        Inspect generated answer text to detect refusal or lack of information in policies.
        """
        lower = answer_text.lower()
        return any(indicator in lower for indicator in self._REFUSAL_INDICATORS)

    def _extract_citation_index(self, cit_str: str) -> Optional[int]:
        """
        Extract numeric citation index from a citation string (e.g. '[1]', '1', '[2] Policy', '2026 Policy [2]').
        """
        bracket_match = re.search(r"\[(\d+)\]", cit_str)
        if bracket_match:
            try:
                return int(bracket_match.group(1))
            except ValueError:
                return None
        leading_match = re.match(r"^\s*(\d+)\b", cit_str)
        if leading_match:
            try:
                return int(leading_match.group(1))
            except ValueError:
                return None
        return None

    async def _save_query_cache(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        cache_key: str,
        prompt_hash: str,
        model_id: str,
        provider_name: str,
        response: PolicyChatResponse,
        token_count: int,
    ) -> None:
        """
        Persist valid repeatable answer in AICacheRepository inside savepoint.
        """
        try:
            async with db.begin_nested():
                cache_repo = AICacheRepository(db, company_id)
                expires_at = datetime.now(timezone.utc) + timedelta(
                    hours=settings.cache_ttl_hours
                )
                payload_json = response.model_dump_json()
                await cache_repo.upsert_cache(
                    cache_key=cache_key,
                    prompt_hash=prompt_hash,
                    task_type="policy_reasoning",
                    provider=provider_name,
                    model_used=model_id,
                    response_text=payload_json,
                    expires_at=expires_at,
                    token_count=token_count,
                )
        except Exception as write_err:
            logger.warning(
                "Query cache write failed for key %s: %s", cache_key[:8], write_err
            )

    async def _record_unanswered_audit_log(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        query: str,
        refusal_reason: Optional[RefusalReason] = None,
        user_id: Optional[uuid.UUID] = None,
    ) -> None:
        """
        Record an append-only compliance audit trail entry when a question cannot be answered.
        """
        await _record_audit_safe(
            db,
            company_id,
            {
                "user_id": user_id,
                "module": "policy_rag",
                "action": "unanswered_policy_question",
                "entity_type": "policy_query",
                "entity_id": None,
                "metadata_json": {
                    "query": _sanitize_audit_query(query),
                    "refusal_reason": (
                        refusal_reason.value
                        if refusal_reason
                        else "insufficient_evidence"
                    ),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            },
        )

    async def ingest_document(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        file_input: Union[bytes, BinaryIO],
        filename: str,
        declared_mime: Optional[str] = None,
        category: Optional[str] = None,
        description: Optional[str] = None,
        user_id: Optional[uuid.UUID] = None,
    ) -> PolicyDocument:
        """
        End-to-end policy document ingestion pipeline:
        1. Validate & extract document text safely in memory.
        2. Segment text into citation-ready semantic chunks.
        3. Check active document uniqueness for tenant.
        4. Generate 1024-dimension vector embeddings via generic adapter.
        5. Persist PolicyDocument and bulk insert chunks in database.
        """
        # 1. Parse and extract in memory
        extracted_doc = DocumentParserFacade.parse_document(
            file_input=file_input,
            filename=filename,
            declared_mime=declared_mime,
        )

        doc_repo = PolicyDocumentRepository(db, company_id)
        chunk_repo = PolicyChunkRepository(db, company_id)

        # 2. Check active hash uniqueness for tenant
        existing_by_hash = await doc_repo.get_by_hash(
            extracted_doc.file_hash, include_deleted=False
        )
        if existing_by_hash:
            raise RecordAlreadyExistsError(
                f"A policy document with identical content already exists: '{existing_by_hash.name}'."
            )

        # Check active name uniqueness for tenant
        existing_by_name = await doc_repo.get_by_name(
            extracted_doc.safe_filename, include_deleted=False
        )
        if existing_by_name:
            raise RecordAlreadyExistsError(
                f"A policy document named '{extracted_doc.safe_filename}' already exists for this organization."
            )

        # 3. Chunk document
        chunk_result = PolicyChunker.chunk_document(extracted_doc)
        if not chunk_result.chunks:
            raise UnextractableTextError(
                f"No extractable text chunks could be generated from '{extracted_doc.safe_filename}'."
            )

        # 3b. Quarantine prompt-injection payloads at ingestion BEFORE embedding or DB persistence
        if PromptGuard.scan_injection(extracted_doc.full_cleaned_text):
            await record_security_audit_event(
                db,
                company_id,
                {
                    "user_id": user_id,
                    "module": "policy_rag",
                    "action": "PROMPT_INJECTION_BLOCKED",
                    "entity_type": "policy_document",
                    "entity_id": extracted_doc.safe_filename[:100],
                    "metadata_json": {
                        "filename": extracted_doc.safe_filename,
                        "reason": "INGESTION_PROMPT_INJECTION_DETECTED",
                    },
                },
            )
            raise PromptInjectionViolationError(
                "Uploaded policy document contains disallowed instruction-override patterns and was quarantined."
            )
        for ch in chunk_result.chunks:
            section_text = ch.source_metadata.section_title or ""
            if PromptGuard.scan_injection(ch.content) or (
                section_text and PromptGuard.scan_injection(section_text)
            ):
                await record_security_audit_event(
                    db,
                    company_id,
                    {
                        "user_id": user_id,
                        "module": "policy_rag",
                        "action": "PROMPT_INJECTION_BLOCKED",
                        "entity_type": "policy_document",
                        "entity_id": extracted_doc.safe_filename[:100],
                        "metadata_json": {
                            "filename": extracted_doc.safe_filename,
                            "chunk_index": ch.chunk_index,
                            "reason": "INGESTION_CHUNK_INJECTION_DETECTED",
                        },
                    },
                )
                raise PromptInjectionViolationError(
                    "Uploaded policy document contains disallowed instruction-override patterns and was quarantined."
                )

        # 4. Create document record with UPLOADED status
        mime_type = (
            "application/pdf"
            if extracted_doc.document_type == SupportedDocumentType.PDF
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        doc = await doc_repo.create(
            {
                "name": extracted_doc.safe_filename,
                "file_name": extracted_doc.safe_filename,
                "file_size": extracted_doc.file_size_bytes,
                "mime_type": mime_type,
                "document_hash": extracted_doc.file_hash,
                "category": (
                    category.strip() if category and category.strip() else "General"
                ),
                "description": (
                    description.strip() if description and description.strip() else None
                ),
                "status": PolicyDocumentStatus.UPLOADED,
                "chunk_count": len(chunk_result.chunks),
                "created_by": user_id,
                "updated_by": user_id,
                "is_deleted": False,
            }
        )

        # 5. Generate embeddings for all chunks via AIEngine (single-flight and tenant-scoped)
        chunks_data: List[Dict[str, Any]] = []

        try:
            for ch in chunk_result.chunks:
                try:
                    embed_resp = await self._ai_engine.generate_embeddings(
                        text=ch.content,
                        company_id=company_id,
                        task_type="embedding",
                        client=self._ai_client,
                        input_type="passage",
                        dimensions=settings.ai_embedding_dimensions,
                    )
                except TypeError:
                    try:
                        embed_resp = await self._ai_engine.generate_embeddings(
                            text=ch.content,
                            company_id=company_id,
                            task_type="embedding",
                            client=self._ai_client,
                            input_type="passage",
                        )
                    except TypeError:
                        embed_resp = await self._ai_engine.generate_embeddings(
                            text=ch.content,
                            company_id=company_id,
                            task_type="embedding",
                            client=self._ai_client,
                        )
                chunks_data.append(
                    {
                        "chunk_index": ch.chunk_index,
                        "section_title": ch.source_metadata.section_title,
                        "page_number": ch.source_metadata.page_number,
                        "token_count": ch.estimated_token_count,
                        "content": ch.content,
                        "embedding": embed_resp.embedding,
                        "metadata_json": {
                            "document_name": extracted_doc.safe_filename,
                            "category": category or "General",
                            "safe_filename": extracted_doc.safe_filename,
                            "embedding_model": getattr(embed_resp, "model_id", None)
                            or settings.ai_embedding_model,
                            "embedding_dimensions": settings.ai_embedding_dimensions,
                        },
                    }
                )

            # 6. Bulk insert chunks
            await chunk_repo.bulk_create_chunks(
                document_id=doc.id,
                chunks_data=chunks_data,
            )

            # 7. Update status to INDEXED
            doc = await doc_repo.update_status(
                document_id=doc.id,
                status=PolicyDocumentStatus.INDEXED,
                chunk_count=len(chunks_data),
                indexed_at=datetime.now(timezone.utc),
            )
            # 8. Invalidate stale tenant policy_reasoning cache entries
            await AICacheRepository(db, company_id).invalidate_task_cache(
                "policy_reasoning"
            )
            return doc

        except Exception as exc:
            logger.error("Failed to index policy chunks for doc %s: %s", doc.id, exc)
            try:
                await doc_repo.update_status(
                    document_id=doc.id,
                    status=PolicyDocumentStatus.FAILED,
                    error_message=str(exc)[:500],
                )
            except Exception:
                pass
            raise

    async def list_documents(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
        category: Optional[str] = None,
        status: Optional[Union[PolicyDocumentStatus, str]] = None,
    ) -> Tuple[List[PolicyDocument], int]:
        """
        List active policy documents for a tenant with pagination and filtering.
        """
        doc_repo = PolicyDocumentRepository(db, company_id)
        filters: Dict[str, Any] = {}
        if category:
            filters["category"] = category
        if status is not None:
            if isinstance(status, PolicyDocumentStatus):
                filters["status"] = status
            else:
                try:
                    filters["status"] = PolicyDocumentStatus(
                        str(status).strip().lower()
                    )
                except ValueError as exc:
                    raise ValidationFailedError(
                        f"Invalid policy document status filter: '{status}'."
                    ) from exc

        docs = await doc_repo.list(
            skip=skip,
            limit=limit,
            sort_by="created_at",
            descending=True,
            include_deleted=False,
            **filters,
        )
        total = await doc_repo.count(include_deleted=False, **filters)
        return list(docs), total

    async def get_document(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> PolicyDocument:
        """
        Retrieve a policy document with associated chunks, strictly scoped to tenant.
        """
        doc_repo = PolicyDocumentRepository(db, company_id)
        doc = await doc_repo.get_with_chunks(document_id, include_deleted=False)
        if not doc:
            raise NotFoundError("PolicyDocument", document_id)
        return doc

    async def delete_document(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        document_id: uuid.UUID,
    ) -> bool:
        """
        Cascade soft-delete a policy document and its chunks, strictly scoped to tenant.
        """
        doc_repo = PolicyDocumentRepository(db, company_id)
        deleted = await doc_repo.delete(document_id)
        if not deleted:
            raise NotFoundError("PolicyDocument", document_id)
        await AICacheRepository(db, company_id).invalidate_task_cache(
            "policy_reasoning"
        )
        return True

    async def get_unanswered_questions(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> Tuple[List[AuditLog], int]:
        """
        Retrieve paginated unanswered questions logged for the tenant.
        """
        audit_repo = AuditRepository(db, company_id)
        logs = await audit_repo.list(
            skip=skip,
            limit=limit,
            module="policy_rag",
            action="unanswered_policy_question",
            sort_by="created_at",
            descending=True,
        )
        total = await audit_repo.count(
            module="policy_rag",
            action="unanswered_policy_question",
        )
        return list(logs), total


# ─── Module Singleton & Dependency Helper ────────────────────────────────────

_policy_rag_service: Optional[PolicyRAGService] = None


def get_policy_rag_service() -> PolicyRAGService:
    """FastAPI dependency yielding the shared PolicyRAGService instance."""
    global _policy_rag_service
    if _policy_rag_service is None:
        _policy_rag_service = PolicyRAGService()
    return _policy_rag_service
