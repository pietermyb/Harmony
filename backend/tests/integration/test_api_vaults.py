"""Integration tests for the vault CRUD API."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.application.vault_service import VaultService
from app.domain.entities import Vault
from app.main import create_app

from .test_indexing_pipeline import FakeDocumentRepo, FakeVaultRepo


@pytest.fixture
def vault_deps():
    v_repo = FakeVaultRepo()
    d_repo = FakeDocumentRepo()
    service = VaultService(vault_repo=v_repo, document_repo=d_repo)
    return v_repo, d_repo, service


@pytest.fixture
def app_with_fakes(vault_deps):
    v_repo, d_repo, service = vault_deps
    app = create_app()

    from app.api.dependencies import get_vault_service
    app.dependency_overrides[get_vault_service] = lambda: service
    return app


@pytest.mark.asyncio
async def test_create_vault(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/vaults", json={
            "name": "test-vault",
            "description": "A test vault",
            "source_type": "git",
            "repo_url": "git@github.com:org/repo.git",
        })

    assert resp.status_code == 201
    data = resp.json()
    assert data["name"] == "test-vault"
    assert data["source_type"] == "git"
    assert data["enabled"] is True


@pytest.mark.asyncio
async def test_create_git_vault_requires_repo_url(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/vaults", json={
            "name": "bad-vault",
            "source_type": "git",
        })

    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_manual_vault_no_repo_url_needed(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/vaults", json={
            "name": "manual-vault",
            "source_type": "manual",
        })

    assert resp.status_code == 201


@pytest.mark.asyncio
async def test_duplicate_vault_name_rejected(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/vaults", json={
            "name": "dup-vault",
            "source_type": "manual",
        })
        resp = await client.post("/api/vaults", json={
            "name": "dup-vault",
            "source_type": "manual",
        })

    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_list_vaults(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post("/api/vaults", json={
            "name": "v1", "source_type": "manual",
        })
        await client.post("/api/vaults", json={
            "name": "v2", "source_type": "manual",
        })
        resp = await client.get("/api/vaults")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 2


@pytest.mark.asyncio
async def test_get_vault_by_id(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_resp = await client.post("/api/vaults", json={
            "name": "get-me", "source_type": "manual",
        })
        vault_id = create_resp.json()["id"]

        resp = await client.get(f"/api/vaults/{vault_id}")

    assert resp.status_code == 200
    assert resp.json()["name"] == "get-me"


@pytest.mark.asyncio
async def test_update_vault(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_resp = await client.post("/api/vaults", json={
            "name": "update-me", "source_type": "manual",
        })
        vault_id = create_resp.json()["id"]

        resp = await client.put(f"/api/vaults/{vault_id}", json={
            "description": "Updated description",
            "enabled": False,
        })

    assert resp.status_code == 200
    assert resp.json()["description"] == "Updated description"
    assert resp.json()["enabled"] is False


@pytest.mark.asyncio
async def test_delete_vault(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        create_resp = await client.post("/api/vaults", json={
            "name": "delete-me", "source_type": "manual",
        })
        vault_id = create_resp.json()["id"]

        resp = await client.delete(f"/api/vaults/{vault_id}")
        assert resp.status_code == 204

        get_resp = await client.get(f"/api/vaults/{vault_id}")
        assert get_resp.status_code == 404
