"""Full and incremental indexing orchestrator — per-vault."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from app.domain.entities import Document, IndexingJob, IndexingStatus
from app.domain.exceptions import IndexingAlreadyRunning, VaultNotFound
from app.domain.protocols import (
    DocProcessorPort,
    DocumentRepository,
    EmbeddingPort,
    GitPort,
    IndexingJobRepository,
    VaultRepository,
)

from .file_discovery import FileDiscovery

logger = logging.getLogger(__name__)

BATCH_SIZE = 100


class IndexingService:
    def __init__(
        self,
        git: GitPort,
        processor: DocProcessorPort,
        embedder: EmbeddingPort,
        document_repo: DocumentRepository,
        vault_repo: VaultRepository,
        job_repo: IndexingJobRepository,
        file_discovery: FileDiscovery,
        repo_cache_dir: str = "/data/repo-cache",
    ) -> None:
        self._git = git
        self._processor = processor
        self._embedder = embedder
        self._doc_repo = document_repo
        self._vault_repo = vault_repo
        self._job_repo = job_repo
        self._file_discovery = file_discovery
        self._repo_cache_dir = repo_cache_dir

    async def run_full_index(self, vault_id: UUID) -> IndexingJob:
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))

        latest_job = await self._job_repo.get_latest_by_vault(vault_id)
        if latest_job and latest_job.status == IndexingStatus.RUNNING:
            raise IndexingAlreadyRunning(vault.name)

        job = IndexingJob(vault_id=vault_id, status=IndexingStatus.RUNNING)
        job = await self._job_repo.create(job)

        try:
            cache_dir = str(Path(self._repo_cache_dir) / vault.name)
            commit_sha = await self._git.clone_or_pull(
                vault.repo_url or "", cache_dir, vault.branch
            )
            job.commit_sha = commit_sha

            all_files = await self._git.list_files(
                cache_dir, vault.file_extensions
            )

            latest_versions = None
            if vault.version_aware:
                latest_versions = self._file_discovery.resolve_latest_versions(
                    cache_dir
                )

            indexable = self._file_discovery.filter_indexable_files(
                all_files, vault, latest_versions
            )
            job.files_total = len(indexable)
            await self._job_repo.update(job)

            logger.info(
                "Indexing vault=%s files=%d (filtered from %d)",
                vault.name,
                len(indexable),
                len(all_files),
            )

            await self._doc_repo.delete_by_vault(vault_id)

            batch: list[Document] = []
            for file_path in indexable:
                try:
                    metadata = self._file_discovery.extract_metadata(
                        file_path, vault.metadata_extraction, cache_dir
                    )
                    chunks = self._processor.process_file(file_path)
                    if not chunks:
                        continue

                    texts = [c.text for c in chunks]
                    embeddings = await self._embedder.embed_batch(texts)

                    for chunk, emb in zip(chunks, embeddings):
                        doc = Document(
                            vault_id=vault_id,
                            file_path=file_path,
                            title=chunk.heading or Path(file_path).stem,
                            content=chunk.text,
                            chunk_index=chunk.index,
                            source_repo=vault.repo_url or "",
                            metadata=metadata,
                            embedding=emb,
                            product=metadata.get("product", ""),
                            version=metadata.get("version", ""),
                            capability=metadata.get("capability", ""),
                            platform=metadata.get("platform", ""),
                            content_type=metadata.get("content_type", ""),
                        )
                        batch.append(doc)

                    if len(batch) >= BATCH_SIZE:
                        await self._doc_repo.save_batch(batch)
                        job.documents_processed += len(batch)
                        batch = []

                except Exception:
                    logger.exception("Failed to process file: %s", file_path)

            if batch:
                await self._doc_repo.save_batch(batch)
                job.documents_processed += len(batch)

            job.status = IndexingStatus.COMPLETED
            job.completed_at = datetime.utcnow()
            logger.info(
                "Indexing complete vault=%s docs=%d",
                vault.name,
                job.documents_processed,
            )

        except Exception as exc:
            job.status = IndexingStatus.FAILED
            job.error_message = str(exc)
            job.completed_at = datetime.utcnow()
            logger.exception("Indexing failed vault=%s", vault.name)

        await self._job_repo.update(job)
        return job
