"""Health check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.persistence.database import get_session
from app.adapters.persistence.models import AIProviderModel, IndexingJobModel, VaultModel
from app.config import settings

router = APIRouter()


@router.get("/health")
async def health(session: AsyncSession = Depends(get_session)):
    try:
        result = await session.execute(text("SELECT 1"))
        db_ok = result.scalar() == 1
    except Exception:
        db_ok = False

    vault_count = 0
    index_status: dict | None = None
    memory_count: int | None = None
    embedding_provider: dict | None = None
    ai_provider: dict | None = None

    if db_ok:
        try:
            result = await session.execute(select(func.count(VaultModel.id)))
            vault_count = result.scalar() or 0

            latest_job_result = await session.execute(
                select(IndexingJobModel)
                .order_by(IndexingJobModel.started_at.desc())
                .limit(1)
            )
            latest_job = latest_job_result.scalar_one_or_none()
            if latest_job:
                index_status = {
                    "status": latest_job.status,
                    "vault_id": str(latest_job.vault_id),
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
                }

            if settings.MEM0_ENABLED:
                try:
                    result = await session.execute(
                        text("SELECT COUNT(*) FROM mem0_memories")
                    )
                    memory_count = result.scalar() or 0
                except Exception:
                    memory_count = None

            # Provider status
            provider_rows = await session.execute(select(AIProviderModel))
            for row in provider_rows.scalars().all():
                info = {
                    "status": "configured",
                    "provider_type": row.provider_type,
                    "model": row.model,
                }
                if row.slot == "embedding":
                    embedding_provider = info
                elif row.slot == "ai":
                    ai_provider = info

        except Exception:
            pass

    response = {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "vault_count": vault_count,
        "last_index": index_status,
        "backend_port": settings.BACKEND_HOST_PORT,
        "mem0_enabled": settings.MEM0_ENABLED,
        "embedding_provider": embedding_provider or {"status": "not_configured"},
        "ai_provider": ai_provider or {"status": "not_configured"},
    }

    if memory_count is not None:
        response["memory_count"] = memory_count

    return response
