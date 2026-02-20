"""Manual knowledge CRUD use case."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.domain.entities import Document
from app.domain.exceptions import DocumentNotFound, VaultNotFound
from app.domain.protocols import DocumentRepository, EmbeddingPort, VaultRepository


class KnowledgeService:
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

    async def add_knowledge(
        self,
        vault_id: UUID,
        title: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> Document:
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))

        embedding = await self._embedder.embed_text(content)
        doc = Document(
            vault_id=vault_id,
            file_path=f"manual/{title}",
            title=title,
            content=content,
            source_repo="manual",
            metadata=metadata or {},
            embedding=embedding,
        )
        return await self._doc_repo.save(doc)

    async def update_knowledge(
        self,
        document_id: UUID,
        title: str | None = None,
        content: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Document:
        doc = await self._doc_repo.get_by_id(document_id)
        if not doc:
            raise DocumentNotFound(str(document_id))

        if title is not None:
            doc.title = title
        if content is not None:
            doc.content = content
            doc.embedding = await self._embedder.embed_text(content)
        if metadata is not None:
            doc.metadata = metadata

        return await self._doc_repo.save(doc)

    async def delete_knowledge(self, document_id: UUID) -> None:
        doc = await self._doc_repo.get_by_id(document_id)
        if not doc:
            raise DocumentNotFound(str(document_id))
        await self._doc_repo.delete(document_id)
