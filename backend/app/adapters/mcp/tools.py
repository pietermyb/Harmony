"""MCP tool endpoints — AI-agent-friendly wrappers around application services.

These FastAPI routes are exposed as MCP tools via fastapi-mcp.
They use human-friendly identifiers (vault names instead of UUIDs) and
return concise responses optimised for AI agent consumption.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.api.dependencies import (
    get_document_repo,
    get_document_service,
    get_job_repo,
    get_search_service,
    get_vault_service,
)
from app.application.document_service import DocumentService
from app.application.search_service import SearchService
from app.application.vault_service import VaultService
from app.domain.exceptions import DocumentNotFound, VaultNotFound
from app.workers.indexing_worker import is_vault_indexing

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


async def _resolve_vault_ids(
    vault_names: list[str] | None,
    vault_service: VaultService,
) -> list[UUID] | None:
    """Resolve vault names to UUIDs. Returns None if no names given."""
    if not vault_names:
        return None
    vaults = await vault_service.list_vaults()
    name_map = {v.name: v.id for v in vaults}
    ids = [name_map[n] for n in vault_names if n in name_map]
    return ids or None


@router.get(
    "/search_knowledge",
    operation_id="search_knowledge",
    summary="Search the knowledge vault for documentation",
    description=(
        "Semantic search across all indexed documentation vaults. "
        "Returns the most relevant documentation chunks ranked by similarity score. "
        "Optionally scope to specific vaults by name, or filter by product/capability."
    ),
)
async def search_knowledge(
    query: str = Query(..., description="Natural language search query"),
    top_k: int = Query(5, ge=1, le=50, description="Maximum results to return"),
    vault_names: list[str] | None = Query(
        None, description="Filter to specific vault(s) by name"
    ),
    product: str | None = Query(None, description="Filter by product name"),
    capability: str | None = Query(None, description="Filter by capability"),
    search_service: SearchService = Depends(get_search_service),
    vault_service: VaultService = Depends(get_vault_service),
) -> dict[str, Any]:
    vault_ids = await _resolve_vault_ids(vault_names, vault_service)

    filters: dict[str, list[str]] = {}
    if product:
        filters["product"] = [product]
    if capability:
        filters["capability"] = [capability]

    results = await search_service.search(
        query=query,
        top_k=top_k,
        vault_ids=vault_ids,
        filters=filters or None,
    )

    return {
        "query": query,
        "total": len(results),
        "results": [
            {
                "id": r["id"],
                "vault_name": r["vault_name"],
                "title": r["title"],
                "content": r["content"],
                "file_path": r["file_path"],
                "score": r["score"],
                "product": r.get("product", ""),
                "capability": r.get("capability", ""),
                "platform": r.get("platform", ""),
                "content_type": r.get("content_type", ""),
            }
            for r in results
        ],
    }


@router.get(
    "/get_document",
    operation_id="get_document",
    summary="Retrieve a document chunk by ID",
    description=(
        "Get the full content of a specific document chunk including "
        "all metadata and vault context. Use document IDs from search results."
    ),
)
async def get_document(
    document_id: str = Query(..., description="Document chunk UUID"),
    doc_service: DocumentService = Depends(get_document_service),
    vault_service: VaultService = Depends(get_vault_service),
) -> dict[str, Any]:
    try:
        doc = await doc_service.get_document(UUID(document_id))
    except (DocumentNotFound, ValueError) as exc:
        return {"error": str(exc)}

    vault_name = ""
    try:
        vault = await vault_service.get_vault(doc.vault_id)
        vault_name = vault.name
    except VaultNotFound:
        pass

    return {
        "id": str(doc.id),
        "vault_name": vault_name,
        "title": doc.title,
        "content": doc.content,
        "file_path": doc.file_path,
        "chunk_index": doc.chunk_index,
        "product": doc.product,
        "version": doc.version,
        "capability": doc.capability,
        "platform": doc.platform,
        "content_type": doc.content_type,
        "metadata": doc.metadata,
        "source_repo": doc.source_repo,
    }


@router.get(
    "/list_vaults",
    operation_id="list_vaults",
    summary="List all registered knowledge vaults",
    description=(
        "Returns all registered vaults with document counts and "
        "last indexing status. Use this to discover available vaults "
        "before scoping searches."
    ),
)
async def list_vaults(
    vault_service: VaultService = Depends(get_vault_service),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
) -> list[dict[str, Any]]:
    vaults = await vault_service.list_vaults()
    result = []
    for v in vaults:
        doc_count = await doc_repo.count(vault_id=v.id)
        latest_job = await job_repo.get_latest_by_vault(v.id)
        result.append(
            {
                "name": v.name,
                "description": v.description,
                "source_type": v.source_type.value,
                "enabled": v.enabled,
                "document_count": doc_count,
                "last_index_status": (
                    latest_job.status.value if latest_job else None
                ),
                "last_index_time": (
                    latest_job.completed_at.isoformat()
                    if latest_job and latest_job.completed_at
                    else None
                ),
            }
        )
    return result


@router.get(
    "/list_products",
    operation_id="list_products",
    summary="List indexed products with document counts",
    description=(
        "Returns all indexed products with their document counts. "
        "Optionally filter by vault name to see products within a specific vault."
    ),
)
async def list_products(
    vault_name: str | None = Query(None, description="Filter by vault name"),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_service: VaultService = Depends(get_vault_service),
) -> list[dict[str, Any]]:
    vault_ids = await _resolve_vault_ids(
        [vault_name] if vault_name else None, vault_service
    )
    return await doc_repo.list_products(vault_ids=vault_ids)


@router.get(
    "/list_sources",
    operation_id="list_sources",
    summary="List indexed source files with chunk counts",
    description=(
        "Returns all indexed source files with their chunk counts. "
        "Optionally filter by vault name and/or product."
    ),
)
async def list_sources(
    vault_name: str | None = Query(None, description="Filter by vault name"),
    product: str | None = Query(None, description="Filter by product name"),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_service: VaultService = Depends(get_vault_service),
) -> list[dict[str, Any]]:
    vault_ids = await _resolve_vault_ids(
        [vault_name] if vault_name else None, vault_service
    )
    return await doc_repo.list_sources(vault_ids=vault_ids, product=product)


@router.get(
    "/get_indexing_status",
    operation_id="get_indexing_status",
    summary="Get indexing status for vaults",
    description=(
        "Returns the current indexing status for all vaults or a specific vault. "
        "Shows whether indexing is in progress, last job result, and statistics."
    ),
)
async def get_indexing_status(
    vault_name: str | None = Query(None, description="Filter by vault name"),
    vault_service: VaultService = Depends(get_vault_service),
    job_repo: IndexingJobRepositoryPG = Depends(get_job_repo),
) -> list[dict[str, Any]]:
    vaults = await vault_service.list_vaults()
    if vault_name:
        vaults = [v for v in vaults if v.name == vault_name]

    result = []
    for v in vaults:
        latest_job = await job_repo.get_latest_by_vault(v.id)
        info: dict[str, Any] = {
            "vault_name": v.name,
            "vault_id": str(v.id),
            "indexing_in_progress": is_vault_indexing(v.id),
            "status": (
                latest_job.status.value if latest_job else "never_indexed"
            ),
        }
        if latest_job:
            info.update(
                {
                    "started_at": (
                        latest_job.started_at.isoformat()
                        if latest_job.started_at
                        else None
                    ),
                    "completed_at": (
                        latest_job.completed_at.isoformat()
                        if latest_job.completed_at
                        else None
                    ),
                    "documents_processed": latest_job.documents_processed,
                    "files_total": latest_job.files_total,
                    "error_message": latest_job.error_message or None,
                }
            )
        result.append(info)
    return result
