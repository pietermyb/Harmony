"""Unit tests for MemoryService — mock MemoryPort."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

import pytest

from app.application.memory_service import MemoryService


@pytest.fixture
def mock_port():
    port = AsyncMock()
    port.add_memory.return_value = {"results": [{"id": "mem-1", "event": "ADD"}]}
    port.search_memory.return_value = [
        {"id": "mem-1", "memory": "User works on payments", "score": 0.92}
    ]
    port.get_memories.return_value = [
        {"id": "mem-1", "memory": "User works on payments"},
        {"id": "mem-2", "memory": "Prefers product-docs vault"},
    ]
    port.delete_memory.return_value = None
    port.delete_user_memories.return_value = None
    return port


@pytest.fixture
def service(mock_port):
    return MemoryService(mock_port)


@pytest.mark.asyncio
async def test_record_interaction(service, mock_port):
    messages = [{"role": "user", "content": "How do I configure payments?"}]
    result = await service.record_interaction("user-1", "session-1", messages)

    mock_port.add_memory.assert_awaited_once_with(
        messages=messages,
        user_id="user-1",
        session_id="session-1",
    )
    assert "results" in result


@pytest.mark.asyncio
async def test_get_context(service, mock_port):
    results = await service.get_context("user-1", "payments config")

    mock_port.search_memory.assert_awaited_once_with(
        query="payments config",
        user_id="user-1",
        session_id=None,
        limit=5,
    )
    assert len(results) == 1
    assert results[0]["memory"] == "User works on payments"


@pytest.mark.asyncio
async def test_list_memories(service, mock_port):
    results = await service.list_memories("user-1")

    mock_port.get_memories.assert_awaited_once_with(
        user_id="user-1",
        session_id=None,
    )
    assert len(results) == 2


@pytest.mark.asyncio
async def test_forget_specific_memory(service, mock_port):
    await service.forget("user-1", memory_id="mem-1")
    mock_port.delete_memory.assert_awaited_once_with("mem-1")
    mock_port.delete_user_memories.assert_not_awaited()


@pytest.mark.asyncio
async def test_forget_all_memories(service, mock_port):
    await service.forget("user-1")
    mock_port.delete_user_memories.assert_awaited_once_with("user-1")
    mock_port.delete_memory.assert_not_awaited()


@pytest.mark.asyncio
async def test_remember(service, mock_port):
    result = await service.remember("user-1", "Working on payments integration")

    mock_port.add_memory.assert_awaited_once()
    call_kwargs = mock_port.add_memory.call_args
    assert call_kwargs.kwargs["user_id"] == "user-1"
    assert call_kwargs.kwargs["messages"][0]["content"] == "Working on payments integration"
    assert "results" in result


@pytest.mark.asyncio
async def test_preserve_context(service, mock_port):
    context = {
        "summary": "Explored payments documentation",
        "active_task": "Configure payment gateway",
        "decisions": ["Use REST API v3"],
        "relevant_sources": ["vault:product-docs/payments-config"],
        "open_questions": ["Which auth method?"],
    }
    result = await service.preserve_context("user-1", "session-42", context)

    mock_port.add_memory.assert_awaited_once()
    call_kwargs = mock_port.add_memory.call_args.kwargs
    assert call_kwargs["user_id"] == "user-1"
    assert call_kwargs["session_id"] == "session-42"
    assert call_kwargs["metadata"]["type"] == "session_context"
    assert "results" in result


@pytest.mark.asyncio
async def test_restore_context_found(service, mock_port):
    mock_port.search_memory.return_value = [
        {
            "id": "mem-ctx",
            "memory": "Session context preserved: {...}",
            "metadata": {
                "type": "session_context",
                "session_id": "session-42",
                "preserved_at": "2026-02-18T10:00:00+00:00",
            },
        }
    ]

    result = await service.restore_context("user-1", session_id="session-42")

    assert result is not None
    assert result["memory_id"] == "mem-ctx"
    assert result["session_id"] == "session-42"


@pytest.mark.asyncio
async def test_restore_context_not_found(service, mock_port):
    mock_port.search_memory.return_value = [
        {"id": "mem-other", "memory": "Something else", "metadata": {}}
    ]

    result = await service.restore_context("user-1")
    assert result is None
