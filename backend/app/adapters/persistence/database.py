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
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=600,
    pool_timeout=15,
    connect_args={
        "server_settings": {
            # Kill any query that runs longer than 25 seconds so a slow
            # Azure OpenAI timeout or runaway vector scan can't monopolise
            # a connection indefinitely.
            "statement_timeout": "25000",
        }
    },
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

        # Ensure tag_models is imported so Base.metadata knows about document_tags
        import app.adapters.persistence.tag_models  # noqa: F401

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
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_base_url TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_spec_url TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_auth_type VARCHAR(20)",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_auth_username TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_auth_password TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_auth_token TEXT",
            "ALTER TABLE vaults ADD COLUMN IF NOT EXISTS api_endpoints TEXT[]",
        ]
        for stmt in migrations:
            await conn.execute(text(stmt))

        # document_tags table and indexes (idempotent)
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS document_tags (
                id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                tag_type    VARCHAR(50) NOT NULL,
                tag_value   VARCHAR(255) NOT NULL,
                confidence  FLOAT DEFAULT 0.5,
                source      VARCHAR(20) DEFAULT 'heuristic',
                created_at  TIMESTAMPTZ DEFAULT now()
            )
        """))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_document_tags_doc "
            "ON document_tags (document_id)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_document_tags_type "
            "ON document_tags (tag_type, tag_value)"
        ))
        await conn.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_document_tag "
            "ON document_tags (document_id, tag_type, tag_value)"
        ))

        # Ensure the embedding column accepts the configured dimension.
        # Older schema versions hardcoded vector(1536); read the current
        # embedding provider config and reconcile the column + HNSW index.
        from app.adapters.persistence.ai_provider_repo import AIProviderRepository
        from app.adapters.persistence.models import AIProviderModel

        emb_row = (
            await conn.execute(
                text(
                    "SELECT embedding_dim FROM ai_providers "
                    "WHERE slot = 'embedding' AND embedding_dim IS NOT NULL "
                    "LIMIT 1"
                )
            )
        ).fetchone()
        desired_dim: int | None = emb_row[0] if emb_row else None

        col_info = (
            await conn.execute(
                text(
                    "SELECT atttypmod FROM pg_attribute "
                    "WHERE attrelid = 'documents'::regclass "
                    "AND attname = 'embedding'"
                )
            )
        ).fetchone()
        current_dim: int | None = None
        if col_info and col_info[0] != -1:
            current_dim = col_info[0]

        if desired_dim and current_dim != desired_dim:
            await conn.execute(
                text("DROP INDEX IF EXISTS idx_documents_embedding_hnsw")
            )
            await conn.execute(
                text(
                    f"ALTER TABLE documents "
                    f"ALTER COLUMN embedding TYPE vector({desired_dim}) "
                    f"USING NULL::vector({desired_dim})"
                )
            )
            current_dim = desired_dim
        elif current_dim and not desired_dim:
            await conn.execute(
                text("DROP INDEX IF EXISTS idx_documents_embedding_hnsw")
            )
            await conn.execute(
                text(
                    "ALTER TABLE documents "
                    "ALTER COLUMN embedding TYPE vector USING embedding::vector"
                )
            )
            current_dim = None

        if current_dim:
            await conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS idx_documents_embedding_hnsw "
                    "ON documents USING hnsw (embedding vector_cosine_ops) "
                    "WITH (m = 16, ef_construction = 64)"
                )
            )

        # ---------------------------------------------------------------------------
        # Performance indexes (all idempotent via IF NOT EXISTS)
        # ---------------------------------------------------------------------------

        # pg_trgm enables GIN index for ILIKE prefix/substring matching on title.
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))

        # Partial GIN trigram on title, scoped to chunk_index=0 (first chunks only).
        # Powers suggest_titles which does:  WHERE title ILIKE 'prefix%' AND chunk_index=0
        # Without this index, every title search is a full sequential scan.
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_documents_title_trgm "
                "ON documents USING gin (title gin_trgm_ops) "
                "WHERE chunk_index = 0"
            )
        )

        # Composite index for indexing_jobs sorted by recency per vault.
        # Powers both get_latest_by_vault (ORDER BY started_at DESC LIMIT 1)
        # and the batch get_latest_per_vault subquery (GROUP BY + MAX(started_at)).
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_indexing_jobs_vault_started "
                "ON indexing_jobs (vault_id, started_at DESC)"
            )
        )

        # Composite (vault_id, product) for list_products when a vault filter is
        # applied, and for vector search pre-filtering on product within a vault.
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_documents_vault_product "
                "ON documents (vault_id, product) "
                "WHERE product != ''"
            )
        )

        # Index on file_path to support list_sources ORDER BY file_path and the
        # GROUP BY file_path aggregations without a full sequential sort.
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_documents_file_path "
                "ON documents (file_path)"
            )
        )

        # Partial index on vaults.enabled to speed up the enabled-only filter used
        # in search_by_embedding when no vault_ids are specified (JOIN vaults WHERE
        # enabled = TRUE), and in vault listing with enabled_only=True.
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS idx_vaults_enabled "
                "ON vaults (id) WHERE enabled = TRUE"
            )
        )
