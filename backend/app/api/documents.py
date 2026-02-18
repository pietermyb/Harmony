"""Document management API routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.application.document_service import DocumentService
from app.domain.entities import Document

from .dependencies import get_document_repo, get_document_service

router = APIRouter(prefix="/documents")


class DocumentResponse(BaseModel):
    id: str
    vault_id: str
    file_path: str
    title: str
    content: str
    chunk_index: int
    product: str = ""
    version: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


def _doc_to_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=str(doc.id),
        vault_id=str(doc.vault_id),
        file_path=doc.file_path,
        title=doc.title,
        content=doc.content,
        chunk_index=doc.chunk_index,
        product=doc.product,
        version=doc.version,
        capability=doc.capability,
        platform=doc.platform,
        content_type=doc.content_type,
        metadata=doc.metadata,
        created_at=doc.created_at.isoformat(),
        updated_at=doc.updated_at.isoformat(),
    )


@router.get("")
async def list_documents(
    offset: int = 0,
    limit: int = 50,
    vault_id: UUID | None = None,
    service: DocumentService = Depends(get_document_service),
):
    docs = await service.list_documents(offset=offset, limit=limit, vault_id=vault_id)
    return [_doc_to_response(d) for d in docs]


@router.get("/stats")
async def get_stats(
    vault_id: UUID | None = None,
    service: DocumentService = Depends(get_document_service),
):
    return await service.get_stats(vault_id=vault_id)


@router.get("/{document_id}")
async def get_document(
    document_id: UUID,
    service: DocumentService = Depends(get_document_service),
):
    doc = await service.get_document(document_id)
    return _doc_to_response(doc)


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: UUID,
    service: DocumentService = Depends(get_document_service),
):
    await service.delete_document(document_id)


class ClassifyRequest(BaseModel):
    product: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""


@router.put("/{document_id}/classify")
async def classify_document(
    document_id: UUID,
    request: ClassifyRequest,
    service: DocumentService = Depends(get_document_service),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
):
    """Update classification for all chunks of the same file as this document."""
    doc = await service.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    updated = await doc_repo.update_classification_by_file(
        vault_id=doc.vault_id,
        file_path=doc.file_path,
        product=request.product,
        capability=request.capability,
        platform=request.platform,
        content_type=request.content_type,
    )
    return {
        "updated_chunks": updated,
        "vault_id": str(doc.vault_id),
        "file_path": doc.file_path,
    }
