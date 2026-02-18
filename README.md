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
| `MEM0_ENABLED` | `false` | Enable mem0 persistent AI memory layer |
| `MEM0_LLM_DEPLOYMENT` | `gpt-5` | Chat completion model for fact extraction (must be a chat model, not embedding) |
| `MEM0_LLM_API_VERSION` | `2024-12-01-preview` | API version for mem0 LLM |
| `MEM0_LLM_TEMPERATURE` | `0.1` | Temperature for mem0 LLM |
| `MEM0_LLM_MAX_TOKENS` | `2000` | Max tokens for mem0 LLM responses |

## mem0 Memory Layer (Optional)

The platform includes an optional **persistent AI memory layer** powered by [mem0](https://github.com/mem0ai/mem0). When enabled, AI agents retain context across sessions — remembering what you've searched for, which vaults are relevant, key terminology, and decisions made.

### Architecture

- **Vector Store**: Reuses existing PostgreSQL + pgVector (separate `mem0_memories` table)
- **Embeddings**: Reuses `EMBEDDING_DEPLOYMENT` (e.g., `text-embedding-3-small`)
- **LLM**: Requires a **chat completion model** (e.g., `gpt-5`) for fact extraction and memory deduplication — this is separate from the embedding model
- **Isolation**: Each `user_id` gets isolated memories (multi-tenant ready)

### Enabling mem0

1. **Set environment variables** in `.env`:
   ```bash
   MEM0_ENABLED=true
   MEM0_LLM_DEPLOYMENT=gpt-5
   MEM0_LLM_API_VERSION=2024-12-01-preview
   ```

2. **Restart the stack**:
   ```bash
   docker compose restart backend
   ```

3. **Verify activation**:
   ```bash
   curl http://localhost:8001/api/health
   # Look for: "mem0_enabled": true
   ```

### Using Memory in the UI

1. **Search Page**: Toggle "AI Memory" in the filter sidebar
   - Enter your user ID (auto-generated and saved to localStorage)
   - When enabled, relevant memories appear above search results
   - Each search interaction is recorded for future context

2. **Memory Page** (`/memory`):
   - View all stored memories for a user
   - Semantically search through memories
   - Delete individual or all memories
   - Filter by session ID

### Using Memory via API

```bash
# Search with memory context
curl -X POST http://localhost:8001/api/search \
  -H "Content-Type: application/json" \
  -d '{
    "query": "payments configuration",
    "top_k": 5,
    "user_id": "developer-123"
  }'

# List memories for a user
curl http://localhost:8001/api/memory/developer-123

# Search memories semantically
curl "http://localhost:8001/api/memory/developer-123/search?query=payments&limit=5"

# Delete all memories for a user
curl -X DELETE http://localhost:8001/api/memory/developer-123
```

### Using Memory via MCP

MCP tools automatically support memory when `user_id` is provided:

- **`search_knowledge`** — accepts optional `user_id` parameter; returns `memory_context` and records interactions
- **`remember`** — manually store a memory
- **`recall`** — search memories without searching vaults
- **`forget`** — delete specific memory or all user memories
- **`list_memories`** — list all stored memories
- **`preserve_context`** — save session context for AI agent handoffs
- **`restore_context`** — restore preserved session context

### Memory Retention & Privacy

- **Memories are persistent** until explicitly deleted (no automatic expiration)
- **User isolation**: Each `user_id` sees only their own memories
- **Storage**: Stored in PostgreSQL `mem0_memories` table (same database as documents)
- **Deletion**: Use the Memory page UI or `DELETE /api/memory/{user_id}` to clear memories

### Troubleshooting

**"Memory layer is disabled" in UI**:
- Verify `MEM0_ENABLED=true` in `.env`
- Check `MEM0_LLM_DEPLOYMENT` points to a valid chat completion model (not an embedding model)
- Restart backend: `docker compose restart backend`

**"Memory count not showing in health endpoint"**:
- The `mem0_memories` table is created on first memory operation
- Trigger a search with `user_id` or add a memory via the API

**"LLM errors in logs"**:
- Ensure `MEM0_LLM_DEPLOYMENT` is a **chat completion model** (e.g., `gpt-5`), not an embedding model
- Verify `AZURE_OPENAI_API_KEY` has access to the deployment
- Check `MEM0_LLM_API_VERSION` matches your Azure OpenAI setup

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check (DB, vault count, index status, mem0 status) |
| `GET` | `/api/vaults` | List all vaults |
| `POST` | `/api/vaults` | Register a new vault |
| `GET` | `/api/vaults/{id}` | Get vault details |
| `PUT` | `/api/vaults/{id}` | Update vault configuration |
| `DELETE` | `/api/vaults/{id}` | Delete vault and its documents |
| `POST` | `/api/vaults/{id}/index` | Trigger indexing for a vault |
| `GET` | `/api/vaults/{id}/status` | Get vault indexing status |
| `POST` | `/api/search` | Semantic search (cross-vault, supports `user_id` for memory) |
| `GET` | `/api/search/facets` | Get filter facet values |
| `GET` | `/api/search/suggest` | Title prefix search |
| `GET` | `/api/documents` | List indexed documents |
| `GET` | `/api/documents/stats` | Document statistics |
| `POST` | `/api/knowledge` | Add manual knowledge entry |
| `GET` | `/api/indexing/status` | Current indexing status |
| `GET` | `/api/indexing/jobs` | Past indexing job history |
| `POST` | `/api/memory` | Store a memory (requires `user_id`, `messages`) |
| `GET` | `/api/memory/{user_id}` | List all memories for a user |
| `GET` | `/api/memory/{user_id}/search` | Search memories semantically |
| `DELETE` | `/api/memory/{user_id}` | Delete all memories for a user |
| `DELETE` | `/api/memory/{user_id}/{memory_id}` | Delete specific memory |
| `GET` | `/api/memory/stats` | Memory layer statistics |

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
