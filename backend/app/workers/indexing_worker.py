"""Background indexing worker — one task per vault, concurrent across vaults."""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

logger = logging.getLogger(__name__)

_running_vaults: set[UUID] = set()
_lock = asyncio.Lock()

_cancelled_vaults: set[UUID] = set()
_paused_vaults: set[UUID] = set()


def request_vault_cancellation(vault_id: UUID) -> None:
    """Signal the running worker for *vault_id* to stop after the current file."""
    _cancelled_vaults.add(vault_id)


def is_vault_cancelled(vault_id: UUID) -> bool:
    return vault_id in _cancelled_vaults


def request_vault_pause(vault_id: UUID) -> None:
    """Signal the running worker for *vault_id* to pause after the current file."""
    _paused_vaults.add(vault_id)


def is_vault_paused(vault_id: UUID) -> bool:
    return vault_id in _paused_vaults


async def start_indexing_task(vault_id: UUID, resume: bool = False) -> None:
    """Run indexing for a vault as a background asyncio task.

    Creates its own database session and service instances so it is
    independent of the HTTP request lifecycle.  Prevents concurrent
    runs for the same vault while allowing multiple vaults to index
    in parallel.

    Args:
        vault_id: The ID of the vault to index
        resume: If True, resume from where a previous job left off instead of starting fresh
    """
    async with _lock:
        if vault_id in _running_vaults:
            logger.warning("Indexing already running for vault %s", vault_id)
            return
        _running_vaults.add(vault_id)

    from app.adapters.persistence.database import async_session_factory

    async with async_session_factory() as session:
        try:
            from app.adapters.persistence.vault_repo import VaultRepositoryPG
            vault_repo = VaultRepositoryPG(session)
            vault = await vault_repo.get_by_id(vault_id)

            if vault and vault.source_type.value == "api":
                service = await _build_api_indexing_service(
                    session,
                    is_cancelled=lambda: is_vault_cancelled(vault_id),
                    is_paused=lambda: is_vault_paused(vault_id),
                )
                if service is None:
                    logger.error(
                        "Embedding provider not configured — cannot index vault %s",
                        vault_id,
                    )
                    await _fail_job(session, vault_id, "Embedding provider not configured. Configure it via PUT /api/providers/embedding")
                    return
                await service.run_index(vault_id)
            else:
                service = await _build_indexing_service(
                    session,
                    is_cancelled=lambda: is_vault_cancelled(vault_id),
                    is_paused=lambda: is_vault_paused(vault_id),
                )
                if service is None:
                    logger.error(
                        "Embedding provider not configured — cannot index vault %s",
                        vault_id,
                    )
                    await _fail_job(session, vault_id, "Embedding provider not configured. Configure it via PUT /api/providers/embedding")
                    return
                await service.run_full_index(vault_id, resume=resume)
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Indexing task failed for vault %s", vault_id)
            try:
                await _fail_job(session, vault_id, "Indexing task crashed — check server logs for details.")
            except Exception:
                logger.exception("Could not mark job as failed for vault %s", vault_id)
        finally:
            _cancelled_vaults.discard(vault_id)
            _paused_vaults.discard(vault_id)
            async with _lock:
                _running_vaults.discard(vault_id)


async def _fail_job(session, vault_id: UUID, error_message: str) -> None:
    from datetime import UTC, datetime

    from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
    from app.domain.entities import IndexingStatus

    job_repo = IndexingJobRepositoryPG(session)
    job = await job_repo.get_latest_by_vault(vault_id)
    if job and job.status in (IndexingStatus.RUNNING, IndexingStatus.PENDING):
        job.status = IndexingStatus.FAILED
        job.error_message = error_message
        job.completed_at = datetime.now(UTC)
        await job_repo.update(job)
        await session.commit()


def is_vault_indexing(vault_id: UUID) -> bool:
    return vault_id in _running_vaults


async def _build_indexing_service(session, is_cancelled=None, is_paused=None):
    """Build an IndexingService with fresh adapter instances using the provided session."""
    from app.adapters.docling.processor import DoclingProcessor
    from app.adapters.git.client import GitClient
    from app.adapters.persistence.ai_provider_repo import AIProviderRepository
    from app.adapters.persistence.document_repo import DocumentRepositoryPG
    from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
    from app.adapters.persistence.tag_repo import TagRepository
    from app.adapters.persistence.vault_repo import VaultRepositoryPG
    from app.application.ai_provider_service import AIProviderService
    from app.application.classification_service import ClassificationService
    from app.application.file_discovery import FileDiscovery
    from app.application.indexing_service import IndexingService
    from app.config import settings

    ai_svc = AIProviderService(repo=AIProviderRepository(session))
    embedder = await ai_svc.get_embedding_provider()
    if embedder is None:
        return None

    ai_provider = await ai_svc.get_ai_provider()

    return IndexingService(
        git=GitClient(),
        processor=DoclingProcessor(max_tokens=settings.CHUNK_MAX_TOKENS),
        embedder=embedder,
        document_repo=DocumentRepositoryPG(session),
        vault_repo=VaultRepositoryPG(session),
        job_repo=IndexingJobRepositoryPG(session),
        file_discovery=FileDiscovery(),
        repo_cache_dir=settings.REPO_CACHE_DIR,
        session=session,
        classification_service=ClassificationService(ai_provider=ai_provider),
        tag_repo=TagRepository(session),
        is_cancelled=is_cancelled,
        is_paused=is_paused,
    )


async def _build_api_indexing_service(session, is_cancelled=None, is_paused=None):
    """Build an ApiIndexingService with fresh adapter instances."""
    from app.adapters.persistence.ai_provider_repo import AIProviderRepository
    from app.adapters.persistence.document_repo import DocumentRepositoryPG
    from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
    from app.adapters.persistence.vault_repo import VaultRepositoryPG
    from app.application.ai_provider_service import AIProviderService
    from app.application.api_indexing_service import ApiIndexingService

    ai_svc = AIProviderService(repo=AIProviderRepository(session))
    embedder = await ai_svc.get_embedding_provider()
    if embedder is None:
        return None

    return ApiIndexingService(
        embedder=embedder,
        document_repo=DocumentRepositoryPG(session),
        vault_repo=VaultRepositoryPG(session),
        job_repo=IndexingJobRepositoryPG(session),
        session=session,
        is_cancelled=is_cancelled,
        is_paused=is_paused,
    )
