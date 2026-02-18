"""Integration tests for indexing trigger and status API."""

from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.application.vault_service import VaultService
from app.domain.entities import IndexingJob, IndexingStatus, Vault
from app.main import create_app

from .test_indexing_pipeline import (
    FakeDocumentRepo,
    FakeJobRepo,
    FakeVaultRepo,
)


@pytest.fixture
def repos():
    v_repo = FakeVaultRepo()
    d_repo = FakeDocumentRepo()
    j_repo = FakeJobRepo()
    return v_repo, d_repo, j_repo


@pytest.fixture
def app_with_fakes(repos):
    v_repo, d_repo, j_repo = repos
    app = create_app()

    vault_service = VaultService(vault_repo=v_repo, document_repo=d_repo)

    from app.api.dependencies import get_job_repo, get_vault_service
    app.dependency_overrides[get_vault_service] = lambda: vault_service
    app.dependency_overrides[get_job_repo] = lambda: j_repo

    return app


@pytest.fixture
def seeded_vault(repos):
    v_repo, d_repo, j_repo = repos
    vault = Vault(name="idx-vault", repo_url="git@host:repo.git")
    v_repo._vaults[vault.id] = vault
    return vault


@pytest.mark.asyncio
async def test_indexing_status_empty(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/indexing/status")

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_indexing_jobs_list(app_with_fakes, repos, seeded_vault):
    _, _, j_repo = repos
    job = IndexingJob(
        vault_id=seeded_vault.id,
        status=IndexingStatus.COMPLETED,
        documents_processed=42,
        files_total=10,
    )
    await j_repo.create(job)

    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/indexing/jobs")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["status"] == "completed"
    assert data[0]["documents_processed"] == 42


@pytest.mark.asyncio
async def test_indexing_jobs_filter_by_vault(app_with_fakes, repos, seeded_vault):
    _, _, j_repo = repos
    await j_repo.create(IndexingJob(vault_id=seeded_vault.id, status=IndexingStatus.COMPLETED))
    await j_repo.create(IndexingJob(vault_id=uuid4(), status=IndexingStatus.COMPLETED))

    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/indexing/jobs", params={"vault_id": str(seeded_vault.id)}
        )

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["vault_id"] == str(seeded_vault.id)


@pytest.mark.asyncio
async def test_vault_status_endpoint(app_with_fakes, repos, seeded_vault):
    _, _, j_repo = repos
    job = IndexingJob(
        vault_id=seeded_vault.id,
        status=IndexingStatus.COMPLETED,
        documents_processed=100,
        files_total=20,
        commit_sha="abc123",
    )
    await j_repo.create(job)

    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(f"/api/vaults/{seeded_vault.id}/status")

    assert resp.status_code == 200
    data = resp.json()
    assert data["vault_name"] == "idx-vault"
    assert data["enabled"] is True
    assert data["indexing_in_progress"] is False
    assert data["last_job"]["status"] == "completed"
    assert data["last_job"]["documents_processed"] == 100


@pytest.mark.asyncio
async def test_trigger_indexing_not_found(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(f"/api/vaults/{uuid4()}/index")

    assert resp.status_code == 404
