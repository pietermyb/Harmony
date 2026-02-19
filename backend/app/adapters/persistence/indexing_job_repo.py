"""IndexingJobRepositoryPG — PostgreSQL implementation."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import IndexingJob, IndexingStatus

from .models import IndexingJobModel


class IndexingJobRepositoryPG:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, job: IndexingJob) -> IndexingJob:
        model = _to_model(job)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_id(self, job_id: UUID) -> IndexingJob | None:
        result = await self._session.execute(
            select(IndexingJobModel).where(IndexingJobModel.id == job_id)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def get_latest_by_vault(self, vault_id: UUID) -> IndexingJob | None:
        result = await self._session.execute(
            select(IndexingJobModel)
            .where(IndexingJobModel.vault_id == vault_id)
            .order_by(IndexingJobModel.started_at.desc())
            .limit(1)
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model else None

    async def get_latest_per_vault(self) -> dict[UUID, IndexingJob]:
        """Return the latest indexing job per vault in a single query."""
        latest_subq = (
            select(
                IndexingJobModel.vault_id,
                func.max(IndexingJobModel.started_at).label("max_started"),
            )
            .group_by(IndexingJobModel.vault_id)
            .subquery()
        )
        stmt = select(IndexingJobModel).join(
            latest_subq,
            (IndexingJobModel.vault_id == latest_subq.c.vault_id)
            & (IndexingJobModel.started_at == latest_subq.c.max_started),
        )
        result = await self._session.execute(stmt)
        return {model.vault_id: _to_entity(model) for model in result.scalars().all()}

    async def list_jobs(
        self,
        vault_id: UUID | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[IndexingJob]:
        stmt = select(IndexingJobModel).order_by(IndexingJobModel.started_at.desc())
        if vault_id:
            stmt = stmt.where(IndexingJobModel.vault_id == vault_id)
        stmt = stmt.offset(offset).limit(limit)
        result = await self._session.execute(stmt)
        return [_to_entity(m) for m in result.scalars().all()]

    async def delete(self, job_id: UUID) -> bool:
        result = await self._session.execute(
            delete(IndexingJobModel).where(IndexingJobModel.id == job_id)
        )
        await self._session.flush()
        return result.rowcount > 0

    async def update(self, job: IndexingJob) -> IndexingJob:
        await self._session.execute(
            update(IndexingJobModel)
            .where(IndexingJobModel.id == job.id)
            .values(
                status=job.status.value,
                commit_sha=job.commit_sha,
                completed_at=job.completed_at,
                documents_processed=job.documents_processed,
                files_total=job.files_total,
                files_processed=job.files_processed,
                current_file=job.current_file,
                error_message=job.error_message,
            )
        )
        await self._session.flush()
        return await self.get_by_id(job.id)  # type: ignore[return-value]


def _to_model(job: IndexingJob) -> IndexingJobModel:
    return IndexingJobModel(
        id=job.id,
        vault_id=job.vault_id,
        status=job.status.value,
        commit_sha=job.commit_sha,
        started_at=job.started_at,
        completed_at=job.completed_at,
        documents_processed=job.documents_processed,
        files_total=job.files_total,
        files_processed=job.files_processed,
        current_file=job.current_file,
        error_message=job.error_message,
    )


def _to_entity(model: IndexingJobModel) -> IndexingJob:
    return IndexingJob(
        id=model.id,
        vault_id=model.vault_id,
        status=IndexingStatus(model.status),
        commit_sha=model.commit_sha,
        started_at=model.started_at,
        completed_at=model.completed_at,
        documents_processed=model.documents_processed,
        files_total=model.files_total,
        files_processed=model.files_processed,
        current_file=model.current_file,
        error_message=model.error_message,
    )
