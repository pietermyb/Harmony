"""Mem0-backed implementation of MemoryPort.

Wraps the mem0 Memory instance, mapping domain calls to mem0's API.
All errors are caught and logged — memory failures never break the system.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import structlog

if TYPE_CHECKING:
    from mem0 import Memory

logger = structlog.stdlib.get_logger(__name__)


class Mem0MemoryAdapter:
    """Implements MemoryPort using a mem0 Memory client."""

    def __init__(self, client: Memory) -> None:
        self._client = client

    async def add_memory(
        self,
        messages: list[dict],
        user_id: str,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        try:
            kwargs: dict[str, Any] = {"user_id": user_id}
            if session_id:
                kwargs["run_id"] = session_id
            if metadata:
                kwargs["metadata"] = metadata

            result = self._client.add(messages, **kwargs)
            logger.debug("Memory added", user_id=user_id, session_id=session_id)
            return result if isinstance(result, dict) else {"results": result}
        except Exception:
            logger.exception("Failed to add memory", user_id=user_id)
            return {"results": [], "error": "memory_add_failed"}

    async def search_memory(
        self,
        query: str,
        user_id: str,
        session_id: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        try:
            kwargs: dict[str, Any] = {"user_id": user_id, "limit": limit}
            if session_id:
                kwargs["run_id"] = session_id

            result = self._client.search(query, **kwargs)
            memories = result.get("results", []) if isinstance(result, dict) else result
            logger.debug(
                "Memory search completed",
                user_id=user_id,
                query=query[:80],
                results=len(memories),
            )
            return memories
        except Exception:
            logger.exception("Failed to search memory", user_id=user_id)
            return []

    async def get_memories(
        self,
        user_id: str,
        session_id: str | None = None,
    ) -> list[dict]:
        try:
            kwargs: dict[str, Any] = {"user_id": user_id}
            if session_id:
                kwargs["run_id"] = session_id

            result = self._client.get_all(**kwargs)
            memories = result.get("results", []) if isinstance(result, dict) else result
            return memories
        except Exception:
            logger.exception("Failed to get memories", user_id=user_id)
            return []

    async def delete_memory(self, memory_id: str) -> None:
        try:
            self._client.delete(memory_id)
            logger.debug("Memory deleted", memory_id=memory_id)
        except Exception:
            logger.exception("Failed to delete memory", memory_id=memory_id)

    async def delete_user_memories(self, user_id: str) -> None:
        try:
            self._client.delete_all(user_id=user_id)
            logger.debug("All memories deleted for user", user_id=user_id)
        except Exception:
            logger.exception("Failed to delete user memories", user_id=user_id)
