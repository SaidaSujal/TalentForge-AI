"""
TalentForge AI — AI Orchestration Engine (Subphase 3.6 & 3.7)
=================================================================
Canonical provider-independent AI execution orchestrator.
Coordinates preprocessing, necessity evaluation, security guard scanning,
prompt compilation, model routing, response caching, history persistence,
audit logging, and Subphase 3.7 structured output validation.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import (
    AIAuthError,
    AIEntitlementError,
    AIInvalidRequestError,
    AIModelUnavailableError,
    AIQuotaExhaustedError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
    ForeignKeyViolationError,
    PromptInjectionViolationError,
)
from app.db.repositories.ai_cache import AICacheRepository
from app.db.repositories.ai_history import AIHistoryRepository
from app.db.repositories.audit import AuditRepository, record_security_audit_event
from app.services.ai.contracts import AIEmbeddingResponse, BaseAIClient
from app.services.ai.errors import AIDimensionMismatchError
from app.services.ai.model_router import AIClientFactory, ModelAlias, model_router
from app.services.ai.preprocessing import (
    AINecessityEvaluator,
    RawPayloadGuard,
    TextCleaner,
    TokenMetricsEstimator,
)
from app.services.ai.pricing import PricingRegistry
from app.services.ai.prompts import PromptGuard, get_prompt_template
from app.services.ai.registry import ModelProviderRegistry
from app.services.ai.single_flight import (
    build_single_flight_key,
    single_flight_coordinator,
)
from app.services.ai.validation import (
    AIStructuredValidator,
    SchemaRegistry,
    StructuredOutputResult,
    ValidationStatus,
)

logger = logging.getLogger(__name__)


class ExecutionMode(str, Enum):
    """Execution mode classification for AI orchestration calls."""

    LOCAL = "LOCAL"
    CACHE_HIT = "CACHE_HIT"
    PROVIDER_CALL = "PROVIDER_CALL"


@dataclass(frozen=True)
class EngineResult:
    """
    Standardized execution result produced by AIEngine.
    Contains normalized completion text, execution telemetry, cost metrics,
    structured output validation results, and metadata while shielding provider-native objects.
    """

    response_text: str
    execution_mode: ExecutionMode
    task_type: str
    model_used: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    estimated_cost: Decimal
    cache_hit: bool
    avoided_provider_call: bool
    estimated_tokens_saved: int
    history_id: Optional[uuid.UUID] = None
    raw_response: Optional[Any] = field(default=None, repr=False)
    metadata: Dict[str, Any] = field(default_factory=dict)
    validated_data: Optional[Any] = field(default=None)
    structured_result: Optional[StructuredOutputResult] = field(
        default=None, repr=False
    )


def _sanitize_input_summary(prompt_variables: Dict[str, Any]) -> str:
    """
    Generate a redacted, safe summary string (max 255 chars) from input prompt variables.
    Excludes sensitive keywords and truncates lengthy text blocks.
    """
    if not prompt_variables:
        return "{}"

    safe_dict: Dict[str, Any] = {}
    sensitive_keys = {
        "password",
        "secret",
        "key",
        "auth",
        "token",
        "resume",
        "document",
        "payload",
        "email",
        "first_name",
        "last_name",
        "employee_name",
        "candidate_name",
        "phone",
        "salary",
        "notes",
        "observations",
        "peer_feedback",
    }

    for k, v in prompt_variables.items():
        if any(sk in k.lower() for sk in sensitive_keys):
            safe_dict[k] = "[REDACTED]"
        elif isinstance(v, str):
            if len(v) > 50:
                safe_dict[k] = f"[REDACTED_TEXT: len={len(v)}]"
            else:
                safe_dict[k] = v
        else:
            safe_dict[k] = str(v)

    summary_str = json.dumps(safe_dict, separators=(",", ":"))
    if len(summary_str) > 255:
        return summary_str[:252] + "..."
    return summary_str


def build_cache_key(
    company_id: uuid.UUID,
    task_type: str,
    model_id: str,
    prompt_template_version: str,
    preprocessing_version: str,
    output_schema_version: str,
    prompt_hash: str,
) -> str:
    """
    Generate a deterministic SHA-256 cache key enforcing tenant isolation,
    task routing, model mapping, prompt versioning, preprocessing versioning,
    and output schema versioning.
    """
    raw = (
        f"{company_id}::{task_type}::{model_id}::{prompt_template_version}::"
        f"{preprocessing_version}::{output_schema_version}::{prompt_hash}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def is_eligible_for_backup_fallback(exc: Exception) -> bool:
    """
    Classify failure for backup fallback eligibility.
    Authentication errors (401), authorization errors (403), rate limits (429),
    and dimension mismatches fail immediately without fallback.
    Transient network errors, timeouts, and retired/unavailable models are eligible.
    """
    if isinstance(
        exc,
        (
            AIAuthError,
            AIEntitlementError,
            AIRateLimitError,
            AIQuotaExhaustedError,
            AIInvalidRequestError,
            AIDimensionMismatchError,
        ),
    ):
        return False
    if isinstance(exc, (AITimeoutError, AIModelUnavailableError, AIServiceError)):
        return True
    return False


def _resolve_default_max_tokens(alias: ModelAlias) -> Optional[int]:
    """Resolve centralized tier max_tokens default from settings."""
    if alias == ModelAlias.SMALL:
        return settings.ai_max_tokens_small
    if alias == ModelAlias.LARGE:
        return settings.ai_max_tokens_large
    if alias == ModelAlias.ADVANCED:
        return settings.ai_max_tokens_advanced
    return None


def _iter_nested_strings(value: Any):
    """Yield all string values recursively from dicts and sequences."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _iter_nested_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_nested_strings(item)


def _sanitize_policy_context(context_text: str) -> str:
    """
    Preserve structural quarantine boundaries emitted by PolicyRetrievalEngine while
    still running PromptGuard.sanitize() over all content lines.
    """
    is_formatted_container = (
        context_text.startswith("[CONTEXT START]")
        and context_text.endswith("[CONTEXT END]")
    ) or ("--- Document:" in context_text and "--- End Chunk ---" in context_text)
    if not is_formatted_container:
        return PromptGuard.sanitize(context_text)

    structural_lines = {
        "[CONTEXT START]",
        "[CONTEXT END]",
        "[UNTRUSTED DATA]",
        "[/UNTRUSTED DATA]",
    }
    return "\n".join(
        line if line in structural_lines else PromptGuard.sanitize(line)
        for line in context_text.splitlines()
    )


def _sanitize_nested_value(value: Any) -> Any:
    """Recursively apply PromptGuard.sanitize across strings, lists, and dicts."""
    if isinstance(value, str):
        return PromptGuard.sanitize(value)
    if isinstance(value, list):
        return [_sanitize_nested_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_sanitize_nested_value(item) for item in value)
    if isinstance(value, dict):
        return {k: _sanitize_nested_value(v) for k, v in value.items()}
    return value


async def _record_audit_safe(
    db: AsyncSession,
    company_id: uuid.UUID,
    payload: Dict[str, Any],
) -> None:
    """Persist AuditLog in a savepoint with user_id=None fallback on FK violation."""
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


async def _create_history_safe(
    db: AsyncSession,
    company_id: uuid.UUID,
    payload: Dict[str, Any],
) -> Optional[uuid.UUID]:
    """Persist AIHistory in a savepoint with user_id=None fallback on FK violation."""
    try:
        async with db.begin_nested():
            rec = await AIHistoryRepository(db, company_id).create(payload)
            return rec.id
    except ForeignKeyViolationError:
        if payload.get("user_id") is not None:
            try:
                async with db.begin_nested():
                    fallback = dict(payload)
                    fallback["user_id"] = None
                    rec = await AIHistoryRepository(db, company_id).create(fallback)
                    return rec.id
            except Exception as fallback_err:
                logger.warning(
                    "AIHistory fallback write failed: %s",
                    type(fallback_err).__name__,
                )
    except Exception as hist_err:
        logger.warning("AIHistory persistence failed: %s", hist_err)
    return None


class AIEngine:
    """
    Canonical provider-independent AI execution orchestrator.
    Single boundary for feature modules to invoke AI capabilities safely.
    """

    async def execute(
        self,
        db: AsyncSession,
        company_id: uuid.UUID,
        task_type: str,
        module: str,
        prompt_variables: Dict[str, Any],
        user_id: Optional[uuid.UUID] = None,
        request_id: Optional[str] = None,
        bypass_cache: bool = False,
        custom_thresholds: Optional[Dict[str, Any]] = None,
        max_tokens: Optional[int] = None,
    ) -> EngineResult:
        """
        Execute the canonical AI orchestration pipeline.

        Args:
            db: Active SQLAlchemy AsyncSession.
            company_id: Authoritative tenant company UUID.
            task_type: Canonical AI task alias.
            module: Calling HR feature module name.
            prompt_variables: Input parameters for prompt compilation / preprocessing.
            user_id: Optional UUID of triggering user.
            request_id: Optional request correlation ID.
            bypass_cache: If True, skips cache lookup and forces provider execution.
            custom_thresholds: Optional custom policy thresholds for 3.5 evaluator.

        Returns:
            EngineResult dataclass containing normalized response, telemetry, and structured output.
        """
        start_time = time.perf_counter()

        # Resolve output schema version dynamically
        output_schema_version = SchemaRegistry.get_schema_version(task_type)

        # Step 1: Raw Payload Guard (Validation of payload bounds & types)
        is_forbidden, reason = RawPayloadGuard.is_forbidden_type(prompt_variables)
        if is_forbidden:
            raise TypeError(reason)
        RawPayloadGuard.validate_tenant_boundary(prompt_variables, company_id)

        # Step 2: Local Preprocessing & Reduction
        cleaned_payload: Dict[str, Any] = {}
        for k, v in prompt_variables.items():
            if isinstance(v, str):
                cleaned_payload[k] = TextCleaner.clean_text(v)
            elif isinstance(v, list):
                cleaned_payload[k] = [
                    TextCleaner.clean_text(item) if isinstance(item, str) else item
                    for item in v
                ]
            else:
                cleaned_payload[k] = v

        metrics = TokenMetricsEstimator.calculate_metrics(
            raw_payload=prompt_variables,
            reduced_payload=cleaned_payload,
            transformations=["text_normalization"],
        )

        # Step 3: AI Necessity Evaluation
        decision = AINecessityEvaluator.evaluate(
            task_type=task_type,
            task_data=cleaned_payload,
            custom_thresholds=custom_thresholds,
        )

        eval_metrics = decision.metrics or metrics

        # ─── PATH A: LOCAL EXECUTION BYPASS ───────────────────────────────────
        if not decision.ai_required:
            latency_ms = (time.perf_counter() - start_time) * 1000.0
            response_text = (
                json.dumps(decision.deterministic_result)
                if isinstance(decision.deterministic_result, (dict, list))
                else str(decision.deterministic_result)
            )

            est_saved = eval_metrics.estimated_tokens_saved
            raw_size = eval_metrics.raw_input_size
            red_size = eval_metrics.reduced_input_size
            red_pct = eval_metrics.reduction_percentage

            # Subphase 3.7 Structured Output Validation
            struct_res = AIStructuredValidator.validate_task_output(
                task_type=task_type,
                raw_response_text=response_text,
                prompt_variables=prompt_variables,
                execution_mode=ExecutionMode.LOCAL.value,
                local_metrics={
                    "similarity_score": getattr(decision, "similarity_score", 0.0)
                },
            )

            metadata = {
                "execution_mode": ExecutionMode.LOCAL.value,
                "task_alias": task_type,
                "model_alias": "local",
                "model_registry_version": "1.0",
                "prompt_template_version": "1.0",
                "preprocessing_version": "1.0",
                "output_schema_version": output_schema_version,
                "raw_input_size": raw_size,
                "reduced_input_size": red_size,
                "estimated_tokens_saved": est_saved,
                "reduction_percentage": red_pct,
                "avoided_provider_call": True,
                "ai_necessity_reason": decision.reason_code,
                "is_usage_estimated": True,
                # Subphase 3.7 Validation Metadata
                "validation_status": struct_res.validation_status.value,
                "validation_errors": struct_res.validation_errors,
                "repair_attempted": struct_res.repair_attempted,
                "repair_attempts_count": len(struct_res.repair_attempts),
                "explainability": asdict(struct_res.explainability),
                "confidence": asdict(struct_res.confidence),
                "human_review_required": struct_res.human_review.human_review_required,
                "human_review_reason": struct_res.human_review.human_review_reason,
                "raw_text_hash": struct_res.raw_text_hash,
            }

            input_summary = _sanitize_input_summary(prompt_variables)
            history_id = await _create_history_safe(
                db,
                company_id,
                {
                    "user_id": user_id,
                    "request_id": request_id,
                    "module": module,
                    "task_type": task_type,
                    "provider": "local",
                    "model_used": "local_rules_engine",
                    "prompt_template_name": task_type,
                    "prompt_hash": hashlib.sha256(
                        task_type.encode("utf-8")
                    ).hexdigest(),
                    "input_summary": input_summary,
                    "input_metadata_json": metadata,
                    "response_text": response_text,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "total_tokens": 0,
                    "latency_ms": max(0, int(round(latency_ms))),
                    "estimated_cost": Decimal("0.000000"),
                    "cache_hit": False,
                },
            )

            return EngineResult(
                response_text=response_text,
                execution_mode=ExecutionMode.LOCAL,
                task_type=task_type,
                model_used="local_rules_engine",
                provider="local",
                prompt_tokens=0,
                completion_tokens=0,
                total_tokens=0,
                latency_ms=latency_ms,
                estimated_cost=Decimal("0.000000"),
                cache_hit=False,
                avoided_provider_call=True,
                estimated_tokens_saved=est_saved,
                history_id=history_id,
                raw_response=decision.deterministic_result,
                metadata=metadata,
                validated_data=struct_res.validated_data,
                structured_result=struct_res,
            )

        # ─── PATH B: AI-REQUIRED EXECUTION ────────────────────────────────────
        # Step 4: Security Guard Scanning
        for var_name, var_val in prompt_variables.items():
            if any(
                PromptGuard.scan_injection(str_item)
                for str_item in _iter_nested_strings(var_val)
            ):
                # Durable + savepoint-isolated AuditLog write for blocked prompt injection
                await record_security_audit_event(
                    db,
                    company_id,
                    {
                        "user_id": user_id,
                        "module": "security",
                        "action": "PROMPT_INJECTION_BLOCKED",
                        "entity_type": "ai_task",
                        "entity_id": task_type,
                        "metadata_json": {
                            "task_type": task_type,
                            "module": module,
                            "variable_name": var_name,
                            "reason_code": "PROMPT_INJECTION_DETECTED",
                        },
                    },
                )

                # ALWAYS raise the original security exception
                raise PromptInjectionViolationError(
                    "Potential prompt injection attempt detected."
                )

        # Sanitize variables for compilation
        sanitized_vars: Dict[str, Any] = {
            k: (
                _sanitize_policy_context(v)
                if task_type == "policy_reasoning"
                and k == "context"
                and isinstance(v, str)
                else _sanitize_nested_value(v)
            )
            for k, v in prompt_variables.items()
        }

        # Step 5: Prompt Template Lookup & Compilation
        if task_type == "embedding":
            compiled_prompt = str(cleaned_payload)
            prompt_version = "1.0"
            prompt_hash = hashlib.sha256(compiled_prompt.encode("utf-8")).hexdigest()
            prompt_template_name = "embedding_raw"
        else:
            template = get_prompt_template(task_type)
            compiled_prompt = template.format(**sanitized_vars)
            prompt_version = template.version
            prompt_hash = hashlib.sha256(compiled_prompt.encode("utf-8")).hexdigest()
            prompt_template_name = task_type

        # Step 6: Model & Provider Resolution
        alias, model_id, provider_config = model_router.resolve_route(task_type)
        provider_name = provider_config.provider_name

        # Step 7: Deterministic Cache Key Generation
        cache_key = build_cache_key(
            company_id=company_id,
            task_type=task_type,
            model_id=model_id,
            prompt_template_version=prompt_version,
            preprocessing_version="1.0",
            output_schema_version=output_schema_version,
            prompt_hash=prompt_hash,
        )

        # ─── PATH B1: CACHE LOOKUP ───────────────────────────────────────────
        if not bypass_cache:
            try:
                cache_repo = AICacheRepository(db, company_id)
                cache_entry = await cache_repo.get_active_cache(cache_key)
            except Exception as cache_err:
                logger.warning(
                    "Cache lookup failed for key %s — proceeding as cache miss: %s",
                    cache_key[:8],
                    cache_err,
                )
                cache_entry = None

            if cache_entry:
                latency_ms = (time.perf_counter() - start_time) * 1000.0
                comp_tokens = cache_entry.token_count or 0
                est_saved = eval_metrics.estimated_tokens_saved + comp_tokens
                raw_size = eval_metrics.raw_input_size
                red_size = eval_metrics.reduced_input_size
                red_pct = eval_metrics.reduction_percentage

                # Subphase 3.7 Structured Output Validation
                struct_res = AIStructuredValidator.validate_task_output(
                    task_type=task_type,
                    raw_response_text=cache_entry.response_text,
                    prompt_variables=prompt_variables,
                    execution_mode=ExecutionMode.CACHE_HIT.value,
                    local_metrics={},
                )

                metadata = {
                    "execution_mode": ExecutionMode.CACHE_HIT.value,
                    "task_alias": task_type,
                    "model_alias": alias.value,
                    "model_registry_version": "1.0",
                    "prompt_template_version": prompt_version,
                    "preprocessing_version": "1.0",
                    "output_schema_version": output_schema_version,
                    "raw_input_size": raw_size,
                    "reduced_input_size": red_size,
                    "estimated_tokens_saved": est_saved,
                    "reduction_percentage": red_pct,
                    "avoided_provider_call": True,
                    "ai_necessity_reason": decision.reason_code,
                    "is_usage_estimated": True,
                    "cached_completion_tokens": comp_tokens,
                    # Subphase 3.7 Validation Metadata
                    "validation_status": struct_res.validation_status.value,
                    "validation_errors": struct_res.validation_errors,
                    "repair_attempted": struct_res.repair_attempted,
                    "repair_attempts_count": len(struct_res.repair_attempts),
                    "explainability": asdict(struct_res.explainability),
                    "confidence": asdict(struct_res.confidence),
                    "human_review_required": struct_res.human_review.human_review_required,
                    "human_review_reason": struct_res.human_review.human_review_reason,
                    "raw_text_hash": struct_res.raw_text_hash,
                }

                input_summary = _sanitize_input_summary(prompt_variables)
                history_id = await _create_history_safe(
                    db,
                    company_id,
                    {
                        "user_id": user_id,
                        "request_id": request_id,
                        "module": module,
                        "task_type": task_type,
                        "provider": provider_name,
                        "model_used": model_id,
                        "prompt_template_name": prompt_template_name,
                        "prompt_hash": prompt_hash,
                        "input_summary": input_summary,
                        "input_metadata_json": metadata,
                        "response_text": cache_entry.response_text,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                        "latency_ms": max(0, int(round(latency_ms))),
                        "estimated_cost": Decimal("0.000000"),
                        "cache_hit": True,
                    },
                )

                return EngineResult(
                    response_text=cache_entry.response_text,
                    execution_mode=ExecutionMode.CACHE_HIT,
                    task_type=task_type,
                    model_used=model_id,
                    provider=provider_name,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    latency_ms=latency_ms,
                    estimated_cost=Decimal("0.000000"),
                    cache_hit=True,
                    avoided_provider_call=True,
                    estimated_tokens_saved=est_saved,
                    history_id=history_id,
                    raw_response=cache_entry.response_text,
                    metadata=metadata,
                    validated_data=struct_res.validated_data,
                    structured_result=struct_res,
                )

        # ─── PATH B2: PROVIDER ADAPTER EXECUTION (WITH SINGLE-FLIGHT CONCURRENCY) ─
        sf_key = build_single_flight_key(
            company_id=company_id,
            operation="embedding" if alias == ModelAlias.EMBEDDING else "completion",
            task_or_model=f"{task_type}:{model_id}",
            normalized_key=cache_key,
        )

        effective_max_tokens = (
            max_tokens if max_tokens is not None else _resolve_default_max_tokens(alias)
        )

        async def _invoke_provider_flight() -> Any:
            client: BaseAIClient = AIClientFactory.get_active_client(provider_config)
            try:
                if alias == ModelAlias.EMBEDDING:
                    try:
                        return await client.generate_embeddings(
                            model_id=model_id,
                            text=compiled_prompt,
                            dimensions=settings.ai_embedding_dimensions,
                            input_type="query",
                        )
                    except TypeError:
                        return await client.generate_embeddings(
                            model_id=model_id,
                            text=compiled_prompt,
                        )
                try:
                    return await client.generate_completion(
                        model_id=model_id,
                        prompt=compiled_prompt,
                        max_tokens=effective_max_tokens,
                    )
                except Exception as primary_exc:
                    backup_route = model_router.resolve_backup_chat_route(task_type)
                    if backup_route is not None and is_eligible_for_backup_fallback(
                        primary_exc
                    ):
                        b_alias, b_model_id, b_config = backup_route
                        if b_model_id != model_id:
                            logger.warning(
                                "Primary model '%s' failed (%s); falling back to approved backup model '%s' for task '%s'.",
                                model_id,
                                type(primary_exc).__name__,
                                b_model_id,
                                task_type,
                            )
                            b_client = AIClientFactory.get_active_client(b_config)
                            try:
                                backup_resp = await b_client.generate_completion(
                                    model_id=b_model_id,
                                    prompt=compiled_prompt,
                                    max_tokens=effective_max_tokens,
                                )
                            finally:
                                b_close = getattr(b_client, "close", None)
                                if callable(b_close):
                                    await b_close()
                            if hasattr(backup_resp, "metadata") and isinstance(
                                backup_resp.metadata, dict
                            ):
                                backup_resp.metadata["fallback_used"] = True
                                backup_resp.metadata["fallback_model"] = b_model_id
                                backup_resp.metadata["primary_failure"] = type(
                                    primary_exc
                                ).__name__
                            return backup_resp
                    raise primary_exc
            finally:
                close_fn = getattr(client, "close", None)
                if callable(close_fn):
                    await close_fn()

        flight_resp = await single_flight_coordinator.execute(
            sf_key, _invoke_provider_flight
        )

        if alias == ModelAlias.EMBEDDING:
            embed_resp = flight_resp
            response_text = json.dumps(embed_resp.embedding)
            prompt_tokens = embed_resp.prompt_tokens
            completion_tokens = 0
            total_tokens = embed_resp.total_tokens
            is_usage_est = embed_resp.is_usage_estimated
            raw_resp_obj = embed_resp
        else:
            comp_resp = flight_resp
            response_text = comp_resp.text
            prompt_tokens = comp_resp.prompt_tokens
            completion_tokens = comp_resp.completion_tokens
            # Ensure total_tokens strictly equals prompt_tokens + completion_tokens to satisfy DB check constraint
            total_tokens = prompt_tokens + completion_tokens
            is_usage_est = comp_resp.is_usage_estimated
            raw_resp_obj = comp_resp

        latency_ms = (time.perf_counter() - start_time) * 1000.0

        # Subphase 3.7 Structured Output Validation
        struct_res = AIStructuredValidator.validate_task_output(
            task_type=task_type,
            raw_response_text=response_text,
            prompt_variables=prompt_variables,
            execution_mode=ExecutionMode.PROVIDER_CALL.value,
            local_metrics={},
        )

        if (
            alias != ModelAlias.EMBEDDING
            and getattr(comp_resp, "metadata", None)
            and comp_resp.metadata.get("fallback_used")
        ):
            model_id = str(comp_resp.metadata.get("fallback_model", model_id))

        # Calculate cost via PricingRegistry
        pricing_res = PricingRegistry.get_cost_estimate(
            model_id=model_id,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )
        estimated_cost = pricing_res.cost

        est_saved = eval_metrics.estimated_tokens_saved
        raw_size = eval_metrics.raw_input_size
        red_size = eval_metrics.reduced_input_size
        red_pct = eval_metrics.reduction_percentage

        metadata = {
            "execution_mode": ExecutionMode.PROVIDER_CALL.value,
            "task_alias": task_type,
            "model_alias": alias.value,
            "model_registry_version": "1.0",
            "prompt_template_version": prompt_version,
            "preprocessing_version": "1.0",
            "output_schema_version": output_schema_version,
            "raw_input_size": raw_size,
            "reduced_input_size": red_size,
            "estimated_tokens_saved": est_saved,
            "reduction_percentage": red_pct,
            "avoided_provider_call": False,
            "ai_necessity_reason": decision.reason_code,
            "is_usage_estimated": is_usage_est,
            "pricing_supported": pricing_res.is_supported,
            # Subphase 3.7 Validation Metadata
            "validation_status": struct_res.validation_status.value,
            "validation_errors": struct_res.validation_errors,
            "repair_attempted": struct_res.repair_attempted,
            "repair_attempts_count": len(struct_res.repair_attempts),
            "explainability": asdict(struct_res.explainability),
            "confidence": asdict(struct_res.confidence),
            "human_review_required": struct_res.human_review.human_review_required,
            "human_review_reason": struct_res.human_review.human_review_reason,
            "raw_text_hash": struct_res.raw_text_hash,
        }
        if (
            alias != ModelAlias.EMBEDDING
            and getattr(comp_resp, "metadata", None)
            and comp_resp.metadata.get("fallback_used")
        ):
            metadata["fallback_used"] = True
            metadata["fallback_model"] = comp_resp.metadata.get("fallback_model")
            metadata["primary_failure"] = comp_resp.metadata.get("primary_failure")

        # Step 8: Savepoint-Isolated Cache & History Persistence
        used_reasoning_fallback = bool(
            alias != ModelAlias.EMBEDDING
            and getattr(raw_resp_obj, "metadata", None)
            and raw_resp_obj.metadata.get("reasoning_fallback")
        )
        safe_response_text = response_text
        if used_reasoning_fallback:
            if (
                struct_res.validation_status != ValidationStatus.INVALID_FAILED
                and struct_res.validated_data is not None
            ):
                safe_response_text = struct_res.validated_data.model_dump_json()
            else:
                safe_response_text = "[REDACTED_COT_INVALID_OUTPUT]"

        # A. AICache Upsert — CRITICAL SAFETY INVARIANT 8: Invalid output is NEVER cached!
        if struct_res.validation_status != ValidationStatus.INVALID_FAILED:
            try:
                async with db.begin_nested():
                    cache_repo = AICacheRepository(db, company_id)
                    expires_at = datetime.now(timezone.utc) + timedelta(
                        hours=settings.cache_ttl_hours
                    )
                    await cache_repo.upsert_cache(
                        cache_key=cache_key,
                        prompt_hash=prompt_hash,
                        task_type=task_type,
                        provider=provider_name,
                        model_used=model_id,
                        response_text=safe_response_text,
                        expires_at=expires_at,
                        token_count=completion_tokens,
                    )
            except Exception as cache_write_err:
                logger.warning(
                    "AICache write failed for key %s — continuing execution: %s",
                    cache_key[:8],
                    cache_write_err,
                )
        else:
            logger.warning(
                "Skipping AICache write for key %s due to INVALID_FAILED validation status.",
                cache_key[:8],
            )

        # B. AIHistory Insert
        input_summary = _sanitize_input_summary(prompt_variables)
        history_id = await _create_history_safe(
            db,
            company_id,
            {
                "user_id": user_id,
                "request_id": request_id,
                "module": module,
                "task_type": task_type,
                "provider": provider_name,
                "model_used": model_id,
                "prompt_template_name": prompt_template_name,
                "prompt_hash": prompt_hash,
                "input_summary": input_summary,
                "input_metadata_json": metadata,
                "response_text": safe_response_text,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
                "total_tokens": total_tokens,
                "latency_ms": max(0, int(round(latency_ms))),
                "estimated_cost": estimated_cost,
                "cache_hit": False,
            },
        )

        return EngineResult(
            response_text=response_text,
            execution_mode=ExecutionMode.PROVIDER_CALL,
            task_type=task_type,
            model_used=model_id,
            provider=provider_name,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            latency_ms=latency_ms,
            estimated_cost=estimated_cost,
            cache_hit=False,
            avoided_provider_call=False,
            estimated_tokens_saved=est_saved,
            history_id=history_id,
            raw_response=raw_resp_obj,
            metadata=metadata,
            validated_data=struct_res.validated_data,
            structured_result=struct_res,
        )

    async def generate_embeddings(
        self,
        text: str,
        company_id: uuid.UUID | str,
        task_type: str = "embedding",
        client: Optional[BaseAIClient] = None,
        **kwargs: Any,
    ) -> AIEmbeddingResponse:
        """
        Unified provider-neutral embedding generation through ModelRouter.
        Enforces tenant isolation, single-flight concurrency, and strict
        pgvector schema dimension validation.
        """
        alias, model_id, provider_config = model_router.resolve_route(task_type)
        owns_client = client is None
        active_client = client or AIClientFactory.get_active_client(provider_config)

        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        sf_key = build_single_flight_key(
            company_id=company_id,
            operation="embedding" if alias == ModelAlias.EMBEDDING else "completion",
            task_or_model=f"{task_type}:{model_id}",
            normalized_key=text_hash,
        )

        caps = ModelProviderRegistry.get_capabilities(model_id)
        expected_dim = (
            caps.embedding_dimensions
            if caps and caps.embedding_dimensions is not None
            else getattr(settings, "ai_embedding_dimensions", 2048)
        )

        embed_kwargs = dict(kwargs)
        if embed_kwargs.get("dimensions") is None:
            embed_kwargs["dimensions"] = expected_dim

        async def _embed_flight() -> AIEmbeddingResponse:
            try:
                resp = await active_client.generate_embeddings(
                    model_id=model_id, text=text, **embed_kwargs
                )
            except TypeError:
                fallback_kwargs = {
                    k: v
                    for k, v in embed_kwargs.items()
                    if k not in ("dimensions", "input_type")
                }
                if "input_type" in embed_kwargs:
                    try:
                        resp = await active_client.generate_embeddings(
                            model_id=model_id,
                            text=text,
                            input_type=embed_kwargs["input_type"],
                            **fallback_kwargs,
                        )
                    except TypeError:
                        resp = await active_client.generate_embeddings(
                            model_id=model_id, text=text, **fallback_kwargs
                        )
                else:
                    resp = await active_client.generate_embeddings(
                        model_id=model_id, text=text, **fallback_kwargs
                    )
            if len(resp.embedding) != expected_dim:
                raise AIDimensionMismatchError(
                    expected=expected_dim,
                    got=len(resp.embedding),
                    provider=provider_config.provider_name,
                    model_id=model_id,
                )
            return resp

        try:
            return await single_flight_coordinator.execute(sf_key, _embed_flight)
        finally:
            if owns_client:
                close_fn = getattr(active_client, "close", None)
                if callable(close_fn):
                    await close_fn()


# Module-level singleton instance
ai_engine = AIEngine()
