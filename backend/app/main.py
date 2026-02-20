"""FastAPI application factory — lifespan, middleware, routers."""

from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.mcp.server import setup_mcp
from app.adapters.memory import create_mem0_client, set_mem0_client
from app.adapters.persistence.ai_provider_repo import AIProviderRepository
from app.adapters.persistence.database import async_session_factory, init_db
from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
from app.adapters.persistence.vault_repo import VaultRepositoryPG
from app.api import api_router
from app.application.ai_provider_service import AIProviderService
from app.config import settings
from app.domain.entities import MetadataExtraction, ProviderSlot, SourceType, Vault
from app.logging_config import setup_logging
from app.middleware import RequestIDMiddleware, register_exception_handlers
from app.workers.indexing_worker import start_indexing_task

setup_logging()
logger = structlog.stdlib.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Harmony - Knowledge Vault...")
    await init_db()
    logger.info("Database initialised")

    # Load AI provider configs from DB for mem0 initialisation
    embedding_config = None
    ai_config = None
    async with async_session_factory() as session:
        ai_svc = AIProviderService(repo=AIProviderRepository(session))
        embedding_config = await ai_svc.get_config(ProviderSlot.EMBEDDING)
        ai_config = await ai_svc.get_config(ProviderSlot.AI)

    mem0_client = create_mem0_client(
        settings,
        embedding_config=embedding_config,
        ai_config=ai_config,
    )
    set_mem0_client(mem0_client)
    if mem0_client:
        logger.info("mem0 memory layer initialised")

    await _recover_stuck_jobs()

    seeded_vault_ids: list[UUID] = []
    if settings.AUTO_SEED_VAULTS:
        seeded_vault_ids = await _seed_default_vaults()

    for vid in seeded_vault_ids:
        logger.info(
            "Auto-triggering indexing for newly seeded vault", vault_id=str(vid)
        )
        asyncio.create_task(start_indexing_task(vid))

    yield
    logger.info("Shutting down Harmony - Knowledge Vault")


async def _recover_stuck_jobs() -> None:
    """On startup, mark any jobs left in 'running' or 'pending' state as failed."""
    from sqlalchemy import text

    async with async_session_factory() as session:
        result = await session.execute(
            text(
                "UPDATE indexing_jobs SET status = 'failed', "
                "error_message = 'Interrupted — server restarted while indexing was in progress. Re-trigger indexing to resume.', "
                "completed_at = NOW() "
                "WHERE status IN ('running', 'pending') "
                "RETURNING id, vault_id"
            )
        )
        recovered = result.fetchall()
        await session.commit()

    if recovered:
        logger.warning(
            "Recovered stuck indexing jobs on startup",
            count=len(recovered),
            job_ids=[str(r.id) for r in recovered],
        )


async def _seed_default_vaults() -> list[UUID]:
    """Seed vaults from seed_vaults.json, return IDs of newly created git vaults."""
    seed_file = Path(__file__).parent.parent / "seed_vaults.json"
    if not seed_file.exists():
        logger.info("No seed_vaults.json found, skipping vault seeding")
        return []

    with open(seed_file) as f:
        vault_defs = json.load(f)

    new_vault_ids: list[UUID] = []

    async with async_session_factory() as session:
        repo = VaultRepositoryPG(session)
        for vdef in vault_defs:
            existing = await repo.get_by_name(vdef["name"])
            if existing:
                logger.info("Vault already exists, skipping", vault=vdef["name"])
                continue

            vault = Vault(
                name=vdef["name"],
                description=vdef.get("description", ""),
                source_type=SourceType(vdef.get("source_type", "git")),
                repo_url=vdef.get("repo_url"),
                branch=vdef.get("branch", "main"),
                file_extensions=vdef.get("file_extensions", [".adoc"]),
                exclude_patterns=vdef.get("exclude_patterns", []),
                version_aware=vdef.get("version_aware", False),
                metadata_extraction=MetadataExtraction(
                    vdef.get("metadata_extraction", "none")
                ),
            )
            created = await repo.create(vault)
            logger.info("Seeded vault", vault=vault.name)

            if created.source_type == SourceType.GIT and created.enabled:
                new_vault_ids.append(created.id)

        await session.commit()

    return new_vault_ids


def create_app() -> FastAPI:
    app = FastAPI(
        title="Harmony - Knowledge Vault",
        description="Multi-vault RAG knowledge platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS.split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )

    register_exception_handlers(app)
    app.include_router(api_router)
    setup_mcp(app)

    return app


app = create_app()
