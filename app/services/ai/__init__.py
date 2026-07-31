"""
TalentForge AI — AI Services Package
Handles model routing, NVIDIA NIM client, prompt templates, response caching, and structured output validation.
"""

from app.services.ai.model_router import (
    AIClientFactory,
    ModelAlias,
    ModelRouter,
    model_router,
)
from app.services.ai.orchestrator import (
    AIEngine,
    EngineResult,
    ExecutionMode,
    ai_engine,
)
from app.services.ai.preprocessing import (
    AIDecision,
    AINecessityEvaluator,
    ApprovedAIContext,
    DataPreprocessingPipeline,
    PreprocessingResult,
    RawPayloadGuard,
    ReductionMetrics,
    TabularCleaner,
    TextCleaner,
    TokenMetricsEstimator,
)
from app.services.ai.prompts import (
    PromptGuard,
    PromptTemplate,
    get_prompt_template,
    list_templates,
)
from app.services.ai.registry import ModelCapabilities, ModelProviderRegistry
from app.services.ai.validation import (
    AIStructuredValidator,
    ConfidenceMetadata,
    DeterministicJSONRepair,
    ExplainabilityMetadata,
    HumanReviewMetadata,
    JobDescriptionOutput,
    OnboardingPlanOutput,
    PerformanceReviewOutput,
    PolicyReasoningOutput,
    RepairAttempt,
    ResumeScoringOutput,
    RetentionStrategyOutput,
    SafeJSONExtractor,
    SchemaRegistry,
    StructuredOutputResult,
    UnknownSchemaTaskError,
    ValidationStatus,
)

__all__ = [
    "AIEngine",
    "ai_engine",
    "ExecutionMode",
    "EngineResult",
    "ModelAlias",
    "ModelRouter",
    "model_router",
    "AIClientFactory",
    "ModelCapabilities",
    "ModelProviderRegistry",
    "PromptTemplate",
    "get_prompt_template",
    "list_templates",
    "PromptGuard",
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
    "AIStructuredValidator",
    "ValidationStatus",
    "ConfidenceMetadata",
    "ExplainabilityMetadata",
    "HumanReviewMetadata",
    "RepairAttempt",
    "StructuredOutputResult",
    "SafeJSONExtractor",
    "DeterministicJSONRepair",
    "SchemaRegistry",
    "UnknownSchemaTaskError",
    "JobDescriptionOutput",
    "ResumeScoringOutput",
    "PolicyReasoningOutput",
    "PerformanceReviewOutput",
    "RetentionStrategyOutput",
    "OnboardingPlanOutput",
]
