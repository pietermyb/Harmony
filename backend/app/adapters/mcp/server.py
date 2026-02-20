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
        description="Harmony Knowledge Vault — multi-vault knowledge platform",
        include_tags=["mcp"],
    )
    # Streamable HTTP transport (MCP 2025-03-26 spec) — POST /mcp
    # Kept for programmatic API consumers and future Cursor support.
    mcp.mount_http()
    # Legacy SSE transport — GET /sse + POST /sse/messages/
    # Cursor uses this path: it always probes POST /sse first (→ 405 Method Not Allowed),
    # then falls back to GET /sse (SSE stream) which immediately emits an 'endpoint' event.
    # The Streamable HTTP GET /mcp stream never sends an initial event, causing Cursor to
    # block indefinitely — which is why we keep both transports mounted.
    mcp.mount_sse()
    return mcp
