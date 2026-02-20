# Harmony Knowledge Vault

A multi-vault RAG (Retrieval-Augmented Generation) platform for RnD. Index, search, and query knowledge from multiple independent sources — any git-hosted content, wikis, API specs, and more.

## What It Does

- **Multi-vault knowledge management** — register any number of knowledge sources (git repos, local docs, manual entries) and search across all of them or drill into one
- **Semantic search** — find answers by meaning, not just keywords, powered by pluggable AI providers (OpenAI, OpenRouter, Ollama) and pgVector
- **MCP server** — use the vault directly from Cursor, Claude, or any MCP-compatible client
- **Version-aware indexing** — automatically detect and index only the latest documentation version per product (configurable per vault)
- **Structured metadata** — extract product, capability, platform, and content type from file paths for faceted filtering
- **Web UI** — search, browse documents, manage vaults, add manual knowledge, and trigger re-indexing

## Tech Stack

| Layer | Technology |
|---|---|
| Document Processing | Docling (HybridChunker) |
| AI Providers | OpenAI / Azure OpenAI / OpenRouter / Ollama (pluggable) |
| Vector Store | PostgreSQL 16 + pgVector (HNSW index) |
| Backend | Python 3.12, FastAPI, structlog |
| MCP Server | fastapi-mcp |
| Frontend | React 18, Vite, TailwindCSS v4 |
| Infrastructure | Docker / Podman Compose |

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env

# 2. Launch everything
docker compose up --build      # or: podman compose up --build

# 3. Open the UI and configure AI providers in Settings
#   UI:  http://localhost:3001
#   API: http://localhost:8001/api/health
#   MCP: http://localhost:8001/mcp
```

Default vaults can be seeded automatically on first start via `seed_vaults.json` (configurable via `AUTO_SEED_VAULTS`). Add more vaults via the UI or API — no code changes or restarts required.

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
| [Implementation Plan](docs/1_KnowledgeVault_plan.md) | Phased build plan with stories and acceptance criteria |
| [Solution Architecture](docs/Architecture/Architecture.md) | Clean architecture, data model, API design, multi-vault patterns |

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

## Configuring AI Providers

Harmony uses a **pluggable AI provider system** with two independently configurable slots:

| Slot | Purpose | Consumed by |
|------|---------|-------------|
| **Embedding Provider** | Generate vector embeddings | Search, Indexing, Knowledge |
| **AI Provider** | Chat completion / LLM tasks | Classification, mem0 memory |

Each slot supports **OpenAI**, **OpenRouter**, and **Ollama**. Configure via the Settings page in the UI, or via the API:

```bash
# Configure embedding provider (e.g. Ollama, local and free)
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "ollama", "api_base": "http://host.docker.internal:11434", "model": "nomic-embed-text", "embedding_dim": 768}'

# Configure AI provider (e.g. OpenRouter)
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "openrouter", "api_base": "https://openrouter.ai/api/v1", "api_key": "sk-or-...", "model": "meta-llama/llama-3.1-70b-instruct"}'
```

No AI settings are stored in `.env` — all provider configuration is managed via the API and stored in the database.

## Environment Variables

All platform-level settings are in `.env`. AI provider config is managed via the API (`GET/PUT /api/providers/{slot}`).

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://vault:vault@db:5432/knowledgevault` | Async DB connection string |
| `REPO_CACHE_DIR` | `/data/repo-cache` | Git clone cache directory |
| `CHUNK_MAX_TOKENS` | `512` | Max tokens per document chunk |
| `AUTO_SEED_VAULTS` | `true` | Seed default vaults on first start |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_FORMAT` | `json` | `json` for structured, `console` for human-readable |
| `CORS_ORIGINS` | `http://localhost:3000` | Allowed CORS origins |
| `MEM0_ENABLED` | `false` | Enable mem0 persistent AI memory layer |

## mem0 Memory Layer (Optional)

The platform includes an optional **persistent AI memory layer** powered by [mem0](https://github.com/mem0ai/mem0). When enabled, AI agents retain context across sessions — remembering what you've searched for, which vaults are relevant, key terminology, and decisions made.

### Architecture

- **Vector Store**: Reuses existing PostgreSQL + pgVector (separate `mem0_memories` table)
- **Embeddings**: Uses the configured **embedding provider** slot
- **LLM**: Uses the configured **AI provider** slot for fact extraction and memory deduplication
- **Isolation**: Each `user_id` gets isolated memories (multi-tenant ready)

### Enabling mem0

1. **Set `MEM0_ENABLED=true`** in `.env`
2. **Configure both AI provider slots** (embedding + AI) via the Settings page or API
3. **Restart the stack**: `docker compose restart backend` (or `podman compose restart backend`)
4. **Verify**: `curl http://localhost:8001/api/health` — look for `"mem0_enabled": true`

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
- Ensure both AI provider slots (embedding + AI) are configured via Settings or API
- Restart backend: `docker compose restart backend` (or `podman compose restart backend`)

**"Memory count not showing in health endpoint"**:
- The `mem0_memories` table is created on first memory operation
- Trigger a search with `user_id` or add a memory via the API

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Health check (DB, vault count, index status, provider status) |
| `GET` | `/api/providers` | List AI provider configurations |
| `PUT` | `/api/providers/{slot}` | Create or update an AI provider (slot: `embedding` or `ai`) |
| `DELETE` | `/api/providers/{slot}` | Remove AI provider configuration |
| `GET` | `/api/providers/{slot}/models` | List available models from the configured provider |
| `POST` | `/api/providers/{slot}/test` | Test provider connectivity |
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
./scripts/reindex.sh my-vault          # specific vault by name
```
