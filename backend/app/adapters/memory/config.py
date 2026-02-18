"""Build mem0 configuration dict from platform settings.

mem0 requires three providers:
  - vector_store: pgvector (reuses existing PostgreSQL, separate collection)
  - embedder: azure_openai (same model as vault document search)
  - llm: azure_openai (chat completion model for fact extraction)
"""

from __future__ import annotations

from typing import Any

from app.config import Settings


def build_mem0_config(settings: Settings) -> dict[str, Any]:
    """Construct the mem0 config dict from application settings.

    The vector store writes to a ``mem0_memories`` collection,
    keeping memory vectors isolated from vault document embeddings.
    """
    return {
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "host": "db",
                "port": 5432,
                "user": settings.POSTGRES_USER,
                "password": settings.POSTGRES_PASSWORD,
                "dbname": settings.POSTGRES_DB,
                "collection_name": "mem0_memories",
                "embedding_model_dims": settings.EMBEDDING_DIM,
            },
        },
        "embedder": {
            "provider": "azure_openai",
            "config": {
                "model": settings.EMBEDDING_DEPLOYMENT,
                "azure_kwargs": {
                    "azure_deployment": settings.EMBEDDING_DEPLOYMENT,
                    "azure_endpoint": settings.AZURE_OPENAI_ENDPOINT,
                    "api_key": settings.AZURE_OPENAI_API_KEY,
                    "api_version": settings.AZURE_OPENAI_API_VERSION,
                },
            },
        },
        "llm": {
            "provider": "azure_openai",
            "config": {
                "model": settings.MEM0_LLM_DEPLOYMENT,
                "temperature": settings.MEM0_LLM_TEMPERATURE,
                "max_tokens": settings.MEM0_LLM_MAX_TOKENS,
                "azure_kwargs": {
                    "azure_deployment": settings.MEM0_LLM_DEPLOYMENT,
                    "azure_endpoint": settings.AZURE_OPENAI_ENDPOINT,
                    "api_key": settings.AZURE_OPENAI_API_KEY,
                    "api_version": settings.MEM0_LLM_API_VERSION,
                },
            },
        },
    }
