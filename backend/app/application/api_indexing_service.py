"""ApiIndexingService — crawls REST API endpoints via an OpenAPI spec and indexes responses."""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.adapters.api.fetcher import ApiSpecFetcher
from app.domain.entities import Document, IndexingJob, IndexingStatus, Vault
from app.domain.exceptions import VaultNotFound
from app.domain.protocols import DocumentRepository, EmbeddingPort, IndexingJobRepository, VaultRepository

logger = logging.getLogger(__name__)

BATCH_SIZE = 5  # Small batches keep per-request token counts low
EMBED_BATCH_SIZE = 50

# Embedding models cap at 8192 tokens. At ~4 chars/token a 28 000-character
# limit gives comfortable headroom while preserving most content.
_MAX_EMBED_CHARS = 28_000

# Seconds to pause between embedding batch calls to stay within rate limits.
_INTER_BATCH_DELAY = 1.0

# Keys commonly used in API responses to identify the "name" of a resource
_TITLE_KEYS = ("name", "title", "label", "displayName", "display_name", "id")

# Keys that map to Document classification fields
_CLASSIFICATION_MAP = {
    "product": "product",
    "productName": "product",
    "product_name": "product",
    "capability": "capability",
    "feature": "capability",
    "featureName": "capability",
    "platform": "platform",
    "version": "version",
    "contentType": "content_type",
    "content_type": "content_type",
    "type": "content_type",
}


# ---------------------------------------------------------------------------
# Response → Document transformation
# ---------------------------------------------------------------------------


class ResponseTransformer:
    """Converts a raw JSON API response into a list of Document objects."""

    def transform(
        self,
        response: Any,
        vault_id: UUID,
        endpoint_path: str,
        base_url: str,
    ) -> list[Document]:
        if isinstance(response, list):
            return [
                self._item_to_document(item, vault_id, endpoint_path, base_url, idx)
                for idx, item in enumerate(response)
                if item is not None
            ]
        if isinstance(response, dict):
            # Check for common envelope patterns (data, items, results, etc.)
            for key in ("data", "items", "results", "content", "records"):
                if key in response and isinstance(response[key], list):
                    return [
                        self._item_to_document(item, vault_id, endpoint_path, base_url, idx)
                        for idx, item in enumerate(response[key])
                        if item is not None
                    ]
            return [self._item_to_document(response, vault_id, endpoint_path, base_url, 0)]
        # Scalar — wrap as single document
        return [
            Document(
                vault_id=vault_id,
                file_path=endpoint_path,
                title=endpoint_path,
                content=str(response),
                chunk_index=0,
                source_repo=base_url,
            )
        ]

    def _item_to_document(
        self,
        item: Any,
        vault_id: UUID,
        endpoint_path: str,
        base_url: str,
        index: int,
    ) -> Document:
        if not isinstance(item, dict):
            return Document(
                vault_id=vault_id,
                file_path=f"{endpoint_path}/{index}",
                title=f"{endpoint_path} [{index}]",
                content=str(item),
                chunk_index=0,
                source_repo=base_url,
            )

        item_id = item.get("id") or item.get("key") or item.get("slug") or str(index)
        file_path = f"{endpoint_path}/{item_id}"

        title = ""
        for key in _TITLE_KEYS:
            if key in item and isinstance(item[key], str) and item[key]:
                title = item[key]
                break
        if not title:
            title = file_path

        classification: dict[str, str] = {}
        for src_key, dest_field in _CLASSIFICATION_MAP.items():
            if src_key in item and isinstance(item[src_key], str):
                classification[dest_field] = item[src_key]

        # Build human-readable content from all string-like fields
        lines = [f"{k}: {v}" for k, v in item.items() if isinstance(v, (str, int, float, bool))]
        content = json.dumps(item, indent=2, default=str) if not lines else "\n".join(lines)

        return Document(
            vault_id=vault_id,
            file_path=file_path,
            title=title,
            content=content,
            chunk_index=0,
            source_repo=base_url,
            metadata=item,
            product=classification.get("product", ""),
            capability=classification.get("capability", ""),
            platform=classification.get("platform", ""),
            version=classification.get("version", ""),
            content_type=classification.get("content_type", ""),
        )


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------


class ApiIndexingService:
    def __init__(
        self,
        embedder: EmbeddingPort,
        document_repo: DocumentRepository,
        vault_repo: VaultRepository,
        job_repo: IndexingJobRepository,
        session: Any = None,
        is_cancelled: Callable[[], bool] | None = None,
        is_paused: Callable[[], bool] | None = None,
    ) -> None:
        self._embedder = embedder
        self._doc_repo = document_repo
        self._vault_repo = vault_repo
        self._job_repo = job_repo
        self._session = session
        self._transformer = ResponseTransformer()
        self._is_cancelled = is_cancelled or (lambda: False)
        self._is_paused = is_paused or (lambda: False)

    async def run_index(self, vault_id: UUID) -> IndexingJob:
        vault = await self._vault_repo.get_by_id(vault_id)
        if not vault:
            raise VaultNotFound(str(vault_id))

        job = await self._create_job(vault)
        if self._session:
            await self._session.commit()

        try:
            await self._run(vault, job)
        except Exception as exc:
            logger.exception("API indexing failed for vault %s", vault_id)
            job.status = IndexingStatus.FAILED
            job.error_message = str(exc)[:1000]
            job.current_file = ""
            job.completed_at = datetime.now(UTC)
            try:
                await self._job_repo.update(job)
                if self._session:
                    await self._session.commit()
            except Exception:
                logger.exception("Could not persist FAILED status for vault %s", vault_id)

        return job

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _create_job(self, vault: Vault) -> IndexingJob:
        latest_job = await self._job_repo.get_latest_by_vault(vault.id)
        if latest_job and latest_job.status in (IndexingStatus.RUNNING, IndexingStatus.PENDING):
            from app.domain.exceptions import IndexingAlreadyRunning
            raise IndexingAlreadyRunning(vault.name)

        job = IndexingJob(vault_id=vault.id, status=IndexingStatus.PENDING)
        return await self._job_repo.create(job)

    async def _run(self, vault: Vault, job: IndexingJob) -> None:
        deleted = await self._doc_repo.delete_by_vault(vault.id)
        if deleted:
            logger.info("Cleared %d existing documents for API vault %s before re-index", deleted, vault.id)
            if self._session:
                await self._session.commit()

        fetcher = ApiSpecFetcher(
            auth_type=vault.api_auth_type,
            username=vault.api_auth_username,
            password=vault.api_auth_password,
            token=vault.api_auth_token,
            timeout=vault.api_timeout,
        )

        spec_url = _resolve_spec_url(vault)
        logger.info("Fetching OpenAPI spec from %s", spec_url)
        spec = await fetcher.fetch_spec(spec_url)

        paths = fetcher.get_indexable_paths(
            spec, 
            vault.api_endpoints, 
            vault.api_exclude_endpoints
        )
        if not paths:
            logger.warning("No indexable GET paths found in spec for vault %s", vault.id)

        job.status = IndexingStatus.RUNNING
        job.files_total = len(paths)
        job.started_at = datetime.now(UTC)
        await self._job_repo.update(job)
        if self._session:
            await self._session.commit()

        base_url = (vault.api_base_url or "").rstrip("/")
        pending_docs: list[Document] = []
        total_docs = 0

        fetch_errors = 0
        embed_errors = 0

        for idx, path in enumerate(paths):
            if self._is_cancelled():
                job.status = IndexingStatus.FAILED
                job.error_message = "Cancelled by user"
                job.completed_at = datetime.now(UTC)
                await self._job_repo.update(job)
                if self._session:
                    await self._session.commit()
                return

            if self._is_paused():
                job.status = IndexingStatus.PAUSED
                job.files_processed = idx
                await self._job_repo.update(job)
                if self._session:
                    await self._session.commit()
                return

            job.current_file = path
            job.files_processed = idx
            await self._job_repo.update(job)
            if self._session:
                await self._session.commit()

            try:
                response = await fetcher.fetch_endpoint(base_url, path)
            except Exception as exc:
                fetch_errors += 1
                # Log detailed error information for debugging
                error_type = type(exc).__name__
                error_msg = str(exc)
                logger.warning(
                    "Failed to fetch %s%s: [%s] %s",
                    base_url,
                    path,
                    error_type,
                    error_msg[:200]  # Limit error message length
                )
                continue

            docs = self._transformer.transform(response, vault.id, path, base_url)
            pending_docs.extend(docs)

            if len(pending_docs) >= BATCH_SIZE:
                try:
                    saved = await self._embed_and_save(pending_docs)
                    total_docs += saved
                except Exception as exc:
                    embed_errors += 1
                    logger.warning("Failed to embed batch at %s: %s", path, exc)
                    if self._session:
                        await self._session.rollback()
                pending_docs = []
                job.documents_processed = total_docs
                await self._job_repo.update(job)
                if self._session:
                    await self._session.commit()
                await asyncio.sleep(_INTER_BATCH_DELAY)

        if pending_docs:
            try:
                saved = await self._embed_and_save(pending_docs)
                total_docs += saved
            except Exception as exc:
                embed_errors += 1
                logger.warning("Failed to embed final batch: %s", exc)
                if self._session:
                    await self._session.rollback()

        job.status = IndexingStatus.COMPLETED
        job.documents_processed = total_docs
        job.files_processed = len(paths)
        job.current_file = ""
        job.completed_at = datetime.now(UTC)
        if fetch_errors or embed_errors:
            job.error_message = f"Completed with {fetch_errors} fetch error(s), {embed_errors} embed error(s)"
        await self._job_repo.update(job)
        if self._session:
            await self._session.commit()

        logger.info(
            "API indexing complete for vault %s: %d documents from %d endpoints (fetch_errors=%d, embed_errors=%d)",
            vault.id,
            total_docs,
            len(paths),
            fetch_errors,
            embed_errors,
        )

    async def _embed_and_save(self, docs: list[Document]) -> int:
        texts = [
            f"{d.title}\n\n{d.content}"[:_MAX_EMBED_CHARS]
            for d in docs
        ]
        embeddings = await self._embedder.embed_batch(texts)
        for doc, emb in zip(docs, embeddings):
            doc.embedding = emb
        return await self._doc_repo.save_batch(docs)


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------


def _resolve_spec_url(vault: Vault) -> str:
    """Build the full spec URL from vault config."""
    spec = vault.api_spec_url or "/openapi.json"
    if spec.startswith("http://") or spec.startswith("https://"):
        return spec
    base = (vault.api_base_url or "").rstrip("/")
    return base + ("/" if not spec.startswith("/") else "") + spec
