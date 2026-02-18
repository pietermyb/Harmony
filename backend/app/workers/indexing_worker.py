"""Background indexing worker — one task per vault, concurrent across vaults."""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

logger = logging.getLogger(__name__)

_running_vaults: set[UUID] = set()
_lock = asyncio.Lock()


async def start_indexing_task(
    vault_id: UUID,
    indexing_service_factory: callable,
) -> None:
    """Run indexing for a vault as a background asyncio task.

    Prevents concurrent runs for the same vault while allowing
    multiple vaults to index in parallel.
    """
    async with _lock:
        if vault_id in _running_vaults:
            logger.warning("Indexing already running for vault %s", vault_id)
            return
        _running_vaults.add(vault_id)

    try:
        service = indexing_service_factory()
        await service.run_full_index(vault_id)
    except Exception:
        logger.exception("Indexing task failed for vault %s", vault_id)
    finally:
        async with _lock:
            _running_vaults.discard(vault_id)


def is_vault_indexing(vault_id: UUID) -> bool:
    return vault_id in _running_vaults
