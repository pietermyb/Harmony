"""Repository for AI provider configuration CRUD."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import AIProviderConfig, ProviderSlot, ProviderType

from .models import AIProviderModel


class AIProviderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_slot(self, slot: str) -> AIProviderConfig | None:
        result = await self._session.execute(
            select(AIProviderModel).where(AIProviderModel.slot == slot)
        )
        row = result.scalar_one_or_none()
        return self._to_entity(row) if row else None

    async def list_all(self) -> list[AIProviderConfig]:
        result = await self._session.execute(
            select(AIProviderModel).order_by(AIProviderModel.slot)
        )
        return [self._to_entity(row) for row in result.scalars().all()]

    async def upsert(self, config: AIProviderConfig) -> AIProviderConfig:
        result = await self._session.execute(
            select(AIProviderModel).where(AIProviderModel.slot == config.slot.value)
        )
        existing = result.scalar_one_or_none()

        if existing:
            existing.provider_type = config.provider_type.value
            existing.api_base = config.api_base
            existing.api_key = config.api_key
            existing.model = config.model
            existing.embedding_dim = config.embedding_dim
            existing.enabled = config.enabled
            await self._session.flush()
            return self._to_entity(existing)

        model = self._to_model(config)
        self._session.add(model)
        await self._session.flush()
        return self._to_entity(model)

    async def delete_by_slot(self, slot: str) -> None:
        await self._session.execute(
            delete(AIProviderModel).where(AIProviderModel.slot == slot)
        )
        await self._session.flush()

    @staticmethod
    def _to_entity(model: AIProviderModel) -> AIProviderConfig:
        return AIProviderConfig(
            id=model.id,
            slot=ProviderSlot(model.slot),
            provider_type=ProviderType(model.provider_type),
            api_base=model.api_base,
            api_key=model.api_key,
            model=model.model,
            embedding_dim=model.embedding_dim,
            enabled=model.enabled,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @staticmethod
    def _to_model(config: AIProviderConfig) -> AIProviderModel:
        return AIProviderModel(
            id=config.id,
            slot=config.slot.value,
            provider_type=config.provider_type.value,
            api_base=config.api_base,
            api_key=config.api_key,
            model=config.model,
            embedding_dim=config.embedding_dim,
            enabled=config.enabled,
        )
