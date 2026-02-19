"""Background indexing worker — one task per vault, concurrent across vaults."""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

logger = logging.getLogger(__name__)

_running_vaults: set[UUID] = set()
_lock = asyncio.Lock()

# Vault IDs for which cancellation has been requested via the API.
# One job runs per vault, so keying by vault_id is sufficient.
# The _index_files loop checks this set before processing each file.
_cancelled_vaults: set[UUID] = set()

# Vault IDs for which a pause has been requested.  The worker will stop after
# the current file and leave the job in PAUSED state so it can be resumed.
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
                service = _build_api_indexing_service(
                    session,
                    is_cancelled=lambda: is_vault_cancelled(vault_id),
                    is_paused=lambda: is_vault_paused(vault_id),
                )
                await service.run_index(vault_id)
            else:
                service = _build_indexing_service(
                    session,
                    is_cancelled=lambda: is_vault_cancelled(vault_id),
                    is_paused=lambda: is_vault_paused(vault_id),
                )
                await service.run_full_index(vault_id, resume=resume)
            # Final commit for completion status
            await session.commit()
        except Exception:
            await session.rollback()
            logger.exception("Indexing task failed for vault %s", vault_id)
            try:
                from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
                from app.domain.entities import IndexingStatus
                from datetime import UTC, datetime

                job_repo = IndexingJobRepositoryPG(session)
                job = await job_repo.get_latest_by_vault(vault_id)
                if job and job.status in (IndexingStatus.RUNNING, IndexingStatus.PENDING):
                    job.status = IndexingStatus.FAILED
                    job.error_message = "Indexing task crashed — check server logs for details."
                    job.completed_at = datetime.now(UTC)
                    await job_repo.update(job)
                    await session.commit()
            except Exception:
                logger.exception("Could not mark job as failed for vault %s", vault_id)
        finally:
            _cancelled_vaults.discard(vault_id)
            _paused_vaults.discard(vault_id)
            async with _lock:
                _running_vaults.discard(vault_id)


def is_vault_indexing(vault_id: UUID) -> bool:
    return vault_id in _running_vaults


def _build_indexing_service(session, is_cancelled=None, is_paused=None):
    """Build an IndexingService with fresh adapter instances using the provided session."""
    from app.adapters.docling.processor import DoclingProcessor
    from app.adapters.embeddings.azure_openai_embedder import AzureOpenAIEmbedder
    from app.adapters.git.client import GitClient
    from app.adapters.persistence.document_repo import DocumentRepositoryPG
    from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
    from app.adapters.persistence.vault_repo import VaultRepositoryPG
    from app.application.classification_service import ClassificationService
    from app.application.file_discovery import FileDiscovery
    from app.application.indexing_service import IndexingService
    from app.config import settings

    return IndexingService(
        git=GitClient(),
        processor=DoclingProcessor(max_tokens=settings.CHUNK_MAX_TOKENS),
        embedder=AzureOpenAIEmbedder(
            endpoint=settings.AZURE_OPENAI_ENDPOINT,
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.AZURE_OPENAI_API_VERSION,
            deployment=settings.EMBEDDING_DEPLOYMENT,
        ),
        document_repo=DocumentRepositoryPG(session),
        vault_repo=VaultRepositoryPG(session),
        job_repo=IndexingJobRepositoryPG(session),
        file_discovery=FileDiscovery(),
        repo_cache_dir=settings.REPO_CACHE_DIR,
        session=session,
        classification_service=ClassificationService(
            endpoint=settings.AZURE_OPENAI_ENDPOINT,
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.CLASSIFICATION_API_VERSION,
            deployment=settings.CLASSIFICATION_DEPLOYMENT,
        ),
        is_cancelled=is_cancelled,
        is_paused=is_paused,
    )


def _build_api_indexing_service(session, is_cancelled=None, is_paused=None):
    """Build an ApiIndexingService with fresh adapter instances."""
    from app.adapters.embeddings.azure_openai_embedder import AzureOpenAIEmbedder
    from app.adapters.persistence.document_repo import DocumentRepositoryPG
    from app.adapters.persistence.indexing_job_repo import IndexingJobRepositoryPG
    from app.adapters.persistence.vault_repo import VaultRepositoryPG
    from app.application.api_indexing_service import ApiIndexingService
    from app.config import settings

    return ApiIndexingService(
        embedder=AzureOpenAIEmbedder(
            endpoint=settings.AZURE_OPENAI_ENDPOINT,
            api_key=settings.AZURE_OPENAI_API_KEY,
            api_version=settings.AZURE_OPENAI_API_VERSION,
            deployment=settings.EMBEDDING_DEPLOYMENT,
        ),
        document_repo=DocumentRepositoryPG(session),
        vault_repo=VaultRepositoryPG(session),
        job_repo=IndexingJobRepositoryPG(session),
        session=session,
        is_cancelled=is_cancelled,
        is_paused=is_paused,
    )
