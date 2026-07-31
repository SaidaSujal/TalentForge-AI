"""
TalentForge AI — Raw Payload Guard & Approved AI Context Boundary
===================================================================
Enforces strict boundary security stopping raw DataFrames, NumPy arrays, ORM entities,
unrestricted DB rows, binary blobs, and oversized contexts before they cross to LLM prompts.
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd

from app.core.config import settings
from app.core.errors import ValidationFailedError
from app.db.base import Base
from app.services.ai.preprocessing.contracts import ApprovedAIContext, ReductionMetrics


class RawPayloadGuard:
    """
    Safeguard layer blocking direct submission of raw data structures, ORM models,
    binary files, or oversized payloads to downstream LLM adapters.
    """

    @classmethod
    def is_forbidden_type(
        cls, payload: Any, current_depth: int = 0, max_depth: int = 10
    ) -> Tuple[bool, str]:
        """
        Recursively check if payload or any nested structure contains an unapproved raw data model.
        """
        if payload is None:
            return False, ""

        if current_depth > max_depth:
            return (
                True,
                f"Payload structure nesting depth exceeds maximum allowed limit ({max_depth}).",
            )

        # Check raw Pandas types
        if isinstance(payload, (pd.DataFrame, pd.Series)):
            return (
                True,
                f"Raw Pandas {type(payload).__name__} cannot be sent to AI. Clean and extract dict/string context first.",
            )

        # Check raw NumPy arrays
        if isinstance(payload, np.ndarray):
            return (
                True,
                "Raw NumPy ndarray cannot be sent to AI. Extract processed metrics or summary dict first.",
            )

        # Check SQLAlchemy ORM Entities
        if (
            isinstance(payload, Base)
            or hasattr(payload, "__tablename__")
            or hasattr(payload, "_sa_instance_state")
        ):
            return (
                True,
                f"SQLAlchemy ORM entity '{type(payload).__name__}' cannot be sent to AI directly. Extract sanitized dictionary fields first.",
            )

        # Check binary bytes / streams
        if isinstance(payload, (bytes, bytearray, memoryview)):
            return (
                True,
                "Raw binary bytes/stream cannot be sent to AI. Extract parsed text context first.",
            )

        # Recursive dict check
        if isinstance(payload, dict):
            if len(payload) > 100:
                return (
                    True,
                    f"Unrestricted database dictionary with {len(payload)} items exceeds maximum allowed size key limit (100).",
                )
            for k, v in payload.items():
                is_sub_forbidden, sub_reason = cls.is_forbidden_type(
                    v, current_depth + 1, max_depth
                )
                if is_sub_forbidden:
                    return True, f"Key '{k}' contains forbidden payload: {sub_reason}"

        # Recursive list / tuple / set check
        elif isinstance(payload, (list, tuple, set)):
            if len(payload) > 500:
                return (
                    True,
                    f"Unrestricted collection with {len(payload)} items exceeds maximum allowed collection count limit (500).",
                )
            for idx, item in enumerate(payload):
                is_sub_forbidden, sub_reason = cls.is_forbidden_type(
                    item, current_depth + 1, max_depth
                )
                if is_sub_forbidden:
                    return (
                        True,
                        f"Element index {idx} contains forbidden payload: {sub_reason}",
                    )

        return False, ""

    @classmethod
    def validate_tenant_boundary(cls, payload: Any, tenant_context: uuid.UUID) -> None:
        """
        Verify that any embedded tenant identifier ('company_id') matches the target tenant_context.
        Raises ValidationFailedError if a cross-tenant or mismatched company_id is found.
        """
        expected_str = str(tenant_context)

        def _check_dict(d: Dict[str, Any]) -> None:
            if "company_id" in d and d["company_id"] is not None:
                if str(d["company_id"]) != expected_str:
                    raise ValidationFailedError(
                        message=f"Cross-tenant data violation: record company_id '{d['company_id']}' does not match context '{expected_str}'.",
                        user_message="Tenant isolation violation detected.",
                    )

        if isinstance(payload, dict):
            _check_dict(payload)
            for v in payload.values():
                if isinstance(v, dict):
                    _check_dict(v)
                elif isinstance(v, list):
                    for item in v:
                        if isinstance(item, dict):
                            _check_dict(item)
        elif isinstance(payload, list):
            for item in payload:
                if isinstance(item, dict):
                    _check_dict(item)

    @classmethod
    def validate_and_approve(
        cls,
        payload: Any,
        metrics: ReductionMetrics,
        tenant_context: uuid.UUID,
        max_token_budget_override: Optional[int] = None,
    ) -> ApprovedAIContext:
        """
        Inspect payload safety recursively, assert tenant boundary, enforce character size limits,
        and output an ApprovedAIContext.
        """
        if not isinstance(tenant_context, uuid.UUID):
            raise ValidationFailedError(
                message="Preprocessing tenant context missing or invalid UUID.",
                user_message="Invalid request context.",
            )

        # 1. Recursive check for forbidden raw types
        is_forbidden, reason = cls.is_forbidden_type(payload)
        if is_forbidden:
            raise TypeError(reason)

        # 2. Check embedded tenant company_id consistency
        cls.validate_tenant_boundary(payload, tenant_context)

        # 3. Serialize to check context size limits
        if isinstance(payload, str):
            approved_dict = {"context": payload}
            serialized = payload
        elif isinstance(payload, dict):
            approved_dict = payload
            try:
                serialized = json.dumps(
                    payload, sort_keys=True, ensure_ascii=False, default=str
                )
            except Exception as e:
                raise TypeError(f"Payload contains non-serializable elements: {str(e)}")
        else:
            raise TypeError(
                f"Approved payload must be a dict or string, received: {type(payload).__name__}"
            )

        # 4. Check context character limit based on config budget
        token_budget = max_token_budget_override or getattr(
            settings, "ai_max_tokens_budget", 4096
        )
        max_char_limit = token_budget * 4

        if len(serialized) > max_char_limit:
            raise ValueError(
                f"Payload size ({len(serialized)} chars) exceeds dynamic token context budget limit ({max_char_limit} chars)."
            )

        return ApprovedAIContext(
            approved_payload=approved_dict,
            metrics=metrics,
            tenant_context=tenant_context,
        )
