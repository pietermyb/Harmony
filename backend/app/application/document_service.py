"""Document query use case."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.domain.entities import Document
from app.domain.exceptions import DocumentNotFound
from app.domain.protocols import DocumentRepository


class DocumentService:
    def __init__(self, document_repo: DocumentRepository) -> None:
        self._doc_repo = document_repo

    async def list_documents(
        self,
        offset: int = 0,
        limit: int = 50,
        vault_id: UUID | None = None,
    ) -> list[Document]:
        return await self._doc_repo.list_documents(
            offset=offset, limit=limit, vault_id=vault_id
        )

    async def get_document(self, document_id: UUID) -> Document:
        doc = await self._doc_repo.get_by_id(document_id)
        if not doc:
            raise DocumentNotFound(str(document_id))
        return doc

    async def delete_document(self, document_id: UUID) -> None:
        await self.get_document(document_id)
        await self._doc_repo.delete(document_id)

    async def get_stats(
        self, vault_id: UUID | None = None
    ) -> dict[str, Any]:
        return await self._doc_repo.get_stats(vault_id=vault_id)
