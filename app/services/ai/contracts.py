"""
TalentForge AI — AI Client Adapter Contracts (Subphase 3.2)
============================================================
Defines the base config structure, completion/embedding response models,
and the abstract interface for all AI provider adapters.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ProviderConfig:
    """
    Immutable configuration structure for a specific AI provider.
    The api_key is excluded from representation to prevent accidental log leakage.
    """

    provider_name: str
    base_url: str
    timeout: int
    retry_policy: Dict[str, Any]
    model_registry: Dict[str, str]
    capability_metadata: Dict[str, Dict[str, Any]]
    api_key: str = field(repr=False)


@dataclass(frozen=True)
class AICompletionResponse:
    """
    Standardized completion response from any adapter.
    """

    text: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_ms: float
    model_id: str
    is_usage_estimated: bool = False


@dataclass(frozen=True)
class AIEmbeddingResponse:
    """
    Standardized embedding response from any adapter.
    """

    embedding: List[float]
    prompt_tokens: int
    total_tokens: int
    latency_ms: float
    model_id: str
    is_usage_estimated: bool = False


class BaseAIClient(ABC):
    """
    Abstract Base Class for all AI model provider clients.
    All feature modules must depend only on this interface.
    """

    @abstractmethod
    async def generate_completion(
        self,
        model_id: str,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: Optional[int] = None,
        temperature: float = 0.7,
        json_mode: bool = False,
        **kwargs: Any,
    ) -> AICompletionResponse:
        """
        Generates text completion based on prompt and system prompt.
        """
        pass

    @abstractmethod
    async def generate_embeddings(
        self,
        model_id: str,
        text: str,
        **kwargs: Any,
    ) -> AIEmbeddingResponse:
        """
        Generates vector embeddings for a given text.
        """
        pass
