"""Full and incremental indexing orchestrator — per-vault."""

from __future__ import annotations

import gc
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.adapters.persistence.tag_repo import TagRepository
from app.domain.entities import Document, IndexingJob, IndexingStatus, MetadataExtraction, Vault
from app.domain.exceptions import IndexingAlreadyRunning, IndexingCancelled, IndexingPaused, VaultNotFound
from app.domain.protocols import (
    DocProcessorPort,
    DocumentRepository,
    EmbeddingPort,
    GitPort,
    IndexingJobRepository,
    VaultRepository,
)
from .classification_service import ClassificationService
from .file_discovery import FileDiscovery

logger = logging.getLogger(__name__)

BATCH_SIZE = 20  # Reduced for better memory management

UPLOAD_ALL_SUFFIXES = {
    ".md", ".txt", ".pdf", ".docx", ".doc",
    ".html", ".htm", ".adoc", ".csv", ".pptx", ".xlsx",
}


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
        session=None,
        classification_service: ClassificationService | None = None,
        tag_repo: TagRepository | None = None,
        is_cancelled: Callable[[], bool] | None = None,
        is_paused: Callable[[], bool] | None = None,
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
        self._classification_service = classification_service
        self._tag_repo = tag_repo
        self._is_cancelled = is_cancelled or (lambda: False)
        self._is_paused = is_paused or (lambda: False)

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
            if vault.local_path:
                cache_dir = vault.local_path
            else:
                cache_dir = str(Path(self._repo_cache_dir) / vault.name)
            cache_path = Path(cache_dir)

            # GitHub vaults: auto-clone or pull from GitHub using HTTPS + optional token
            if vault.source_type.value == "github" and vault.repo_url:
                try:
                    if vault.github_token:
                        await self._git.clone_or_pull_with_token(
                            vault.repo_url, cache_dir, vault.branch, vault.github_token
                        )
                    else:
                        await self._git.clone_or_pull(vault.repo_url, cache_dir, vault.branch)
                except Exception as exc:
                    raise RuntimeError(
                        f"Failed to clone/pull GitHub repo '{vault.repo_url}': {exc}"
                    ) from exc

            # Upload vaults: ensure directory exists; files arrive via the upload endpoint
            elif vault.source_type.value == "upload":
                cache_path.mkdir(parents=True, exist_ok=True)
                if not any(f for f in cache_path.iterdir() if f.is_file()):
                    raise RuntimeError(
                        f"No files found in upload directory for vault '{vault.name}'. "
                        f"Please upload documents first via POST /api/vaults/{vault.id}/upload"
                    )

            # Generic git / local vaults: expect directory to already exist
            else:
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

        except IndexingPaused:
            job.status = IndexingStatus.PAUSED
            job.current_file = ""
            logger.info("Indexing paused vault=%s docs=%d", vault.name, job.documents_processed)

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
            if vault.local_path:
                cache_dir = vault.local_path
            else:
                cache_dir = str(Path(self._repo_cache_dir) / vault.name)
            cache_path = Path(cache_dir)

            # GitHub vaults: pull latest changes before incremental diff
            if vault.source_type.value == "github" and vault.repo_url:
                try:
                    if vault.github_token:
                        await self._git.clone_or_pull_with_token(
                            vault.repo_url, cache_dir, vault.branch, vault.github_token
                        )
                    else:
                        await self._git.clone_or_pull(vault.repo_url, cache_dir, vault.branch)
                except Exception as exc:
                    raise RuntimeError(
                        f"Failed to pull GitHub repo '{vault.repo_url}': {exc}"
                    ) from exc
            elif not cache_path.exists():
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

        except IndexingPaused:
            job.status = IndexingStatus.PAUSED
            job.current_file = ""
            logger.info(
                "Incremental indexing paused vault=%s docs=%d",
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
        """Resume an existing running or paused job, or create a new one."""
        latest_job = await self._job_repo.get_latest_by_vault(vault.id)
        if latest_job and latest_job.status in (
            IndexingStatus.RUNNING,
            IndexingStatus.PAUSED,
        ):
            logger.info(
                "Resuming existing job vault=%s docs_processed=%d status=%s",
                vault.name,
                latest_job.documents_processed,
                latest_job.status.value,
            )
            latest_job.status = IndexingStatus.RUNNING
            await self._job_repo.update(latest_job)
            return latest_job

        job = IndexingJob(vault_id=vault.id, status=IndexingStatus.RUNNING)
        return await self._job_repo.create(job)

    async def _discover_files(self, vault: Vault, cache_dir: str) -> list[str]:
        if vault.source_type.value == "upload":
            extensions = list(UPLOAD_ALL_SUFFIXES)
        else:
            extensions = vault.file_extensions
        all_files = await self._git.list_files(cache_dir, extensions)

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
        from app.domain.entities import Tag

        batch: list[Document] = []
        pending_tags: list[tuple[UUID, list[Tag]]] = []
        files_ok = 0
        files_err = 0

        for file_path in files:
            if self._is_cancelled():
                raise IndexingCancelled()
            if self._is_paused():
                raise IndexingPaused()

            try:
                # Update job to show current file being processed and commit immediately
                # so the UI sees progress within the next poll cycle (every 5 s)
                job.current_file = file_path
                await self._job_repo.update(job)
                if self._session:
                    await self._session.commit()

                metadata = self._file_discovery.extract_metadata(
                    file_path, vault.metadata_extraction, cache_dir, vault.docs_base_url
                )
                chunks = self._processor.process_file(file_path)
                if not chunks:
                    continue

                # Apply sidecar classification override (from upload-time metadata)
                sidecar = Path(file_path).parent / (Path(file_path).stem + ".classify.json")
                if sidecar.is_file():
                    try:
                        sidecar_data = json.loads(sidecar.read_text(encoding="utf-8"))
                        for key in ("product", "capability", "platform", "content_type"):
                            val = sidecar_data.get(key, "")
                            if val:
                                metadata[key] = val
                    except Exception:
                        logger.debug("Could not read sidecar for %s", file_path)

                # Classification: always run when a classification service is
                # available.  LLM tags are extracted when an AI provider is
                # configured; heuristic tags are produced as a baseline regardless.
                _file_tags = []
                if self._classification_service:
                    title = chunks[0].heading or Path(file_path).stem
                    first_content = chunks[0].text[:800] if chunks else ""
                    try:
                        ai_result = await self._classification_service.classify_document(
                            title=title,
                            content_snippet=first_content,
                            file_path=file_path,
                        )
                        _file_tags = ai_result.tags
                        for key, val in {
                            "product": ai_result.product,
                            "capability": ai_result.capability,
                            "platform": ai_result.platform,
                            "content_type": ai_result.content_type,
                        }.items():
                            if val and not metadata.get(key):
                                metadata[key] = val
                    except Exception:
                        logger.warning("Classification failed for %s", file_path, exc_info=True)

                # Callback surfaced by the embedder's tenacity before_sleep hook
                async def _on_embed_retry(message: str) -> None:
                    job.current_file = message
                    await self._job_repo.update(job)
                    if self._session:
                        await self._session.commit()

                # Process chunks in smaller groups to reduce memory usage
                MAX_CHUNKS_PER_FILE = 50
                for chunk_group_start in range(0, len(chunks), MAX_CHUNKS_PER_FILE):
                    chunk_group = chunks[chunk_group_start:chunk_group_start + MAX_CHUNKS_PER_FILE]
                    texts = [c.text for c in chunk_group]
                    embeddings = await self._embedder.embed_batch(
                        texts, status_callback=_on_embed_retry
                    )
                    # Restore current_file after a retry message was displayed
                    if job.current_file != file_path:
                        job.current_file = file_path
                        await self._job_repo.update(job)
                        if self._session:
                            await self._session.commit()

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
                        # Flush pending tags now that their documents are persisted
                        if self._tag_repo and pending_tags:
                            for doc_id, tags in pending_tags:
                                try:
                                    await self._tag_repo.save_tags(doc_id, tags)
                                except Exception:
                                    logger.warning("Failed to save tags for doc %s", doc_id, exc_info=True)
                            pending_tags.clear()
                        job.documents_processed += len(batch)
                        await self._job_repo.update(job)
                        if self._session:
                            await self._session.commit()
                        batch.clear()
                        gc.collect()
                    
                    del texts, embeddings

                # Defer tag saving — tags will be written after the next save_batch
                if _file_tags and self._tag_repo and batch:
                    first_doc_in_file = next(
                        (d for d in reversed(batch) if d.file_path == file_path),
                        None,
                    )
                    if first_doc_in_file:
                        pending_tags.append((first_doc_in_file.id, _file_tags))

                files_ok += 1
                job.files_processed += 1

                del chunks

            except Exception:
                files_err += 1
                logger.exception("Failed to process file: %s", file_path)

        if batch:
            await self._doc_repo.save_batch(batch)
            # Flush any remaining pending tags
            if self._tag_repo and pending_tags:
                for doc_id, tags in pending_tags:
                    try:
                        await self._tag_repo.save_tags(doc_id, tags)
                    except Exception:
                        logger.warning("Failed to save tags for doc %s", doc_id, exc_info=True)
                pending_tags.clear()
            job.documents_processed += len(batch)

        logger.info(
            "Indexed vault=%s ok=%d errors=%d",
            vault.name,
            files_ok,
            files_err,
        )
        return job
