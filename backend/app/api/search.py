"""Search API routes — cross-vault semantic search."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.application.search_service import SearchService

from .dependencies import get_search_service

router = APIRouter(prefix="/search")


class SearchRequest(BaseModel):
    query: str
    top_k: int = 10
    vault_ids: list[UUID] | None = None
    filters: dict[str, list[str]] | None = None


class SearchResult(BaseModel):
    id: str
    vault_id: str
    title: str
    content: str
    file_path: str
    score: float
    product: str = ""
    capability: str = ""
    platform: str = ""
    content_type: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    results: list[SearchResult]
    query: str
    total: int


@router.post("")
async def search(
    request: SearchRequest,
    service: SearchService = Depends(get_search_service),
):
    results = await service.search(
        query=request.query,
        top_k=request.top_k,
        vault_ids=request.vault_ids,
        filters=request.filters,
    )
    return SearchResponse(
        results=[SearchResult(**r) for r in results],
        query=request.query,
        total=len(results),
    )


@router.get("/facets")
async def get_facets(
    service: SearchService = Depends(get_search_service),
):
    return await service.get_facets()
