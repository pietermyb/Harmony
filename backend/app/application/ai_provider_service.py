"""Application service for managing AI provider configuration and lifecycle."""

from __future__ import annotations

import logging
from typing import Any

from app.adapters.ai.factory import create_ai_provider, create_embedding_provider
from app.adapters.ai.protocols import AIProvider, EmbeddingProvider
from app.adapters.persistence.ai_provider_repo import AIProviderRepository
from app.domain.entities import AIProviderConfig, ProviderSlot, ProviderType

logger = logging.getLogger(__name__)


class AIProviderService:
    def __init__(self, repo: AIProviderRepository) -> None:
        self._repo = repo
        self._cache: dict[str, tuple[AIProviderConfig, Any]] = {}

    async def get_config(self, slot: ProviderSlot) -> AIProviderConfig | None:
        return await self._repo.get_by_slot(slot.value)

    async def list_configs(self) -> list[AIProviderConfig]:
        return await self._repo.list_all()

    async def save_config(self, config: AIProviderConfig) -> AIProviderConfig:
        if config.provider_type != ProviderType.OLLAMA and not config.api_key:
            existing = await self._repo.get_by_slot(config.slot.value)
            if not existing or not existing.api_key:
                raise ValueError(
                    f"api_key is required for provider type '{config.provider_type.value}'"
                )
            config.api_key = existing.api_key

        saved = await self._repo.upsert(config)
        self.invalidate_cache(config.slot)
        logger.info(
            "Saved AI provider config: slot=%s provider=%s model=%s",
            saved.slot.value,
            saved.provider_type.value,
            saved.model,
        )
        return saved

    async def delete_config(self, slot: ProviderSlot) -> None:
        await self._repo.delete_by_slot(slot.value)
        self.invalidate_cache(slot)
        logger.info("Deleted AI provider config: slot=%s", slot.value)

    async def get_embedding_provider(self) -> EmbeddingProvider | None:
        cached = self._cache.get(ProviderSlot.EMBEDDING.value)
        if cached:
            return cached[1]

        config = await self._repo.get_by_slot(ProviderSlot.EMBEDDING.value)
        if not config or not config.enabled:
            return None

        provider = create_embedding_provider(config)
        self._cache[ProviderSlot.EMBEDDING.value] = (config, provider)
        return provider

    async def get_ai_provider(self) -> AIProvider | None:
        cached = self._cache.get(ProviderSlot.AI.value)
        if cached:
            return cached[1]

        config = await self._repo.get_by_slot(ProviderSlot.AI.value)
        if not config or not config.enabled:
            return None

        provider = create_ai_provider(config)
        self._cache[ProviderSlot.AI.value] = (config, provider)
        return provider

    def invalidate_cache(self, slot: ProviderSlot | None = None) -> None:
        if slot is None:
            self._cache.clear()
        else:
            self._cache.pop(slot.value, None)
