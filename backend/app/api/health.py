"""Health check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.persistence.database import get_session

router = APIRouter()


@router.get("/health")
async def health(session: AsyncSession = Depends(get_session)):
    try:
        result = await session.execute(text("SELECT 1"))
        db_ok = result.scalar() == 1
    except Exception:
        db_ok = False

    vault_count = 0
    if db_ok:
        try:
            from app.adapters.persistence.models import VaultModel
            from sqlalchemy import func, select

            result = await session.execute(
                select(func.count(VaultModel.id))
            )
            vault_count = result.scalar() or 0
        except Exception:
            pass

    return {
        "status": "healthy" if db_ok else "degraded",
        "database": "connected" if db_ok else "disconnected",
        "vault_count": vault_count,
    }
