"""DocumentRepositoryPG — PostgreSQL + pgVector implementation."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import delete, distinct, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import Document

from .models import DocumentModel, VaultModel


class DocumentRepositoryPG:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, document: Document) -> Document:
        model = _to_model(document)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def save_batch(self, documents: list[Document]) -> int:
        models = [_to_model(d) for d in documents]
        self._session.add_all(models)
        await self._session.flush()
        return len(models)

    async def get_by_id(self, document_id: UUID) -> Document | None:
        result = await self._session.execute(
            select(DocumentModel).where(DocumentModel.id == document_id)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def list_documents(
        self,
        offset: int = 0,
        limit: int = 50,
        vault_id: UUID | None = None,
    ) -> list[Document]:
        stmt = select(DocumentModel).order_by(DocumentModel.created_at.desc())
        if vault_id:
            stmt = stmt.where(DocumentModel.vault_id == vault_id)
        stmt = stmt.offset(offset).limit(limit)
        result = await self._session.execute(stmt)
        return [_to_entity(m) for m in result.scalars().all()]

    async def search_by_embedding(
        self,
        embedding: list[float],
        top_k: int = 10,
        vault_ids: list[UUID] | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[tuple[Document, float]]:
        distance = DocumentModel.embedding.cosine_distance(embedding).label("distance")
        stmt = (
            select(DocumentModel, distance)
            .where(DocumentModel.embedding.isnot(None))
            .order_by(distance)
            .limit(top_k)
        )

        if vault_ids:
            stmt = stmt.where(DocumentModel.vault_id.in_(vault_ids))
        else:
            stmt = stmt.join(VaultModel).where(VaultModel.enabled.is_(True))

        if filters:
            for key, values in filters.items():
                if values and hasattr(DocumentModel, key):
                    col = getattr(DocumentModel, key)
                    stmt = stmt.where(col.in_(values))

        result = await self._session.execute(stmt)
        rows = result.all()
        return [(_to_entity(row[0]), 1.0 - float(row[1])) for row in rows]

    async def delete(self, document_id: UUID) -> None:
        await self._session.execute(
            delete(DocumentModel).where(DocumentModel.id == document_id)
        )
        await self._session.flush()

    async def delete_by_vault(self, vault_id: UUID) -> int:
        result = await self._session.execute(
            delete(DocumentModel).where(DocumentModel.vault_id == vault_id)
        )
        await self._session.flush()
        return result.rowcount  # type: ignore[return-value]

    async def get_indexed_file_paths(self, vault_id: UUID) -> set[str]:
        """Get distinct file paths that have been indexed for a vault."""
        stmt = (
            select(DocumentModel.file_path)
            .where(DocumentModel.vault_id == vault_id)
            .distinct()
        )
        result = await self._session.execute(stmt)
        return {row[0] for row in result.all()}

    async def delete_by_file_paths(self, vault_id: UUID, file_paths: list[str]) -> int:
        result = await self._session.execute(
            delete(DocumentModel).where(
                DocumentModel.vault_id == vault_id,
                DocumentModel.file_path.in_(file_paths),
            )
        )
        await self._session.flush()
        return result.rowcount  # type: ignore[return-value]

    async def get_stats(self, vault_id: UUID | None = None) -> dict[str, Any]:
        base = select(func.count(DocumentModel.id).label("total_chunks"))
        if vault_id:
            base = base.where(DocumentModel.vault_id == vault_id)
        result = await self._session.execute(base)
        total_chunks = result.scalar() or 0

        files_stmt = select(
            func.count(
                distinct(func.concat(DocumentModel.vault_id, DocumentModel.file_path))
            )
        )
        if vault_id:
            files_stmt = files_stmt.where(DocumentModel.vault_id == vault_id)
        files_result = await self._session.execute(files_stmt)
        total_files = files_result.scalar() or 0

        vault_count_stmt = select(func.count(distinct(DocumentModel.vault_id)))
        vc_result = await self._session.execute(vault_count_stmt)
        vault_count = vc_result.scalar() or 0

        return {
            "total_chunks": total_chunks,
            "total_files": total_files,
            "vault_count": vault_count,
        }

    async def get_facets(
        self, vault_ids: list[UUID] | None = None
    ) -> dict[str, list[str]]:
        facets: dict[str, list[str]] = {}
        for col_name in ("product", "capability", "platform", "content_type"):
            col = getattr(DocumentModel, col_name)
            stmt = select(distinct(col)).where(col != "").order_by(col)
            if vault_ids:
                stmt = stmt.where(DocumentModel.vault_id.in_(vault_ids))
            result = await self._session.execute(stmt)
            facets[col_name] = [row[0] for row in result.all()]

        vault_stmt = select(VaultModel.id, VaultModel.name).order_by(VaultModel.name)
        if vault_ids:
            vault_stmt = vault_stmt.where(VaultModel.id.in_(vault_ids))
        vault_result = await self._session.execute(vault_stmt)
        facets["vaults"] = [f"{row[0]}:{row[1]}" for row in vault_result.all()]

        return facets

    async def suggest_titles(
        self,
        prefix: str,
        vault_ids: list[UUID] | None = None,
        limit: int = 10,
    ) -> list[dict[str, str]]:
        stmt = (
            select(
                DocumentModel.title,
                DocumentModel.file_path,
                DocumentModel.vault_id,
            )
            .where(DocumentModel.title.ilike(f"{prefix}%"))
            .where(DocumentModel.chunk_index == 0)
            .distinct(DocumentModel.file_path)
            .order_by(DocumentModel.file_path, DocumentModel.title)
            .limit(limit)
        )
        if vault_ids:
            stmt = stmt.where(DocumentModel.vault_id.in_(vault_ids))
        else:
            stmt = stmt.join(VaultModel).where(VaultModel.enabled.is_(True))

        result = await self._session.execute(stmt)
        return [
            {
                "title": row[0],
                "file_path": row[1],
                "vault_id": str(row[2]),
            }
            for row in result.all()
        ]

    async def list_products(
        self, vault_ids: list[UUID] | None = None
    ) -> list[dict[str, Any]]:
        stmt = (
            select(
                DocumentModel.product,
                func.count(DocumentModel.id).label("document_count"),
            )
            .where(DocumentModel.product != "")
            .group_by(DocumentModel.product)
            .order_by(func.count(DocumentModel.id).desc())
        )
        if vault_ids:
            stmt = stmt.where(DocumentModel.vault_id.in_(vault_ids))
        result = await self._session.execute(stmt)
        return [{"product": row[0], "document_count": row[1]} for row in result.all()]

    async def list_sources(
        self,
        vault_ids: list[UUID] | None = None,
        product: str | None = None,
    ) -> list[dict[str, Any]]:
        stmt = (
            select(
                DocumentModel.file_path,
                DocumentModel.product,
                func.count(DocumentModel.id).label("chunk_count"),
            )
            .group_by(DocumentModel.file_path, DocumentModel.product)
            .order_by(DocumentModel.file_path)
        )
        if vault_ids:
            stmt = stmt.where(DocumentModel.vault_id.in_(vault_ids))
        if product:
            stmt = stmt.where(DocumentModel.product == product)
        result = await self._session.execute(stmt)
        return [
            {
                "file_path": row[0],
                "product": row[1],
                "chunk_count": row[2],
            }
            for row in result.all()
        ]

    async def update_classification_by_file(
        self,
        vault_id: UUID,
        file_path: str,
        product: str = "",
        capability: str = "",
        platform: str = "",
        content_type: str = "",
    ) -> int:
        """Update classification fields for all chunks of a given file."""
        stmt = (
            update(DocumentModel)
            .where(
                DocumentModel.vault_id == vault_id,
                DocumentModel.file_path == file_path,
            )
            .values(
                product=product,
                capability=capability,
                platform=platform,
                content_type=content_type,
            )
        )
        result = await self._session.execute(stmt)
        await self._session.flush()
        return result.rowcount  # type: ignore[return-value]

    async def list_distinct_files(
        self,
        vault_id: UUID | None = None,
        limit: int = 1000,
    ) -> list[dict]:
        """Return one row per distinct file_path with aggregated metadata."""
        stmt = (
            select(
                DocumentModel.file_path,
                DocumentModel.vault_id,
                DocumentModel.product,
                DocumentModel.capability,
                DocumentModel.platform,
                DocumentModel.content_type,
                DocumentModel.title,
                func.count(DocumentModel.id).label("chunk_count"),
            )
            .group_by(
                DocumentModel.file_path,
                DocumentModel.vault_id,
                DocumentModel.product,
                DocumentModel.capability,
                DocumentModel.platform,
                DocumentModel.content_type,
                DocumentModel.title,
            )
            .order_by(DocumentModel.file_path)
            .limit(limit)
        )
        if vault_id:
            stmt = stmt.where(DocumentModel.vault_id == vault_id)
        result = await self._session.execute(stmt)
        return [
            {
                "file_path": row.file_path,
                "vault_id": str(row.vault_id),
                "product": row.product or "",
                "capability": row.capability or "",
                "platform": row.platform or "",
                "content_type": row.content_type or "",
                "title": row.title or "",
                "chunk_count": row.chunk_count,
            }
            for row in result.all()
        ]

    async def count(self, vault_id: UUID | None = None) -> int:
        stmt = select(func.count(DocumentModel.id))
        if vault_id:
            stmt = stmt.where(DocumentModel.vault_id == vault_id)
        result = await self._session.execute(stmt)
        return result.scalar() or 0

    async def count_by_vault_all(self) -> dict[UUID, int]:
        """Return document count per vault in a single GROUP BY query."""
        stmt = select(
            DocumentModel.vault_id,
            func.count(DocumentModel.id).label("cnt"),
        ).group_by(DocumentModel.vault_id)
        result = await self._session.execute(stmt)
        return {row[0]: row[1] for row in result.all()}


def _to_model(doc: Document) -> DocumentModel:
    return DocumentModel(
        id=doc.id,
        vault_id=doc.vault_id,
        source_repo=doc.source_repo,
        file_path=doc.file_path,
        title=doc.title,
        content=doc.content,
        chunk_index=doc.chunk_index,
        metadata_=doc.metadata,
        product=doc.product,
        version=doc.version,
        capability=doc.capability,
        platform=doc.platform,
        content_type=doc.content_type,
        embedding=doc.embedding if doc.embedding else None,
    )


def _to_entity(model: DocumentModel) -> Document:
    return Document(
        id=model.id,
        vault_id=model.vault_id,
        source_repo=model.source_repo,
        file_path=model.file_path,
        title=model.title,
        content=model.content,
        chunk_index=model.chunk_index,
        metadata=model.metadata_ or {},
        product=model.product,
        version=model.version,
        capability=model.capability,
        platform=model.platform,
        content_type=model.content_type,
        embedding=list(model.embedding) if model.embedding is not None else [],
        created_at=model.created_at,
        updated_at=model.updated_at,
    )
