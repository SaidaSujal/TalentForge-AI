"""
TalentForge AI — Token & Reduction Metrics Estimator
====================================================
Local deterministic token approximation (tokens ≈ ceil(char_count / 4)) and reduction
metrics computation. Does not depend on external tokenizer APIs or libraries.
"""

from __future__ import annotations

import json
import math
import unicodedata
from typing import Any, List, Optional

from app.services.ai.preprocessing.contracts import ReductionMetrics


class TokenMetricsEstimator:
    """
    Deterministic character-based token and reduction metrics estimator.
    """

    @staticmethod
    def estimate_tokens(payload: Any) -> int:
        """
        Estimate token count based on string length (approx. 4 characters per token).
        Handles strings, dictionaries, lists, and numeric primitives.
        """
        if payload is None:
            return 0

        if isinstance(payload, str):
            text = unicodedata.normalize("NFKC", payload)
            char_count = len(text)
        elif isinstance(payload, (dict, list)):
            try:
                text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
                char_count = len(text)
            except (TypeError, ValueError):
                char_count = len(str(payload))
        else:
            char_count = len(str(payload))

        if char_count <= 0:
            return 0

        return math.ceil(char_count / 4.0)

    @classmethod
    def calculate_metrics(
        cls,
        raw_payload: Any,
        reduced_payload: Any,
        transformations: Optional[List[str]] = None,
    ) -> ReductionMetrics:
        """
        Compute ReductionMetrics comparing raw input payload vs reduced output payload.
        Handles zero-length inputs, payload expansions, and warnings safely.
        """
        transform_list = list(transformations) if transformations else []
        warnings: List[str] = []

        # Serialize if structured objects
        if isinstance(raw_payload, str):
            raw_str = raw_payload
        else:
            try:
                raw_str = (
                    json.dumps(raw_payload, sort_keys=True, ensure_ascii=False)
                    if raw_payload is not None
                    else ""
                )
            except Exception:
                raw_str = str(raw_payload) if raw_payload is not None else ""

        if isinstance(reduced_payload, str):
            reduced_str = reduced_payload
        else:
            try:
                reduced_str = (
                    json.dumps(reduced_payload, sort_keys=True, ensure_ascii=False)
                    if reduced_payload is not None
                    else ""
                )
            except Exception:
                reduced_str = (
                    str(reduced_payload) if reduced_payload is not None else ""
                )

        raw_size = len(raw_str)
        reduced_size = len(reduced_str)

        estimated_raw_tokens = cls.estimate_tokens(raw_str)
        estimated_reduced_tokens = cls.estimate_tokens(reduced_str)

        if raw_size == 0:
            return ReductionMetrics(
                raw_input_size=0,
                reduced_input_size=0,
                estimated_raw_tokens=0,
                estimated_reduced_tokens=0,
                estimated_tokens_saved=0,
                reduction_percentage=0.0,
                transformations_applied=transform_list,
                warnings=warnings,
            )

        if reduced_size > raw_size:
            warnings.append("Payload expanded during formatting.")
            estimated_tokens_saved = 0
            reduction_pct = 0.0
        else:
            estimated_tokens_saved = max(
                0, estimated_raw_tokens - estimated_reduced_tokens
            )
            reduction_pct = round(((raw_size - reduced_size) / raw_size) * 100.0, 2)

        return ReductionMetrics(
            raw_input_size=raw_size,
            reduced_input_size=reduced_size,
            estimated_raw_tokens=estimated_raw_tokens,
            estimated_reduced_tokens=estimated_reduced_tokens,
            estimated_tokens_saved=estimated_tokens_saved,
            reduction_percentage=reduction_pct,
            transformations_applied=transform_list,
            warnings=warnings,
        )
