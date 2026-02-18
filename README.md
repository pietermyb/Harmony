# RnD Knowledge Vault

A multi-vault RAG (Retrieval-Augmented Generation) platform for RnD. Index, search, and query knowledge from multiple independent sources — starting with Backbase.io documentation and expandable to any git-hosted content.

## What It Does

- **Multi-vault knowledge management** — register any number of knowledge sources (git repos, local docs, manual entries) and search across all of them or drill into one
- **Semantic search** — find answers by meaning, not just keywords, powered by OpenAI embeddings and pgVector
- **MCP server** — use the vault directly from Cursor, Claude, or any MCP-compatible client
- **Version-aware indexing** — automatically detect and index only the latest documentation version per product (configurable per vault)
- **Structured metadata** — extract product, capability, platform, and content type from file paths for faceted filtering
- **Web UI** — search, browse documents, manage vaults, add manual knowledge, and trigger re-indexing

## Tech Stack

| Layer | Technology |
|---|---|
| Document Processing | Docling (HybridChunker) |
| Embeddings | OpenAI (`text-embedding-3-small`) |
| Vector Store | PostgreSQL 16 + pgVector |
| Backend | Python 3.12, FastAPI |
| MCP Server | fastapi-mcp |
| Frontend | React 18, Vite, TailwindCSS |
| Infrastructure | Docker / Podman Compose |

## Quick Start

```bash
cp .env.example .env          # add your OPENAI_API_KEY
docker compose up --build      # or: podman-compose up --build
# UI at http://localhost:3000 — MCP at http://localhost:8000/mcp
```

The Backbase.io vault is seeded automatically on first start. Add more vaults via the UI or API.

## Documentation

| Document | Description |
|---|---|
| [Implementation Plan](docs/1_RND_KnowledgeVault_plan.md) | Phased build plan with stories and acceptance criteria |
| [Solution Architecture](docs/Architecture/Architecture.md) | Clean architecture, data model, API design, multi-vault patterns |
| [Backbase.io Structure](docs/backbase_io_structure.md) | Analysis of the Backbase.io documentation repository |

## Project Structure

```
├── backend/           # FastAPI app (clean/onion architecture)
├── frontend/          # React + Vite + TailwindCSS
├── docker/            # Dockerfiles
├── docs/              # Architecture, plans, analysis
├── scripts/           # Helper scripts (reset-db, reindex)
├── docker-compose.yml
└── .env.example
```

## Adding a Vault

Register a new knowledge source via the API:

```bash
curl -X POST http://localhost:8000/api/vaults \
  -H "Content-Type: application/json" \
  -d '{
    "name": "internal-wiki",
    "description": "Internal engineering wiki",
    "source_type": "git",
    "repo_url": "git@github.com:org/wiki.git",
    "branch": "main",
    "file_extensions": [".md"],
    "metadata_extraction": "frontmatter"
  }'
```

Or use the Vaults page in the web UI.

## MCP Configuration

Add to your Cursor/Claude MCP settings:

```json
{
  "mcpServers": {
    "knowledge-vault": {
      "url": "http://localhost:8000/mcp"
    }
  }
}
```
