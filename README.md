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
| Embeddings | Azure OpenAI via BackbaseGPT (`text-embedding-3-small`) |
| Vector Store | PostgreSQL 16 + pgVector (HNSW index) |
| Backend | Python 3.12, FastAPI, structlog |
| MCP Server | fastapi-mcp |
| Frontend | React 18, Vite, TailwindCSS v4 |
| Infrastructure | Docker / Podman Compose |

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env          # edit: set AZURE_OPENAI_API_KEY

# 2. Launch everything
docker compose up --build      # or: podman-compose up --build

# 3. Open
#   UI:  http://localhost:3001
#   API: http://localhost:8001/api/health
#   MCP: http://localhost:8001/mcp
```

The Backbase.io vault is seeded automatically on first start (configurable via `AUTO_SEED_VAULTS`). Add more vaults via the UI or API — no code changes or restarts required.

## Architecture

```
┌──────────────┐     ┌──────────────────────────────────┐     ┌────────────┐
│  React UI    │────▶│  FastAPI Backend                  │────▶│ PostgreSQL │
│  (Vite)      │     │  ├─ /api/vaults     (vault CRUD)  │     │ + pgVector │
│  port 3001   │     │  ├─ /api/search     (cross-vault) │     │ port 5432  │
└──────────────┘     │  ├─ /api/documents                │     └────────────┘
                     │  ├─ /api/knowledge                 │
┌──────────────┐     │  └─ /mcp  (MCP Server)             │
│  MCP Clients │────▶│                                    │
│  (Cursor,    │     │  Background Workers:                │
│   Claude)    │     │  ├─ per-vault git pull & index      │
└──────────────┘     │  └─ Docling processing              │
                     └──────────────────────────────────┘
```

## Documentation

| Document | Description |
|---|---|
| [Implementation Plan](docs/1_RND_KnowledgeVault_plan.md) | Phased build plan with stories and acceptance criteria |
| [Solution Architecture](docs/Architecture/Architecture.md) | Clean architecture, data model, API design, multi-vault patterns |
| [Backbase.io Structure](docs/backbase_io_structure.md) | Analysis of the Backbase.io documentation repository |

## Project Structure

```
├── backend/           # FastAPI app (clean/onion architecture)
│   ├── app/
│   │   ├── domain/        # Pure Python entities, protocols, exceptions
│   │   ├── application/   # Use cases (search, indexing, vaults)
│   │   ├── adapters/      # Infrastructure (DB, embeddings, git, MCP)
│   │   ├── api/           # HTTP routes (thin transport layer)
│   │   └── workers/       # Background indexing tasks
│   ├── seed_vaults.json   # Default vault definitions
│   └── requirements.txt
├── frontend/          # React + Vite + TailwindCSS v4
├── docker/            # Dockerfiles + nginx config
├── docs/              # Architecture, plans, analysis
├── scripts/           # Helper scripts
├── docker-compose.yml
└── .env.example
```

## Adding a New Vault

### Via API

```bash
curl -X POST http://localhost:8001/api/vaults \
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

### Via UI

Navigate to the **Vaults** page and click **Register New Vault**. Fill in the form and submit.

### Via `seed_vaults.json`

Add an entry to `backend/seed_vaults.json` to have it auto-created on first startup:

```json
{
  "name": "my-vault",
  "description": "Description here",
  "source_type": "git",
  "repo_url": "git@github.com:org/repo.git",
  "branch": "main",
  "file_extensions": [".md", ".adoc"],
  "exclude_patterns": ["images/", "_drafts/"],
  "version_aware": false,
  "metadata_extraction": "frontmatter"
}
```

## Environment Variables

All platform-level settings are in `.env`. Vault-specific config lives in the database.

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://vault:vault@db:5432/knowledgevault` | Async DB connection string |
| `AZURE_OPENAI_ENDPOINT` | — | BackbaseGPT Model Proxy URL |
| `AZURE_OPENAI_API_KEY` | — | API key for embeddings |
| `AZURE_OPENAI_API_VERSION` | `2023-05-15` | Azure OpenAI API version |
| `EMBEDDING_DEPLOYMENT` | `text-embedding-3-small` | Embedding model deployment name |
| `EMBEDDING_DIM` | `1536` | Embedding vector dimensions |
| `REPO_CACHE_DIR` | `/data/repo-cache` | Git clone cache directory |
| `CHUNK_MAX_TOKENS` | `512` | Max tokens per document chunk |
| `AUTO_SEED_VAULTS` | `true` | Seed default vaults on first start |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_FORMAT` | `json` | `json` for structured, `console` for human-readable |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins |
| `MEM0_ENABLED` | `false` | Enable mem0 memory layer |

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check (DB, vault count, index status) |
| `GET` | `/api/vaults` | List all vaults |
| `POST` | `/api/vaults` | Register a new vault |
| `GET` | `/api/vaults/{id}` | Get vault details |
| `PUT` | `/api/vaults/{id}` | Update vault configuration |
| `DELETE` | `/api/vaults/{id}` | Delete vault and its documents |
| `POST` | `/api/vaults/{id}/index` | Trigger indexing for a vault |
| `GET` | `/api/vaults/{id}/status` | Get vault indexing status |
| `POST` | `/api/search` | Semantic search (cross-vault) |
| `GET` | `/api/search/facets` | Get filter facet values |
| `GET` | `/api/search/suggest` | Title prefix search |
| `GET` | `/api/documents` | List indexed documents |
| `GET` | `/api/documents/stats` | Document statistics |
| `POST` | `/api/knowledge` | Add manual knowledge entry |
| `GET` | `/api/indexing/status` | Current indexing status |
| `GET` | `/api/indexing/jobs` | Past indexing job history |

## MCP Configuration

Add to your Cursor or VS Code MCP settings:

```json
{
  "mcpServers": {
    "knowledge-vault": {
      "url": "http://localhost:8001/mcp"
    }
  }
}
```

## Helper Scripts

```bash
# Reset database (drops volume and restarts)
./scripts/reset-db.sh

# Trigger re-indexing (all vaults or a specific one)
./scripts/reindex.sh                  # all enabled git vaults
./scripts/reindex.sh backbase-io      # specific vault by name
```
