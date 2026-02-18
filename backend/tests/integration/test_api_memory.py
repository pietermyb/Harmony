"""Integration tests for memory REST API endpoints."""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_memory_service
from app.application.memory_service import MemoryService
from app.main import create_app

from .test_memory_mcp import FakeMemoryPort


@pytest.fixture
def fake_memory_port():
    return FakeMemoryPort()


@pytest.fixture
def app_with_memory(fake_memory_port):
    app = create_app()
    memory_svc = MemoryService(fake_memory_port)
    app.dependency_overrides[get_memory_service] = lambda: memory_svc
    return app


@pytest.mark.asyncio
async def test_post_memory(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post(
            "/api/memory",
            json={
                "user_id": "user-1",
                "messages": [{"role": "user", "content": "Test memory"}],
            },
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "results" in data["result"]


@pytest.mark.asyncio
async def test_list_user_memories(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-2",
                "messages": [{"role": "user", "content": "First"}],
            },
        )
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-2",
                "messages": [{"role": "user", "content": "Second"}],
            },
        )

        resp = await client.get("/api/memory/user-2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["user_id"] == "user-2"
    assert data["total"] == 2


@pytest.mark.asyncio
async def test_search_user_memories(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-3",
                "messages": [{"role": "user", "content": "Payment gateway config"}],
            },
        )

        resp = await client.get(
            "/api/memory/user-3/search",
            params={"query": "payment"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 1


@pytest.mark.asyncio
async def test_delete_all_user_memories(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-4",
                "messages": [{"role": "user", "content": "Ephemeral"}],
            },
        )

        resp = await client.delete("/api/memory/user-4")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

        resp = await client.get("/api/memory/user-4")
        assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_delete_specific_memory(app_with_memory, fake_memory_port):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-5",
                "messages": [{"role": "user", "content": "Keep me"}],
            },
        )
        await client.post(
            "/api/memory",
            json={
                "user_id": "user-5",
                "messages": [{"role": "user", "content": "Delete me"}],
            },
        )

        mems = [m for m in fake_memory_port._memories if m["user_id"] == "user-5"]
        assert len(mems) == 2
        to_delete = mems[1]["id"]

        resp = await client.delete(f"/api/memory/user-5/{to_delete}")
        assert resp.status_code == 200

        resp = await client.get("/api/memory/user-5")
        assert resp.json()["total"] == 1


@pytest.mark.asyncio
async def test_memory_stats(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/memory/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert "mem0_enabled" in data
