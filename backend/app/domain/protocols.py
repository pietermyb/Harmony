"""Domain protocol interfaces — contracts for adapters."""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from .entities import Document, IndexingJob, Vault
from .value_objects import Chunk


class VaultRepository(Protocol):
    async def create(self, vault: Vault) -> Vault: ...
    async def get_by_id(self, vault_id: UUID) -> Vault | None: ...
    async def get_by_name(self, name: str) -> Vault | None: ...
    async def list_all(self, enabled_only: bool = False) -> list[Vault]: ...
    async def update(self, vault: Vault) -> Vault: ...
    async def delete(self, vault_id: UUID) -> None: ...


class DocumentRepository(Protocol):
    async def save(self, document: Document) -> Document: ...
    async def save_batch(self, documents: list[Document]) -> int: ...
    async def get_by_id(self, document_id: UUID) -> Document | None: ...
    async def list_documents(
        self,
        offset: int = 0,
        limit: int = 50,
        vault_id: UUID | None = None,
    ) -> list[Document]: ...
    async def search_by_embedding(
        self,
        embedding: list[float],
        top_k: int = 10,
        vault_ids: list[UUID] | None = None,
        filters: dict[str, Any] | None = None,
    ) -> list[tuple[Document, float]]: ...
    async def delete(self, document_id: UUID) -> None: ...
    async def delete_by_vault(self, vault_id: UUID) -> int: ...
    async def delete_by_file_paths(
        self, vault_id: UUID, file_paths: list[str]
    ) -> int: ...
    async def get_stats(self, vault_id: UUID | None = None) -> dict[str, Any]: ...
    async def get_facets(
        self, vault_ids: list[UUID] | None = None
    ) -> dict[str, list[str]]: ...
    async def suggest_titles(
        self,
        prefix: str,
        vault_ids: list[UUID] | None = None,
        limit: int = 10,
    ) -> list[dict[str, str]]: ...
    async def count(self, vault_id: UUID | None = None) -> int: ...
    async def list_products(
        self, vault_ids: list[UUID] | None = None
    ) -> list[dict[str, Any]]: ...
    async def list_sources(
        self,
        vault_ids: list[UUID] | None = None,
        product: str | None = None,
    ) -> list[dict[str, Any]]: ...


class EmbeddingPort(Protocol):
    async def embed_text(self, text: str) -> list[float]: ...
    async def embed_batch(
        self,
        texts: list[str],
        status_callback: object = None,
    ) -> list[list[float]]: ...


class DocProcessorPort(Protocol):
    def process_file(self, file_path: str) -> list[Chunk]: ...


class GitPort(Protocol):
    async def clone_or_pull(
        self, repo_url: str, target_dir: str, branch: str = "main"
    ) -> str: ...
    async def get_last_commit_hash(self, target_dir: str) -> str: ...
    async def list_files(self, target_dir: str, extensions: list[str]) -> list[str]: ...
    async def get_changed_files(
        self, target_dir: str, since_commit: str, extensions: list[str]
    ) -> list[str]: ...


class MemoryPort(Protocol):
    async def add_memory(
        self,
        messages: list[dict],
        user_id: str,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> dict: ...

    async def search_memory(
        self,
        query: str,
        user_id: str,
        session_id: str | None = None,
        limit: int = 5,
    ) -> list[dict]: ...

    async def get_memories(
        self,
        user_id: str,
        session_id: str | None = None,
    ) -> list[dict]: ...

    async def delete_memory(self, memory_id: str) -> None: ...

    async def delete_user_memories(self, user_id: str) -> None: ...


class IndexingJobRepository(Protocol):
    async def create(self, job: IndexingJob) -> IndexingJob: ...
    async def get_by_id(self, job_id: UUID) -> IndexingJob | None: ...
    async def get_latest_by_vault(self, vault_id: UUID) -> IndexingJob | None: ...
    async def list_jobs(
        self,
        vault_id: UUID | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> list[IndexingJob]: ...
    async def update(self, job: IndexingJob) -> IndexingJob: ...
