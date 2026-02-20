# Harmony — AI Provider Abstraction

## Overview

**Introduce a pluggable AI provider system** — replace the hard-coded Azure OpenAI adapter with a provider abstraction that supports **Ollama**, **OpenRouter**, and **OpenAI** out of the box, with two independently configurable provider slots: an **Embedding Provider** and an **AI Provider** (for classification, memory, and general LLM tasks).

All AI provider configuration is **stored in the database** and managed through a REST API — no AI settings in `.env`. This enables runtime configuration through the UI or API without restarts.

Additionally: expose a **model discovery API**, add **free-model filtering** for OpenRouter, and provide **one-click MCP server install** via AntiGravity.

---

## 1 — Provider Abstraction Architecture

### System overview

```mermaid
flowchart TD
    subgraph ui [Frontend / Settings Page]
        ProvPanel["Provider Configuration Panel"]
    end

    subgraph api [REST API]
        ProvCRUD["PUT /api/providers/{slot}"]
        ModelsAPI["GET /api/providers/{slot}/models"]
        TestAPI["POST /api/providers/{slot}/test"]
    end

    subgraph db [PostgreSQL]
        ProvTable["ai_providers table\nslot | provider_type | api_base |\napi_key | model | embedding_dim"]
    end

    subgraph cache [In-Memory Cache]
        ProvCache["AIProviderService cache\nrefreshed on write or TTL"]
    end

    subgraph factory [Provider Factory]
        OpenAIProv["OpenAIProvider"]
        OpenRouterProv["OpenRouterProvider"]
        OllamaProv["OllamaProvider"]
    end

    subgraph consumers [Service Consumers]
        Embedder["EmbeddingProvider\nsearch, indexing, knowledge"]
        ClassSvc["AIProvider\nclassification"]
        Mem0Svc["mem0\nmemory layer"]
    end

    ProvPanel --> ProvCRUD
    ProvPanel --> ModelsAPI
    ProvCRUD --> ProvTable
    ProvTable --> ProvCache
    ProvCache --> factory
    factory --> OpenAIProv & OpenRouterProv & OllamaProv
    OpenAIProv --> consumers
    OpenRouterProv --> consumers
    OllamaProv --> consumers
```

### Two provider slots

The platform requires **two independent AI provider configurations** to function:

| Slot | Purpose | Consumed by |
|------|---------|-------------|
| **Embedding Provider** | Generate vector embeddings for document chunks and search queries | `SearchService`, `IndexingService`, `KnowledgeService` |
| **AI Provider** | Chat completion / instruction-following | `ClassificationService`, `mem0` memory layer, future LLM features |

Each slot is independently configured with a **provider type**, **base URL**, **API key**, and **model name**. This allows mixed setups, for example Ollama for embeddings (local, free) and OpenRouter for classification (cloud, powerful models).

### Supported providers

| Provider | Embedding support | Chat/completion support | Auth |
|----------|-------------------|------------------------|------|
| **OpenAI** | Yes | Yes | API key |
| **OpenRouter** | Yes | Yes | API key |
| **Ollama** | Yes | Yes | None (local) |

### Provider interface (domain protocol)

```python
class EmbeddingProvider(Protocol):
    async def embed_text(self, text: str) -> list[float]: ...
    async def embed_batch(self, texts: list[str], status_callback: StatusCallback | None = None) -> list[list[float]]: ...
    async def list_models(self) -> list[ModelInfo]: ...

class AIProvider(Protocol):
    async def chat_completion(self, messages: list[dict], **kwargs) -> str: ...
    async def list_models(self) -> list[ModelInfo]: ...

@dataclass
class ModelInfo:
    id: str
    name: str
    context_length: int | None = None
    is_free: bool = False
    capabilities: list[str] = field(default_factory=list)  # ["embedding", "chat", "vision"]
```

### Adapter implementations

```
backend/app/adapters/ai/
├── __init__.py
├── protocols.py              # EmbeddingProvider, AIProvider, ModelInfo
├── openai_provider.py        # OpenAI-compatible (also works with Azure OpenAI)
├── openrouter_provider.py    # OpenRouter (OpenAI-compatible base + model listing + free filter)
├── ollama_provider.py        # Ollama REST API
└── factory.py                # create_embedding_provider(config), create_ai_provider(config)
```

All three providers follow the OpenAI SDK pattern for embeddings and chat completions. The key differences are:

- **OpenAI**: Standard `openai.AsyncOpenAI` client with `api_key` and optional `base_url`. Azure OpenAI is auto-detected when `api_base` contains `.azure.` or `azure.com`, and the factory switches to `AsyncAzureOpenAI`.
- **OpenRouter**: Same OpenAI-compatible API at `https://openrouter.ai/api/v1`, but model listing comes from `GET /api/v1/models` with additional metadata (pricing, `is_free`).
- **Ollama**: Local HTTP API at `http://localhost:11434`. Model listing via `GET /api/tags`. Embeddings via `POST /api/embed`. Chat via `POST /api/chat`. No API key needed.

### Factory wiring

The factory accepts an `AIProviderConfig` entity (loaded from the database) and returns the appropriate adapter:

```python
def create_embedding_provider(config: AIProviderConfig) -> EmbeddingProvider:
    match config.provider_type:
        case ProviderType.OPENAI:
            return OpenAIProvider(base_url=config.api_base, api_key=config.api_key, model=config.model)
        case ProviderType.OPENROUTER:
            return OpenRouterProvider(api_key=config.api_key, model=config.model)
        case ProviderType.OLLAMA:
            return OllamaProvider(base_url=config.api_base, model=config.model)
```

Same pattern for `create_ai_provider()`.

---

## 2 — Database-Backed Configuration

### Database model

All AI provider configuration lives in a new `ai_providers` table. No AI settings are stored in `.env`.

```mermaid
erDiagram
    ai_providers {
        UUID id PK
        TEXT slot UK "UNIQUE: embedding | ai"
        TEXT provider_type "openai | openrouter | ollama"
        TEXT api_base "e.g. https://api.openai.com/v1"
        TEXT api_key "nullable (Ollama needs none)"
        TEXT model "e.g. text-embedding-3-small"
        INTEGER embedding_dim "nullable, only for embedding slot"
        BOOLEAN enabled "DEFAULT true"
        TIMESTAMPTZ created_at "DEFAULT now()"
        TIMESTAMPTZ updated_at "DEFAULT now()"
    }
```

```python
# domain/entities.py

class ProviderSlot(str, Enum):
    EMBEDDING = "embedding"
    AI = "ai"

class ProviderType(str, Enum):
    OPENAI = "openai"
    OPENROUTER = "openrouter"
    OLLAMA = "ollama"

@dataclass
class AIProviderConfig:
    slot: ProviderSlot
    provider_type: ProviderType
    api_base: str
    api_key: str | None = None
    model: str = ""
    embedding_dim: int | None = None    # only for slot=embedding
    enabled: bool = True
    id: UUID = field(default_factory=uuid4)
    created_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
```

### Provider management REST API

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/providers` | List both provider slots with current config (api_key masked) |
| `GET` | `/api/providers/{slot}` | Get config for a specific slot |
| `PUT` | `/api/providers/{slot}` | Create or update provider config for a slot |
| `DELETE` | `/api/providers/{slot}` | Remove provider config (disables the slot) |
| `GET` | `/api/providers/{slot}/models` | List available models from the configured provider |
| `GET` | `/api/providers/{slot}/models?free_only=true` | List only free models (OpenRouter) |
| `POST` | `/api/providers/{slot}/test` | Test connectivity and validate the config |

**`PUT /api/providers/{slot}` request body:**

```json
{
  "provider_type": "openai",
  "api_base": "https://api.openai.com/v1",
  "api_key": "sk-...",
  "model": "text-embedding-3-small",
  "embedding_dim": 1536
}
```

**`GET /api/providers` response:**

```json
[
  {
    "slot": "embedding",
    "provider_type": "openai",
    "api_base": "https://api.openai.com/v1",
    "api_key": "sk-...***",
    "model": "text-embedding-3-small",
    "embedding_dim": 1536,
    "enabled": true
  },
  {
    "slot": "ai",
    "provider_type": "ollama",
    "api_base": "http://localhost:11434",
    "api_key": null,
    "model": "llama3.1:8b",
    "embedding_dim": null,
    "enabled": true
  }
]
```

### What stays in `.env`

Only infrastructure settings remain in `.env` — everything AI-related is in the database:

```env
# --- Database ---
DATABASE_URL=postgresql+asyncpg://vault:vault@db:5432/knowledgevault
POSTGRES_USER=vault
POSTGRES_PASSWORD=vault
POSTGRES_DB=knowledgevault

# --- Vault Platform ---
REPO_CACHE_DIR=/data/repo-cache
CHUNK_MAX_TOKENS=512
AUTO_SEED_VAULTS=true

# --- mem0 (feature flag only) ---
MEM0_ENABLED=true

# --- Server ---
CORS_ORIGINS=http://localhost:3000,http://localhost:3001
LOG_LEVEL=INFO
LOG_FORMAT=json
```

### Removed environment variables

All of the following are replaced by the `ai_providers` table:

| Removed variable | Replaced by |
|------------------|-------------|
| `AZURE_OPENAI_ENDPOINT` | `ai_providers.api_base` |
| `AZURE_OPENAI_API_KEY` | `ai_providers.api_key` |
| `AZURE_OPENAI_API_VERSION` | Auto-detected from `api_base` |
| `EMBEDDING_DEPLOYMENT` | `ai_providers.model` (embedding slot) |
| `EMBEDDING_DIM` | `ai_providers.embedding_dim` |
| `CLASSIFICATION_DEPLOYMENT` | `ai_providers.model` (ai slot) |
| `CLASSIFICATION_API_VERSION` | Removed |
| `MEM0_LLM_DEPLOYMENT` | Reuses ai slot `model` |
| `MEM0_LLM_API_VERSION` | Removed |
| `MEM0_LLM_TEMPERATURE` | Removed (hardcoded default, or future DB config) |
| `MEM0_LLM_MAX_TOKENS` | Removed (hardcoded default, or future DB config) |

---

## 3 — Service Layer & Caching

### AIProviderService

The `AIProviderService` sits in the application layer and manages provider lifecycle:

```mermaid
flowchart LR
    Request["Incoming request\nsearch / index / classify"]
    Cache["In-memory cache"]
    DB["ai_providers table"]
    Factory["Provider factory"]
    Adapter["Provider adapter instance"]

    Request --> Cache
    Cache -->|miss or expired| DB
    DB --> Factory
    Factory --> Adapter
    Cache -->|hit| Adapter
    Adapter --> Request
```

- **Read path**: `get_embedding_provider()` / `get_ai_provider()` check the in-memory cache first. Cache miss loads from DB and instantiates the adapter via the factory.
- **Write path**: `PUT /api/providers/{slot}` updates the DB and immediately invalidates the cache, so the next request picks up the new config.
- **Not configured**: Returns `None` when no row exists for a slot. Callers handle gracefully.

### Graceful degradation

When a provider slot is not configured:

| Feature | Embedding not configured | AI not configured |
|---------|--------------------------|-------------------|
| **Search** | 503 — "Embedding provider not configured" | Works normally |
| **Indexing** | Refuses to start with clear error | Falls back to heuristic-only classification |
| **Knowledge** | Cannot add (needs embeddings) | Works normally |
| **mem0** | Disabled (uses NoOpMemoryAdapter) | Disabled (uses NoOpMemoryAdapter) |
| **Health** | Reports `"embedding_provider": "not_configured"` | Reports `"ai_provider": "not_configured"` |
| **Frontend** | Shows setup prompt in Settings | Shows setup prompt in Settings |

---

## 4 — Model Discovery API

### Response schema

```json
{
  "provider": "openrouter",
  "models": [
    {
      "id": "meta-llama/llama-3.1-8b-instruct:free",
      "name": "Llama 3.1 8B Instruct (Free)",
      "context_length": 131072,
      "is_free": true,
      "capabilities": ["chat"]
    },
    {
      "id": "openai/gpt-4o-mini",
      "name": "GPT-4o Mini",
      "context_length": 128000,
      "is_free": false,
      "capabilities": ["chat", "vision"]
    }
  ]
}
```

### Provider-specific model listing

| Provider | Source | Free-model filter |
|----------|--------|-------------------|
| **OpenAI** | `GET /v1/models` | N/A (no free models) |
| **OpenRouter** | `GET /api/v1/models` — includes `pricing` object | Filter where `pricing.prompt == "0"` and `pricing.completion == "0"` |
| **Ollama** | `GET /api/tags` — lists locally pulled models | N/A (all local models are free) |

### Frontend integration

The Settings page gets a **provider configuration panel** where the admin can:

1. Select provider type (dropdown: OpenAI / OpenRouter / Ollama)
2. Enter API base URL and key (Ollama auto-fills `http://localhost:11434`, no key)
3. Click **"Load Models"** to fetch available models from the provider
4. For OpenRouter: toggle **"Show free models only"**
5. Select a model from the returned list
6. For the embedding slot: set the embedding dimension (auto-filled from model metadata when available)
7. Click **"Save"** — calls `PUT /api/providers/{slot}`
8. Click **"Test Connection"** — calls `POST /api/providers/{slot}/test` to validate

---

## 5 — Vector Column Dimension Handling

The `documents.embedding` column is a pgVector `Vector(dim)` with an HNSW index. Changing embedding providers may change the vector dimension.

**On provider save (`PUT /api/providers/embedding`):**

1. Compare new `embedding_dim` with the current column dimension
2. If dimensions match — no action needed
3. If dimensions differ — return a warning that re-indexing is required
4. Provide a dedicated migration path: alter column type, drop and recreate HNSW index, clear stale embeddings

**The `AIProviderService` tracks this and reports dimension mismatch status in the health endpoint.**

---

## 6 — AntiGravity One-Click MCP Install

### What is AntiGravity

AntiGravity provides one-click install buttons that auto-configure an MCP server in supported clients (Cursor, Claude Desktop, Windsurf, etc.) by generating the correct JSON config.

### Implementation

Add an `antigravity.json` manifest to the repository root:

```json
{
  "name": "Harmony Knowledge Vault",
  "description": "Multi-vault RAG knowledge platform with semantic search, document management, and AI memory",
  "icon": "https://raw.githubusercontent.com/<owner>/Harmony/main/frontend/public/favicon.svg",
  "servers": {
    "harmony-knowledge-vault": {
      "command": "",
      "transportType": "sse",
      "url": "{HARMONY_URL}/sse"
    }
  },
  "variables": {
    "HARMONY_URL": {
      "description": "Base URL of your Harmony backend (e.g. http://localhost:8001)",
      "default": "http://localhost:8001"
    }
  }
}
```

### README badge

Add one-click install buttons for each supported client:

```markdown
[![Install in Cursor](https://img.shields.io/badge/Cursor-Install%20MCP-blue)](https://antigravity.dev/install?repo=<owner>/Harmony&client=cursor)
[![Install in Claude Desktop](https://img.shields.io/badge/Claude-Install%20MCP-orange)](https://antigravity.dev/install?repo=<owner>/Harmony&client=claude)
```

### What the user gets

Clicking the button:
1. Opens AntiGravity install page
2. User enters their `HARMONY_URL` (defaults to `http://localhost:8001`)
3. AntiGravity generates the MCP client config JSON
4. User clicks "Install" -- config is written to their client's config file
5. MCP server is immediately available in Cursor / Claude Desktop

---

## 7 — Implementation Stories

### Story 1: Domain model & database table

Add the `AIProviderConfig` entity, enums, and the `ai_providers` database table.

**Modified files:**

| File | Change |
|------|--------|
| `backend/app/domain/entities.py` | Add `AIProviderConfig` dataclass, `ProviderSlot` and `ProviderType` enums |
| `backend/app/adapters/persistence/models.py` | Add `AIProviderModel` SQLAlchemy model |
| `backend/app/adapters/persistence/database.py` | Add idempotent migration for the new table |

**New files:**

| File | Contents |
|------|----------|
| `backend/app/adapters/persistence/ai_provider_repo.py` | `AIProviderRepository` — CRUD for the `ai_providers` table |

---

### Story 2: Provider protocol & adapters

Implement the `EmbeddingProvider` and `AIProvider` protocols plus three concrete adapters.

**New files:**

| File | Contents |
|------|----------|
| `backend/app/adapters/ai/__init__.py` | Package init |
| `backend/app/adapters/ai/protocols.py` | `EmbeddingProvider`, `AIProvider`, `ModelInfo` |
| `backend/app/adapters/ai/openai_provider.py` | OpenAI + Azure OpenAI adapter (auto-detect via `.azure.` in base URL) |
| `backend/app/adapters/ai/openrouter_provider.py` | OpenRouter adapter with free-model filter |
| `backend/app/adapters/ai/ollama_provider.py` | Ollama local adapter |
| `backend/app/adapters/ai/factory.py` | `create_embedding_provider(config)`, `create_ai_provider(config)` |

**Deleted files:**

| File | Reason |
|------|--------|
| `backend/app/adapters/embeddings/azure_openai_embedder.py` | Replaced by `adapters/ai/openai_provider.py` |

---

### Story 3: Provider service & caching

Application-layer service that loads config from DB, caches instances, and exposes provider accessors.

**New files:**

| File | Contents |
|------|----------|
| `backend/app/application/ai_provider_service.py` | `AIProviderService` — get/set config, cache management, provider instantiation |

---

### Story 4: Provider management API

REST endpoints for CRUD, model discovery, and connectivity testing.

**New files:**

| File | Contents |
|------|----------|
| `backend/app/api/providers.py` | Full CRUD at `/api/providers/{slot}`, model listing, test endpoint |

---

### Story 5: Rewire dependencies & graceful degradation

Replace all direct Azure OpenAI usage with the DB-backed provider system.

**Modified files:**

| File | Change |
|------|--------|
| `backend/app/config.py` | Remove all AI-related settings (Azure, embedding, classification, mem0 LLM) |
| `backend/app/api/dependencies.py` | Use `AIProviderService` instead of `Settings` for embedder, classification, mem0 |
| `backend/app/application/classification_service.py` | Accept `AIProvider` protocol instead of Azure OpenAI constructor args |
| `backend/app/adapters/memory/config.py` | Build mem0 config from DB-stored AI provider config |
| `backend/app/workers/indexing_worker.py` | Wire up via `AIProviderService` |
| `backend/app/api/health.py` | Report provider configuration status per slot |
| `.env.example` | Remove all AI settings, keep infrastructure only |

---

### Story 6: Frontend provider settings

Add a provider configuration panel to the Settings page.

**Modified files:**

| File | Change |
|------|--------|
| `frontend/src/api/client.ts` | Add provider CRUD functions, `fetchModels(slot, freeOnly?)`, `testProvider(slot)` |
| `frontend/src/api/types.ts` | Add `AIProviderConfig`, `ModelInfo` TypeScript interfaces |
| `frontend/src/pages/SettingsPage.tsx` | Add provider configuration panel with model picker per slot |

---

### Story 7: AntiGravity MCP install

**New files:**

| File | Contents |
|------|----------|
| `antigravity.json` | MCP install manifest |

**Modified files:**

| File | Change |
|------|--------|
| `README.md` | Add one-click install badges |

---

## 8 — Migration Path

For existing deployments currently using Azure OpenAI via environment variables:

**Step 1**: Update to the new version (new code, new DB table auto-created on startup).

**Step 2**: Configure providers via the API (one-time setup):

```bash
# Configure embedding provider
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{
    "provider_type": "openai",
    "api_base": "https://my-instance.openai.azure.com",
    "api_key": "abc123",
    "model": "text-embedding-3-small",
    "embedding_dim": 1536
  }'

# Configure AI provider
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{
    "provider_type": "openai",
    "api_base": "https://my-instance.openai.azure.com",
    "api_key": "abc123",
    "model": "gpt-4o-mini"
  }'
```

**Step 3**: Remove old AI settings from `.env` (they are now ignored).

No re-indexing required — embeddings remain compatible as long as the same model and dimension are used.

---

## 9 — Example Configurations

### Fully local (Ollama)

```bash
# Embedding provider
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "ollama", "api_base": "http://host.docker.internal:11434", "model": "nomic-embed-text", "embedding_dim": 768}'

# AI provider
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "ollama", "api_base": "http://host.docker.internal:11434", "model": "llama3.1:8b"}'
```

### Mixed (local embeddings, cloud LLM)

```bash
# Embedding: Ollama (local, free)
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "ollama", "api_base": "http://host.docker.internal:11434", "model": "nomic-embed-text", "embedding_dim": 768}'

# AI: OpenRouter (cloud, powerful)
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "openrouter", "api_base": "https://openrouter.ai/api/v1", "api_key": "sk-or-...", "model": "meta-llama/llama-3.1-70b-instruct"}'
```

### Cloud only (OpenAI)

```bash
# Embedding provider
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "openai", "api_base": "https://api.openai.com/v1", "api_key": "sk-...", "model": "text-embedding-3-small", "embedding_dim": 1536}'

# AI provider
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "openai", "api_base": "https://api.openai.com/v1", "api_key": "sk-...", "model": "gpt-4o-mini"}'
```

### Budget-friendly (OpenRouter free models)

```bash
# Embedding: Ollama (local, free)
curl -X PUT http://localhost:8001/api/providers/embedding \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "ollama", "api_base": "http://host.docker.internal:11434", "model": "nomic-embed-text", "embedding_dim": 768}'

# AI: OpenRouter free tier
curl -X PUT http://localhost:8001/api/providers/ai \
  -H "Content-Type: application/json" \
  -d '{"provider_type": "openrouter", "api_base": "https://openrouter.ai/api/v1", "api_key": "sk-or-...", "model": "meta-llama/llama-3.1-8b-instruct:free"}'
```
