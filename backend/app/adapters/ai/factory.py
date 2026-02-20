"""Provider factory — instantiate the correct adapter from a DB-stored config."""

from __future__ import annotations

from app.domain.entities import AIProviderConfig, ProviderType

from .ollama_provider import OllamaProvider
from .openai_provider import OpenAIProvider
from .openrouter_provider import OpenRouterProvider
from .protocols import AIProvider, EmbeddingProvider


def create_embedding_provider(config: AIProviderConfig) -> EmbeddingProvider:
    match config.provider_type:
        case ProviderType.OPENAI:
            return OpenAIProvider(
                base_url=config.api_base,
                api_key=config.api_key or "",
                model=config.model,
            )
        case ProviderType.OPENROUTER:
            return OpenRouterProvider(
                api_key=config.api_key or "",
                model=config.model,
            )
        case ProviderType.OLLAMA:
            return OllamaProvider(
                base_url=config.api_base,
                model=config.model,
            )
        case _:
            raise ValueError(f"Unknown provider type: {config.provider_type}")


def create_ai_provider(config: AIProviderConfig) -> AIProvider:
    match config.provider_type:
        case ProviderType.OPENAI:
            return OpenAIProvider(
                base_url=config.api_base,
                api_key=config.api_key or "",
                model=config.model,
            )
        case ProviderType.OPENROUTER:
            return OpenRouterProvider(
                api_key=config.api_key or "",
                model=config.model,
            )
        case ProviderType.OLLAMA:
            return OllamaProvider(
                base_url=config.api_base,
                model=config.model,
            )
        case _:
            raise ValueError(f"Unknown provider type: {config.provider_type}")
