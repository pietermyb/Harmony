"""Integration tests for memory-augmented MCP tools.

Uses NoOpMemoryAdapter by default (mem0 disabled), overriding with
an in-memory fake for scenarios that need actual memory behaviour.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.dependencies import get_memory_service
from app.application.memory_service import MemoryService
from app.main import create_app


class FakeMemoryPort:
    """In-memory fake implementing MemoryPort for integration tests."""

    def __init__(self):
        self._memories: list[dict[str, Any]] = []
        self._counter = 0

    async def add_memory(self, messages, user_id, session_id=None, metadata=None):
        self._counter += 1
        mem_id = f"fake-mem-{self._counter}"
        content = messages[0].get("content", "") if messages else ""
        self._memories.append(
            {
                "id": mem_id,
                "memory": content,
                "user_id": user_id,
                "session_id": session_id,
                "metadata": metadata or {},
            }
        )
        return {"results": [{"id": mem_id, "event": "ADD"}]}

    async def search_memory(self, query, user_id, session_id=None, limit=5):
        user_mems = [m for m in self._memories if m["user_id"] == user_id]
        if session_id:
            user_mems = [m for m in user_mems if m.get("session_id") == session_id]
        return user_mems[:limit]

    async def get_memories(self, user_id, session_id=None):
        user_mems = [m for m in self._memories if m["user_id"] == user_id]
        if session_id:
            user_mems = [m for m in user_mems if m.get("session_id") == session_id]
        return user_mems

    async def delete_memory(self, memory_id):
        self._memories = [m for m in self._memories if m["id"] != memory_id]

    async def delete_user_memories(self, user_id):
        self._memories = [m for m in self._memories if m["user_id"] != user_id]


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
async def test_remember_and_recall(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-1", "content": "Working on payments"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"

        resp = await client.get(
            "/api/mcp/recall",
            params={"user_id": "dev-1", "query": "payments"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        assert any("payments" in m.get("memory", "").lower() for m in data["memories"])


@pytest.mark.asyncio
async def test_list_memories(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-2", "content": "Memory one"},
        )
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-2", "content": "Memory two"},
        )

        resp = await client.get(
            "/api/mcp/list_memories",
            params={"user_id": "dev-2"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 2


@pytest.mark.asyncio
async def test_forget_specific_memory(app_with_memory, fake_memory_port):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-3", "content": "To be deleted"},
        )
        mem_id = fake_memory_port._memories[0]["id"]

        resp = await client.get(
            "/api/mcp/forget",
            params={"user_id": "dev-3", "memory_id": mem_id},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

        resp = await client.get(
            "/api/mcp/list_memories",
            params={"user_id": "dev-3"},
        )
        assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_forget_all_memories(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-4", "content": "Mem A"},
        )
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "dev-4", "content": "Mem B"},
        )

        resp = await client.get(
            "/api/mcp/forget",
            params={"user_id": "dev-4"},
        )
        assert resp.status_code == 200

        resp = await client.get(
            "/api/mcp/list_memories",
            params={"user_id": "dev-4"},
        )
        assert resp.json()["total"] == 0


@pytest.mark.asyncio
async def test_preserve_and_restore_context(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/mcp/preserve_context",
            params={
                "user_id": "dev-5",
                "session_id": "sess-99",
                "summary": "Explored payments docs",
                "active_task": "Configure gateway",
                "decisions": "Use REST v3,Enable webhooks",
                "relevant_sources": "vault:product-docs/payments",
                "open_questions": "Which auth method?",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

        resp = await client.get(
            "/api/mcp/restore_context",
            params={"user_id": "dev-5", "session_id": "sess-99"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["context"] is not None


@pytest.mark.asyncio
async def test_restore_context_not_found(app_with_memory):
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get(
            "/api/mcp/restore_context",
            params={"user_id": "nobody"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["context"] is None


@pytest.mark.asyncio
async def test_memory_user_isolation(app_with_memory):
    """Different user_ids see isolated memories."""
    transport = ASGITransport(app=app_with_memory)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "alice", "content": "Alice's secret"},
        )
        await client.get(
            "/api/mcp/remember",
            params={"user_id": "bob", "content": "Bob's secret"},
        )

        resp = await client.get(
            "/api/mcp/list_memories",
            params={"user_id": "alice"},
        )
        alice_mems = resp.json()["memories"]
        assert len(alice_mems) == 1
        assert "Alice" in alice_mems[0]["memory"]

        resp = await client.get(
            "/api/mcp/list_memories",
            params={"user_id": "bob"},
        )
        bob_mems = resp.json()["memories"]
        assert len(bob_mems) == 1
        assert "Bob" in bob_mems[0]["memory"]
