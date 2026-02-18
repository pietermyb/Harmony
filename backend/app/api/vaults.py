"""Vault management API routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from app.application.indexing_service import IndexingService
from app.application.vault_service import VaultService
from app.domain.entities import MetadataExtraction, SourceType, Vault
from app.domain.exceptions import DomainError

from .dependencies import get_indexing_service, get_vault_service

router = APIRouter(prefix="/vaults")


class CreateVaultRequest(BaseModel):
    name: str
    description: str = ""
    source_type: str = "git"
    repo_url: str | None = None
    branch: str = "main"
    file_extensions: list[str] = Field(default_factory=lambda: [".adoc"])
    exclude_patterns: list[str] = Field(default_factory=list)
    version_aware: bool = False
    metadata_extraction: str = "none"


class UpdateVaultRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    repo_url: str | None = None
    branch: str | None = None
    file_extensions: list[str] | None = None
    exclude_patterns: list[str] | None = None
    version_aware: bool | None = None
    metadata_extraction: str | None = None
    enabled: bool | None = None


class VaultResponse(BaseModel):
    id: str
    name: str
    description: str
    source_type: str
    repo_url: str | None
    branch: str
    file_extensions: list[str]
    exclude_patterns: list[str]
    version_aware: bool
    metadata_extraction: str
    enabled: bool
    created_at: str
    updated_at: str


def _vault_to_response(vault: Vault) -> VaultResponse:
    return VaultResponse(
        id=str(vault.id),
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
        created_at=vault.created_at.isoformat(),
        updated_at=vault.updated_at.isoformat(),
    )


@router.get("")
async def list_vaults(
    enabled_only: bool = False,
    service: VaultService = Depends(get_vault_service),
):
    vaults = await service.list_vaults(enabled_only=enabled_only)
    return [_vault_to_response(v) for v in vaults]


@router.post("", status_code=201)
async def create_vault(
    request: CreateVaultRequest,
    service: VaultService = Depends(get_vault_service),
):
    try:
        vault = Vault(
            name=request.name,
            description=request.description,
            source_type=SourceType(request.source_type),
            repo_url=request.repo_url,
            branch=request.branch,
            file_extensions=request.file_extensions,
            exclude_patterns=request.exclude_patterns,
            version_aware=request.version_aware,
            metadata_extraction=MetadataExtraction(request.metadata_extraction),
        )
        created = await service.register_vault(vault)
        return _vault_to_response(created)
    except DomainError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/{vault_id}")
async def get_vault(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    try:
        vault = await service.get_vault(vault_id)
        return _vault_to_response(vault)
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.put("/{vault_id}")
async def update_vault(
    vault_id: UUID,
    request: UpdateVaultRequest,
    service: VaultService = Depends(get_vault_service),
):
    try:
        updates = request.model_dump(exclude_unset=True)
        if "metadata_extraction" in updates:
            updates["metadata_extraction"] = MetadataExtraction(
                updates["metadata_extraction"]
            )
        if "source_type" in updates:
            updates["source_type"] = SourceType(updates["source_type"])
        vault = await service.update_vault(vault_id, **updates)
        return _vault_to_response(vault)
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{vault_id}", status_code=204)
async def delete_vault(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    try:
        await service.delete_vault(vault_id)
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/{vault_id}/index", status_code=202)
async def trigger_indexing(
    vault_id: UUID,
    background_tasks: BackgroundTasks,
    indexing_service: IndexingService = Depends(get_indexing_service),
):
    try:
        background_tasks.add_task(indexing_service.run_full_index, vault_id)
        return {"message": "Indexing started", "vault_id": str(vault_id)}
    except DomainError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
