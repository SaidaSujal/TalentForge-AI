"""
TalentForge AI — Structured Output Validation Contracts (Subphase 3.7)
========================================================================
Provider-independent dataclasses, enums, and generic result structures for
JSON schema validation, explainability metadata, confidence semantics,
and mandatory human-review tagging.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Generic, List, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class ValidationStatus(str, Enum):
    """Status of structured output validation and deterministic repair."""

    VALID = "VALID"
    DETERMINISTIC_REPAIRED = "DETERMINISTIC_REPAIRED"
    PROVIDER_REPAIRED = "PROVIDER_REPAIRED"
    INVALID_FAILED = "INVALID_FAILED"


@dataclass(frozen=True)
class ConfidenceMetadata:
    """
    Truthful confidence semantics.
    Distinguishes factual/similarity scores from heuristic indicators.
    Never fabricates arbitrary scores from schema validity.
    """

    score: Optional[float] = None  # None if no factual score exists; range 0.0-1.0
    source: str = "none"  # "provider", "deterministic_metric", "none"
    meaning: str = "No numerical confidence available for this task."
    limitations: str = "Not a calibrated probability."
    calibrated: bool = False  # Always False for heuristic or similarity scores


@dataclass(frozen=True)
class ExplainabilityMetadata:
    """
    Concise, auditable, safe, and feature-neutral explainability.
    Enforces no_chain_of_thought = True to protect private model reasoning.
    """

    key_factors: List[str] = field(default_factory=list)
    local_scores: Dict[str, float] = field(default_factory=dict)
    source_fields: List[str] = field(default_factory=list)
    rule_codes: List[str] = field(default_factory=list)
    confidence_limitations: str = "Standard decision support evaluation."
    execution_mode: str = "UNKNOWN"
    no_chain_of_thought: bool = True


@dataclass(frozen=True)
class HumanReviewMetadata:
    """
    Mandatory human-review metadata for sensitive HR tasks.
    Enforces human oversight disclaimers on AI recommendations.
    """

    human_review_required: bool
    human_review_reason: str
    disclaimer: str = (
        "AI outputs are decision-support recommendations only. "
        "Automated hiring, firing, or disciplinary actions are strictly prohibited."
    )


@dataclass(frozen=True)
class RepairAttempt:
    """Audit record of a deterministic or bounded repair step."""

    attempt_number: int
    strategy: str  # e.g. "deterministic_fence_removal", "deterministic_trailing_comma"
    error_summary: str
    success: bool


@dataclass(frozen=True)
class StructuredOutputResult(Generic[T]):
    """
    Generic container for validated structured outputs.
    Privacy invariant: raw provider response and parsed details are masked
    in __repr__ and excluded from logs/exceptions.
    """

    validated_data: Optional[T]
    schema_name: str
    schema_version: str
    validation_status: ValidationStatus
    completeness_status: str
    validation_errors: List[str]
    repair_attempted: bool
    repair_attempts: List[RepairAttempt]
    confidence: ConfidenceMetadata
    explainability: ExplainabilityMetadata
    human_review: HumanReviewMetadata
    raw_text_hash: str = field(default="", repr=False)

    def __repr__(self) -> str:
        hash_short = self.raw_text_hash[:8] if self.raw_text_hash else "none"
        return (
            f"StructuredOutputResult(schema_name='{self.schema_name}', "
            f"schema_version='{self.schema_version}', "
            f"validation_status={self.validation_status.value}, "
            f"completeness_status='{self.completeness_status}', "
            f"raw_text_hash='{hash_short}')"
        )

    @classmethod
    def compute_hash(cls, text: str) -> str:
        """Utility helper to generate SHA-256 hash of raw model output."""
        if not text:
            return ""
        return hashlib.sha256(text.encode("utf-8")).hexdigest()
