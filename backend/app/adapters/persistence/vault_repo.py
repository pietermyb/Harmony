"""VaultRepositoryPG — PostgreSQL implementation of VaultRepository protocol."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import ApiAuthType, MetadataExtraction, SourceType, Vault

from .models import VaultModel


class VaultRepositoryPG:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, vault: Vault) -> Vault:
        model = _to_model(vault)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_id(self, vault_id: UUID) -> Vault | None:
        result = await self._session.execute(
            select(VaultModel).where(VaultModel.id == vault_id)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def get_by_name(self, name: str) -> Vault | None:
        result = await self._session.execute(
            select(VaultModel).where(VaultModel.name == name)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def list_all(self, enabled_only: bool = False) -> list[Vault]:
        stmt = select(VaultModel).order_by(VaultModel.created_at)
        if enabled_only:
            stmt = stmt.where(VaultModel.enabled.is_(True))
        result = await self._session.execute(stmt)
        return [_to_entity(m) for m in result.scalars().all()]

    async def update(self, vault: Vault) -> Vault:
        await self._session.execute(
            update(VaultModel)
            .where(VaultModel.id == vault.id)
            .values(
                name=vault.name,
                description=vault.description,
                source_type=vault.source_type.value,
                repo_url=vault.repo_url,
                branch=vault.branch,
                file_extensions=vault.file_extensions,
                exclude_patterns=vault.exclude_patterns,
                version_aware=vault.version_aware,
                metadata_extraction=vault.metadata_extraction.value,
                enabled=vault.enabled,
                docs_base_url=vault.docs_base_url,
                github_token=vault.github_token,
                local_path=vault.local_path,
                api_base_url=vault.api_base_url,
                api_spec_url=vault.api_spec_url,
                api_auth_type=vault.api_auth_type.value if vault.api_auth_type else None,
                api_auth_username=vault.api_auth_username,
                api_auth_password=vault.api_auth_password,
                api_auth_token=vault.api_auth_token,
                api_endpoints=vault.api_endpoints,
                api_exclude_endpoints=vault.api_exclude_endpoints,
                api_timeout=vault.api_timeout,
            )
        )
        await self._session.flush()
        return await self.get_by_id(vault.id)  # type: ignore[return-value]

    async def delete(self, vault_id: UUID) -> None:
        await self._session.execute(delete(VaultModel).where(VaultModel.id == vault_id))
        await self._session.flush()


def _to_model(vault: Vault) -> VaultModel:
    return VaultModel(
        id=vault.id,
        name=vault.name,
        description=vault.description,
        source_type=vault.source_type.value,
        repo_url=vault.repo_url,
        branch=vault.branch,
        file_extensions=vault.file_extensions,
        exclude_patterns=vault.exclude_patterns,
        version_aware=vault.version_aware,
        metadata_extraction=vault.metadata_extraction.value,
        enabled=vault.enabled,
        docs_base_url=vault.docs_base_url,
        github_token=vault.github_token,
        local_path=vault.local_path,
        api_base_url=vault.api_base_url,
        api_spec_url=vault.api_spec_url,
        api_auth_type=vault.api_auth_type.value if vault.api_auth_type else None,
        api_auth_username=vault.api_auth_username,
        api_auth_password=vault.api_auth_password,
        api_auth_token=vault.api_auth_token,
        api_endpoints=vault.api_endpoints,
        api_exclude_endpoints=vault.api_exclude_endpoints,
        api_timeout=vault.api_timeout,
    )


def _to_entity(model: VaultModel) -> Vault:
    return Vault(
        id=model.id,
        name=model.name,
        description=model.description,
        source_type=SourceType(model.source_type),
        repo_url=model.repo_url,
        branch=model.branch,
        file_extensions=model.file_extensions if model.file_extensions is not None else [".adoc"],
        exclude_patterns=model.exclude_patterns or [],
        version_aware=model.version_aware,
        metadata_extraction=MetadataExtraction(model.metadata_extraction),
        enabled=model.enabled,
        docs_base_url=model.docs_base_url,
        github_token=model.github_token,
        local_path=model.local_path or "",
        api_base_url=model.api_base_url,
        api_spec_url=model.api_spec_url,
        api_auth_type=ApiAuthType(model.api_auth_type) if model.api_auth_type else None,
        api_auth_username=model.api_auth_username,
        api_auth_password=model.api_auth_password,
        api_auth_token=model.api_auth_token,
        api_endpoints=list(model.api_endpoints) if model.api_endpoints else None,
        api_exclude_endpoints=model.api_exclude_endpoints or [],
        api_timeout=model.api_timeout,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )
