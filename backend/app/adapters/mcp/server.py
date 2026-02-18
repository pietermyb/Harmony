"""MCP server setup — mounts on FastAPI via fastapi-mcp.

Registers MCP tool routes and configures FastApiMCP to expose only
the routes tagged with "mcp" as MCP tools.
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi_mcp import FastApiMCP

from .tools import router as mcp_tools_router


def setup_mcp(app: FastAPI) -> FastApiMCP:
    app.include_router(mcp_tools_router)

    mcp = FastApiMCP(
        app,
        name="knowledge-vault",
        description="RnD Knowledge Vault — multi-vault knowledge platform",
        include_tags=["mcp"],
    )
    mcp.mount_http()
    return mcp
