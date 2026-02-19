#!/usr/bin/env python3
"""
Update ProductCatalog vault with endpoint exclusions to prevent fetch errors.

This script adds the problematic endpoints to the api_exclude_endpoints list
to prevent them from causing errors during indexing.
"""

import asyncio
from uuid import UUID

from sqlalchemy import text
from backend.app.adapters.persistence.database import async_session_factory


async def update_vault_exclusions():
    """Update the ProductCatalog vault with endpoint exclusions."""
    
    vault_id = UUID("23daf2e1-1c91-49cd-9a17-fe80c1f9e413")
    
    # Endpoints to exclude based on testing:
    # 1. /api/search - requires query parameter 'q'
    # 2. /api/dashboard/coverage-gaps - returns HTTP 500 error
    # 3. /api/dashboard/team-view - times out (>30s)
    exclusions = [
        "/api/search",
        "/api/dashboard/coverage-gaps",
        "/api/dashboard/team-view",
    ]
    
    async with async_session_factory() as session:
        result = await session.execute(
            text(
                "UPDATE vaults "
                "SET api_exclude_endpoints = :exclusions "
                "WHERE id = :vault_id "
                "RETURNING name"
            ),
            {"vault_id": vault_id, "exclusions": exclusions}
        )
        vault_name = result.scalar_one_or_none()
        await session.commit()
        
        if vault_name:
            print(f"✓ Updated vault '{vault_name}' with {len(exclusions)} exclusions:")
            for exc in exclusions:
                print(f"  - {exc}")
        else:
            print(f"✗ Vault with ID {vault_id} not found")


if __name__ == "__main__":
    asyncio.run(update_vault_exclusions())
