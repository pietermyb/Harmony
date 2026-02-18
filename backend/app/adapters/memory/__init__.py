"""Memory adapter package — mem0 integration for persistent AI agent memory."""

from __future__ import annotations

from typing import TYPE_CHECKING

import structlog

from app.config import Settings

if TYPE_CHECKING:
    from mem0 import Memory

logger = structlog.stdlib.get_logger(__name__)

_mem0_client: Memory | None = None


def create_mem0_client(settings: Settings) -> Memory | None:
    """Create a configured mem0 Memory instance, or None when disabled."""
    if not settings.MEM0_ENABLED:
        logger.info("mem0 memory layer disabled (MEM0_ENABLED=false)")
        return None

    try:
        from mem0 import Memory

        from .config import build_mem0_config

        config = build_mem0_config(settings)
        client = Memory.from_config(config_dict=config)
        logger.info("mem0 memory client initialised successfully")
        return client
    except Exception:
        logger.exception("Failed to initialise mem0 — memory layer disabled")
        return None


def get_mem0_client() -> Memory | None:
    """Return the singleton mem0 client (set during app startup)."""
    return _mem0_client


def set_mem0_client(client: Memory | None) -> None:
    """Store the singleton mem0 client (called from lifespan)."""
    global _mem0_client
    _mem0_client = client
