"""Async SQLAlchemy engine, session factory, and declarative Base."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_size=20,
    max_overflow=30,
    pool_pre_ping=True,
    pool_recycle=600,
    pool_timeout=30,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_session() -> AsyncSession:  # type: ignore[misc]
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create tables, enable pgVector extension, and add performance indexes."""
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)

        # Idempotent schema migrations — ADD COLUMN IF NOT EXISTS is safe to
        # run every startup and handles databases created before these columns
        # were introduced to the model.
        migrations = [
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS github_token TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS docs_base_url TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS version_aware BOOLEAN DEFAULT FALSE",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS exclude_patterns TEXT[] DEFAULT '{}'",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS metadata_extraction VARCHAR(50) DEFAULT 'none'",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS local_path TEXT DEFAULT ''",
            "ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS current_file TEXT DEFAULT ''",
            "ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS error_message TEXT DEFAULT ''",
            "ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS files_total INTEGER DEFAULT 0",
            "ALTER TABLE indexing_jobs ADD COLUMN IF NOT EXISTS files_processed INTEGER DEFAULT 0",
        ]
        for stmt in migrations:
            await conn.execute(text(stmt))

        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_documents_embedding_hnsw "
                "ON documents USING hnsw (embedding vector_cosine_ops) "
                "WITH (m = 16, ef_construction = 64)"
            )
        )
