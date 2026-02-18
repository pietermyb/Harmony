"""Semantic search use case — vault-scoped, cross-vault by default."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.domain.entities import Document
from app.domain.protocols import DocumentRepository, EmbeddingPort


class SearchService:
    def __init__(
        self,
        document_repo: DocumentRepository,
        embedder: EmbeddingPort,
    ) -> None:
        self._doc_repo = document_repo
        self._embedder = embedder

    async def search(
        self,
        query: str,
        top_k: int = 10,
        vault_ids: list[UUID] | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        embedding = await self._embedder.embed_text(query)
        results = await self._doc_repo.search_by_embedding(
            embedding=embedding,
            top_k=top_k,
            vault_ids=vault_ids,
            filters=filters,
        )
        return [
            {
                "id": str(doc.id),
                "vault_id": str(doc.vault_id),
                "title": doc.title,
                "content": doc.content,
                "file_path": doc.file_path,
                "score": round(score, 4),
                "product": doc.product,
                "capability": doc.capability,
                "platform": doc.platform,
                "content_type": doc.content_type,
                "metadata": doc.metadata,
            }
            for doc, score in results
        ]

    async def get_facets(
        self, vault_ids: list[UUID] | None = None
    ) -> dict[str, list[str]]:
        return await self._doc_repo.get_facets(vault_ids=vault_ids)
