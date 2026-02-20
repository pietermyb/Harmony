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

## 7 — Implementation Phases, Stories & Steps

Each story below is scoped to fit within a single AI context window (~8-16K tokens of generated code). Steps within a story should be implemented sequentially in one session.

```
Phase 1 (Foundation) ──> Phase 2 (Adapters) ──> Phase 3 (Service & API) ──> Phase 4 (Rewire Backend) ──> Phase 5 (Frontend) ──> Phase 6 (Polish)
```

---

### Phase 1 — Foundation: Domain Model & Persistence

#### Story 1.1: Domain entities & enums

Add provider-related types to the domain layer. Pure Python, no dependencies.

**File: `backend/app/domain/entities.py`**

- [x] **1.1.1** Add `ProviderSlot` enum: `EMBEDDING = "embedding"`, `AI = "ai"`
- [x] **1.1.2** Add `ProviderType` enum: `OPENAI = "openai"`, `OPENROUTER = "openrouter"`, `OLLAMA = "ollama"`
- [x] **1.1.3** Add `AIProviderConfig` dataclass with fields: `slot` (ProviderSlot), `provider_type` (ProviderType), `api_base` (str), `api_key` (str | None), `model` (str), `embedding_dim` (int | None), `enabled` (bool, default True), `id` (UUID), `created_at`, `updated_at`

---

#### Story 1.2: Database model, migration & repository

Add the `ai_providers` table and a repository for CRUD operations.

**File: `backend/app/adapters/persistence/models.py`**

- [x] **1.2.1** Add `AIProviderModel` SQLAlchemy model mapping to `ai_providers` table with columns: `id` (UUID PK), `slot` (String, UNIQUE), `provider_type` (String), `api_base` (Text), `api_key` (Text, nullable), `model` (String), `embedding_dim` (Integer, nullable), `enabled` (Boolean, default True), `created_at`, `updated_at`

**File: `backend/app/adapters/persistence/database.py`**

- [x] **1.2.2** Add idempotent `CREATE TABLE IF NOT EXISTS` or rely on `Base.metadata.create_all` (table is auto-created since `AIProviderModel` extends `Base`)

**New file: `backend/app/adapters/persistence/ai_provider_repo.py`**

- [x] **1.2.3** Create `AIProviderRepository` class with constructor accepting `AsyncSession`
- [x] **1.2.4** Implement `get_by_slot(slot: str) -> AIProviderConfig | None` — load single row by slot
- [x] **1.2.5** Implement `list_all() -> list[AIProviderConfig]` — return both slot configs
- [x] **1.2.6** Implement `upsert(config: AIProviderConfig) -> AIProviderConfig` — insert or update by slot (ON CONFLICT slot DO UPDATE)
- [x] **1.2.7** Implement `delete_by_slot(slot: str) -> None` — remove config for a slot
- [x] **1.2.8** Add private `_to_entity()` and `_to_model()` mapping methods between domain entity and ORM model

---

### Phase 2 — Provider Adapters

#### Story 2.1: Protocols & package structure

Define the abstract interfaces that all providers implement.

**New file: `backend/app/adapters/ai/__init__.py`**

- [x] **2.1.1** Create empty package init

**New file: `backend/app/adapters/ai/protocols.py`**

- [x] **2.1.2** Define `ModelInfo` dataclass: `id` (str), `name` (str), `context_length` (int | None), `is_free` (bool), `capabilities` (list[str])
- [x] **2.1.3** Define `EmbeddingProvider` Protocol with methods: `embed_text(text) -> list[float]`, `embed_batch(texts, status_callback?) -> list[list[float]]`, `list_models() -> list[ModelInfo]`
- [x] **2.1.4** Define `AIProvider` Protocol with methods: `chat_completion(messages, **kwargs) -> str`, `list_models() -> list[ModelInfo]`

---

#### Story 2.2: OpenAI provider (including Azure auto-detect)

Port the existing `AzureOpenAIEmbedder` into a unified provider that handles both OpenAI and Azure OpenAI.

**New file: `backend/app/adapters/ai/openai_provider.py`**

- [x] **2.2.1** Create `OpenAIProvider` class implementing both `EmbeddingProvider` and `AIProvider`
- [x] **2.2.2** Constructor: accept `base_url`, `api_key`, `model`. Auto-detect Azure when `base_url` contains `.azure.` or `azure.com` — use `AsyncAzureOpenAI` with inferred `api_version`, otherwise use `AsyncOpenAI`
- [x] **2.2.3** Implement `embed_text()` and `embed_batch()` — port the retry logic (exponential backoff, 8 retries, rate-limit handling) and batch chunking (50 texts per chunk) from the existing `azure_openai_embedder.py`
- [x] **2.2.4** Implement `chat_completion()` — call `client.chat.completions.create()` with retry logic
- [x] **2.2.5** Implement `list_models()` — call `client.models.list()`, map to `ModelInfo` dataclass
- [ ] **2.2.6** Add unit tests in `backend/tests/unit/adapters/test_openai_provider.py` — mock the OpenAI client, test Azure auto-detection, test retry behaviour

---

#### Story 2.3: OpenRouter provider

OpenRouter uses an OpenAI-compatible API with additional model metadata.

**New file: `backend/app/adapters/ai/openrouter_provider.py`**

- [x] **2.3.1** Create `OpenRouterProvider` class implementing both `EmbeddingProvider` and `AIProvider`
- [x] **2.3.2** Constructor: accept `api_key`, `model`. Set `base_url = "https://openrouter.ai/api/v1"`. Use `AsyncOpenAI` client with custom base URL
- [x] **2.3.3** Implement `embed_text()` and `embed_batch()` — same pattern as OpenAI (the API is compatible)
- [x] **2.3.4** Implement `chat_completion()` — same as OpenAI, add `HTTP-Referer` and `X-Title` headers per OpenRouter docs
- [x] **2.3.5** Implement `list_models()` — `GET https://openrouter.ai/api/v1/models`, parse `pricing` object, set `is_free = True` when `pricing.prompt == "0"` and `pricing.completion == "0"`
- [x] **2.3.6** Add `list_models(free_only=True)` filter parameter
- [ ] **2.3.7** Add unit tests in `backend/tests/unit/adapters/test_openrouter_provider.py`

---

#### Story 2.4: Ollama provider & factory

Ollama uses its own REST API (not OpenAI-compatible for embeddings).

**New file: `backend/app/adapters/ai/ollama_provider.py`**

- [x] **2.4.1** Create `OllamaProvider` class implementing both `EmbeddingProvider` and `AIProvider`
- [x] **2.4.2** Constructor: accept `base_url` (default `http://localhost:11434`), `model`. Use `httpx.AsyncClient`
- [x] **2.4.3** Implement `embed_text()` — `POST {base_url}/api/embed` with `{"model": model, "input": text}`
- [x] **2.4.4** Implement `embed_batch()` — Ollama supports batch input in the `input` field; chunk to 50 texts per request
- [x] **2.4.5** Implement `chat_completion()` — `POST {base_url}/api/chat` with `{"model": model, "messages": messages, "stream": false}`
- [x] **2.4.6** Implement `list_models()` — `GET {base_url}/api/tags`, map to `ModelInfo` (all models are `is_free = True`)
- [ ] **2.4.7** Add unit tests in `backend/tests/unit/adapters/test_ollama_provider.py`

**New file: `backend/app/adapters/ai/factory.py`**

- [x] **2.4.8** Implement `create_embedding_provider(config: AIProviderConfig) -> EmbeddingProvider` — match on `config.provider_type`, return the appropriate adapter instance
- [x] **2.4.9** Implement `create_ai_provider(config: AIProviderConfig) -> AIProvider` — same pattern
- [ ] **2.4.10** Add unit tests for factory in `backend/tests/unit/adapters/test_ai_factory.py`

---

### Phase 3 — Service Layer & REST API

#### Story 3.1: AIProviderService with caching

Application-layer service that loads config from DB, caches provider instances, and exposes accessors.

**New file: `backend/app/application/ai_provider_service.py`**

- [x] **3.1.1** Create `AIProviderService` class. Constructor accepts `AIProviderRepository`
- [x] **3.1.2** Add private `_cache: dict[str, tuple[AIProviderConfig, EmbeddingProvider | AIProvider]]` for in-memory caching
- [x] **3.1.3** Implement `get_config(slot: ProviderSlot) -> AIProviderConfig | None` — load from DB via repo
- [x] **3.1.4** Implement `list_configs() -> list[AIProviderConfig]` — return all configured slots
- [x] **3.1.5** Implement `save_config(config: AIProviderConfig) -> AIProviderConfig` — validate (api_key required for non-ollama, embedding_dim required for embedding slot), upsert to DB, invalidate cache for that slot
- [x] **3.1.6** Implement `delete_config(slot: ProviderSlot) -> None` — delete from DB, invalidate cache
- [x] **3.1.7** Implement `get_embedding_provider() -> EmbeddingProvider | None` — check cache, load config from DB if miss, call factory, cache and return. Return `None` if slot not configured
- [x] **3.1.8** Implement `get_ai_provider() -> AIProvider | None` — same pattern for the AI slot
- [x] **3.1.9** Implement `invalidate_cache(slot: ProviderSlot | None = None)` — clear one or all cached instances
- [ ] **3.1.10** Add unit tests in `backend/tests/unit/application/test_ai_provider_service.py` — mock repo, test cache hit/miss, test validation

---

#### Story 3.2: Provider management REST API

Full CRUD endpoints, model discovery, and connection testing.

**New file: `backend/app/api/providers.py`**

- [x] **3.2.1** Create Pydantic request models: `ProviderConfigRequest` (provider_type, api_base, api_key, model, embedding_dim)
- [x] **3.2.2** Create Pydantic response models: `ProviderConfigResponse` (includes slot, masks api_key), `ModelListResponse`, `TestResultResponse`
- [x] **3.2.3** Implement `GET /api/providers` — list all provider slots, mask api_key in response (show first 3 + last 3 chars + `***`)
- [x] **3.2.4** Implement `GET /api/providers/{slot}` — get specific slot config, validate slot enum
- [x] **3.2.5** Implement `PUT /api/providers/{slot}` — create/update config, call `AIProviderService.save_config()`, return saved config
- [x] **3.2.6** Implement `DELETE /api/providers/{slot}` — remove config, return 204
- [x] **3.2.7** Implement `GET /api/providers/{slot}/models` — instantiate a temporary provider from the stored config, call `list_models()`, return results. Accept `?free_only=true` query param
- [x] **3.2.8** Implement `POST /api/providers/{slot}/test` — instantiate provider, attempt a simple operation (embed a test string or run a minimal chat completion), return success/failure with latency
- [x] **3.2.9** Register the router in `backend/app/api/__init__.py`
- [x] **3.2.10** Wire `AIProviderService` and `AIProviderRepository` into `backend/app/api/dependencies.py` — add `get_ai_provider_repo()` and `get_ai_provider_service()` factory functions

---

### Phase 4 — Rewire Backend

#### Story 4.1: Strip AI settings from config & .env

Remove all AI-related environment variables. Keep only infrastructure settings.

**File: `backend/app/config.py`**

- [x] **4.1.1** Remove `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`
- [x] **4.1.2** Remove `EMBEDDING_DEPLOYMENT`, `EMBEDDING_DIM`
- [x] **4.1.3** Remove `CLASSIFICATION_DEPLOYMENT`, `CLASSIFICATION_API_VERSION`
- [x] **4.1.4** Remove `MEM0_LLM_DEPLOYMENT`, `MEM0_LLM_API_VERSION`, `MEM0_LLM_TEMPERATURE`, `MEM0_LLM_MAX_TOKENS`

**File: `.env.example`**

- [x] **4.1.5** Remove entire `# --- Azure OpenAI` section
- [x] **4.1.6** Remove embedding deployment/dim variables
- [x] **4.1.7** Simplify mem0 section to just `MEM0_ENABLED=true` (remove LLM deployment vars)
- [x] **4.1.8** Add a comment: `# AI provider config is managed via the API (GET/PUT /api/providers/{slot})`

---

#### Story 4.2: Rewire dependencies & classification service

Replace all hard-coded Azure OpenAI wiring with the DB-backed provider system.

**File: `backend/app/api/dependencies.py`**

- [x] **4.2.1** Remove the `get_embedder()` function that creates `AzureOpenAIEmbedder` from settings
- [x] **4.2.2** Add `get_ai_provider_service()` function that creates `AIProviderService` with `AIProviderRepository`
- [x] **4.2.3** Update `get_search_service()` — get embedder from `AIProviderService.get_embedding_provider()`, pass to `SearchService` (can be `None`)
- [x] **4.2.4** Update `get_knowledge_service()` — same pattern, embedder from `AIProviderService`
- [x] **4.2.5** Remove the `get_classification_service()` function that reads Azure settings
- [x] **4.2.6** Add new `get_classification_service()` that gets AI provider from `AIProviderService.get_ai_provider()`, passes to `ClassificationService`
- [x] **4.2.7** Update `get_indexing_service()` — wire embedder and classification from `AIProviderService`
- [x] **4.2.8** Remove `from app.adapters.embeddings.azure_openai_embedder import AzureOpenAIEmbedder`

**File: `backend/app/application/classification_service.py`**

- [x] **4.2.9** Refactor constructor: replace `endpoint, api_key, api_version, deployment` params with a single `ai_provider: AIProvider | None` parameter
- [x] **4.2.10** Update `classify_document()` — if `ai_provider is None`, skip LLM and go straight to heuristics
- [x] **4.2.11** Update `_classify_with_llm()` — use `ai_provider.chat_completion()` instead of direct `openai.AsyncAzureOpenAI` calls

---

#### Story 4.3: Rewire mem0 & indexing worker

Update mem0 config builder and the indexing worker to use DB-stored provider config.

**File: `backend/app/adapters/memory/config.py`**

- [x] **4.3.1** Refactor `build_mem0_config()` — accept `embedding_config: AIProviderConfig` and `ai_config: AIProviderConfig` instead of `Settings`
- [x] **4.3.2** Build the `embedder` section from `embedding_config` (provider type, api_base, api_key, model)
- [x] **4.3.3** Build the `llm` section from `ai_config` (provider type, api_base, api_key, model)
- [x] **4.3.4** Handle provider type mapping: `openai` → `openai` mem0 provider (or `azure_openai` if `.azure.` in base URL), `ollama` → `ollama` mem0 provider, `openrouter` → `openai` mem0 provider (compatible API)

**File: `backend/app/adapters/memory/__init__.py`**

- [x] **4.3.5** Update `create_mem0_client()` — accept `AIProviderService` instead of `Settings`, load both provider configs from DB

**File: `backend/app/main.py`**

- [x] **4.3.6** Update lifespan: create `AIProviderService`, pass it to `create_mem0_client()` instead of `settings`

**File: `backend/app/workers/indexing_worker.py`**

- [x] **4.3.7** Update `start_indexing_task()` — get embedder and classification service from `AIProviderService` instead of constructing from settings
- [x] **4.3.8** Add guard: if embedding provider is not configured, fail the job immediately with a clear error message

---

#### Story 4.4: Graceful degradation & health

Add guards throughout the codebase and update the health endpoint.

**File: `backend/app/api/search.py`**

- [x] **4.4.1** Add check at the start of the search endpoint: if `SearchService` has no embedder, return 503 with `{"detail": "Embedding provider not configured. Configure it via PUT /api/providers/embedding"}`

**File: `backend/app/api/knowledge.py`**

- [x] **4.4.2** Add same guard for knowledge creation endpoint

**File: `backend/app/api/health.py`**

- [x] **4.4.3** Add provider status to health response: `"embedding_provider": "configured"` or `"not_configured"`, same for `"ai_provider"`
- [x] **4.4.4** Include provider type and model name when configured (for diagnostics)

**File: `backend/app/adapters/mcp/tools.py`**

- [x] **4.4.5** Update `search_knowledge` MCP tool: if embedder is not available, return a helpful error message instead of crashing

**Delete: `backend/app/adapters/embeddings/azure_openai_embedder.py`**

- [ ] **4.4.6** Delete the old embedder file (replaced by `adapters/ai/openai_provider.py`)
- [ ] **4.4.7** Delete `backend/app/adapters/embeddings/__init__.py` if the directory is now empty
> Note: Old embedder file kept for now as a reference; can be deleted after migration is verified.

**File: `backend/app/adapters/persistence/models.py`**

- [x] **4.4.8** Update `DocumentModel.embedding` column: change `Vector(settings.EMBEDDING_DIM)` to `Vector(1536)` as a static default (dimension changes handled via migration at runtime, not import-time settings)

---

### Phase 5 — Frontend

#### Story 5.1: API client & TypeScript types

Add provider API functions and type definitions.

**File: `frontend/src/api/types.ts`**

- [x] **5.1.1** Add `ProviderSlot` type: `"embedding" | "ai"`
- [x] **5.1.2** Add `ProviderType` type: `"openai" | "openrouter" | "ollama"`
- [x] **5.1.3** Add `AIProviderConfig` interface: `slot`, `provider_type`, `api_base`, `api_key`, `model`, `embedding_dim`, `enabled`
- [x] **5.1.4** Add `ModelInfo` interface: `id`, `name`, `context_length`, `is_free`, `capabilities`
- [x] **5.1.5** Add `ModelListResponse` interface: `provider`, `models`
- [x] **5.1.6** Add `TestResult` interface: `success`, `message`, `latency_ms`

**File: `frontend/src/api/client.ts`**

- [x] **5.1.7** Add `fetchProviders(): Promise<AIProviderConfig[]>` — `GET /api/providers`
- [x] **5.1.8** Add `fetchProvider(slot): Promise<AIProviderConfig>` — `GET /api/providers/{slot}`
- [x] **5.1.9** Add `saveProvider(slot, config): Promise<AIProviderConfig>` — `PUT /api/providers/{slot}`
- [x] **5.1.10** Add `deleteProvider(slot): Promise<void>` — `DELETE /api/providers/{slot}`
- [x] **5.1.11** Add `fetchModels(slot, freeOnly?): Promise<ModelListResponse>` — `GET /api/providers/{slot}/models`
- [x] **5.1.12** Add `testProvider(slot): Promise<TestResult>` — `POST /api/providers/{slot}/test`

---

#### Story 5.2: Provider configuration panel

Add a provider settings UI to the Settings page.

**File: `frontend/src/pages/SettingsPage.tsx`**

- [x] **5.2.1** Create a `ProviderConfigCard` component that renders one provider slot: provider type dropdown, API base input, API key input (password field), model selector, embedding_dim input (only for embedding slot)
- [x] **5.2.2** Add a "Load Models" button that calls `fetchModels()` and populates the model selector dropdown
- [x] **5.2.3** For OpenRouter: add a "Free models only" toggle that passes `free_only=true`
- [x] **5.2.4** For Ollama: auto-fill API base with `http://localhost:11434`, hide API key field
- [x] **5.2.5** Add a "Test Connection" button that calls `testProvider()` and shows a success/failure toast with latency
- [x] **5.2.6** Add a "Save" button that calls `saveProvider()` and shows a success toast
- [x] **5.2.7** Add a "Remove" button with confirmation that calls `deleteProvider()`
- [x] **5.2.8** Render two `ProviderConfigCard` instances on the Settings page: one for the `embedding` slot, one for the `ai` slot
- [x] **5.2.9** On page load, call `fetchProviders()` to populate both cards with current config (or show "Not configured" state)
- [ ] **5.2.10** Show a banner/alert on pages that require providers (Search, Indexing) if the relevant provider is not configured, linking to Settings

---

### Phase 6 — Polish & AntiGravity

#### Story 6.1: AntiGravity MCP install & README

**New file: `antigravity.json`**

- [x] **6.1.1** Create the AntiGravity manifest with `name`, `description`, `servers` (SSE transport at `{HARMONY_URL}/sse`), and `variables` (HARMONY_URL with default `http://localhost:8001`)

**File: `README.md`**

- [ ] **6.1.2** Add one-click MCP install badges for Cursor and Claude Desktop at the top of the README
- [x] **6.1.3** Update the Environment Variables table to remove all AI settings and add a note that provider config is managed via the API
- [x] **6.1.4** Add a "Configuring AI Providers" section explaining the two slots and how to set them up via UI or API

---

### Implementation Order & Dependencies

```
Phase 1 ─── Story 1.1 ──> Story 1.2
                              │
Phase 2 ─── Story 2.1 ──> Story 2.2 ──> Story 2.3 ──> Story 2.4
                              │                           │
Phase 3 ─── Story 3.1 ◄──────┘                           │
                │                                         │
             Story 3.2 ◄─────────────────────────────────┘
                │
Phase 4 ─── Story 4.1 ──> Story 4.2 ──> Story 4.3 ──> Story 4.4
                                                          │
Phase 5 ─── Story 5.1 ──> Story 5.2 ◄────────────────────┘
                                │
Phase 6 ─── Story 6.1 ◄────────┘
```

**Key dependencies:**
- Phase 2 requires Phase 1 (adapters need the domain entity and protocols)
- Phase 3 requires Phase 1 + Phase 2 (service needs repo + adapters)
- Phase 4 requires Phase 3 (rewiring needs the service and API to exist first)
- Phase 5 requires Phase 3 (frontend calls the provider API)
- Phase 6 can run in parallel with Phase 5

**Estimated scope per story:** Each story produces ~100-300 lines of new/modified code, fitting comfortably within a single AI context window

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
