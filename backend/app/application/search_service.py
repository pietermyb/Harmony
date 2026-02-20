"""Semantic search use case — vault-scoped, cross-vault by default."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.cache import facets_cache, make_cache_key, search_cache
from app.domain.protocols import DocumentRepository, EmbeddingPort, VaultRepository


class SearchService:
    def __init__(
        self,
        document_repo: DocumentRepository,
        embedder: EmbeddingPort | None,
        vault_repo: VaultRepository,
    ) -> None:
        self._doc_repo = document_repo
        self._embedder = embedder
        self._vault_repo = vault_repo

    @property
    def has_embedder(self) -> bool:
        return self._embedder is not None

    async def search(
        self,
        query: str,
        top_k: int = 10,
        vault_ids: list[UUID] | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        cache_key = make_cache_key(
            "search",
            query=query,
            top_k=top_k,
            vault_ids=vault_ids,
            filters=filters,
        )
        cached = search_cache.get(cache_key)
        if cached is not None:
            return cached

        embedding = await self._embedder.embed_text(query)
        results = await self._doc_repo.search_by_embedding(
            embedding=embedding,
            top_k=top_k,
            vault_ids=vault_ids,
            filters=filters,
        )

        if results:
            all_vaults = await self._vault_repo.list_all()
            vault_names: dict[UUID, str] = {v.id: v.name for v in all_vaults}
        else:
            vault_names = {}

        response = [
            {
                "id": str(doc.id),
                "vault_id": str(doc.vault_id),
                "vault_name": vault_names.get(doc.vault_id, ""),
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

        search_cache.set(cache_key, response)
        return response

    async def get_facets(
        self, vault_ids: list[UUID] | None = None
    ) -> dict[str, list[str]]:
        cache_key = make_cache_key("facets", vault_ids=vault_ids)
        cached = facets_cache.get(cache_key)
        if cached is not None:
            return cached

        result = await self._doc_repo.get_facets(vault_ids=vault_ids)
        facets_cache.set(cache_key, result)
        return result

    async def suggest(
        self,
        prefix: str,
        vault_ids: list[UUID] | None = None,
        limit: int = 10,
    ) -> list[dict[str, str]]:
        return await self._doc_repo.suggest_titles(
            prefix=prefix, vault_ids=vault_ids, limit=limit
        )
