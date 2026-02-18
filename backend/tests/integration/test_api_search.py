"""Integration tests for the search API — cross-vault and single-vault scenarios.

Uses in-memory fakes injected via dependency overrides.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.application.search_service import SearchService
from app.domain.entities import Document, Vault
from app.main import create_app

from .test_indexing_pipeline import (
    FakeDocumentRepo,
    FakeEmbedder,
    FakeVaultRepo,
)


@pytest.fixture
def vault_a():
    return Vault(name="vault-a")


@pytest.fixture
def vault_b():
    return Vault(name="vault-b")


@pytest.fixture
def doc_repo(vault_a, vault_b):
    repo = FakeDocumentRepo()
    return repo


@pytest.fixture
def vault_repo(vault_a, vault_b):
    repo = FakeVaultRepo()
    return repo


@pytest.fixture
def embedder():
    return FakeEmbedder()


def _seed_search_data(doc_repo: FakeDocumentRepo, vault_a: Vault, vault_b: Vault):
    """Populate the fake repo with documents for both vaults."""
    import asyncio

    docs = [
        Document(
            vault_id=vault_a.id,
            file_path="payments/guide.adoc",
            title="Payments Guide",
            content="Configure payment processing",
            product="retail-banking",
            capability="payments",
            platform="web",
            content_type="configure",
            embedding=[0.1] * 10,
        ),
        Document(
            vault_id=vault_a.id,
            file_path="loans/overview.adoc",
            title="Loans Overview",
            content="Understanding loans module",
            product="retail-banking",
            capability="loans",
            platform="services",
            content_type="understand",
            embedding=[0.2] * 10,
        ),
        Document(
            vault_id=vault_b.id,
            file_path="wiki/api-design.md",
            title="API Design Standards",
            content="REST API conventions",
            product="internal",
            capability="engineering",
            platform="services",
            content_type="reference",
            embedding=[0.3] * 10,
        ),
    ]
    for d in docs:
        doc_repo._docs[d.id] = d


class SearchableFakeDocumentRepo(FakeDocumentRepo):
    """Extends FakeDocumentRepo with a working search_by_embedding."""

    async def search_by_embedding(self, embedding, top_k=10, vault_ids=None, filters=None):
        docs = list(self._docs.values())
        if vault_ids:
            docs = [d for d in docs if d.vault_id in vault_ids]
        if filters:
            for key, values in filters.items():
                if values:
                    docs = [d for d in docs if getattr(d, key, "") in values]
        return [(d, 0.95 - i * 0.05) for i, d in enumerate(docs[:top_k])]

    async def suggest_titles(self, prefix, vault_ids=None, limit=10):
        docs = list(self._docs.values())
        if vault_ids:
            docs = [d for d in docs if d.vault_id in vault_ids]
        matches = [
            d for d in docs
            if d.title.lower().startswith(prefix.lower()) and d.chunk_index == 0
        ]
        return [
            {"title": d.title, "file_path": d.file_path, "vault_id": str(d.vault_id)}
            for d in matches[:limit]
        ]


@pytest.fixture
def app_with_fakes(vault_a, vault_b):
    app = create_app()

    v_repo = FakeVaultRepo()
    d_repo = SearchableFakeDocumentRepo()
    emb = FakeEmbedder()

    v_repo._vaults[vault_a.id] = vault_a
    v_repo._vaults[vault_b.id] = vault_b
    _seed_search_data(d_repo, vault_a, vault_b)

    search_svc = SearchService(
        document_repo=d_repo, embedder=emb, vault_repo=v_repo
    )

    from app.api.dependencies import get_search_service
    app.dependency_overrides[get_search_service] = lambda: search_svc

    return app


@pytest.mark.asyncio
async def test_cross_vault_search(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/search", json={"query": "payments", "top_k": 10})

    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 3
    vault_ids = {r["vault_id"] for r in data["results"]}
    assert len(vault_ids) == 2


@pytest.mark.asyncio
async def test_single_vault_search(app_with_fakes, vault_a):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/search",
            json={"query": "payments", "top_k": 10, "vault_ids": [str(vault_a.id)]},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert all(r["vault_id"] == str(vault_a.id) for r in data["results"])


@pytest.mark.asyncio
async def test_search_results_include_vault_name(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/api/search", json={"query": "anything"})

    assert resp.status_code == 200
    data = resp.json()
    for r in data["results"]:
        assert "vault_name" in r
        assert r["vault_name"] in ("vault-a", "vault-b")


@pytest.mark.asyncio
async def test_suggest_endpoint(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/search/suggest", params={"q": "Pay"})

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["title"] == "Payments Guide"


@pytest.mark.asyncio
async def test_suggest_requires_query(app_with_fakes):
    transport = ASGITransport(app=app_with_fakes)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/search/suggest")

    assert resp.status_code == 422
