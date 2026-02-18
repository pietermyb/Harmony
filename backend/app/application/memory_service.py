"""Memory service — application use case for persistent AI agent memory.

Orchestrates memory operations through the MemoryPort abstraction.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

import structlog

from app.domain.protocols import MemoryPort

logger = structlog.stdlib.get_logger(__name__)


class MemoryService:
    def __init__(self, memory_port: MemoryPort) -> None:
        self._memory = memory_port

    async def record_interaction(
        self,
        user_id: str,
        session_id: str | None,
        messages: list[dict],
    ) -> dict:
        """Store a conversation turn as a memory."""
        return await self._memory.add_memory(
            messages=messages,
            user_id=user_id,
            session_id=session_id,
        )

    async def get_context(
        self,
        user_id: str,
        query: str,
        session_id: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        """Retrieve relevant memories for a query."""
        return await self._memory.search_memory(
            query=query,
            user_id=user_id,
            session_id=session_id,
            limit=limit,
        )

    async def list_memories(
        self,
        user_id: str,
        session_id: str | None = None,
    ) -> list[dict]:
        """List all stored memories for a user."""
        return await self._memory.get_memories(
            user_id=user_id,
            session_id=session_id,
        )

    async def forget(
        self,
        user_id: str,
        memory_id: str | None = None,
    ) -> None:
        """Delete a specific memory or all user memories."""
        if memory_id:
            await self._memory.delete_memory(memory_id)
        else:
            await self._memory.delete_user_memories(user_id)

    async def remember(
        self,
        user_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
    ) -> dict:
        """Manually store a memory (e.g. 'I'm working on payments integration')."""
        messages = [{"role": "user", "content": content}]
        return await self._memory.add_memory(
            messages=messages,
            user_id=user_id,
            metadata=metadata,
        )

    async def preserve_context(
        self,
        user_id: str,
        session_id: str,
        context: dict[str, Any],
    ) -> dict:
        """Save session context for AI agent handoffs."""
        context_message = json.dumps(context, default=str)
        messages = [
            {
                "role": "assistant",
                "content": f"Session context preserved: {context_message}",
            }
        ]
        metadata = {
            "type": "session_context",
            "session_id": session_id,
            "preserved_at": datetime.now(timezone.utc).isoformat(),
        }
        return await self._memory.add_memory(
            messages=messages,
            user_id=user_id,
            session_id=session_id,
            metadata=metadata,
        )

    async def restore_context(
        self,
        user_id: str,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Retrieve the most recent preserved session context."""
        memories = await self._memory.search_memory(
            query="session context preserved",
            user_id=user_id,
            session_id=session_id,
            limit=5,
        )

        for mem in memories:
            mem_metadata = mem.get("metadata", {})
            if isinstance(mem_metadata, dict) and mem_metadata.get("type") == "session_context":
                return {
                    "memory_id": mem.get("id", ""),
                    "context": mem.get("memory", ""),
                    "session_id": mem_metadata.get("session_id", ""),
                    "preserved_at": mem_metadata.get("preserved_at", ""),
                    "metadata": mem_metadata,
                }

        return None
