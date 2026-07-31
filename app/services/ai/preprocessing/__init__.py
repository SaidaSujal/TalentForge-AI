"""
TalentForge AI — Local Preprocessing & AI-Necessity Package
============================================================
Exposes local text/tabular cleaning, metrics estimation, raw payload guards,
TF-IDF vector similarity pipelines, and deterministic AI-necessity decision layers.
"""

from app.services.ai.preprocessing.blocker import RawPayloadGuard
from app.services.ai.preprocessing.cleaner import TabularCleaner, TextCleaner
from app.services.ai.preprocessing.contracts import (
    AIDecision,
    ApprovedAIContext,
    PreprocessingResult,
    ReductionMetrics,
)
from app.services.ai.preprocessing.metrics import TokenMetricsEstimator
from app.services.ai.preprocessing.necessity import AINecessityEvaluator
from app.services.ai.preprocessing.pipeline import DataPreprocessingPipeline

__all__ = [
    "ReductionMetrics",
    "PreprocessingResult",
    "AIDecision",
    "ApprovedAIContext",
    "TextCleaner",
    "TabularCleaner",
    "TokenMetricsEstimator",
    "RawPayloadGuard",
    "DataPreprocessingPipeline",
    "AINecessityEvaluator",
]
