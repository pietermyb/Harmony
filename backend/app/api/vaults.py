"""Vault management API routes."""

from __future__ import annotations

import asyncio
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator

from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.application.vault_service import VaultService
from app.domain.entities import MetadataExtraction, SourceType, Vault
from app.workers.indexing_worker import is_vault_indexing, start_indexing_task

from .dependencies import get_job_repo, get_vault_service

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
    docs_base_url: str | None = None

    @model_validator(mode="after")
    def _validate_repo_url(self) -> "CreateVaultRequest":
        if self.source_type == "git" and not self.repo_url:
            raise ValueError("repo_url is required for git-type vaults")
        return self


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
    docs_base_url: str | None = None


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
    docs_base_url: str | None
    created_at: str
    updated_at: str


class VaultListResponse(BaseModel):
    vaults: list[VaultResponse]
    total: int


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
        docs_base_url=vault.docs_base_url,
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
        docs_base_url=request.docs_base_url,
    )
    created = await service.register_vault(vault)
    return _vault_to_response(created)


@router.get("/{vault_id}")
async def get_vault(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    vault = await service.get_vault(vault_id)
    return _vault_to_response(vault)


@router.get("/{vault_id}/status")
async def get_vault_status(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
):
    vault = await service.get_vault(vault_id)

    latest_job = await job_repo.get_latest_by_vault(vault_id)
    job_info = None
    if latest_job:
        job_info = {
            "id": str(latest_job.id),
            "status": latest_job.status.value,
            "commit_sha": latest_job.commit_sha,
            "started_at": (
                latest_job.started_at.isoformat() if latest_job.started_at else None
            ),
            "completed_at": (
                latest_job.completed_at.isoformat() if latest_job.completed_at else None
            ),
            "documents_processed": latest_job.documents_processed,
            "files_total": latest_job.files_total,
            "current_file": latest_job.current_file,
            "error_message": latest_job.error_message,
        }

    return {
        "vault_id": str(vault.id),
        "vault_name": vault.name,
        "enabled": vault.enabled,
        "indexing_in_progress": is_vault_indexing(vault_id),
        "last_job": job_info,
    }


@router.put("/{vault_id}")
async def update_vault(
    vault_id: UUID,
    request: UpdateVaultRequest,
    service: VaultService = Depends(get_vault_service),
):
    updates = request.model_dump(exclude_unset=True)
    if "metadata_extraction" in updates:
        updates["metadata_extraction"] = MetadataExtraction(
            updates["metadata_extraction"]
        )
    if "source_type" in updates:
        updates["source_type"] = SourceType(updates["source_type"])
    vault = await service.update_vault(vault_id, **updates)
    return _vault_to_response(vault)


@router.delete("/{vault_id}", status_code=204)
async def delete_vault(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    await service.delete_vault(vault_id)


@router.post("/{vault_id}/index", status_code=202)
async def trigger_indexing(
    vault_id: UUID,
    resume: bool = False,
    service: VaultService = Depends(get_vault_service),
):
    vault = await service.get_vault(vault_id)

    if is_vault_indexing(vault_id):
        raise HTTPException(
            status_code=409,
            detail=f"Indexing already in progress for vault: {vault.name}",
        )

    asyncio.create_task(start_indexing_task(vault_id, resume=resume))
    return {
        "message": "Indexing started" if not resume else "Indexing resumed",
        "vault_id": str(vault_id),
        "resume": resume,
    }


@router.post("/{vault_id}/index/resume", status_code=202)
async def resume_indexing(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    """Resume a stuck indexing job for this vault."""
    vault = await service.get_vault(vault_id)

    # Allow resuming even if is_vault_indexing returns True,
    # since that's the stuck state we're trying to recover from
    
    asyncio.create_task(start_indexing_task(vault_id, resume=True))
    return {
        "message": "Indexing resumed",
        "vault_id": str(vault_id),
    }
