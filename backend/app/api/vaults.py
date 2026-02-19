"""Vault management API routes."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, model_validator

from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.application.vault_service import VaultService
from app.config import settings
from app.domain.entities import ApiAuthType, MetadataExtraction, SourceType, Vault
from app.workers.indexing_worker import is_vault_indexing, start_indexing_task

from .dependencies import get_job_repo, get_vault_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/vaults")

_REPO_REQUIRED_TYPES = {"git", "github"}
_API_REQUIRED_FIELDS = {"api_base_url", "api_spec_url"}
_UPLOAD_ALLOWED_SUFFIXES = {
    ".md", ".txt", ".pdf", ".docx", ".doc",
    ".html", ".htm", ".adoc", ".csv", ".pptx", ".xlsx",
}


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
    github_token: str | None = None
    local_path: str = ""
    # API source type fields
    api_base_url: str | None = None
    api_spec_url: str | None = None
    api_auth_type: str | None = None
    api_auth_username: str | None = None
    api_auth_password: str | None = None
    api_auth_token: str | None = None
    api_endpoints: list[str] | None = None
    api_exclude_endpoints: list[str] | None = None
    api_timeout: float = 30.0

    @model_validator(mode="after")
    def _validate_source(self) -> "CreateVaultRequest":
        if self.source_type in _REPO_REQUIRED_TYPES and not self.repo_url:
            raise ValueError(f"repo_url is required for {self.source_type}-type vaults")
        if self.source_type == "api" and not self.api_base_url:
            raise ValueError("api_base_url is required for api-type vaults")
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
    github_token: str | None = None
    local_path: str | None = None
    # API source type fields
    api_base_url: str | None = None
    api_spec_url: str | None = None
    api_auth_type: str | None = None
    api_auth_username: str | None = None
    api_auth_password: str | None = None
    api_auth_token: str | None = None
    api_endpoints: list[str] | None = None
    api_exclude_endpoints: list[str] | None = None
    api_timeout: float | None = None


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
    github_token_set: bool
    local_path: str
    # API source type fields
    api_base_url: str | None
    api_spec_url: str | None
    api_auth_type: str | None
    api_auth_token_set: bool
    api_auth_username: str | None
    api_endpoints: list[str] | None
    api_exclude_endpoints: list[str] | None
    api_timeout: float
    created_at: str
    updated_at: str


class VaultListResponse(BaseModel):
    vaults: list[VaultResponse]
    total: int


def _vault_cache_dir(vault: Vault) -> Path:
    """Return the local filesystem path used for this vault's files / git clone.

    If the vault has an explicit ``local_path`` set, that is used directly so
    that the path is fully decoupled from the vault's display name.  This means
    docker-compose volume mounts and git clones survive vault renames.

    Falls back to ``REPO_CACHE_DIR / vault.name`` for vaults that predate the
    field or where no override is needed.
    """
    if vault.local_path:
        return Path(vault.local_path)
    return Path(settings.REPO_CACHE_DIR) / vault.name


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
        github_token_set=bool(vault.github_token),
        local_path=vault.local_path,
        api_base_url=vault.api_base_url,
        api_spec_url=vault.api_spec_url,
        api_auth_type=vault.api_auth_type.value if vault.api_auth_type else None,
        api_auth_token_set=bool(vault.api_auth_token or vault.api_auth_password),
        api_auth_username=vault.api_auth_username,
        api_endpoints=vault.api_endpoints,
        api_exclude_endpoints=vault.api_exclude_endpoints,
        api_timeout=vault.api_timeout,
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
        github_token=request.github_token or None,
        local_path=request.local_path,
        api_base_url=request.api_base_url,
        api_spec_url=request.api_spec_url,
        api_auth_type=ApiAuthType(request.api_auth_type) if request.api_auth_type else None,
        api_auth_username=request.api_auth_username,
        api_auth_password=request.api_auth_password,
        api_auth_token=request.api_auth_token,
        api_endpoints=request.api_endpoints,
        api_exclude_endpoints=request.api_exclude_endpoints or [],
        api_timeout=request.api_timeout,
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
    # Empty string means "clear the token"
    if "github_token" in updates and updates["github_token"] == "":
        updates["github_token"] = None
    if "api_auth_type" in updates:
        updates["api_auth_type"] = (
            ApiAuthType(updates["api_auth_type"]) if updates["api_auth_type"] else None
        )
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


@router.post("/{vault_id}/upload", status_code=200)
async def upload_documents(
    vault_id: UUID,
    files: list[UploadFile] = File(...),
    product: str = Form(""),
    capability: str = Form(""),
    platform: str = Form(""),
    content_type: str = Form(""),
    auto_index: bool = Form(False),
    service: VaultService = Depends(get_vault_service),
):
    """Upload documents to an upload-type vault.

    Files are written into the vault's cache directory so the indexing
    pipeline can discover and process them on the next index run.
    Optional classification fields (product, capability, platform, content_type)
    are saved as sidecar .classify.json files for the indexer to pick up.
    Set auto_index=true to trigger indexing immediately after upload.
    """
    vault = await service.get_vault(vault_id)

    if vault.source_type != SourceType.UPLOAD:
        raise HTTPException(
            status_code=400,
            detail=f"Vault '{vault.name}' is not an upload-type vault (source_type={vault.source_type.value})",
        )

    upload_dir = _vault_cache_dir(vault)
    upload_dir.mkdir(parents=True, exist_ok=True)

    classification = {
        "product": product.strip(),
        "capability": capability.strip(),
        "platform": platform.strip(),
        "content_type": content_type.strip(),
    }
    has_classification = any(classification.values())

    uploaded: list[dict] = []
    skipped: list[str] = []

    for file in files:
        filename = file.filename or "unknown"
        suffix = Path(filename).suffix.lower()

        if suffix not in _UPLOAD_ALLOWED_SUFFIXES:
            skipped.append(filename)
            logger.warning("Rejected upload file with unsupported suffix: %s", filename)
            continue

        dest = upload_dir / filename
        content = await file.read()
        dest.write_bytes(content)
        uploaded.append({"filename": filename, "size": len(content)})
        logger.info("Uploaded file to vault=%s path=%s size=%d", vault.name, dest, len(content))

        if has_classification:
            sidecar = upload_dir / (Path(filename).stem + ".classify.json")
            sidecar_json = json.dumps(classification, ensure_ascii=False)
            sidecar.write_text(sidecar_json)
            logger.info(
                "Wrote classification sidecar vault=%s path=%s size=%d",
                vault.name, sidecar, len(sidecar_json),
            )

    if auto_index and uploaded and not is_vault_indexing(vault_id):
        asyncio.create_task(start_indexing_task(vault_id, resume=False))
        logger.info("Auto-triggered indexing for vault=%s after upload", vault.name)

    return {
        "vault_id": str(vault_id),
        "vault_name": vault.name,
        "uploaded": uploaded,
        "skipped": skipped,
        "upload_dir": str(upload_dir),
        "auto_index_triggered": auto_index and bool(uploaded),
    }


@router.get("/{vault_id}/uploads")
async def list_uploads(
    vault_id: UUID,
    service: VaultService = Depends(get_vault_service),
):
    """List files currently in the upload directory of an upload-type vault."""
    vault = await service.get_vault(vault_id)

    if vault.source_type != SourceType.UPLOAD:
        raise HTTPException(
            status_code=400,
            detail=f"Vault '{vault.name}' is not an upload-type vault",
        )

    upload_dir = _vault_cache_dir(vault)
    if not upload_dir.exists():
        return {"vault_id": str(vault_id), "files": [], "total": 0}

    files = [
        {
            "filename": f.name,
            "size": f.stat().st_size,
            "suffix": f.suffix.lower(),
        }
        for f in sorted(upload_dir.iterdir())
        if f.is_file() and not f.name.endswith(".classify.json")
    ]
    return {"vault_id": str(vault_id), "files": files, "total": len(files)}
