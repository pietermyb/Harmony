"""MCP server setup — mounts on FastAPI via fastapi-mcp."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi_mcp import FastApiMCP


def setup_mcp(app: FastAPI) -> FastApiMCP:
    mcp = FastApiMCP(
        app,
        name="knowledge-vault",
        description="RnD Knowledge Vault — multi-vault knowledge platform",
    )
    mcp.mount_http()
    return mcp
