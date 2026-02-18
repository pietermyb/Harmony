"""FastAPI application factory — lifespan, middleware, routers."""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.mcp.server import setup_mcp
from app.adapters.persistence.database import async_session_factory, init_db
from app.adapters.persistence.vault_repo import VaultRepositoryPG
from app.api import api_router
from app.config import settings
from app.domain.entities import MetadataExtraction, SourceType, Vault

logger = logging.getLogger(__name__)

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Knowledge Vault...")
    await init_db()
    logger.info("Database initialised")

    if settings.AUTO_SEED_VAULTS:
        await _seed_default_vaults()

    yield
    logger.info("Shutting down Knowledge Vault")


async def _seed_default_vaults() -> None:
    seed_file = Path(__file__).parent.parent / "seed_vaults.json"
    if not seed_file.exists():
        logger.info("No seed_vaults.json found, skipping vault seeding")
        return

    with open(seed_file) as f:
        vault_defs = json.load(f)

    async with async_session_factory() as session:
        repo = VaultRepositoryPG(session)
        for vdef in vault_defs:
            existing = await repo.get_by_name(vdef["name"])
            if existing:
                logger.info("Vault '%s' already exists, skipping", vdef["name"])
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
            await repo.create(vault)
            logger.info("Seeded vault: %s", vault.name)

        await session.commit()


def create_app() -> FastAPI:
    app = FastAPI(
        title="RnD Knowledge Vault",
        description="Multi-vault RAG knowledge platform",
        version="0.1.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS.split(","),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)
    setup_mcp(app)

    return app


app = create_app()
