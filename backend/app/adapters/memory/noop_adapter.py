"""No-op implementation of MemoryPort.

Used when MEM0_ENABLED=false — the system works identically,
just without memory persistence.
"""

from __future__ import annotations


class NoOpMemoryAdapter:
    """Returns empty results for all memory operations."""

    async def add_memory(
        self,
        messages: list[dict],
        user_id: str,
        session_id: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        return {"results": []}

    async def search_memory(
        self,
        query: str,
        user_id: str,
        session_id: str | None = None,
        limit: int = 5,
    ) -> list[dict]:
        return []

    async def get_memories(
        self,
        user_id: str,
        session_id: str | None = None,
    ) -> list[dict]:
        return []

    async def delete_memory(self, memory_id: str) -> None:
        pass

    async def delete_user_memories(self, user_id: str) -> None:
        pass
