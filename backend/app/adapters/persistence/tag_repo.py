"""Repository for document tag persistence and co-occurrence queries."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import Tag

from .tag_models import DocumentTagModel


class TagRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save_tags(self, document_id: UUID, tags: list[Tag]) -> None:
        if not tags:
            return
        rows = [
            {
                "document_id": document_id,
                "tag_type": t.tag_type,
                "tag_value": t.tag_value,
                "confidence": t.confidence,
                "source": t.source,
            }
            for t in tags
        ]
        stmt = pg_insert(DocumentTagModel).values(rows)
        stmt = stmt.on_conflict_do_nothing(
            constraint="uq_document_tag",
        )
        await self._session.execute(stmt)

    async def get_tags_for_documents(
        self, doc_ids: list[UUID]
    ) -> dict[UUID, list[Tag]]:
        if not doc_ids:
            return {}
        stmt = select(DocumentTagModel).where(
            DocumentTagModel.document_id.in_(doc_ids)
        )
        result = await self._session.execute(stmt)
        rows = result.scalars().all()

        out: dict[UUID, list[Tag]] = {}
        for r in rows:
            tag = Tag(
                tag_type=r.tag_type,
                tag_value=r.tag_value,
                confidence=r.confidence,
                source=r.source,
            )
            out.setdefault(r.document_id, []).append(tag)
        return out

    async def delete_tags_for_document(self, document_id: UUID) -> None:
        stmt = delete(DocumentTagModel).where(
            DocumentTagModel.document_id == document_id
        )
        await self._session.execute(stmt)

    async def get_top_tags(
        self,
        vault_id: UUID | None = None,
        tag_type: str | None = None,
        limit: int = 50,
    ) -> list[dict]:
        q = (
            select(
                DocumentTagModel.tag_type,
                DocumentTagModel.tag_value,
                func.count().label("count"),
            )
            .group_by(DocumentTagModel.tag_type, DocumentTagModel.tag_value)
            .order_by(func.count().desc())
            .limit(limit)
        )

        if vault_id is not None:
            from .models import DocumentModel

            q = q.join(
                DocumentModel, DocumentModel.id == DocumentTagModel.document_id
            ).where(DocumentModel.vault_id == vault_id)

        if tag_type is not None:
            q = q.where(DocumentTagModel.tag_type == tag_type)

        result = await self._session.execute(q)
        return [
            {"tag_type": r.tag_type, "tag_value": r.tag_value, "count": r.count}
            for r in result.all()
        ]

    async def get_tag_co_occurrences(
        self,
        vault_id: UUID | None = None,
        min_count: int = 2,
        limit: int = 200,
    ) -> list[dict]:
        vault_filter = ""
        params: dict = {"min_count": min_count, "limit": limit}
        if vault_id is not None:
            vault_filter = (
                "JOIN documents d1 ON d1.id = a.document_id "
                "JOIN documents d2 ON d2.id = b.document_id "
                "AND d1.vault_id = :vault_id AND d2.vault_id = :vault_id "
            )
            params["vault_id"] = vault_id

        sql = text(f"""
            SELECT
                a.tag_type  AS tag_a_type,
                a.tag_value AS tag_a_value,
                b.tag_type  AS tag_b_type,
                b.tag_value AS tag_b_value,
                COUNT(DISTINCT a.document_id) AS shared_count
            FROM document_tags a
            JOIN document_tags b
                ON a.document_id = b.document_id
                AND (a.tag_type, a.tag_value) < (b.tag_type, b.tag_value)
            {vault_filter}
            GROUP BY a.tag_type, a.tag_value, b.tag_type, b.tag_value
            HAVING COUNT(DISTINCT a.document_id) >= :min_count
            ORDER BY shared_count DESC
            LIMIT :limit
        """)

        result = await self._session.execute(sql, params)
        return [
            {
                "tag_a_type": r.tag_a_type,
                "tag_a_value": r.tag_a_value,
                "tag_b_type": r.tag_b_type,
                "tag_b_value": r.tag_b_value,
                "shared_count": r.shared_count,
            }
            for r in result.all()
        ]

    async def get_documents_by_tag(
        self,
        tag_type: str,
        tag_value: str,
        vault_id: UUID | None = None,
    ) -> list[UUID]:
        q = select(DocumentTagModel.document_id).where(
            DocumentTagModel.tag_type == tag_type,
            DocumentTagModel.tag_value == tag_value,
        )
        if vault_id is not None:
            from .models import DocumentModel

            q = q.join(
                DocumentModel, DocumentModel.id == DocumentTagModel.document_id
            ).where(DocumentModel.vault_id == vault_id)

        result = await self._session.execute(q)
        return [r[0] for r in result.all()]
