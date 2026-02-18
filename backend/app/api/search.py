"""Search API routes — cross-vault semantic search."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query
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


class SearchResponse(BaseModel):
    results: list[SearchResult]
    query: str
    total: int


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
