"""Knowledge management API routes — manual knowledge entries."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.application.knowledge_service import KnowledgeService
from app.domain.exceptions import DomainError

from .dependencies import get_knowledge_service

router = APIRouter(prefix="/knowledge")


class CreateKnowledgeRequest(BaseModel):
    vault_id: UUID
    title: str
    content: str = Field(..., min_length=10)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def title_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Title must not be empty")
        return v.strip()


class UpdateKnowledgeRequest(BaseModel):
    title: str | None = None
    content: str | None = Field(None, min_length=10)
    metadata: dict[str, Any] | None = None


@router.post("", status_code=201)
async def add_knowledge(
    request: CreateKnowledgeRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
):
    try:
        doc = await service.add_knowledge(
            vault_id=request.vault_id,
            title=request.title,
            content=request.content,
            metadata=request.metadata,
        )
        return {"id": str(doc.id), "title": doc.title, "vault_id": str(doc.vault_id)}
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.put("/{document_id}")
async def update_knowledge(
    document_id: UUID,
    request: UpdateKnowledgeRequest,
    service: KnowledgeService = Depends(get_knowledge_service),
):
    try:
        doc = await service.update_knowledge(
            document_id=document_id,
            title=request.title,
            content=request.content,
            metadata=request.metadata,
        )
        return {"id": str(doc.id), "title": doc.title}
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.delete("/{document_id}", status_code=204)
async def delete_knowledge(
    document_id: UUID,
    service: KnowledgeService = Depends(get_knowledge_service),
):
    try:
        await service.delete_knowledge(document_id)
    except DomainError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
