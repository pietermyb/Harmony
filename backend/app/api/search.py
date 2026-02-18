"""Search API routes — cross-vault semantic search."""

from __future__ import annotations

import structlog
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.application.search_service import SearchService
from app.application.memory_service import MemoryService

from .dependencies import get_search_service, get_memory_service

logger = structlog.stdlib.get_logger(__name__)

router = APIRouter(prefix="/search")


class SearchRequest(BaseModel):
    query: str
    top_k: int = 10
    vault_ids: list[UUID] | None = None
    filters: dict[str, list[str]] | None = None
    user_id: str | None = None  # For memory-augmented search (Phase 8)


class SearchResult(BaseModel):
    id: str
    vault_id: str
    vault_name: str = ""
    title: str
    content: str
    file_path: str
    score: float
    product: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class MemoryContext(BaseModel):
    memory: str
    score: float


class SearchResponse(BaseModel):
    results: list[SearchResult]
    query: str
    total: int
    memory_context: list[MemoryContext] | None = None


class SearchFacets(BaseModel):
    product: list[str] = Field(default_factory=list)
    capability: list[str] = Field(default_factory=list)
    platform: list[str] = Field(default_factory=list)
    content_type: list[str] = Field(default_factory=list)
    vaults: list[str] = Field(default_factory=list)


class SuggestItem(BaseModel):
    title: str
    file_path: str
    vault_id: str


@router.post("")
async def search(
    request: SearchRequest,
    service: SearchService = Depends(get_search_service),
    memory_service: MemoryService = Depends(get_memory_service),
):
    # Memory-augmented search (Phase 8)
    memory_context: list[dict] = []
    if request.user_id:
        try:
            memory_context = await memory_service.get_context(
                request.user_id, request.query
            )
        except Exception:
            logger.warning(
                "Memory context retrieval failed", user_id=request.user_id
            )

    try:
        results = await service.search(
            query=request.query,
            top_k=request.top_k,
            vault_ids=request.vault_ids,
            filters=request.filters,
        )
    except Exception as e:
        logger.error(
            "Search failed",
            error=str(e),
            query=request.query,
            exc_info=True
        )
        # Check if it's an Azure OpenAI configuration issue
        if "azure_endpoint" in str(e).lower() or "api_key" in str(e).lower():
            from fastapi import HTTPException
            raise HTTPException(
                status_code=503,
                detail="Search service not configured. Please set AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY in environment variables."
            )
        raise

    # Record interaction for memory if user_id provided and results found
    if request.user_id and results:
        try:
            messages = [
                {"role": "user", "content": request.query},
                {
                    "role": "assistant",
                    "content": f"Found {len(results)} results: {', '.join(r['title'] for r in results[:3])}",
                },
            ]
            await memory_service.record_interaction(
                request.user_id, None, messages
            )
        except Exception:
            logger.warning("Memory recording failed", user_id=request.user_id)

    response_data = {
        "results": [SearchResult(**r) for r in results],
        "query": request.query,
        "total": len(results),
    }

    if memory_context:
        response_data["memory_context"] = [
            MemoryContext(memory=m.get("memory", ""), score=m.get("score", 0))
            for m in memory_context
        ]

    return SearchResponse(**response_data)


@router.get("/facets", response_model=SearchFacets)
async def get_facets(
    service: SearchService = Depends(get_search_service),
):
    facets = await service.get_facets()
    return SearchFacets(**facets)


@router.get("/suggest")
async def suggest(
    q: str = Query(..., min_length=1, description="Title prefix to search"),
    vault_id: UUID | None = None,
    limit: int = Query(10, ge=1, le=50),
    service: SearchService = Depends(get_search_service),
):
    vault_ids = [vault_id] if vault_id else None
    return await service.suggest(prefix=q, vault_ids=vault_ids, limit=limit)
