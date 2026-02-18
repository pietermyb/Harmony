"""Full and incremental indexing orchestrator — per-vault."""

from __future__ import annotations

import gc
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.domain.entities import Document, IndexingJob, IndexingStatus, Vault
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

BATCH_SIZE = 20  # Reduced for better memory management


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
        session = None,
    ) -> None:
        self._git = git
        self._processor = processor
        self._embedder = embedder
        self._doc_repo = document_repo
        self._vault_repo = vault_repo
        self._job_repo = job_repo
        self._file_discovery = file_discovery
        self._repo_cache_dir = repo_cache_dir
        self._session = session

    # ------------------------------------------------------------------
    # Full index
    # ------------------------------------------------------------------

    async def run_full_index(self, vault_id: UUID, resume: bool = False) -> IndexingJob:
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))

        if resume:
            job = await self._resume_or_create_job(vault)
        else:
            job = await self._create_job(vault)
        
        # Commit immediately so job is visible in UI
        if self._session:
            await self._session.commit()

        try:
            cache_dir = str(Path(self._repo_cache_dir) / vault.name)
            cache_path = Path(cache_dir)
            
            # Skip git operations - expect user to manually clone
            if not cache_path.exists():
                raise RuntimeError(
                    f"Repository not found at {cache_dir}. "
                    f"Please manually clone the repository to this location before indexing."
                )
            
            # Try to get commit SHA if it's a git repo, otherwise use timestamp
            if (cache_path / ".git").exists():
                try:
                    commit_sha = await self._git.get_last_commit_hash(cache_dir)
                except Exception:
                    commit_sha = datetime.now(UTC).isoformat()
            else:
                commit_sha = datetime.now(UTC).isoformat()
            
            job.commit_sha = commit_sha

            indexable = await self._discover_files(vault, cache_dir)
            job.files_total = len(indexable)
            await self._job_repo.update(job)
            
            # Commit so UI sees file count
            if self._session:
                await self._session.commit()

            logger.info("Full index vault=%s files=%d", vault.name, len(indexable))

            # If resuming, skip already-indexed files
            if resume:
                already_indexed = await self._doc_repo.get_indexed_file_paths(vault_id)
                indexable = [f for f in indexable if f not in already_indexed]
                logger.info(
                    "Resuming indexing vault=%s already=%d remaining=%d",
                    vault.name,
                    len(already_indexed),
                    len(indexable),
                )
            else:
                # Fresh start - delete all existing documents
                await self._doc_repo.delete_by_vault(vault_id)
            
            job = await self._index_files(indexable, vault, cache_dir, job)

            job.status = IndexingStatus.COMPLETED
            job.current_file = ""
            job.completed_at = datetime.now(UTC)
            logger.info(
                "Indexing complete vault=%s docs=%d",
                vault.name,
                job.documents_processed,
            )

        except Exception as exc:
            job.status = IndexingStatus.FAILED
            job.current_file = ""
            job.error_message = str(exc)
            job.completed_at = datetime.now(UTC)
            logger.exception("Indexing failed vault=%s", vault.name)

        await self._job_repo.update(job)
        return job

    # ------------------------------------------------------------------
    # Incremental index
    # ------------------------------------------------------------------

    async def run_incremental_index(self, vault_id: UUID) -> IndexingJob:
        """Only process files changed since the last successful commit."""
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))

        last_job = await self._job_repo.get_latest_by_vault(vault_id)
        last_sha = (
            last_job.commit_sha
            if last_job and last_job.status == IndexingStatus.COMPLETED
            else ""
        )

        if not last_sha:
            logger.info(
                "No prior successful index for vault=%s, running full index",
                vault.name,
            )
            return await self.run_full_index(vault_id)

        job = await self._create_job(vault)
        
        # Commit immediately so job is visible in UI
        if self._session:
            await self._session.commit()

        try:
            cache_dir = str(Path(self._repo_cache_dir) / vault.name)
            cache_path = Path(cache_dir)
            
            # Skip git operations - expect user to manually update
            if not cache_path.exists():
                raise RuntimeError(
                    f"Repository not found at {cache_dir}. "
                    f"Please manually clone the repository to this location before indexing."
                )
            
            # Try to get commit SHA if it's a git repo, otherwise use timestamp
            if (cache_path / ".git").exists():
                try:
                    commit_sha = await self._git.get_last_commit_hash(cache_dir)
                except Exception:
                    commit_sha = datetime.now(UTC).isoformat()
            else:
                commit_sha = datetime.now(UTC).isoformat()
            
            job.commit_sha = commit_sha

            if commit_sha == last_sha:
                logger.info("No new commits for vault=%s, skipping", vault.name)
                job.status = IndexingStatus.COMPLETED
                job.completed_at = datetime.now(UTC)
                await self._job_repo.update(job)
                return job

            # For incremental index when git is available
            changed = []
            if (cache_path / ".git").exists():
                try:
                    changed = await self._git.get_changed_files(
                        cache_dir, last_sha, vault.file_extensions
                    )
                except Exception:
                    logger.warning("Could not get changed files, falling back to full index")
                    return await self.run_full_index(vault_id)
            else:
                # No git history, do full re-index
                logger.info("No git repository, running full re-index")
                return await self.run_full_index(vault_id)

            latest_versions = None
            if vault.version_aware:
                latest_versions = self._file_discovery.resolve_latest_versions(
                    cache_dir
                )

            indexable = self._file_discovery.filter_indexable_files(
                changed, vault, latest_versions
            )
            job.files_total = len(indexable)
            await self._job_repo.update(job)

            logger.info(
                "Incremental index vault=%s changed=%d indexable=%d",
                vault.name,
                len(changed),
                len(indexable),
            )

            await self._doc_repo.delete_by_file_paths(vault_id, indexable)

            job = await self._index_files(indexable, vault, cache_dir, job)

            await self.delete_stale_documents(vault_id, cache_dir, vault)

            job.status = IndexingStatus.COMPLETED
            job.current_file = ""
            job.completed_at = datetime.now(UTC)
            logger.info(
                "Incremental index complete vault=%s docs=%d",
                vault.name,
                job.documents_processed,
            )

        except Exception as exc:
            job.status = IndexingStatus.FAILED
            job.current_file = ""
            job.error_message = str(exc)
            job.completed_at = datetime.now(UTC)
            logger.exception("Incremental indexing failed vault=%s", vault.name)

        await self._job_repo.update(job)
        return job

    # ------------------------------------------------------------------
    # Stale document cleanup
    # ------------------------------------------------------------------

    async def delete_stale_documents(
        self, vault_id: UUID, cache_dir: str, vault: Vault
    ) -> int:
        """Remove documents whose source files no longer exist or are excluded."""
        all_files = await self._git.list_files(cache_dir, vault.file_extensions)
        latest_versions = None
        if vault.version_aware:
            latest_versions = self._file_discovery.resolve_latest_versions(cache_dir)
        current_paths = set(
            self._file_discovery.filter_indexable_files(
                all_files, vault, latest_versions
            )
        )

        existing_docs = await self._doc_repo.list_documents(
            offset=0, limit=100_000, vault_id=vault_id
        )
        stale_paths = {
            d.file_path
            for d in existing_docs
            if d.file_path not in current_paths and d.source_repo != "manual"
        }

        if stale_paths:
            count = await self._doc_repo.delete_by_file_paths(
                vault_id, list(stale_paths)
            )
            logger.info("Removed %d stale documents from vault=%s", count, vault.name)
            return count
        return 0

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _create_job(self, vault: Vault) -> IndexingJob:
        latest_job = await self._job_repo.get_latest_by_vault(vault.id)
        if latest_job and latest_job.status == IndexingStatus.RUNNING:
            raise IndexingAlreadyRunning(vault.name)

        job = IndexingJob(vault_id=vault.id, status=IndexingStatus.RUNNING)
        return await self._job_repo.create(job)

    async def _resume_or_create_job(self, vault: Vault) -> IndexingJob:
        """Resume existing running job or create a new one."""
        latest_job = await self._job_repo.get_latest_by_vault(vault.id)
        if latest_job and latest_job.status == IndexingStatus.RUNNING:
            logger.info(
                "Resuming existing job vault=%s docs_processed=%d",
                vault.name,
                latest_job.documents_processed,
            )
            return latest_job

        job = IndexingJob(vault_id=vault.id, status=IndexingStatus.RUNNING)
        return await self._job_repo.create(job)

    async def _discover_files(self, vault: Vault, cache_dir: str) -> list[str]:
        all_files = await self._git.list_files(cache_dir, vault.file_extensions)

        latest_versions = None
        if vault.version_aware:
            latest_versions = self._file_discovery.resolve_latest_versions(cache_dir)

        return self._file_discovery.filter_indexable_files(
            all_files, vault, latest_versions
        )

    async def _index_files(
        self,
        files: list[str],
        vault: Vault,
        cache_dir: str,
        job: IndexingJob,
    ) -> IndexingJob:
        batch: list[Document] = []
        files_ok = 0
        files_err = 0

        for file_path in files:
            try:
                # Update job to show current file being processed
                job.current_file = file_path
                await self._job_repo.update(job)
                
                metadata = self._file_discovery.extract_metadata(
                    file_path, vault.metadata_extraction, cache_dir, vault.docs_base_url
                )
                chunks = self._processor.process_file(file_path)
                if not chunks:
                    continue

                # Process chunks in smaller groups to reduce memory usage
                MAX_CHUNKS_PER_FILE = 50
                for chunk_group_start in range(0, len(chunks), MAX_CHUNKS_PER_FILE):
                    chunk_group = chunks[chunk_group_start:chunk_group_start + MAX_CHUNKS_PER_FILE]
                    texts = [c.text for c in chunk_group]
                    embeddings = await self._embedder.embed_batch(texts)

                    for chunk, emb in zip(chunk_group, embeddings):
                        doc = Document(
                            vault_id=vault.id,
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
                        await self._job_repo.update(job)
                        # Commit periodically so UI sees progress
                        if self._session:
                            await self._session.commit()
                        batch.clear()  # Clear list explicitly
                        gc.collect()  # Force garbage collection to free memory
                    
                    # Clear chunk group data to free memory
                    del texts, embeddings

                files_ok += 1
                
                # Clear processed file data to free memory
                del chunks

            except Exception:
                files_err += 1
                logger.exception("Failed to process file: %s", file_path)

        if batch:
            await self._doc_repo.save_batch(batch)
            job.documents_processed += len(batch)

        logger.info(
            "Indexed vault=%s ok=%d errors=%d",
            vault.name,
            files_ok,
            files_err,
        )
        return job
