# RnD Knowledge Vault — Implementation Plan

## Project Summary

Build a **multi-vault** RAG (Retrieval-Augmented Generation) Knowledge Platform for RnD. The platform manages one or more independent **Vaults** — each representing a distinct knowledge source (git repository, local directory, or manually curated content). Vaults can be registered, configured, indexed, and searched independently or together via cross-vault search.

The **first vault** is Backbase.io documentation (`git@github.com:backbase-rnd/documentation.git`), which contains **~34,300 AsciiDoc (`.adoc`) files** organised by product, version, capability, and platform. Additional vaults (e.g., internal wikis, Confluence exports, API specifications, runbooks) can be added at runtime through the API or UI — no code changes or restarts required.

Documents are processed with **Docling**, stored as embeddings in **PostgreSQL + pgVector**, exposed via a **FastAPI** backend with an **MCP server**, and searchable through a lightweight **React** UI.

The entire stack runs as Docker containers orchestrated via `docker-compose.yml` (compatible with both Docker Compose and Podman Compose).

### Tech Stack

| Layer | Technology |
|---|---|
| Document Processing | Docling (HybridChunker) |
| Embeddings | Azure OpenAI via BackbaseGPT Model Proxy (`text-embedding-3-small` default, `text-embedding-ada-002` supported) |
| Vector Store | PostgreSQL 16 + pgVector |
| Backend API | Python 3.12 + FastAPI |
| MCP Server | fastapi-mcp (mounted on FastAPI) |
| Background Jobs | FastAPI BackgroundTasks + asyncio |
| Frontend | React 18 + Vite + TailwindCSS |
| Containerisation | Docker / Podman Compose |

### Architecture Overview

```
┌──────────────┐     ┌──────────────────────────────────┐     ┌────────────┐
│  React UI    │────▶│  FastAPI Backend                  │────▶│ PostgreSQL │
│  (Vite)      │     │  ├─ /api/vaults     (vault CRUD)  │     │ + pgVector │
│  port 3000   │     │  ├─ /api/search     (cross-vault) │     │ port 5432  │
└──────────────┘     │  ├─ /api/documents                │     └────────────┘
                     │  ├─ /api/knowledge                 │
┌──────────────┐     │  └─ /mcp  (MCP Server)             │
│  MCP Clients │────▶│                                    │
│  (Cursor,    │     │  Background Workers:                │
│   Claude)    │     │  ├─ per-vault git pull & index      │
└──────────────┘     │  └─ Docling processing              │
                     └──────────────────────────────────┘

Vaults (registered at runtime):
  ├── backbase-io        (git, .adoc, version-aware)
  ├── internal-wiki      (git, .md, frontmatter metadata)
  └── ...                (added via API / UI)
```

---

## Acceptance Criteria

### Multi-Vault Platform
- [ ] The system supports multiple independent **Vaults** — each with its own git repo, file types, exclusion rules, and metadata strategy
- [ ] Vaults can be registered, updated, disabled, and deleted at runtime via the REST API and React UI
- [ ] Backbase.io is seeded as the default vault on first startup (configurable via `AUTO_SEED_VAULTS`)
- [ ] Additional vaults can be added without code changes or container restarts

### Infrastructure
- [ ] `docker compose up` (or `podman-compose up`) starts all services with zero manual setup
- [ ] Health check endpoint confirms all services are running
- [ ] Environment is fully configurable via `.env` file (platform-level settings); vault-level settings are managed in the database

### Indexing (per vault)
- [ ] Backbase.io documentation repo is cloned and indexed on first start
- [ ] Only the **latest version** per product is indexed for version-aware vaults
- [ ] AsciiDoc (`.adoc`) files are parsed via Docling and chunked with HybridChunker
- [ ] Structured metadata is extracted per vault's configured strategy (path-based for Backbase.io)
- [ ] Non-content files are excluded per vault's `exclude_patterns`
- [ ] Chunks + embeddings are stored in PostgreSQL with pgVector, scoped by `vault_id`
- [ ] Background indexing does not block the API
- [ ] Each vault can be indexed independently

### Search (cross-vault)
- [ ] Semantic search returns ranked results via the FastAPI `/api/search` endpoint
- [ ] Search defaults to **all enabled vaults** (cross-vault search)
- [ ] Search supports scoping to specific vault(s) via `vault_ids` parameter
- [ ] Search supports faceted filtering by product, capability, platform, and content type
- [ ] Search results include vault name/identifier for provenance

### MCP & UI
- [ ] MCP server at `/mcp` exposes `search_knowledge`, `get_document`, `list_vaults` tools
- [ ] React UI allows full-text and semantic search across all vaults or specific vaults
- [ ] React UI provides a Vaults management page for CRUD operations on vaults
- [ ] React UI allows manual addition of knowledge entries (assigned to a vault)
- [ ] React UI can trigger a git pull + re-index operation for any vault

---

## Phase 1 — Project Scaffold & Infrastructure

### Story 1.1: Repository & Project Structure

- [x] **1.1.1** Create top-level directory structure:
  ```
  ├── backend/          # FastAPI app
  ├── frontend/         # React app
  ├── docker/           # Dockerfiles
  ├── docs/             # Plans & documentation
  ├── scripts/          # Helper scripts
  ├── .env.example      # Environment template
  ├── docker-compose.yml
  └── README.md
  ```
- [x] **1.1.2** Create `backend/` Python package structure (clean / onion architecture):
  ```
  backend/
  ├── app/
  │   ├── __init__.py
  │   ├── main.py                     # FastAPI app factory, lifespan, middleware
  │   ├── config.py                   # pydantic-settings: Settings class
  │   │
  │   ├── domain/                     # ── DOMAIN RING (pure Python, no deps) ──
  │   │   ├── __init__.py
  │   │   ├── entities.py             # Vault, Document, IndexingJob dataclasses
  │   │   ├── value_objects.py        # Chunk, EmbeddingVector, SearchScore
  │   │   ├── protocols.py            # Protocol classes (VaultRepository, DocumentRepository, …)
  │   │   └── exceptions.py           # DomainError, VaultNotFound, DocumentNotFound, etc.
  │   │
  │   ├── application/                # ── APPLICATION RING (use cases) ──
  │   │   ├── __init__.py
  │   │   ├── vault_service.py        # Vault CRUD / registry use case
  │   │   ├── search_service.py       # SemanticSearch use case (vault-scoped)
  │   │   ├── indexing_service.py     # FullIndex, IncrementalIndex use cases (per vault)
  │   │   ├── file_discovery.py       # Version-aware file filtering & metadata extraction
  │   │   ├── knowledge_service.py    # ManualKnowledge CRUD use case
  │   │   ├── document_service.py     # Document query use case
  │   │   └── memory_service.py       # Memory CRUD & context retrieval (Phase 7, mem0)
  │   │
  │   ├── adapters/                   # ── ADAPTERS RING (framework bindings) ──
  │   │   ├── __init__.py
  │   │   ├── persistence/
  │   │   │   ├── __init__.py
  │   │   │   ├── database.py         # async engine, sessionmaker, Base
  │   │   │   ├── models.py           # SQLAlchemy ORM models (VaultModel, DocumentModel, …)
  │   │   │   ├── vault_repo.py       # VaultRepositoryPG implements VaultRepository
  │   │   │   └── document_repo.py    # DocumentRepositoryPG implements DocumentRepository
  │   │   ├── docling/
  │   │   │   ├── __init__.py
  │   │   │   └── processor.py        # DoclingProcessor implements DocProcessorPort
  │   │   ├── embeddings/
  │   │   │   ├── __init__.py
  │   │   │   └── azure_openai_embedder.py  # AzureOpenAIEmbedder implements EmbeddingPort
  │   │   ├── git/
  │   │   │   ├── __init__.py
  │   │   │   └── client.py           # GitClient implements GitPort
  │   │   ├── mcp/
  │   │   │   ├── __init__.py
  │   │   │   └── server.py           # FastApiMCP mount + tool registrations
  │   │   └── memory/                 # ── mem0 memory layer (Phase 7) ──
  │   │       ├── __init__.py         # create_mem0_client() factory
  │   │       ├── config.py           # Build mem0 config from Settings
  │   │       ├── mem0_adapter.py     # Mem0MemoryAdapter implements MemoryPort
  │   │       └── noop_adapter.py     # NoOpMemoryAdapter (when MEM0_ENABLED=false)
  │   │
  │   ├── api/                        # ── HTTP Adapter (thin transport layer) ──
  │   │   ├── __init__.py             # router aggregator
  │   │   ├── dependencies.py         # Depends() factories — composition root
  │   │   ├── health.py               # GET  /api/health
  │   │   ├── vaults.py               # CRUD /api/vaults (vault registry)
  │   │   ├── search.py               # POST /api/search (cross-vault), GET /api/search/suggest
  │   │   ├── documents.py            # CRUD /api/documents (vault-filterable)
  │   │   ├── knowledge.py            # CRUD /api/knowledge (vault-assigned)
  │   │   ├── memory.py               # /api/memory — memory CRUD (Phase 7)
  │   │   └── indexing.py             # POST /api/vaults/{id}/index, GET status
  │   │
  │   └── workers/                    # ── Background task runners ──
  │       ├── __init__.py
  │       └── indexing_worker.py      # asyncio task wrapping IndexingService (per vault)
  │
  ├── seed_vaults.json                # Default vault definitions for first-start seeding
  ├── tests/
  │   ├── unit/
  │   │   ├── domain/
  │   │   ├── application/
  │   │   └── adapters/
  │   └── integration/
  │       ├── conftest.py             # test DB, fixtures
  │       └── test_indexing_pipeline.py
  │
  ├── requirements.txt
  ├── pyproject.toml
  └── Dockerfile
  ```
- [x] **1.1.3** Create `frontend/` React scaffold (Vite + TypeScript + TailwindCSS):
  ```
  frontend/
  ├── src/
  │   ├── App.tsx
  │   ├── main.tsx
  │   ├── components/
  │   ├── pages/
  │   ├── hooks/
  │   └── api/
  ├── package.json
  ├── vite.config.ts
  ├── tailwind.config.js
  └── Dockerfile
  ```
- [x] **1.1.4** Create `.env.example` with all configuration variables (DB connection, embedding model, repo URL, etc.)

### Story 1.2: Docker Compose & Database Setup

- [x] **1.2.1** Create `docker/Dockerfile.backend` — Python 3.12-slim, install system deps (git, libpq), pip install requirements
- [x] **1.2.2** Create `docker/Dockerfile.frontend` — Node 20-alpine, build React app, serve with nginx
- [x] **1.2.3** Create `docker-compose.yml` with three services:
  - `db` — PostgreSQL 16 with pgVector extension (`pgvector/pgvector:pg16`)
  - `backend` — FastAPI app, depends on `db`
  - `frontend` — React app, depends on `backend`
- [x] **1.2.4** Add volume mounts: `pgdata` for persistence, `repo-cache` for cloned docs
- [x] **1.2.5** Add health checks for each service in compose file
- [x] **1.2.6** Verify `docker compose up --build` (or `podman-compose up --build`) starts all three services cleanly

### Story 1.3: Domain Entities & Database Schema

- [x] **1.3.1** Create `backend/app/domain/entities.py` — pure Python dataclasses (no ORM imports):
  - `Vault`: id (UUID), name (str, unique), description, source_type (enum: GIT, LOCAL, MANUAL), repo_url, branch, file_extensions (list[str]), exclude_patterns (list[str]), version_aware (bool), metadata_extraction (str: "path_based" | "frontmatter" | "none"), enabled (bool), created_at, updated_at
  - `Document`: id (UUID), **vault_id (UUID)**, source_repo, file_path, title, content, chunk_index, metadata (dict), embedding (list[float]), created_at, updated_at
    - **Structured metadata fields** (extracted per vault's metadata strategy, stored in `metadata` JSONB):
      - `product` — top-level dir (e.g., `retail-banking-universal`)
      - `version` — version dir (e.g., `2025.10`)
      - `capability` — capability subdir (e.g., `payments`, `loans`)
      - `platform` — platform subdir (e.g., `web`, `mobile`, `services`)
      - `content_type` — file name suffix (e.g., `understand`, `reference`, `configure`, `manage`)
  - `IndexingJob`: id (UUID), **vault_id (UUID)**, status (IndexingStatus enum), commit_sha, started_at, completed_at, documents_processed, files_total, error_message
- [x] **1.3.2** Create `backend/app/domain/value_objects.py` — `Chunk`, `EmbeddingVector`, `SearchScore`
- [x] **1.3.3** Create `backend/app/domain/protocols.py` — Protocol interfaces: **`VaultRepository`**, `DocumentRepository` (vault-scoped queries), `EmbeddingPort`, `DocProcessorPort`, `GitPort`
- [x] **1.3.4** Create `backend/app/domain/exceptions.py` — `DomainError`, `DocumentNotFound`, `IndexingAlreadyRunning`, **`VaultNotFound`**, **`VaultAlreadyExists`**
- [x] **1.3.5** Create `backend/app/adapters/persistence/database.py` — async SQLAlchemy engine + session factory using `asyncpg`
- [x] **1.3.6** Create SQL migration / init script to enable `vector` extension: `CREATE EXTENSION IF NOT EXISTS vector;`
- [x] **1.3.7** Create `backend/app/adapters/persistence/models.py` — SQLAlchemy ORM models mapping to DB tables:
  - **`VaultModel` → `vaults` table:**
    - `id` (UUID, PK), `name` (text, UNIQUE), `description` (text), `source_type` (text)
    - `repo_url` (text, nullable), `branch` (text, default "main")
    - `file_extensions` (text[], default [".adoc"]), `exclude_patterns` (text[])
    - `version_aware` (bool, default false), `metadata_extraction` (text, default "none")
    - `enabled` (bool, default true), `created_at`, `updated_at`
  - `DocumentModel` → `documents` table:
    - `id` (UUID, PK), **`vault_id` (UUID, FK → vaults, NOT NULL)**, `source_repo` (text), `file_path` (text), `title` (text)
    - `content` (text), `chunk_index` (int), `metadata` (JSONB)
    - `product` (text, indexed), `version` (text), `capability` (text, indexed), `platform` (text, indexed), `content_type` (text, indexed)
    - `embedding` (Vector(1536)) — pgVector column
    - `created_at`, `updated_at` (timestamps)
    - UNIQUE constraint on `(vault_id, file_path, chunk_index)`
  - `IndexingJobModel` → `indexing_jobs` table:
    - `id` (UUID, PK), **`vault_id` (UUID, FK → vaults)**, `status` (text), `commit_sha` (text)
    - `started_at`, `completed_at`, `documents_processed` (int), `files_total` (int), `error_message` (text)
- [x] **1.3.8** Create `backend/app/adapters/persistence/vault_repo.py` — `VaultRepositoryPG` implementing `VaultRepository` protocol
- [x] **1.3.9** Create `backend/app/adapters/persistence/document_repo.py` — `DocumentRepositoryPG` implementing `DocumentRepository` protocol (with vault-scoped queries)
- [x] **1.3.10** Verify DB initialisation on `docker compose up`: extension enabled, tables created, default vault seeded

---

## Phase 2 — Document Processing Pipeline

### Story 2.1: Git Repository Manager & File Discovery

- [x] **2.1.1** Create `backend/app/adapters/git/client.py` with class `GitClient` implementing `GitPort` protocol:
  - `clone_or_pull(repo_url, target_dir, branch)` — clones if not exists, pulls if exists; uses vault's configured branch
  - `get_last_commit_hash(target_dir)` — returns HEAD sha
  - `list_files(target_dir, extensions)` — list indexable files using vault's `file_extensions`
- [x] **2.1.2** Use `asyncio.create_subprocess_exec` for non-blocking git operations
- [x] **2.1.3** Per-vault cache directory: each vault clones into `{REPO_CACHE_DIR}/{vault.name}/` to isolate repo caches
- [x] **2.1.4** Create `backend/app/application/file_discovery.py` — vault-aware file filtering:
  - `resolve_latest_versions(repo_dir)` — scan product directories, detect version subdirs, return map of `{product: latest_version_path}` (only used when `vault.version_aware = true`)
  - `filter_indexable_files(files, vault)` — exclude non-content files using `vault.exclude_patterns`:
    - Skip patterns configured per vault (Backbase.io defaults: `_config.adoc`, `_navigation.adoc`, `images/`, `archive/`, `.vale/`, `dependency-component-versions/`, `partials/`)
    - Skip older version directories when `vault.version_aware = true`
  - `extract_metadata(file_path, strategy)` — parse structured metadata per vault's `metadata_extraction` strategy:
    - `path_based`: `{product}/{version}/{capability}/{platform}/{filename}` → `product`, `version`, `capability`, `platform`, `content_type`
    - `frontmatter`: parse YAML front matter from Markdown files
    - `none`: minimal metadata (file path only)
- [x] **2.1.5** Add unit tests in `backend/tests/unit/adapters/test_git_client.py` (mock subprocess)
- [x] **2.1.6** Add unit tests in `backend/tests/unit/application/test_file_discovery.py` (test version resolution, exclusion, metadata extraction for multiple strategies)

### Story 2.2: Docling Document Processor (AsciiDoc-Focused)

- [x] **2.2.1** Add `docling` and `docling-core[chunking]` to `requirements.txt`
- [x] **2.2.2** Validate Docling AsciiDoc support:
  - Test `DocumentConverter` with representative `.adoc` files from the repository
  - Test files with `include::` directives (may need pre-resolution or fallback)
  - If Docling lacks native AsciiDoc support: add `asciidoctor` pre-processing step to convert `.adoc` → HTML, then feed HTML to Docling
- [x] **2.2.3** Create `backend/app/adapters/docling/processor.py` with class `DoclingProcessor` implementing `DocProcessorPort` protocol:
  - `process_file(file_path) -> list[Chunk]` — convert file using `DocumentConverter`, chunk using `HybridChunker`
  - Internally: (optional AsciiDoc→HTML pre-conversion) → `DoclingDocument` → `HybridChunker` → map to domain `Chunk` value objects
  - Strip AsciiDoc directives that don't carry content value (`:attribute:` lines, `ifdef::` conditionals)
- [x] **2.2.4** Configure `DocumentConverter` pipeline options; primary format is AsciiDoc (`.adoc`), with fallback support for HTML, Markdown, PDF
- [x] **2.2.5** Handle `include::` directives: either resolve relative includes from the `partials/` directory, or process files as standalone (with graceful fallback for unresolvable includes)
- [x] **2.2.6** Handle Docling errors gracefully: log failures, skip unprocessable files, continue pipeline
- [x] **2.2.7** Add unit tests in `backend/tests/unit/adapters/test_docling_processor.py` with sample `.adoc` test documents (plain, with tables, with includes, with xref cross-references)

### Story 2.3: Embedding Service (Azure OpenAI via BackbaseGPT Model Proxy)

- [x] **2.3.1** Add `openai` to `requirements.txt`
- [x] **2.3.2** Create `backend/app/adapters/embeddings/azure_openai_embedder.py` with class `AzureOpenAIEmbedder` implementing `EmbeddingPort`:
  - `__init__(endpoint, api_key, api_version, deployment)` — initialise `openai.AzureOpenAI` client pointing at BackbaseGPT Model Proxy
  - `embed_text(text: str) -> list[float]` — returns 1536-dim vector via Azure OpenAI embeddings API
  - `embed_batch(texts: list[str]) -> list[list[float]]` — batch embedding (API accepts up to 2048 inputs)
  - Azure API format: `POST {endpoint}/openai/deployments/{deployment}/embeddings?api-version={api_version}` with `Api-Key` header
- [x] **2.3.3** Make deployment name configurable via `config.py`:
  - `EMBEDDING_DEPLOYMENT` (default: `text-embedding-3-small`, also supports `text-embedding-ada-002`)
  - Both produce 1536-dim vectors
- [x] **2.3.4** Add retry logic with exponential backoff for rate limits (429) and transient errors
- [x] **2.3.5** Add `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` to config and `.env.example`
- [x] **2.3.6** Add unit tests in `backend/tests/unit/adapters/test_azure_openai_embedder.py` (mock AzureOpenAI client)

### Story 2.4: Indexing Pipeline Orchestrator

- [x] **2.4.1** Create `backend/app/application/indexing_service.py` with class `IndexingService`:
  - Constructor receives `GitPort`, `DocProcessorPort`, `EmbeddingPort`, `DocumentRepository`, **`VaultRepository`**, `FileDiscovery`
  - `run_full_index(vault_id: UUID)` — orchestrates indexing for **a single vault**:
    1. Load vault config from `VaultRepository`
    2. `git.clone_or_pull(vault.repo_url, cache_dir / vault.name, vault.branch)` — fetch latest docs
    3. `file_discovery.resolve_latest_versions()` — only when `vault.version_aware = true`
    4. `file_discovery.filter_indexable_files(files, vault)` — apply vault's exclusion rules
    5. For each file: `file_discovery.extract_metadata(path, vault.metadata_extraction)` → `processor.process_file()` → `embedder.embed_batch()` → `repo.save_batch()`
  - `run_incremental_index(vault_id: UUID)` — only process files changed since last commit hash (git diff) for the given vault
  - `_store_chunks(chunks, embeddings, file_path, vault)` — bulk insert with `vault_id` and structured metadata
- [x] **2.4.2** Implement batch database inserts (chunks of 100) for performance
- [x] **2.4.3** Update `indexing_job` record with progress, status, and `vault_id`
- [x] **2.4.4** Add `delete_stale_documents(vault_id, file_paths)` — remove documents for files no longer in the vault's repo or for superseded versions; scoped to the specific vault
- [x] **2.4.5** Log indexing summary per vault: vault name, files processed per product, files skipped, errors encountered
- [x] **2.4.6** Add integration tests in `backend/tests/integration/test_indexing_pipeline.py` (using test fixtures, testing multi-vault isolation)

---

## Phase 3 — FastAPI Backend & Search

### Story 3.1: FastAPI Application Setup

- [x] **3.1.1** Create `backend/app/main.py`:
  - FastAPI app with lifespan handler (init DB, validate OpenAI key on startup, **seed default vaults if `AUTO_SEED_VAULTS=true`**)
  - CORS middleware (allow frontend origin)
  - Include all API routers
- [x] **3.1.2** Create `backend/app/config.py` using `pydantic-settings`:
  - **Platform-level settings only** (vault-specific config lives in the DB):
  - `DATABASE_URL`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`, `EMBEDDING_DEPLOYMENT`, `EMBEDDING_DIM`, `REPO_CACHE_DIR`, `CHUNK_MAX_TOKENS`
  - `AUTO_SEED_VAULTS` (bool, default `true`) — seed default vault(s) from `seed_vaults.json` on first startup
  - Load from environment / `.env`
- [x] **3.1.3** Create `backend/seed_vaults.json` — default vault definitions seeded on first start:
  ```json
  [
    {
      "name": "backbase-io",
      "description": "Backbase.io product documentation",
      "source_type": "git",
      "repo_url": "git@github.com:backbase-rnd/documentation.git",
      "branch": "main",
      "file_extensions": [".adoc"],
      "exclude_patterns": ["_config.adoc", "_navigation.adoc", "images/", "archive/", ".vale/", "dependency-component-versions/"],
      "version_aware": true,
      "metadata_extraction": "path_based"
    }
  ]
  ```
- [x] **3.1.4** Create `backend/app/api/dependencies.py` — composition root:
  - `Depends()` factories wiring concrete adapters to domain protocols
  - `get_settings()`, `get_db_session()`, **`get_vault_repo()`**, **`get_vault_service()`**, `get_document_repo()`, `get_embedder()`, `get_search_service()`, `get_indexing_service()`, etc.
- [x] **3.1.5** Create `backend/app/api/__init__.py` — register all route modules (including `vaults.py`)
- [x] **3.1.6** Create `backend/app/api/health.py` — `GET /api/health` returns DB status, **vault count**, index status
- [x] **3.1.7** Verify backend starts, default vault is seeded, and `/api/health` responds on `docker compose up`

### Story 3.2: Search API

- [x] **3.2.1** Create `backend/app/application/search_service.py` — `SearchService` use case:
  - Constructor receives `DocumentRepository` and `EmbeddingPort` (protocols)
  - `search(query, top_k, vault_ids?, filters)` — embed query, delegate to repository for cosine similarity with optional **vault scoping** and faceted filters
- [x] **3.2.2** Create `backend/app/api/search.py` — thin HTTP route `POST /api/search`:
  - Request body: `{ query: str, top_k: int = 10, vault_ids?: UUID[], filters: { product?: str[], capability?: str[], platform?: str[], content_type?: str[] } }`
  - `vault_ids = null` means search **all enabled vaults** (cross-vault search)
  - Inject `SearchService` via `Depends(get_search_service)`
  - Return ranked results with: `id`, `title`, `content`, `file_path`, `score`, **`vault_id`**, **`vault_name`**, `product`, `capability`, `platform`, `content_type`, `metadata`
- [x] **3.2.3** Add faceted filtering on indexed columns: `vault_id`, `product`, `capability`, `platform`, `content_type`
- [x] **3.2.4** Add `GET /api/search/facets` — return distinct values for each filter dimension, **including vault names** (for populating UI dropdowns)
- [x] **3.2.5** Create Pydantic response models: `SearchResult`, `SearchResponse`, `SearchFacets`
- [x] **3.2.6** Add `GET /api/search/suggest` — lightweight prefix search on document titles (optionally scoped by vault)
- [x] **3.2.7** Add integration tests for search endpoint (including cross-vault and single-vault scenarios)

### Story 3.3: Document Management API

- [x] **3.3.1** Create `backend/app/application/document_service.py` — `DocumentService` use case:
  - Constructor receives `DocumentRepository` (protocol)
  - `list_documents(offset, limit, vault_id?)`, `get_document(id)`, `delete_document(id)`, `get_stats(vault_id?)`
- [x] **3.3.2** Create `backend/app/api/documents.py` — thin HTTP routes:
  - `GET /api/documents` — paginated list of indexed documents (grouped by file), **filterable by `vault_id`**
  - `GET /api/documents/{id}` — get single document chunk with full metadata (includes vault context)
  - `DELETE /api/documents/{id}` — soft-delete a document chunk
  - Inject `DocumentService` via `Depends(get_document_service)`
- [x] **3.3.3** Add `GET /api/documents/stats` — return total documents, total chunks, **vault count**, last index time, index status (optionally filtered by `vault_id`)
- [x] **3.3.4** Add Pydantic request/response models for all document endpoints

### Story 3.4: Knowledge Management API

- [x] **3.4.1** Create `backend/app/application/knowledge_service.py` — `KnowledgeService` use case:
  - Constructor receives `DocumentRepository`, `EmbeddingPort`, and **`VaultRepository`** (protocols)
  - `add_knowledge(vault_id, title, content, metadata)` — embed content, store with `source_repo = "manual"` and the given `vault_id`
  - `update_knowledge(id, title, content, metadata)` — re-embed on content change
  - `delete_knowledge(id)` — delete manual entry
- [x] **3.4.2** Create `backend/app/api/knowledge.py` — thin HTTP routes:
  - `POST /api/knowledge` — request: `{ vault_id, title, content, metadata }` — manual entries are assigned to a vault
  - `PUT /api/knowledge/{id}` — update a manual knowledge entry
  - `DELETE /api/knowledge/{id}` — delete a manual entry
  - Inject `KnowledgeService` via `Depends(get_knowledge_service)`
- [x] **3.4.3** Add validation: title required, content min 10 chars, **vault_id must reference an existing vault**
- [x] **3.4.4** Add Pydantic models for knowledge endpoints

### Story 3.5: Vault Management API

- [x] **3.5.1** Create `backend/app/application/vault_service.py` — `VaultService` use case:
  - Constructor receives `VaultRepository` (protocol)
  - `register_vault(vault)` — create a new vault definition
  - `list_vaults(enabled_only)` — list all registered vaults
  - `get_vault(vault_id)` — get vault details including last index status
  - `update_vault(vault_id, **updates)` — update vault configuration
  - `disable_vault(vault_id)` — soft-disable (stops indexing, excludes from search)
  - `delete_vault(vault_id)` — delete vault and all associated documents
- [x] **3.5.2** Create `backend/app/api/vaults.py` — thin HTTP routes:
  - `GET /api/vaults` — list all vaults with status summary
  - `POST /api/vaults` — register a new vault: `{ name, description, source_type, repo_url, branch, file_extensions, exclude_patterns, version_aware, metadata_extraction }`
  - `GET /api/vaults/{vault_id}` — get vault details
  - `PUT /api/vaults/{vault_id}` — update vault configuration
  - `DELETE /api/vaults/{vault_id}` — delete vault and its documents
  - `POST /api/vaults/{vault_id}/index` — trigger indexing for a specific vault
  - `GET /api/vaults/{vault_id}/status` — get indexing status for a vault
- [x] **3.5.3** Add Pydantic models: `CreateVaultRequest`, `UpdateVaultRequest`, `VaultResponse`, `VaultListResponse`
- [x] **3.5.4** Add validation: unique vault name, repo_url required for git-type vaults
- [x] **3.5.5** Add integration tests for vault CRUD

### Story 3.6: Indexing Trigger API

- [x] **3.6.1** Create `backend/app/api/indexing.py`:
  - `POST /api/vaults/{vault_id}/index` — start background indexing job **for a specific vault**, return job ID
  - `GET /api/indexing/status` — return current/last job status (across all vaults)
  - `GET /api/indexing/jobs` — paginated list of past indexing jobs (filterable by `vault_id`)
- [x] **3.6.2** Create `backend/app/workers/indexing_worker.py`:
  - Use `BackgroundTasks` or `asyncio.create_task` to run indexing without blocking
  - Prevent concurrent indexing runs **per vault** (multiple vaults can index concurrently)
- [x] **3.6.3** Add auto-index on first startup: seed default vaults, then trigger indexing for each enabled vault with `source_type = git`
- [x] **3.6.4** Add integration tests for indexing trigger (single vault and concurrent multi-vault)

---

## Phase 4 — MCP Server

### Story 4.1: MCP Server Setup with fastapi-mcp

- [x] **4.1.1** Add `fastapi-mcp` to `requirements.txt`
- [x] **4.1.2** Create `backend/app/adapters/mcp/server.py`:
  - Import FastAPI app
  - Create `FastApiMCP(app, name="knowledge-vault", description="RnD Knowledge Vault — multi-vault knowledge platform")`
  - Mount with `mcp.mount_http()` — exposes at `/mcp`
- [x] **4.1.3** Verify MCP endpoint is accessible at `http://localhost:8000/mcp`

### Story 4.2: MCP Tools Implementation

- [x] **4.2.1** Create `backend/app/adapters/mcp/tools.py` — define custom MCP tools (thin wrappers calling application services):
  - `search_knowledge(query: str, top_k: int = 5, vault_names?: list[str], product?: str, capability?: str)` — semantic search with optional **vault scoping** and faceted filters; defaults to all enabled vaults
  - `get_document(document_id: str)` — retrieve full chunk content by ID (includes vault context)
  - **`list_vaults()`** — list all registered vaults with document counts and last index status
  - `list_products(vault_name?: str)` — list all indexed products with document counts, optionally filtered by vault
  - `list_sources(vault_name?: str, product?: str)` — list all indexed source files with chunk counts
  - `get_indexing_status(vault_name?: str)` — return indexing status (for a vault, or across all vaults)
- [x] **4.2.2** Register tools with the MCP server
- [x] **4.2.3** Add MCP client config example for Cursor IDE in `docs/mcp-config.json`:
  ```json
  {
    "mcpServers": {
      "knowledge-vault": {
        "url": "http://localhost:8000/mcp"
      }
    }
  }
  ```
- [x] **4.2.4** Test MCP tools using an MCP client or curl (verify cross-vault and single-vault search)
- [x] **4.2.5** Add MCP Install buttons for Cursor and VS Code. These must be on the UI under Settings > MCP.
---

## Phase 5 — React Frontend

### Story 5.1: Frontend Foundation

- [x] **5.1.1** Initialise Vite + React + TypeScript project in `frontend/`
- [x] **5.1.2** Install and configure TailwindCSS v4
- [x] **5.1.2.1** Create a modern dark theme for the frontend using TailwindCSS 4.
- [x] **5.1.2.2** Create a modern light theme for the frontend using TailwindCSS 4.
- [x] **5.1.2.3** allow for theme switching between light and dark.
- [x] **5.1.3** Create `frontend/src/api/client.ts` — Axios/fetch wrapper for backend API
- [x] **5.1.4** Create `frontend/src/api/types.ts` — TypeScript interfaces matching backend Pydantic models (**including `Vault` type**)
- [x] **5.1.5** Set up React Router with routes: `/` (search), **`/vaults`** (vault management), `/documents`, `/knowledge`, `/indexing`, **`/memory`** (Phase 7)
- [x] **5.1.6** Create `frontend/src/components/Layout.tsx` — shared layout with sidebar navigation (includes vault context)


### Story 5.2: Search Page

- [x] **5.2.1** Create `frontend/src/pages/SearchPage.tsx`:
  - **Vault scope selector** at the top: "All Vaults" (default) or select specific vault(s)
  - Search input with debounced query
  - Results list showing: title, content snippet (highlighted), file path, **vault badge**, product badge, relevance score
  - Empty state and loading spinner
- [x] **5.2.2** Create `frontend/src/components/SearchResultCard.tsx` — individual result display with **vault name**, product/capability/platform tags
- [x] **5.2.3** Create `frontend/src/components/FilterPanel.tsx` — faceted filter sidebar:
  - **Vault selector** (multi-select)
  - Dropdowns populated from `GET /api/search/facets`: product, capability, platform, content type
  - `top_k` slider (5–50)
  - Active filter chips with clear button
- [x] **5.2.4** Add keyboard navigation (Enter to search, arrow keys for results)

### Story 5.3: Vaults Management Page

- [x] **5.3.1** Create `frontend/src/pages/VaultsPage.tsx`:
  - Card grid showing all registered vaults with: name, description, source type, document count, last index status, enabled/disabled badge
  - "Register New Vault" button → opens `CreateVaultDialog`
  - Click a vault card → expand `VaultDetailPanel` for editing settings and triggering indexing
- [x] **5.3.2** Create `frontend/src/components/CreateVaultDialog.tsx` — form to register a new vault:
  - Fields: name, description, source type (git/local/manual), repo URL, branch, file extensions, exclude patterns, version-aware toggle, metadata extraction strategy
  - Sensible defaults for common vault types
- [x] **5.3.3** Create `frontend/src/components/VaultDetailPanel.tsx`:
  - Edit vault configuration
  - Enable/disable toggle
  - "Trigger Re-index" button
  - Delete vault with confirmation
  - Show last indexing job status and history
- [x] **5.3.4** Add vault status polling (auto-refresh when indexing is in progress)

### Story 5.4: Documents Page

- [x] **5.4.1** Create `frontend/src/pages/DocumentsPage.tsx`:
  - **Vault filter dropdown** at the top
  - Table/list of all indexed files with: file path, chunk count, **vault name**, last indexed date
  - Pagination controls
  - Click to expand and see individual chunks
- [x] **5.4.2** Create `frontend/src/components/DocumentDetail.tsx` — chunk viewer with metadata (including vault provenance)
- [x] **5.4.3** Add stats banner at top (total docs, total chunks, **vault count**, last index time)

### Story 5.5: Knowledge Management Page

- [x] **5.5.1** Create `frontend/src/pages/KnowledgePage.tsx`:
  - **Vault selector** — choose which vault to assign manual knowledge to (or create entries in a dedicated "manual" vault)
  - Form to add new knowledge: title (input), content (textarea), metadata (JSON editor)
  - List of manually added knowledge entries (filterable by vault)
- [x] **5.5.2** Add edit and delete functionality for manual entries
- [x] **5.5.3** Add confirmation dialog for delete actions
- [x] **5.5.4** Show success/error toast notifications for all operations

### Story 5.6: Indexing Dashboard Page

- [x] **5.6.1** Create `frontend/src/pages/IndexingPage.tsx`:
  - **Vault selector** — choose which vault to index (or "index all")
  - "Trigger Re-index" button with confirmation dialog
  - Current job status display per vault (status badge, progress, start time)
  - History table of past indexing jobs (**filterable by vault**)
- [x] **5.6.2** Add auto-refresh (polling every 5s) when a job is running
- [x] **5.6.3** Disable trigger button for a vault while its indexing job is running (other vaults remain triggerable)

---

## Phase 6 — Integration, Polish & Hardening

### Story 6.1: End-to-End Integration Testing

- [x] **6.1.1** Write a docker-compose based integration test:
  - Start all services
  - Verify default vault (Backbase.io) is seeded
  - **Register a second test vault** via the API
  - Trigger indexing for both vaults
  - Wait for completion
  - Run a **cross-vault search** query and verify results from both vaults
  - Run a **single-vault search** and verify results are scoped correctly
- [x] **6.1.2** Add `scripts/test-e2e.sh` for running the integration test
- [x] **6.1.3** Test with Podman Compose and verify compatibility

### Story 6.2: Error Handling & Logging

- [x] **6.2.1** Add structured logging (JSON) with `structlog` or `python-json-logger` across all backend services
- [x] **6.2.2** Add global exception handler in FastAPI returning consistent error responses
- [x] **6.2.3** Add request ID middleware for tracing
- [x] **6.2.4** Add frontend error boundary component

### Story 6.3: Configuration & Documentation

- [x] **6.3.1** Finalise `.env.example` with all platform-level variables documented inline (vault-specific config is in the DB / `seed_vaults.json`)
- [x] **6.3.2** Create `README.md`:
  - Quick start (3 commands)
  - Architecture diagram (multi-vault)
  - **How to add a new vault** (API example + UI walkthrough)
  - Environment variables reference (platform-level)
  - `seed_vaults.json` format reference
  - MCP client configuration
  - API endpoints summary
- [x] **6.3.3** Add `scripts/reset-db.sh` — drop and recreate database
- [x] **6.3.4** Add `scripts/reindex.sh` — trigger reindex via API (**accepts optional vault name argument**)

### Story 6.4: Performance Optimisation

- [x] **6.4.1** Add pgVector HNSW index on `embedding` column for faster similarity search
- [x] **6.4.2** Add database connection pooling configuration
- [x] **6.4.3** Add batch embedding (process up to 2048 texts per OpenAI API call, chunked internally)
- [x] **6.4.4** Add API response caching for frequently searched queries (TTL-based)
- [x] **6.4.5** Frontend: add search result caching and optimistic UI updates

### Story 6.5: Makefile for Testing, Building & Running

- [x] **6.5.1** Create a top-level `Makefile` with self-documenting `make help` target
- [x] **6.5.2** Add Docker Compose targets: `build`, `up`, `up-build`, `down`, `restart`, `logs`, `logs-backend`, `logs-db`, `status`
- [x] **6.5.3** Add local dev targets using `backend/.venv`: `db` (start only DB container), `backend` (run FastAPI with `--reload`), `frontend` (Vite dev server), `dev` (backend + frontend in parallel)
- [x] **6.5.4** Add testing targets: `test` (all), `test-unit` (backend pytest via venv), `test-e2e` (against running stack), `test-e2e-full` (start stack, test, stop)
- [x] **6.5.5** Add linting targets using `backend/.venv` for Python tools:
  - `lint` (all), `lint-backend` (`black --check` + `flake8`), `lint-frontend` (ESLint with `typescript-eslint` + `react-hooks` + `react-refresh`)
  - `format` (all), `format-backend` (`black`), `format-frontend` (`eslint --fix`)
  - Add `black` and `flake8` to `requirements.txt`; add `.flake8` config (line-length 88, aligned with black)
  - Add ESLint flat config (`eslint.config.js`) with TypeScript, React hooks, and React refresh rules to frontend
- [x] **6.5.6** Add utility targets: `install`, `install-backend`, `install-frontend`, `reset-db`, `reindex`, `reindex-vault VAULT=name`, `clean`, `shell-backend`, `shell-db`

---

## Phase 7 — mem0 Memory Layer: Core Integration

> **Goal**: Give AI agents that connect via MCP a persistent memory layer so they retain context across sessions — what the user searched for, which vaults are relevant, what terminology matters, and what decisions were made. Powered by [mem0](https://github.com/mem0ai/mem0) (open-source), reusing the existing PostgreSQL + pgVector database and Azure OpenAI (BackbaseGPT Model Proxy) for embeddings.
>
> **Reference**: [mem0 docs](https://docs.mem0.ai) · [pgVector config](https://docs.mem0.ai/components/vectordbs/dbs/pgvector) · [Azure OpenAI embedder](https://docs.mem0.ai/components/embedders/models/azure_openai) · [Azure OpenAI LLM](https://docs.mem0.ai/components/llms/models/azure_openai)

### Story 7.1: mem0 Dependencies & Configuration

- [x] **7.1.1** Add `mem0ai` to `requirements.txt`
- [x] **7.1.2** Add mem0-specific environment variables to `.env` and `.env.example`:
  ```
  # --- mem0 Memory Layer ---
  MEM0_ENABLED=true
  # LLM for fact extraction & context memory creation.
  # This MUST be a chat completion model (not an embedding model).
  # Embedding is handled separately by EMBEDDING_DEPLOYMENT (text-embedding-3-small).
  MEM0_LLM_DEPLOYMENT=gpt-5
  MEM0_LLM_API_VERSION=2024-12-01-preview
  MEM0_LLM_TEMPERATURE=0.1
  MEM0_LLM_MAX_TOKENS=2000
  ```
- [x] **7.1.3** Create `backend/app/adapters/memory/config.py` — build mem0 configuration dict:
  - **Vector store**: `pgvector` — reuse the existing PostgreSQL instance (same `db` container, separate `mem0` collection/table to isolate from vault documents)
  - **Embedder**: `azure_openai` — reuse `EMBEDDING_DEPLOYMENT` (e.g. `text-embedding-3-small`). This is the **same** embedding model used for vault document search — it only converts text to vectors.
  - **LLM**: `azure_openai` — **must be a chat completion model** (e.g. `gpt-5`), NOT an embedding model. The LLM performs fact extraction from conversations, deduplication of memories, and context summarisation — all reasoning tasks that require a generative model. Falls back to disabled if unavailable.
  ```python
  config = {
      "vector_store": {
          "provider": "pgvector",
          "config": {
              "host": "db",
              "port": 5432,
              "user": settings.POSTGRES_USER,
              "password": settings.POSTGRES_PASSWORD,
              "dbname": settings.POSTGRES_DB,
              "collection_name": "mem0_memories",
              "embedding_model_dims": settings.EMBEDDING_DIM,
          },
      },
      # Embedding model for vector similarity search on memories.
      # Reuses the same model as vault document search (text-embedding-3-small).
      "embedder": {
          "provider": "azure_openai",
          "config": {
              "model": settings.EMBEDDING_DEPLOYMENT,
              "azure_kwargs": {
                  "azure_deployment": settings.EMBEDDING_DEPLOYMENT,
                  "azure_endpoint": settings.AZURE_OPENAI_ENDPOINT,
                  "api_key": settings.AZURE_OPENAI_API_KEY,
                  "api_version": settings.AZURE_OPENAI_API_VERSION,
              },
          },
      },
      # Chat completion model for fact extraction & context memory creation.
      # This is a DIFFERENT model from the embedder — it must support
      # chat completions (e.g. gpt-5), not just embeddings.
      # Note: uses its own api_version (2024-12-01-preview) which may differ
      # from the embedding model's api_version (2023-05-15).
      "llm": {
          "provider": "azure_openai",
          "config": {
              "model": settings.MEM0_LLM_DEPLOYMENT,
              "temperature": settings.MEM0_LLM_TEMPERATURE,
              "max_tokens": settings.MEM0_LLM_MAX_TOKENS,
              "azure_kwargs": {
                  "azure_deployment": settings.MEM0_LLM_DEPLOYMENT,
                  "azure_endpoint": settings.AZURE_OPENAI_ENDPOINT,
                  "api_key": settings.AZURE_OPENAI_API_KEY,
                  "api_version": settings.MEM0_LLM_API_VERSION,
              },
          },
      },
  }
  ```
- [x] **7.1.4** Create `backend/app/adapters/memory/__init__.py` — factory function `create_mem0_client()` that returns a configured `Memory.from_config(config)` instance, or `None` when `MEM0_ENABLED=false`
- [x] **7.1.5** Initialise mem0 client in FastAPI lifespan handler (alongside DB init); make it available via dependency injection
- [x] **7.1.6** Verify mem0 creates its tables in PostgreSQL on startup (`mem0_memories` collection in pgVector)

### Story 7.2: Memory Service (Application Layer)

- [x] **7.2.1** Create `backend/app/domain/protocols.py` — add `MemoryPort` protocol:
  ```python
  class MemoryPort(Protocol):
      async def add_memory(self, messages: list[dict], user_id: str, session_id: str | None = None, metadata: dict | None = None) -> dict: ...
      async def search_memory(self, query: str, user_id: str, session_id: str | None = None, limit: int = 5) -> list[dict]: ...
      async def get_memories(self, user_id: str, session_id: str | None = None) -> list[dict]: ...
      async def delete_memory(self, memory_id: str) -> None: ...
      async def delete_user_memories(self, user_id: str) -> None: ...
  ```
- [x] **7.2.2** Create `backend/app/adapters/memory/mem0_adapter.py` — `Mem0MemoryAdapter` implementing `MemoryPort`:
  - Wraps `mem0.Memory` instance
  - Maps domain calls to mem0 API (`m.add()`, `m.search()`, `m.get_all()`, `m.delete()`)
  - Handles mem0 errors gracefully (memory layer failure must never break search/MCP)
- [x] **7.2.3** Create `backend/app/adapters/memory/noop_adapter.py` — `NoOpMemoryAdapter` implementing `MemoryPort`:
  - Returns empty results for all operations
  - Used when `MEM0_ENABLED=false` — system works identically, just without memory persistence
- [x] **7.2.4** Create `backend/app/application/memory_service.py` — `MemoryService` use case:
  - Constructor receives `MemoryPort`
  - `record_interaction(user_id, session_id, messages)` — store conversation turn as memory
  - `get_context(user_id, query, session_id?)` — retrieve relevant memories for a query
  - `list_memories(user_id, session_id?)` — list all stored memories for a user
  - `forget(user_id, memory_id?)` — delete specific memory or all user memories
- [x] **7.2.5** Wire `MemoryService` into `api/dependencies.py`:
  ```python
  def get_memory_service(settings: Settings = Depends(get_settings)) -> MemoryService:
      if settings.MEM0_ENABLED:
          adapter = Mem0MemoryAdapter(mem0_client)
      else:
          adapter = NoOpMemoryAdapter()
      return MemoryService(adapter)
  ```
- [x] **7.2.6** Add unit tests in `backend/tests/unit/application/test_memory_service.py` (mock MemoryPort)

### Story 7.3: MCP Tools — Memory-Augmented Search

- [x] **7.3.1** Enhance the existing `search_knowledge` MCP tool to be memory-aware:
  - Accept optional `user_id` parameter (identifies the calling agent/user)
  - Before searching vaults, call `memory_service.get_context(user_id, query)` to retrieve relevant memories
  - Append memory context to the search response as a `memory_context` field
  - After returning results, call `memory_service.record_interaction(user_id, session_id, messages)` to store the query and top results as a conversation memory
- [x] **7.3.2** Add new MCP tools for explicit memory operations:
  - `remember(user_id, content, metadata?)` — manually store a memory (e.g., "I'm working on the payments integration")
  - `recall(user_id, query, limit?)` — search memories without searching vaults
  - `forget(user_id, memory_id?)` — delete a specific memory or all memories
  - `list_memories(user_id, limit?)` — list stored memories for the user
- [x] **7.3.3** Ensure all memory operations are scoped by `user_id` — different MCP clients / developers get isolated memories
- [x] **7.3.4** Memory layer failures are logged but never propagate as errors to MCP clients — search always works, memory is best-effort
- [x] **7.3.5** Add MCP tool for preserving session context across AI agent handoffs:
  - `preserve_context(user_id, session_id, context)` — allows an AI LLM to save its current session context (conversation summary, active task state, key decisions, relevant vault/document references, unresolved questions) so that the **next AI agent** picking up the same task can restore full situational awareness
  - `context` payload structure:
    ```json
    {
      "summary": "Brief description of what this session accomplished",
      "active_task": "What the user is currently working on",
      "decisions": ["Key decisions made during this session"],
      "relevant_sources": ["vault:backbase-io/doc-id-1", "vault:internal-wiki/doc-id-2"],
      "open_questions": ["Unresolved items the next agent should address"],
      "custom_notes": "Any additional context the agent wants to preserve"
    }
    ```
  - Stored as a structured memory entry with `type=session_context` metadata, scoped by `user_id` and `session_id`
- [x] **7.3.6** Add MCP tool for restoring preserved context:
  - `restore_context(user_id, session_id?)` — retrieves the most recent preserved session context for the user (or a specific session), allowing the next AI agent to bootstrap its understanding before starting work
  - If no `session_id` is provided, returns the latest preserved context for the `user_id`
  - Returns the full context payload plus metadata (timestamp, originating agent/session)
- [x] **7.3.7** Context preservation is best-effort and optional — agents that don't call `preserve_context` still benefit from the implicit memory captured by `search_knowledge` (Story 7.3.1)
- [x] **7.3.8** Add integration tests for memory-augmented MCP tools (including context preservation and restoration)

### Story 7.4: Memory Management REST API

- [x] **7.4.1** Create `backend/app/api/memory.py` — thin HTTP routes:
  - `POST /api/memory` — store a memory: `{ user_id, messages, session_id?, metadata? }`
  - `GET /api/memory/{user_id}` — list all memories for a user (optional `session_id` filter)
  - `GET /api/memory/{user_id}/search` — search memories: `{ query, limit? }`
  - `DELETE /api/memory/{user_id}` — delete all memories for a user
  - `DELETE /api/memory/{user_id}/{memory_id}` — delete a specific memory
- [x] **7.4.2** Add Pydantic request/response models: `AddMemoryRequest`, `MemorySearchRequest`, `MemoryResponse`, `MemoryListResponse`
- [x] **7.4.3** Add `GET /api/memory/stats` — return total memories, active users, memory table size
- [x] **7.4.4** Add integration tests for memory REST endpoints

---

## Phase 8 — mem0 Memory Layer: Frontend & Polish

### Story 8.1: Memory-Aware Search Experience

- [x] **8.1.1** Update `frontend/src/pages/SearchPage.tsx`:
  - Add optional "User ID" input (pre-filled from local storage or browser fingerprint) to enable memory features
  - When `user_id` is provided, show a "Memory Context" section above search results displaying relevant memories that influenced the search
  - Badge on results indicating "informed by memory" when memory context was used
- [x] **8.1.2** Update `frontend/src/hooks/useSearch.ts`:
  - Pass `user_id` to `POST /api/search` when memory is enabled
  - Handle `memory_context` field in search response
- [x] **8.1.3** Add user preference toggle: "Enable memory" in the layout header — stored in `localStorage`

### Story 8.2: Memory Management Page

- [x] **8.2.1** Create `frontend/src/pages/MemoryPage.tsx` — route: `/memory`:
  - User ID selector / input
  - List of stored memories for the selected user with timestamps and metadata
  - Search box to semantically search through memories
  - Delete individual memories (with confirmation)
  - "Clear all memories" button with confirmation dialog
- [x] **8.2.2** Create `frontend/src/components/MemoryCard.tsx` — individual memory display:
  - Memory text
  - Timestamp, session ID, metadata tags
  - Delete button
- [x] **8.2.3** Add memory stats to the health/stats dashboard (total memories, active users)
- [x] **8.2.4** Add route to sidebar navigation

### Story 8.3: Testing & Observability

- [x] **8.3.1** Add structured logging for all memory operations (add, search, delete) with user_id and timing
- [x] **8.3.2** Add `GET /api/health` enhancement — include mem0 status (enabled/disabled, memory count, last activity)
- [x] **8.3.3** Add E2E test scenario:
  - MCP client searches for "payments configuration"
  - Memory is stored for the interaction
  - MCP client searches again — verify memory context is returned
  - Delete memory — verify it's gone
- [x] **8.3.4** Add memory metrics to indexing dashboard: memory table row count, storage size estimate
- [x] **8.3.5** Document mem0 configuration in README (how to enable, configure LLM provider, memory retention)

---

## Implementation Order & Dependencies

```
Phase 1 (Scaffold + Vault Entity) ──▶ Phase 2 (Pipeline, per-vault) ──▶ Phase 3 (API + Vault CRUD) ──▶ Phase 4 (MCP)
                                                                                │
                                                                                ▼
                                                                         Phase 5 (Frontend + Vault UI)
                                                                                │
                                                                                ▼
                                                                         Phase 6 (Polish + Multi-Vault E2E)
                                                                                │
                                                                                ▼
                                                                         Phase 7 (mem0 Core Integration)
                                                                                │
                                                                                ▼
                                                                         Phase 8 (mem0 Frontend & Polish)
```

**Key multi-vault dependency**: The `Vault` entity and `vaults` table (Phase 1, Story 1.3) must be in place before any other phase, since `documents` and `indexing_jobs` both carry a `vault_id` foreign key.

**Key mem0 dependency**: Phase 7 requires Phase 4 (MCP) and Phase 3 (API + database) to be complete. mem0 reuses the existing PostgreSQL instance and Azure OpenAI config — no new infrastructure containers. The `MEM0_ENABLED` feature flag ensures the system works with or without the memory layer.

**Estimated effort per story**: Each story (1.1, 1.2, 2.1, etc.) is scoped to fit within a single AI LLM context window (~8K–16K tokens of generated code). Sub-steps within a story can be implemented sequentially in one session.
