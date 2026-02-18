"""Memory management REST API — CRUD for persistent AI agent memories."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.application.memory_service import MemoryService
from app.config import settings

from .dependencies import get_memory_service

router = APIRouter(prefix="/memory")


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class AddMemoryRequest(BaseModel):
    user_id: str
    messages: list[dict[str, str]]
    session_id: str | None = None
    metadata: dict[str, Any] | None = None


class MemorySearchRequest(BaseModel):
    query: str
    limit: int = Field(5, ge=1, le=50)


class MemoryItem(BaseModel):
    id: str = ""
    memory: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    score: float | None = None
    created_at: str | None = None
    updated_at: str | None = None


class MemoryResponse(BaseModel):
    status: str = "ok"
    result: dict[str, Any] = Field(default_factory=dict)


class MemoryListResponse(BaseModel):
    user_id: str
    total: int
    memories: list[dict[str, Any]]


class MemoryStatsResponse(BaseModel):
    mem0_enabled: bool
    total_memories: int | None = None
    note: str = ""


# ---------------------------------------------------------------------------
# Routes — static paths MUST come before parameterised paths
# ---------------------------------------------------------------------------


@router.post("", response_model=MemoryResponse)
async def add_memory(
    request: AddMemoryRequest,
    service: MemoryService = Depends(get_memory_service),
):
    """Store a memory: { user_id, messages, session_id?, metadata? }"""
    result = await service.record_interaction(
        user_id=request.user_id,
        session_id=request.session_id,
        messages=request.messages,
    )
    return MemoryResponse(result=result)


@router.get("/stats", response_model=MemoryStatsResponse)
async def memory_stats(
    service: MemoryService = Depends(get_memory_service),
):
    """Return memory layer statistics."""
    if not settings.MEM0_ENABLED:
        return MemoryStatsResponse(
            mem0_enabled=False,
            note="Memory layer is disabled (MEM0_ENABLED=false)",
        )

    return MemoryStatsResponse(
        mem0_enabled=True,
        note="Memory layer active. Use per-user endpoints for detailed counts.",
    )


@router.get("/{user_id}", response_model=MemoryListResponse)
async def list_user_memories(
    user_id: str,
    session_id: str | None = Query(None, description="Optional session filter"),
    service: MemoryService = Depends(get_memory_service),
):
    """List all memories for a user (optional session_id filter)."""
    memories = await service.list_memories(user_id, session_id=session_id)
    return MemoryListResponse(
        user_id=user_id,
        total=len(memories),
        memories=memories,
    )


@router.get("/{user_id}/search", response_model=MemoryListResponse)
async def search_user_memories(
    user_id: str,
    query: str = Query(..., description="Semantic search query"),
    limit: int = Query(5, ge=1, le=50),
    service: MemoryService = Depends(get_memory_service),
):
    """Search memories semantically: { query, limit? }"""
    memories = await service.get_context(user_id, query, limit=limit)
    return MemoryListResponse(
        user_id=user_id,
        total=len(memories),
        memories=memories,
    )


@router.delete("/{user_id}")
async def delete_user_memories(
    user_id: str,
    service: MemoryService = Depends(get_memory_service),
):
    """Delete all memories for a user."""
    await service.forget(user_id)
    return {"status": "ok", "deleted": "all", "user_id": user_id}


@router.delete("/{user_id}/{memory_id}")
async def delete_specific_memory(
    user_id: str,
    memory_id: str,
    service: MemoryService = Depends(get_memory_service),
):
    """Delete a specific memory."""
    await service.forget(user_id, memory_id=memory_id)
    return {"status": "ok", "deleted": memory_id, "user_id": user_id}
