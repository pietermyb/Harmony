"""Integration tests for the indexing pipeline — tests multi-vault isolation,
full index, incremental index, and stale document cleanup.

Uses in-memory fakes for all ports so no external services are needed.
"""

from __future__ import annotations

import copy
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.file_discovery import FileDiscovery
from app.application.indexing_service import IndexingService
from app.domain.entities import (
    Document,
    IndexingJob,
    IndexingStatus,
    MetadataExtraction,
    SourceType,
    Vault,
)
from app.domain.value_objects import Chunk


# ── Fake adapters ──


class FakeGitClient:
    def __init__(self, files: dict[str, list[str]] | None = None):
        self._files = files or {}
        self._commit = "abc123"
        self._changed: list[str] = []

    def set_files(self, vault_name: str, paths: list[str]):
        self._files[vault_name] = paths

    def set_commit(self, sha: str):
        self._commit = sha

    def set_changed_files(self, paths: list[str]):
        self._changed = paths

    async def clone_or_pull(self, repo_url: str, target_dir: str, branch: str = "main") -> str:
        return self._commit

    async def get_last_commit_hash(self, target_dir: str) -> str:
        return self._commit

    async def list_files(self, target_dir: str, extensions: list[str]) -> list[str]:
        for key, files in self._files.items():
            if key in target_dir:
                return [f for f in files if any(f.endswith(e) for e in extensions)]
        return []

    async def get_changed_files(self, target_dir: str, since_commit: str, extensions: list[str]) -> list[str]:
        return [f for f in self._changed if any(f.endswith(e) for e in extensions)]


class FakeProcessor:
    def process_file(self, file_path: str) -> list[Chunk]:
        return [
            Chunk(text=f"Content of {file_path}", index=0, heading=file_path.split("/")[-1]),
        ]


class FakeEmbedder:
    async def embed_text(self, text: str) -> list[float]:
        return [0.1] * 10

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 10 for _ in texts]


class FakeDocumentRepo:
    def __init__(self):
        self._docs: dict[UUID, Document] = {}

    async def save(self, document: Document) -> Document:
        self._docs[document.id] = document
        return document

    async def save_batch(self, documents: list[Document]) -> int:
        for d in documents:
            self._docs[d.id] = d
        return len(documents)

    async def get_by_id(self, document_id: UUID) -> Document | None:
        return self._docs.get(document_id)

    async def list_documents(self, offset: int = 0, limit: int = 50, vault_id: UUID | None = None) -> list[Document]:
        docs = list(self._docs.values())
        if vault_id:
            docs = [d for d in docs if d.vault_id == vault_id]
        return docs[offset : offset + limit]

    async def search_by_embedding(self, embedding, top_k=10, vault_ids=None, filters=None):
        return []

    async def delete(self, document_id: UUID) -> None:
        self._docs.pop(document_id, None)

    async def delete_by_vault(self, vault_id: UUID) -> int:
        to_del = [k for k, v in self._docs.items() if v.vault_id == vault_id]
        for k in to_del:
            del self._docs[k]
        return len(to_del)

    async def delete_by_file_paths(self, vault_id: UUID, file_paths: list[str]) -> int:
        to_del = [
            k for k, v in self._docs.items()
            if v.vault_id == vault_id and v.file_path in file_paths
        ]
        for k in to_del:
            del self._docs[k]
        return len(to_del)

    async def get_stats(self, vault_id=None):
        return {"total_chunks": len(self._docs)}

    async def get_facets(self, vault_ids=None):
        return {}

    async def suggest_titles(self, prefix, vault_ids=None, limit=10):
        docs = list(self._docs.values())
        if vault_ids:
            docs = [d for d in docs if d.vault_id in vault_ids]
        matches = [d for d in docs if d.title.lower().startswith(prefix.lower()) and d.chunk_index == 0]
        return [
            {"title": d.title, "file_path": d.file_path, "vault_id": str(d.vault_id)}
            for d in matches[:limit]
        ]

    async def count(self, vault_id=None):
        if vault_id:
            return sum(1 for d in self._docs.values() if d.vault_id == vault_id)
        return len(self._docs)


class FakeVaultRepo:
    def __init__(self):
        self._vaults: dict[UUID, Vault] = {}

    async def create(self, vault: Vault) -> Vault:
        self._vaults[vault.id] = vault
        return vault

    async def get_by_id(self, vault_id: UUID) -> Vault | None:
        return self._vaults.get(vault_id)

    async def get_by_name(self, name: str) -> Vault | None:
        return next((v for v in self._vaults.values() if v.name == name), None)

    async def list_all(self, enabled_only: bool = False) -> list[Vault]:
        vaults = list(self._vaults.values())
        if enabled_only:
            vaults = [v for v in vaults if v.enabled]
        return vaults

    async def update(self, vault: Vault) -> Vault:
        self._vaults[vault.id] = vault
        return vault

    async def delete(self, vault_id: UUID) -> None:
        self._vaults.pop(vault_id, None)


class FakeJobRepo:
    def __init__(self):
        self._jobs: dict[UUID, IndexingJob] = {}

    async def create(self, job: IndexingJob) -> IndexingJob:
        self._jobs[job.id] = job
        return job

    async def get_by_id(self, job_id: UUID) -> IndexingJob | None:
        return self._jobs.get(job_id)

    async def get_latest_by_vault(self, vault_id: UUID) -> IndexingJob | None:
        vault_jobs = [j for j in self._jobs.values() if j.vault_id == vault_id]
        if not vault_jobs:
            return None
        return max(vault_jobs, key=lambda j: j.started_at)

    async def list_jobs(self, vault_id=None, offset=0, limit=20):
        jobs = list(self._jobs.values())
        if vault_id:
            jobs = [j for j in jobs if j.vault_id == vault_id]
        return jobs[offset : offset + limit]

    async def update(self, job: IndexingJob) -> IndexingJob:
        self._jobs[job.id] = job
        return job


# ── Fixtures ──


@pytest.fixture
def git():
    return FakeGitClient()


@pytest.fixture
def processor():
    return FakeProcessor()


@pytest.fixture
def embedder():
    return FakeEmbedder()


@pytest.fixture
def doc_repo():
    return FakeDocumentRepo()


@pytest.fixture
def vault_repo():
    return FakeVaultRepo()


@pytest.fixture
def job_repo():
    return FakeJobRepo()


@pytest.fixture
def file_discovery():
    return FileDiscovery()


def _make_vault(name: str, **kwargs) -> Vault:
    return Vault(
        name=name,
        source_type=SourceType.GIT,
        repo_url=f"git@host:{name}.git",
        file_extensions=[".adoc"],
        exclude_patterns=kwargs.pop("exclude_patterns", []),
        version_aware=kwargs.pop("version_aware", False),
        metadata_extraction=kwargs.pop(
            "metadata_extraction", MetadataExtraction.NONE
        ),
        **kwargs,
    )


def _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery):
    return IndexingService(
        git=git,
        processor=processor,
        embedder=embedder,
        document_repo=doc_repo,
        vault_repo=vault_repo,
        job_repo=job_repo,
        file_discovery=file_discovery,
        repo_cache_dir="/tmp/test-cache",
    )


# ── Tests ──


class TestFullIndex:
    @pytest.mark.asyncio
    async def test_indexes_all_files(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("vault-a")
        await vault_repo.create(vault)
        git.set_files("vault-a", [
            "/tmp/test-cache/vault-a/doc1.adoc",
            "/tmp/test-cache/vault-a/doc2.adoc",
        ])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        job = await svc.run_full_index(vault.id)

        assert job.status == IndexingStatus.COMPLETED
        assert job.documents_processed == 2
        assert job.files_total == 2

        docs = await doc_repo.list_documents(vault_id=vault.id)
        assert len(docs) == 2
        assert all(d.vault_id == vault.id for d in docs)

    @pytest.mark.asyncio
    async def test_clears_existing_docs(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("vault-b")
        await vault_repo.create(vault)

        old_doc = Document(vault_id=vault.id, file_path="old.adoc", content="old")
        await doc_repo.save(old_doc)
        assert await doc_repo.count(vault.id) == 1

        git.set_files("vault-b", ["/tmp/test-cache/vault-b/new.adoc"])
        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        await svc.run_full_index(vault.id)

        docs = await doc_repo.list_documents(vault_id=vault.id)
        assert len(docs) == 1
        assert "new.adoc" in docs[0].file_path

    @pytest.mark.asyncio
    async def test_vault_not_found(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        from app.domain.exceptions import VaultNotFound

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        with pytest.raises(VaultNotFound):
            await svc.run_full_index(uuid4())

    @pytest.mark.asyncio
    async def test_prevents_concurrent_indexing(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        from app.domain.exceptions import IndexingAlreadyRunning

        vault = _make_vault("vault-c")
        await vault_repo.create(vault)

        running_job = IndexingJob(vault_id=vault.id, status=IndexingStatus.RUNNING)
        await job_repo.create(running_job)

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        with pytest.raises(IndexingAlreadyRunning):
            await svc.run_full_index(vault.id)

    @pytest.mark.asyncio
    async def test_applies_exclude_patterns(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("vault-d", exclude_patterns=["_config.adoc", "images/"])
        await vault_repo.create(vault)
        git.set_files("vault-d", [
            "/tmp/test-cache/vault-d/guide.adoc",
            "/tmp/test-cache/vault-d/_config.adoc",
            "/tmp/test-cache/vault-d/images/diagram.adoc",
        ])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        job = await svc.run_full_index(vault.id)

        assert job.documents_processed == 1
        docs = await doc_repo.list_documents(vault_id=vault.id)
        assert "guide.adoc" in docs[0].file_path


class TestMultiVaultIsolation:
    @pytest.mark.asyncio
    async def test_separate_vaults_isolated(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault_a = _make_vault("alpha")
        vault_b = _make_vault("beta")
        await vault_repo.create(vault_a)
        await vault_repo.create(vault_b)

        git.set_files("alpha", ["/tmp/test-cache/alpha/a.adoc"])
        git.set_files("beta", [
            "/tmp/test-cache/beta/b1.adoc",
            "/tmp/test-cache/beta/b2.adoc",
        ])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        job_a = await svc.run_full_index(vault_a.id)
        job_b = await svc.run_full_index(vault_b.id)

        assert job_a.documents_processed == 1
        assert job_b.documents_processed == 2

        docs_a = await doc_repo.list_documents(vault_id=vault_a.id)
        docs_b = await doc_repo.list_documents(vault_id=vault_b.id)
        assert len(docs_a) == 1
        assert len(docs_b) == 2
        assert all(d.vault_id == vault_a.id for d in docs_a)
        assert all(d.vault_id == vault_b.id for d in docs_b)

    @pytest.mark.asyncio
    async def test_reindex_one_vault_doesnt_affect_other(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault_a = _make_vault("va")
        vault_b = _make_vault("vb")
        await vault_repo.create(vault_a)
        await vault_repo.create(vault_b)

        git.set_files("va", ["/tmp/test-cache/va/a.adoc"])
        git.set_files("vb", ["/tmp/test-cache/vb/b.adoc"])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        await svc.run_full_index(vault_a.id)
        await svc.run_full_index(vault_b.id)

        assert await doc_repo.count(vault_a.id) == 1
        assert await doc_repo.count(vault_b.id) == 1

        git.set_files("va", ["/tmp/test-cache/va/a2.adoc"])
        await svc.run_full_index(vault_a.id)

        assert await doc_repo.count(vault_a.id) == 1
        assert await doc_repo.count(vault_b.id) == 1


class TestIncrementalIndex:
    @pytest.mark.asyncio
    async def test_falls_back_to_full_when_no_prior(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("inc-vault")
        await vault_repo.create(vault)
        git.set_files("inc-vault", ["/tmp/test-cache/inc-vault/doc.adoc"])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        job = await svc.run_incremental_index(vault.id)

        assert job.status == IndexingStatus.COMPLETED
        assert job.documents_processed == 1

    @pytest.mark.asyncio
    async def test_skips_when_no_new_commits(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("inc-skip")
        await vault_repo.create(vault)
        git.set_files("inc-skip", ["/tmp/test-cache/inc-skip/doc.adoc"])
        git.set_commit("same-sha")

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        await svc.run_full_index(vault.id)

        job = await svc.run_incremental_index(vault.id)
        assert job.status == IndexingStatus.COMPLETED
        assert job.documents_processed == 0

    @pytest.mark.asyncio
    async def test_indexes_only_changed_files(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("inc-partial")
        await vault_repo.create(vault)
        git.set_files("inc-partial", [
            "/tmp/test-cache/inc-partial/a.adoc",
            "/tmp/test-cache/inc-partial/b.adoc",
        ])
        git.set_commit("sha-1")

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        await svc.run_full_index(vault.id)
        assert await doc_repo.count(vault.id) == 2

        git.set_commit("sha-2")
        git.set_changed_files(["/tmp/test-cache/inc-partial/a.adoc"])

        job = await svc.run_incremental_index(vault.id)
        assert job.status == IndexingStatus.COMPLETED
        assert job.files_total == 1


class TestDeleteStaleDocuments:
    @pytest.mark.asyncio
    async def test_removes_docs_for_deleted_files(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("stale-vault")
        await vault_repo.create(vault)

        doc = Document(
            vault_id=vault.id,
            file_path="/tmp/test-cache/stale-vault/removed.adoc",
            content="old",
        )
        await doc_repo.save(doc)

        git.set_files("stale-vault", ["/tmp/test-cache/stale-vault/kept.adoc"])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        count = await svc.delete_stale_documents(
            vault.id, "/tmp/test-cache/stale-vault", vault
        )

        assert count == 1
        remaining = await doc_repo.list_documents(vault_id=vault.id)
        assert len(remaining) == 0

    @pytest.mark.asyncio
    async def test_preserves_manual_entries(
        self, git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery
    ):
        vault = _make_vault("manual-vault")
        await vault_repo.create(vault)

        manual_doc = Document(
            vault_id=vault.id,
            file_path="manual/entry",
            content="manual knowledge",
            source_repo="manual",
        )
        await doc_repo.save(manual_doc)

        git.set_files("manual-vault", [])

        svc = _make_service(git, processor, embedder, doc_repo, vault_repo, job_repo, file_discovery)
        count = await svc.delete_stale_documents(
            vault.id, "/tmp/test-cache/manual-vault", vault
        )

        assert count == 0
        remaining = await doc_repo.list_documents(vault_id=vault.id)
        assert len(remaining) == 1
