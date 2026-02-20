"""Build mem0 configuration dict from AI provider configs.

mem0 requires three providers:
  - vector_store: pgvector (reuses existing PostgreSQL, separate collection)
  - embedder: configured from the embedding provider slot
  - llm: configured from the AI provider slot
"""

from __future__ import annotations

from typing import Any

from app.config import Settings
from app.domain.entities import AIProviderConfig, ProviderType


def _mem0_provider_name(config: AIProviderConfig) -> str:
    """Map our ProviderType to mem0's provider name."""
    if config.provider_type == ProviderType.OLLAMA:
        return "ollama"
    if config.provider_type in (ProviderType.OPENAI, ProviderType.OPENROUTER):
        base = config.api_base.lower()
        if ".azure." in base or "azure.com" in base:
            return "azure_openai"
        return "openai"
    return "openai"


def build_mem0_config(
    settings: Settings,
    embedding_config: AIProviderConfig | None = None,
    ai_config: AIProviderConfig | None = None,
) -> dict[str, Any]:
    """Construct the mem0 config dict from AI provider configs.

    The vector store writes to a ``mem0_memories`` collection,
    keeping memory vectors isolated from vault document embeddings.
    """
    cfg: dict[str, Any] = {
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "host": "db",
                "port": 5432,
                "user": settings.POSTGRES_USER,
                "password": settings.POSTGRES_PASSWORD,
                "dbname": settings.POSTGRES_DB,
                "collection_name": "mem0_memories",
                "embedding_model_dims": (
                    embedding_config.embedding_dim if embedding_config else 1536
                ),
            },
        },
    }

    if embedding_config:
        provider_name = _mem0_provider_name(embedding_config)
        if provider_name == "azure_openai":
            cfg["embedder"] = {
                "provider": "azure_openai",
                "config": {
                    "model": embedding_config.model,
                    "azure_kwargs": {
                        "azure_deployment": embedding_config.model,
                        "azure_endpoint": embedding_config.api_base,
                        "api_key": embedding_config.api_key or "",
                        "api_version": "2024-06-01",
                    },
                },
            }
        elif provider_name == "ollama":
            cfg["embedder"] = {
                "provider": "ollama",
                "config": {
                    "model": embedding_config.model,
                    "ollama_base_url": embedding_config.api_base,
                },
            }
        else:
            cfg["embedder"] = {
                "provider": "openai",
                "config": {
                    "model": embedding_config.model,
                    "api_key": embedding_config.api_key or "",
                },
            }
            if embedding_config.api_base and "openrouter" not in embedding_config.api_base:
                cfg["embedder"]["config"]["openai_base_url"] = embedding_config.api_base

    if ai_config:
        provider_name = _mem0_provider_name(ai_config)
        if provider_name == "azure_openai":
            cfg["llm"] = {
                "provider": "azure_openai",
                "config": {
                    "model": ai_config.model,
                    "temperature": 0.1,
                    "max_tokens": 2000,
                    "azure_kwargs": {
                        "azure_deployment": ai_config.model,
                        "azure_endpoint": ai_config.api_base,
                        "api_key": ai_config.api_key or "",
                        "api_version": "2024-06-01",
                    },
                },
            }
        elif provider_name == "ollama":
            cfg["llm"] = {
                "provider": "ollama",
                "config": {
                    "model": ai_config.model,
                    "temperature": 0.1,
                    "max_tokens": 2000,
                    "ollama_base_url": ai_config.api_base,
                },
            }
        else:
            llm_cfg: dict[str, Any] = {
                "model": ai_config.model,
                "temperature": 0.1,
                "max_tokens": 2000,
                "api_key": ai_config.api_key or "",
            }
            if ai_config.api_base:
                llm_cfg["openai_base_url"] = ai_config.api_base
            cfg["llm"] = {"provider": "openai", "config": llm_cfg}

    return cfg
