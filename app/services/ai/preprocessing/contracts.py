"""
TalentForge AI — Preprocessing Contracts
========================================
Provider-independent dataclasses for local preprocessing results, reduction metrics,
AI necessity decisions, and approved AI context boundaries.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ReductionMetrics:
    """
    Encapsulates input size reduction and estimated token savings.
    Uses character-based token approximation (tokens ≈ ceil(char_count / 4)).
    """

    raw_input_size: int
    reduced_input_size: int
    estimated_raw_tokens: int
    estimated_reduced_tokens: int
    estimated_tokens_saved: int
    reduction_percentage: float
    transformations_applied: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert metrics to a serializable dictionary for history/audit logging."""
        return {
            "raw_input_size": self.raw_input_size,
            "reduced_input_size": self.reduced_input_size,
            "estimated_raw_tokens": self.estimated_raw_tokens,
            "estimated_reduced_tokens": self.estimated_reduced_tokens,
            "estimated_tokens_saved": self.estimated_tokens_saved,
            "reduction_percentage": round(self.reduction_percentage, 2),
            "transformations_applied": list(self.transformations_applied),
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class PreprocessingResult:
    """
    Output wrapper for local data cleaning and reduction operations.
    """

    cleaned_payload: Any
    metrics: ReductionMetrics
    safe_metadata: Dict[str, Any] = field(default_factory=dict)
    tenant_context: Optional[uuid.UUID] = None


@dataclass(frozen=True)
class AIDecision:
    """
    Deterministic AI necessity evaluation result.
    Specifies whether downstream LLM invocation is required or can be bypassed locally.
    """

    ai_required: bool
    reason_code: str
    reason_description: str
    recommended_task_alias: Optional[str] = None
    deterministic_result: Optional[Any] = None
    metrics: Optional[ReductionMetrics] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert decision metrics to a serializable dictionary."""
        return {
            "ai_required": self.ai_required,
            "reason_code": self.reason_code,
            "reason_description": self.reason_description,
            "recommended_task_alias": self.recommended_task_alias,
            "has_deterministic_result": self.deterministic_result is not None,
            "metrics": self.metrics.to_dict() if self.metrics else None,
        }


@dataclass(frozen=True)
class ApprovedAIContext:
    """
    Validated, reduced, and safe payload boundary that is approved to cross into
    PromptGuard and downstream LLM model routing.
    """

    approved_payload: Dict[str, Any]
    metrics: ReductionMetrics
    tenant_context: uuid.UUID
