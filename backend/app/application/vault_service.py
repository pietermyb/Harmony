"""Vault CRUD / registry use case."""

from __future__ import annotations

from uuid import UUID

from app.cache import make_cache_key, vault_list_cache
from app.domain.entities import Vault
from app.domain.exceptions import VaultAlreadyExists, VaultNotFound
from app.domain.protocols import DocumentRepository, VaultRepository


class VaultService:
    def __init__(
        self,
        vault_repo: VaultRepository,
        document_repo: DocumentRepository,
    ) -> None:
        self._vault_repo = vault_repo
        self._doc_repo = document_repo

    async def register_vault(self, vault: Vault) -> Vault:
        existing = await self._vault_repo.get_by_name(vault.name)
        if existing:
            raise VaultAlreadyExists(vault.name)
        result = await self._vault_repo.create(vault)
        vault_list_cache.invalidate()
        return result

    async def list_vaults(self, enabled_only: bool = False) -> list[Vault]:
        cache_key = make_cache_key("vault_list", enabled_only=enabled_only)
        cached = vault_list_cache.get(cache_key)
        if cached is not None:
            return cached
        vaults = await self._vault_repo.list_all(enabled_only=enabled_only)
        vault_list_cache.set(cache_key, vaults)
        return vaults

    async def get_vault(self, vault_id: UUID) -> Vault:
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))
        return vault

    async def update_vault(self, vault_id: UUID, **updates: object) -> Vault:
        vault = await self.get_vault(vault_id)
        for key, value in updates.items():
            if hasattr(vault, key):
                setattr(vault, key, value)
        result = await self._vault_repo.update(vault)
        vault_list_cache.invalidate()
        return result

    async def disable_vault(self, vault_id: UUID) -> Vault:
        return await self.update_vault(vault_id, enabled=False)

    async def delete_vault(self, vault_id: UUID) -> None:
        await self.get_vault(vault_id)
        await self._doc_repo.delete_by_vault(vault_id)
        await self._vault_repo.delete(vault_id)
        vault_list_cache.invalidate()
