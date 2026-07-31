"""
TalentForge AI — Core Structured Validator (Subphase 3.7)
===========================================================
Orchestrates safe candidate JSON extraction, strict Pydantic v2 schema validation,
safe deterministic repair, truthful confidence semantics, explainability metadata,
and mandatory human-review tagging for AI responses.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

from pydantic import ValidationError

from app.services.ai.prompts.templates import get_prompt_template
from app.services.ai.validation.contracts import (
    ConfidenceMetadata,
    ExplainabilityMetadata,
    HumanReviewMetadata,
    RepairAttempt,
    StructuredOutputResult,
    ValidationStatus,
)
from app.services.ai.validation.extractor import SafeJSONExtractor
from app.services.ai.validation.repair import DeterministicJSONRepair
from app.services.ai.validation.schemas import (
    SchemaRegistry,
    UnknownSchemaTaskError,
)

logger = logging.getLogger(__name__)

# Mandatory sensitive HR tasks requiring human review
SENSITIVE_HR_TASKS: Set[str] = {
    "resume_scoring",
    "performance_review",
    "retention_strategy",
}


class AIStructuredValidator:
    """
    Central provider-independent structured output validator.
    Makes zero network or provider calls.
    """

    @classmethod
    def validate_task_output(
        cls,
        task_type: str,
        raw_response_text: str,
        prompt_variables: Optional[Dict[str, Any]] = None,
        execution_mode: str = "PROVIDER_CALL",
        local_metrics: Optional[Dict[str, Any]] = None,
    ) -> StructuredOutputResult:
        """
        Validate raw model output text against the registered Pydantic v2 schema for task_type.

        Args:
            task_type: Canonical task alias (e.g. "resume_scoring")
            raw_response_text: Text output from LLM/cache/local execution
            prompt_variables: Input parameters passed to prompt formatting
            execution_mode: Mode ("LOCAL", "CACHE_HIT", "PROVIDER_CALL")
            local_metrics: Preprocessing token metrics / similarity scores

        Returns:
            StructuredOutputResult containing validated Pydantic model instance and metadata.
        """
        prompt_variables = prompt_variables or {}
        local_metrics = local_metrics or {}
        raw_hash = StructuredOutputResult.compute_hash(raw_response_text)

        # 1. Resolve Schema and Schema Version
        try:
            schema_cls = SchemaRegistry.get_schema(task_type)
            schema_version = SchemaRegistry.get_schema_version(task_type)
            schema_name = schema_cls.__name__
        except UnknownSchemaTaskError as err:
            logger.warning(
                "Unregistered task alias '%s' passed to validator: %s", task_type, err
            )
            return cls._build_invalid_result(
                schema_name=f"Unknown_{task_type}",
                schema_version="1.0",
                errors=[str(err)],
                task_type=task_type,
                prompt_variables=prompt_variables,
                execution_mode=execution_mode,
                raw_hash=raw_hash,
            )

        # 2. Extract Candidate JSON Object
        validation_errors: List[str] = []
        parsed_json: Optional[Any] = None
        status = ValidationStatus.VALID
        repair_attempted = False
        repair_attempts: List[RepairAttempt] = []

        try:
            parsed_json, _ = SafeJSONExtractor.extract_candidate(raw_response_text)
        except Exception as extract_err:
            validation_errors.append(f"JSON extraction failed: {str(extract_err)}")

        # 3. Validate parsed JSON against Pydantic v2 schema (Strict mode)
        validated_instance = None
        if parsed_json is not None:
            try:
                validated_instance = schema_cls.model_validate(parsed_json)
                status = ValidationStatus.VALID
            except ValidationError as val_err:
                status = ValidationStatus.INVALID_FAILED
                for err_item in val_err.errors():
                    field_loc = "->".join(str(loc) for loc in err_item.get("loc", []))
                    validation_errors.append(
                        f"Field '{field_loc}': {err_item.get('msg')}"
                    )

        # 4. Apply Safe Deterministic Repair if initial validation failed
        if validated_instance is None and raw_response_text:
            repair_attempted = True
            initial_err = (
                "; ".join(validation_errors)
                if validation_errors
                else "Extraction failure"
            )

            repaired_json, attempts = DeterministicJSONRepair.repair(
                raw_text=raw_response_text,
                initial_error=initial_err,
            )
            repair_attempts.extend(attempts)

            if repaired_json is not None:
                try:
                    repaired_instance = schema_cls.model_validate(repaired_json)

                    # Verify immutable sensitive decision fields were not mutated by repair
                    if cls._verify_immutable_fields(
                        parsed_json, repaired_json, task_type
                    ):
                        validated_instance = repaired_instance
                        status = ValidationStatus.DETERMINISTIC_REPAIRED
                        validation_errors.clear()
                    else:
                        validation_errors.append(
                            "Deterministic repair altered sensitive immutable decision fields."
                        )
                        status = ValidationStatus.INVALID_FAILED
                except ValidationError as val_err2:
                    status = ValidationStatus.INVALID_FAILED
                    for err_item in val_err2.errors():
                        field_loc = "->".join(
                            str(loc) for loc in err_item.get("loc", [])
                        )
                        validation_errors.append(
                            f"Repair validation field '{field_loc}': {err_item.get('msg')}"
                        )

        if validated_instance is None:
            status = ValidationStatus.INVALID_FAILED

        # 5. Compile Truthful Confidence Semantics
        confidence_meta = cls._compile_confidence_metadata(
            task_type=task_type,
            validated_instance=validated_instance,
            local_metrics=local_metrics,
        )

        # 6. Compile Explainability Metadata
        explainability_meta = cls._compile_explainability_metadata(
            task_type=task_type,
            prompt_variables=prompt_variables,
            execution_mode=execution_mode,
            local_metrics=local_metrics,
        )

        # 7. Compile Human Review Metadata
        human_review_meta = cls._compile_human_review_metadata(task_type=task_type)

        completeness_status = (
            "COMPLETE"
            if status
            in (ValidationStatus.VALID, ValidationStatus.DETERMINISTIC_REPAIRED)
            else "INCOMPLETE_FAILED"
        )

        return StructuredOutputResult(
            validated_data=validated_instance,
            schema_name=schema_name,
            schema_version=schema_version,
            validation_status=status,
            completeness_status=completeness_status,
            validation_errors=validation_errors,
            repair_attempted=repair_attempted,
            repair_attempts=repair_attempts,
            confidence=confidence_meta,
            explainability=explainability_meta,
            human_review=human_review_meta,
            raw_text_hash=raw_hash,
        )

    @classmethod
    def _verify_immutable_fields(
        cls,
        original_json: Optional[Any],
        repaired_json: Any,
        task_type: str,
    ) -> bool:
        """
        Verify that deterministic repair did not mutate sensitive decision fields
        (e.g., score, recommendation, risk_level).
        """
        if not isinstance(original_json, dict) or not isinstance(repaired_json, dict):
            return True

        immutable_keys = {"score", "recommendation", "risk_level", "rating"}
        for key in immutable_keys:
            if key in original_json and key in repaired_json:
                if original_json[key] != repaired_json[key]:
                    logger.warning(
                        "Immutable field '%s' mutated during repair on task '%s': original=%r repaired=%r",
                        key,
                        task_type,
                        original_json[key],
                        repaired_json[key],
                    )
                    return False
        return True

    @classmethod
    def _compile_confidence_metadata(
        cls,
        task_type: str,
        validated_instance: Optional[Any],
        local_metrics: Dict[str, Any],
    ) -> ConfidenceMetadata:
        """Compile truthful confidence semantics."""
        # 1. RAG policy_reasoning provider-supplied confidence
        if task_type == "policy_reasoning" and validated_instance is not None:
            score_val = getattr(validated_instance, "confidence_score", None)
            if score_val is not None:
                return ConfidenceMetadata(
                    score=float(score_val),
                    source="provider",
                    meaning="RAG context retrieval confidence score provided by model.",
                    limitations="Retrieved chunk similarity score; not a calibrated probability.",
                    calibrated=False,
                )

        # 2. Local TF-IDF or rule similarity metric
        if "similarity_score" in local_metrics:
            score_val = float(local_metrics["similarity_score"])
            return ConfidenceMetadata(
                score=score_val,
                source="deterministic_metric",
                meaning="Local TF-IDF / rule-based similarity metric score.",
                limitations="Deterministic text similarity score; not a calibrated probability.",
                calibrated=False,
            )

        # 3. Default: No factual confidence available
        return ConfidenceMetadata(
            score=None,
            source="none",
            meaning="No numerical confidence available for this task.",
            limitations="Not a calibrated probability.",
            calibrated=False,
        )

    @classmethod
    def _compile_explainability_metadata(
        cls,
        task_type: str,
        prompt_variables: Dict[str, Any],
        execution_mode: str,
        local_metrics: Dict[str, Any],
    ) -> ExplainabilityMetadata:
        """Compile safe, concise explainability factors without chain-of-thought."""
        key_factors = list(prompt_variables.keys())
        source_fields = [k for k, v in prompt_variables.items() if v]
        local_scores = {
            k: float(v) for k, v in local_metrics.items() if isinstance(v, (int, float))
        }

        rule_codes = [f"RULE_{task_type.upper()}_V1"]
        if execution_mode == "LOCAL":
            rule_codes.append("BYPASS_LOCAL_PREPROCESS")
        elif execution_mode == "CACHE_HIT":
            rule_codes.append("RESOLVED_VIA_AICACHE")

        return ExplainabilityMetadata(
            key_factors=key_factors[:10],
            local_scores=local_scores,
            source_fields=source_fields[:10],
            rule_codes=rule_codes,
            confidence_limitations="Standard decision-support evaluation.",
            execution_mode=execution_mode,
            no_chain_of_thought=True,
        )

    @classmethod
    def _compile_human_review_metadata(cls, task_type: str) -> HumanReviewMetadata:
        """Determine if human review is required for the task."""
        is_sensitive = task_type in SENSITIVE_HR_TASKS

        # Check prompt template configuration
        try:
            tmpl = get_prompt_template(task_type)
            if tmpl.is_hr_sensitive:
                is_sensitive = True
        except ValueError:
            pass

        if is_sensitive:
            return HumanReviewMetadata(
                human_review_required=True,
                human_review_reason=(
                    f"Sensitive HR task '{task_type}' recommendation requires human oversight."
                ),
                disclaimer=(
                    "AI outputs are decision-support recommendations only. "
                    "Automated hiring, firing, promotion, or disciplinary actions are strictly prohibited."
                ),
            )

        return HumanReviewMetadata(
            human_review_required=False,
            human_review_reason="Standard non-sensitive task; human review is optional.",
            disclaimer=("AI outputs are decision-support recommendations only."),
        )

    @classmethod
    def _build_invalid_result(
        cls,
        schema_name: str,
        schema_version: str,
        errors: List[str],
        task_type: str,
        prompt_variables: Dict[str, Any],
        execution_mode: str,
        raw_hash: str,
    ) -> StructuredOutputResult:
        """Helper to build an invalid result object."""
        return StructuredOutputResult(
            validated_data=None,
            schema_name=schema_name,
            schema_version=schema_version,
            validation_status=ValidationStatus.INVALID_FAILED,
            completeness_status="INCOMPLETE_FAILED",
            validation_errors=errors,
            repair_attempted=False,
            repair_attempts=[],
            confidence=ConfidenceMetadata(),
            explainability=cls._compile_explainability_metadata(
                task_type=task_type,
                prompt_variables=prompt_variables,
                execution_mode=execution_mode,
                local_metrics={},
            ),
            human_review=cls._compile_human_review_metadata(task_type),
            raw_text_hash=raw_hash,
        )
