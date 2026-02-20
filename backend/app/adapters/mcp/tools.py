"""MCP tool endpoints — AI-agent-friendly wrappers around application services.

These FastAPI routes are exposed as MCP tools via fastapi-mcp.
They use human-friendly identifiers (vault names instead of UUIDs) and
return concise responses optimised for AI agent consumption.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID

_TOOL_TIMEOUT = 25.0  # seconds — just under the DB statement_timeout of 25s

# Search results return a short preview to protect LLM context budget.
# Call get_document with the result ID to retrieve the full content.
_CONTENT_PREVIEW_CHARS = 500

import structlog
from fastapi import APIRouter, Depends, Query

from app.adapters.persistence.document_repo import DocumentRepositoryPG
from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.api.dependencies import (
    get_document_repo,
    get_document_service,
    get_job_repo,
    get_memory_service,
    get_search_service,
    get_vault_service,
)
from app.application.document_service import DocumentService
from app.application.memory_service import MemoryService
from app.application.search_service import SearchService
from app.application.vault_service import VaultService
from app.config import settings
from app.domain.exceptions import DocumentNotFound, VaultNotFound
from app.workers.indexing_worker import is_vault_indexing

logger = structlog.stdlib.get_logger(__name__)

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


def _derive_docs_url(
    file_path: str,
    docs_base_url: str,
    vault_name: str,
) -> str | None:
    """Derive the public docs URL from a cached file path.

    The cache layout is  {REPO_CACHE_DIR}/{vault_name}/{product}/{version}/...
    which maps 1-to-1 to  {docs_base_url}/{product}/{version}/...html
    """
    prefix = str(Path(settings.REPO_CACHE_DIR) / vault_name) + "/"
    if not file_path.startswith(prefix):
        return None
    rel = file_path[len(prefix):]
    rel_no_ext = str(Path(rel).with_suffix(""))
    return f"{docs_base_url.rstrip('/')}/{rel_no_ext}"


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


def _resolve_vault_ids_from_list(
    vault_names: list[str] | None,
    all_vaults: list,
) -> list[UUID] | None:
    """Resolve vault names to UUIDs from an already-fetched vault list."""
    if not vault_names:
        return None
    name_map = {v.name: v.id for v in all_vaults}
    ids = [name_map[n] for n in vault_names if n in name_map]
    return ids or None


@router.get(
    "/search_knowledge",
    operation_id="search_knowledge",
    summary="Search the knowledge vault for documentation",
    description=(
        "Semantic search across all indexed documentation vaults. "
        "Returns ranked results with a short content preview (~500 chars) and a document ID. "
        "Call get_document with the ID to read the full content of any result. "
        "Keep top_k small (3–5) to avoid filling your context window. "
        "Optionally scope to specific vaults by name, or filter by product/capability. "
        "When user_id is provided, relevant memories are returned as additional context "
        "and the interaction is recorded for future recall."
    ),
)
async def search_knowledge(
    query: str = Query(..., description="Natural language search query"),
    top_k: int = Query(3, ge=1, le=20, description="Maximum results to return. Keep low (3-5) to avoid filling context."),
    vault_names: str | None = Query(
        None, 
        description="Comma-separated list of vault names to filter (e.g., 'my-docs,internal-wiki'). Leave empty to search all vaults."
    ),
    product: str | None = Query(None, description="Filter by product name"),
    capability: str | None = Query(None, description="Filter by capability"),
    user_id: str | None = Query(
        None, description="User/agent ID for memory-augmented search"
    ),
    search_service: SearchService = Depends(get_search_service),
    vault_service: VaultService = Depends(get_vault_service),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    # Parse comma-separated vault names
    vault_names_list = (
        [name.strip() for name in vault_names.split(",") if name.strip()]
        if vault_names
        else None
    )

    # Fetch vault list once — used for both ID resolution and URL derivation
    all_vaults = await vault_service.list_vaults()
    vault_ids = _resolve_vault_ids_from_list(vault_names_list, all_vaults)

    filters: dict[str, list[str]] = {}
    if product:
        filters["product"] = [product]
    if capability:
        filters["capability"] = [capability]

    memory_context: list[dict] = []
    if user_id:
        try:
            memory_context = await memory_service.get_context(user_id, query)
        except Exception:
            logger.warning("Memory context retrieval failed", user_id=user_id)

    if not search_service.has_embedder:
        return {
            "query": query,
            "total": 0,
            "results": [],
            "error": "Embedding provider not configured. Configure it via PUT /api/providers/embedding",
        }

    try:
        results = await asyncio.wait_for(
            search_service.search(
                query=query,
                top_k=top_k,
                vault_ids=vault_ids,
                filters=filters or None,
            ),
            timeout=_TOOL_TIMEOUT,
        )
    except asyncio.TimeoutError:
        return {"query": query, "total": 0, "results": [], "error": "Search timed out — the embedding service may be slow. Please retry."}

    if user_id and results:
        try:
            top_titles = [r["title"] for r in results[:3]]
            messages = [
                {"role": "user", "content": query},
                {
                    "role": "assistant",
                    "content": f"Found {len(results)} results. Top: {', '.join(top_titles)}",
                },
            ]
            await memory_service.record_interaction(user_id, None, messages)
        except Exception:
            logger.warning("Memory recording failed", user_id=user_id)

    # Build vault name → docs_base_url map from already-fetched list (no second DB call)
    vault_docs_url: dict[str, str | None] = {
        v.name: v.docs_base_url for v in all_vaults
    }

    def _get_docs_url(r: dict[str, Any]) -> str | None:
        # Prefer URL stored in metadata (set during re-indexing)
        if r.get("metadata", {}).get("docs_url"):
            return r["metadata"]["docs_url"]
        # Fall back to runtime derivation for already-indexed documents
        base = vault_docs_url.get(r["vault_name"])
        if base:
            return _derive_docs_url(r["file_path"], base, r["vault_name"])
        return None

    response: dict[str, Any] = {
        "query": query,
        "total": len(results),
        "hint": "Results contain a short preview. Call get_document(id) for full content.",
        "results": [
            {
                "id": r["id"],
                "vault_name": r["vault_name"],
                "title": r["title"],
                "content_preview": r["content"][:_CONTENT_PREVIEW_CHARS],
                "content_truncated": len(r["content"]) > _CONTENT_PREVIEW_CHARS,
                "file_path": r["file_path"],
                "score": round(r["score"], 4),
                "product": r.get("product", ""),
                "capability": r.get("capability", ""),
                "platform": r.get("platform", ""),
                "content_type": r.get("content_type", ""),
                "docs_url": _get_docs_url(r),
            }
            for r in results
        ],
    }
    if memory_context:
        response["memory_context"] = [
            {"memory": m.get("memory", ""), "score": m.get("score", 0)}
            for m in memory_context
        ]

    return response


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
    docs_url: str | None = None
    try:
        vault = await vault_service.get_vault(doc.vault_id)
        vault_name = vault.name
        if vault.docs_base_url:
            docs_url = (
                doc.metadata.get("docs_url")
                or _derive_docs_url(doc.file_path, vault.docs_base_url, vault_name)
            )
    except VaultNotFound:
        pass

    # Cap very large documents (e.g. large JSON API responses) to protect context budget.
    # 8 000 chars ≈ 2 000 tokens — enough for a full readable document chunk.
    _MAX_FULL_CHARS = 8_000
    content = doc.content
    content_truncated = len(content) > _MAX_FULL_CHARS
    if content_truncated:
        content = content[:_MAX_FULL_CHARS]

    return {
        "id": str(doc.id),
        "vault_name": vault_name,
        "title": doc.title,
        "content": content,
        "content_truncated": content_truncated,
        "file_path": doc.file_path,
        "chunk_index": doc.chunk_index,
        "product": doc.product,
        "version": doc.version,
        "capability": doc.capability,
        "platform": doc.platform,
        "content_type": doc.content_type,
        "source_repo": doc.source_repo,
        "docs_url": docs_url,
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
    # Batch-fetch counts and latest jobs in 2 queries instead of 2*N
    doc_counts = await doc_repo.count_by_vault_all()
    latest_jobs = await job_repo.get_latest_per_vault()
    result = []
    for v in vaults:
        latest_job = latest_jobs.get(v.id)
        result.append(
            {
                "name": v.name,
                "description": v.description,
                "source_type": v.source_type.value,
                "enabled": v.enabled,
                "document_count": doc_counts.get(v.id, 0),
                "last_index_status": (latest_job.status.value if latest_job else None),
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
        "Returns indexed source files with their chunk counts (capped at 100). "
        "Filter by vault name and/or product to narrow results."
    ),
)
async def list_sources(
    vault_name: str | None = Query(None, description="Filter by vault name"),
    product: str | None = Query(None, description="Filter by product name"),
    limit: int = Query(100, ge=1, le=500, description="Maximum sources to return"),
    doc_repo: DocumentRepositoryPG = Depends(get_document_repo),
    vault_service: VaultService = Depends(get_vault_service),
) -> list[dict[str, Any]]:
    vault_ids = await _resolve_vault_ids(
        [vault_name] if vault_name else None, vault_service
    )
    sources = await doc_repo.list_sources(vault_ids=vault_ids, product=product)
    return sources[:limit]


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

    # Batch-fetch latest jobs in one query instead of one per vault
    latest_jobs = await job_repo.get_latest_per_vault()

    result = []
    for v in vaults:
        latest_job = latest_jobs.get(v.id)
        info: dict[str, Any] = {
            "vault_name": v.name,
            "vault_id": str(v.id),
            "indexing_in_progress": is_vault_indexing(v.id),
            "status": (latest_job.status.value if latest_job else "never_indexed"),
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


# ---------------------------------------------------------------------------
# Memory MCP tools (Story 7.3)
# ---------------------------------------------------------------------------


@router.get(
    "/remember",
    operation_id="remember",
    summary="Manually store a memory",
    description=(
        "Store a piece of information as a persistent memory for the given user. "
        "For example: 'I'm working on the payments integration' or "
        "'The team decided to use REST API v3'. Memories are automatically "
        "de-duplicated and can be recalled later."
    ),
)
async def remember(
    user_id: str = Query(..., description="User or agent identifier"),
    content: str = Query(
        ..., description="The information to remember"
    ),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    try:
        result = await memory_service.remember(user_id, content)
        return {"status": "ok", "user_id": user_id, "result": result}
    except Exception:
        logger.exception("remember failed", user_id=user_id)
        return {"status": "error", "message": "Failed to store memory"}


@router.get(
    "/recall",
    operation_id="recall",
    summary="Search memories without searching vaults",
    description=(
        "Semantically search through stored memories for a user. "
        "Unlike search_knowledge, this only searches the memory layer — "
        "not the indexed documentation vaults."
    ),
)
async def recall(
    user_id: str = Query(..., description="User or agent identifier"),
    query: str = Query(..., description="What to search for in memories"),
    limit: int = Query(5, ge=1, le=50, description="Maximum memories to return"),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    try:
        memories = await memory_service.get_context(user_id, query, limit=limit)
        return {"user_id": user_id, "query": query, "total": len(memories), "memories": memories}
    except Exception:
        logger.exception("recall failed", user_id=user_id)
        return {"user_id": user_id, "query": query, "total": 0, "memories": []}


@router.get(
    "/forget",
    operation_id="forget",
    summary="Delete a specific memory or all memories for a user",
    description=(
        "Remove memories. If memory_id is provided, deletes that specific memory. "
        "If only user_id is given, deletes ALL memories for that user."
    ),
)
async def forget(
    user_id: str = Query(..., description="User or agent identifier"),
    memory_id: str | None = Query(
        None, description="Specific memory ID to delete (omit to delete all)"
    ),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    try:
        await memory_service.forget(user_id, memory_id=memory_id)
        scope = f"memory {memory_id}" if memory_id else "all memories"
        return {"status": "ok", "user_id": user_id, "deleted": scope}
    except Exception:
        logger.exception("forget failed", user_id=user_id)
        return {"status": "error", "message": "Failed to delete memory"}


@router.get(
    "/list_memories",
    operation_id="list_memories",
    summary="List stored memories for a user",
    description=(
        "Returns all stored memories for the given user. "
        "Optionally filter by session to see memories from a specific conversation."
    ),
)
async def list_memories(
    user_id: str = Query(..., description="User or agent identifier"),
    limit: int = Query(20, ge=1, le=50, description="Maximum memories to return. Keep low to avoid filling context."),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    try:
        memories = await memory_service.list_memories(user_id)
        sliced = memories[:limit]
        return {
            "user_id": user_id,
            "total": len(memories),
            "returned": len(sliced),
            "memories": sliced,
        }
    except Exception:
        logger.exception("list_memories failed", user_id=user_id)
        return {"user_id": user_id, "total": 0, "returned": 0, "memories": []}


@router.get(
    "/preserve_context",
    operation_id="preserve_context",
    summary="Save session context for AI agent handoffs",
    description=(
        "Allows an AI agent to save its current session context so the next agent "
        "picking up the same task can restore full situational awareness. "
        "Context includes a summary, active task, decisions, relevant sources, "
        "and open questions."
    ),
)
async def preserve_context(
    user_id: str = Query(..., description="User or agent identifier"),
    session_id: str = Query(..., description="Current session identifier"),
    summary: str = Query(..., description="Brief description of what this session accomplished"),
    active_task: str = Query("", description="What the user is currently working on"),
    decisions: str = Query("", description="Comma-separated key decisions made"),
    relevant_sources: str = Query("", description="Comma-separated vault/doc references"),
    open_questions: str = Query("", description="Comma-separated unresolved items"),
    custom_notes: str = Query("", description="Any additional context to preserve"),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    context = {
        "summary": summary,
        "active_task": active_task,
        "decisions": [d.strip() for d in decisions.split(",") if d.strip()] if decisions else [],
        "relevant_sources": [s.strip() for s in relevant_sources.split(",") if s.strip()] if relevant_sources else [],
        "open_questions": [q.strip() for q in open_questions.split(",") if q.strip()] if open_questions else [],
        "custom_notes": custom_notes,
    }
    try:
        result = await memory_service.preserve_context(user_id, session_id, context)
        return {"status": "ok", "user_id": user_id, "session_id": session_id, "result": result}
    except Exception:
        logger.exception("preserve_context failed", user_id=user_id)
        return {"status": "error", "message": "Failed to preserve context"}


@router.get(
    "/restore_context",
    operation_id="restore_context",
    summary="Restore preserved session context",
    description=(
        "Retrieves the most recent preserved session context for a user, "
        "allowing the next AI agent to bootstrap its understanding before "
        "starting work. If no session_id is provided, returns the latest context."
    ),
)
async def restore_context(
    user_id: str = Query(..., description="User or agent identifier"),
    session_id: str | None = Query(
        None, description="Specific session to restore (omit for latest)"
    ),
    memory_service: MemoryService = Depends(get_memory_service),
) -> dict[str, Any]:
    try:
        ctx = await memory_service.restore_context(user_id, session_id=session_id)
        if ctx:
            return {"status": "ok", "user_id": user_id, "context": ctx}
        return {"status": "ok", "user_id": user_id, "context": None, "message": "No preserved context found"}
    except Exception:
        logger.exception("restore_context failed", user_id=user_id)
        return {"status": "error", "message": "Failed to restore context"}
