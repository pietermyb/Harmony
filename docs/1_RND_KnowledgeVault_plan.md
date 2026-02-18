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

- [ ] **1.1.1** Create top-level directory structure:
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
- [ ] **1.1.2** Create `backend/` Python package structure (clean / onion architecture):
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
  │   │   └── document_service.py     # Document query use case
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
  │   │   └── mcp/
  │   │       ├── __init__.py
  │   │       └── server.py           # FastApiMCP mount + tool registrations
  │   │
  │   ├── api/                        # ── HTTP Adapter (thin transport layer) ──
  │   │   ├── __init__.py             # router aggregator
  │   │   ├── dependencies.py         # Depends() factories — composition root
  │   │   ├── health.py               # GET  /api/health
  │   │   ├── vaults.py               # CRUD /api/vaults (vault registry)
  │   │   ├── search.py               # POST /api/search (cross-vault), GET /api/search/suggest
  │   │   ├── documents.py            # CRUD /api/documents (vault-filterable)
  │   │   ├── knowledge.py            # CRUD /api/knowledge (vault-assigned)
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
- [ ] **1.1.3** Create `frontend/` React scaffold (Vite + TypeScript + TailwindCSS):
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
- [ ] **1.1.4** Create `.env.example` with all configuration variables (DB connection, embedding model, repo URL, etc.)

### Story 1.2: Docker Compose & Database Setup

- [ ] **1.2.1** Create `docker/Dockerfile.backend` — Python 3.12-slim, install system deps (git, libpq), pip install requirements
- [ ] **1.2.2** Create `docker/Dockerfile.frontend` — Node 20-alpine, build React app, serve with nginx
- [ ] **1.2.3** Create `docker-compose.yml` with three services:
  - `db` — PostgreSQL 16 with pgVector extension (`pgvector/pgvector:pg16`)
  - `backend` — FastAPI app, depends on `db`
  - `frontend` — React app, depends on `backend`
- [ ] **1.2.4** Add volume mounts: `pgdata` for persistence, `repo-cache` for cloned docs
- [ ] **1.2.5** Add health checks for each service in compose file
- [ ] **1.2.6** Verify `docker compose up --build` (or `podman-compose up --build`) starts all three services cleanly

### Story 1.3: Domain Entities & Database Schema

- [ ] **1.3.1** Create `backend/app/domain/entities.py` — pure Python dataclasses (no ORM imports):
  - `Vault`: id (UUID), name (str, unique), description, source_type (enum: GIT, LOCAL, MANUAL), repo_url, branch, file_extensions (list[str]), exclude_patterns (list[str]), version_aware (bool), metadata_extraction (str: "path_based" | "frontmatter" | "none"), enabled (bool), created_at, updated_at
  - `Document`: id (UUID), **vault_id (UUID)**, source_repo, file_path, title, content, chunk_index, metadata (dict), embedding (list[float]), created_at, updated_at
    - **Structured metadata fields** (extracted per vault's metadata strategy, stored in `metadata` JSONB):
      - `product` — top-level dir (e.g., `retail-banking-universal`)
      - `version` — version dir (e.g., `2025.10`)
      - `capability` — capability subdir (e.g., `payments`, `loans`)
      - `platform` — platform subdir (e.g., `web`, `mobile`, `services`)
      - `content_type` — file name suffix (e.g., `understand`, `reference`, `configure`, `manage`)
  - `IndexingJob`: id (UUID), **vault_id (UUID)**, status (IndexingStatus enum), commit_sha, started_at, completed_at, documents_processed, files_total, error_message
- [ ] **1.3.2** Create `backend/app/domain/value_objects.py` — `Chunk`, `EmbeddingVector`, `SearchScore`
- [ ] **1.3.3** Create `backend/app/domain/protocols.py` — Protocol interfaces: **`VaultRepository`**, `DocumentRepository` (vault-scoped queries), `EmbeddingPort`, `DocProcessorPort`, `GitPort`
- [ ] **1.3.4** Create `backend/app/domain/exceptions.py` — `DomainError`, `DocumentNotFound`, `IndexingAlreadyRunning`, **`VaultNotFound`**, **`VaultAlreadyExists`**
- [ ] **1.3.5** Create `backend/app/adapters/persistence/database.py` — async SQLAlchemy engine + session factory using `asyncpg`
- [ ] **1.3.6** Create SQL migration / init script to enable `vector` extension: `CREATE EXTENSION IF NOT EXISTS vector;`
- [ ] **1.3.7** Create `backend/app/adapters/persistence/models.py` — SQLAlchemy ORM models mapping to DB tables:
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
- [ ] **1.3.8** Create `backend/app/adapters/persistence/vault_repo.py` — `VaultRepositoryPG` implementing `VaultRepository` protocol
- [ ] **1.3.9** Create `backend/app/adapters/persistence/document_repo.py` — `DocumentRepositoryPG` implementing `DocumentRepository` protocol (with vault-scoped queries)
- [ ] **1.3.10** Verify DB initialisation on `docker compose up`: extension enabled, tables created, default vault seeded

---

## Phase 2 — Document Processing Pipeline

### Story 2.1: Git Repository Manager & File Discovery

- [ ] **2.1.1** Create `backend/app/adapters/git/client.py` with class `GitClient` implementing `GitPort` protocol:
  - `clone_or_pull(repo_url, target_dir, branch)` — clones if not exists, pulls if exists; uses vault's configured branch
  - `get_last_commit_hash(target_dir)` — returns HEAD sha
  - `list_files(target_dir, extensions)` — list indexable files using vault's `file_extensions`
- [ ] **2.1.2** Use `asyncio.create_subprocess_exec` for non-blocking git operations
- [ ] **2.1.3** Per-vault cache directory: each vault clones into `{REPO_CACHE_DIR}/{vault.name}/` to isolate repo caches
- [ ] **2.1.4** Create `backend/app/application/file_discovery.py` — vault-aware file filtering:
  - `resolve_latest_versions(repo_dir)` — scan product directories, detect version subdirs, return map of `{product: latest_version_path}` (only used when `vault.version_aware = true`)
  - `filter_indexable_files(files, vault)` — exclude non-content files using `vault.exclude_patterns`:
    - Skip patterns configured per vault (Backbase.io defaults: `_config.adoc`, `_navigation.adoc`, `images/`, `archive/`, `.vale/`, `dependency-component-versions/`, `partials/`)
    - Skip older version directories when `vault.version_aware = true`
  - `extract_metadata(file_path, strategy)` — parse structured metadata per vault's `metadata_extraction` strategy:
    - `path_based`: `{product}/{version}/{capability}/{platform}/{filename}` → `product`, `version`, `capability`, `platform`, `content_type`
    - `frontmatter`: parse YAML front matter from Markdown files
    - `none`: minimal metadata (file path only)
- [ ] **2.1.5** Add unit tests in `backend/tests/unit/adapters/test_git_client.py` (mock subprocess)
- [ ] **2.1.6** Add unit tests in `backend/tests/unit/application/test_file_discovery.py` (test version resolution, exclusion, metadata extraction for multiple strategies)

### Story 2.2: Docling Document Processor (AsciiDoc-Focused)

- [ ] **2.2.1** Add `docling` and `docling-core[chunking]` to `requirements.txt`
- [ ] **2.2.2** Validate Docling AsciiDoc support:
  - Test `DocumentConverter` with representative `.adoc` files from the repository
  - Test files with `include::` directives (may need pre-resolution or fallback)
  - If Docling lacks native AsciiDoc support: add `asciidoctor` pre-processing step to convert `.adoc` → HTML, then feed HTML to Docling
- [ ] **2.2.3** Create `backend/app/adapters/docling/processor.py` with class `DoclingProcessor` implementing `DocProcessorPort` protocol:
  - `process_file(file_path) -> list[Chunk]` — convert file using `DocumentConverter`, chunk using `HybridChunker`
  - Internally: (optional AsciiDoc→HTML pre-conversion) → `DoclingDocument` → `HybridChunker` → map to domain `Chunk` value objects
  - Strip AsciiDoc directives that don't carry content value (`:attribute:` lines, `ifdef::` conditionals)
- [ ] **2.2.4** Configure `DocumentConverter` pipeline options; primary format is AsciiDoc (`.adoc`), with fallback support for HTML, Markdown, PDF
- [ ] **2.2.5** Handle `include::` directives: either resolve relative includes from the `partials/` directory, or process files as standalone (with graceful fallback for unresolvable includes)
- [ ] **2.2.6** Handle Docling errors gracefully: log failures, skip unprocessable files, continue pipeline
- [ ] **2.2.7** Add unit tests in `backend/tests/unit/adapters/test_docling_processor.py` with sample `.adoc` test documents (plain, with tables, with includes, with xref cross-references)

### Story 2.3: Embedding Service (Azure OpenAI via BackbaseGPT Model Proxy)

- [ ] **2.3.1** Add `openai` to `requirements.txt`
- [ ] **2.3.2** Create `backend/app/adapters/embeddings/azure_openai_embedder.py` with class `AzureOpenAIEmbedder` implementing `EmbeddingPort`:
  - `__init__(endpoint, api_key, api_version, deployment)` — initialise `openai.AzureOpenAI` client pointing at BackbaseGPT Model Proxy
  - `embed_text(text: str) -> list[float]` — returns 1536-dim vector via Azure OpenAI embeddings API
  - `embed_batch(texts: list[str]) -> list[list[float]]` — batch embedding (API accepts up to 2048 inputs)
  - Azure API format: `POST {endpoint}/openai/deployments/{deployment}/embeddings?api-version={api_version}` with `Api-Key` header
- [ ] **2.3.3** Make deployment name configurable via `config.py`:
  - `EMBEDDING_DEPLOYMENT` (default: `text-embedding-3-small`, also supports `text-embedding-ada-002`)
  - Both produce 1536-dim vectors
- [ ] **2.3.4** Add retry logic with exponential backoff for rate limits (429) and transient errors
- [ ] **2.3.5** Add `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION` to config and `.env.example`
- [ ] **2.3.6** Add unit tests in `backend/tests/unit/adapters/test_azure_openai_embedder.py` (mock AzureOpenAI client)

### Story 2.4: Indexing Pipeline Orchestrator

- [ ] **2.4.1** Create `backend/app/application/indexing_service.py` with class `IndexingService`:
  - Constructor receives `GitPort`, `DocProcessorPort`, `EmbeddingPort`, `DocumentRepository`, **`VaultRepository`**, `FileDiscovery`
  - `run_full_index(vault_id: UUID)` — orchestrates indexing for **a single vault**:
    1. Load vault config from `VaultRepository`
    2. `git.clone_or_pull(vault.repo_url, cache_dir / vault.name, vault.branch)` — fetch latest docs
    3. `file_discovery.resolve_latest_versions()` — only when `vault.version_aware = true`
    4. `file_discovery.filter_indexable_files(files, vault)` — apply vault's exclusion rules
    5. For each file: `file_discovery.extract_metadata(path, vault.metadata_extraction)` → `processor.process_file()` → `embedder.embed_batch()` → `repo.save_batch()`
  - `run_incremental_index(vault_id: UUID)` — only process files changed since last commit hash (git diff) for the given vault
  - `_store_chunks(chunks, embeddings, file_path, vault)` — bulk insert with `vault_id` and structured metadata
- [ ] **2.4.2** Implement batch database inserts (chunks of 100) for performance
- [ ] **2.4.3** Update `indexing_job` record with progress, status, and `vault_id`
- [ ] **2.4.4** Add `delete_stale_documents(vault_id, file_paths)` — remove documents for files no longer in the vault's repo or for superseded versions; scoped to the specific vault
- [ ] **2.4.5** Log indexing summary per vault: vault name, files processed per product, files skipped, errors encountered
- [ ] **2.4.6** Add integration tests in `backend/tests/integration/test_indexing_pipeline.py` (using test fixtures, testing multi-vault isolation)

---

## Phase 3 — FastAPI Backend & Search

### Story 3.1: FastAPI Application Setup

- [ ] **3.1.1** Create `backend/app/main.py`:
  - FastAPI app with lifespan handler (init DB, validate OpenAI key on startup, **seed default vaults if `AUTO_SEED_VAULTS=true`**)
  - CORS middleware (allow frontend origin)
  - Include all API routers
- [ ] **3.1.2** Create `backend/app/config.py` using `pydantic-settings`:
  - **Platform-level settings only** (vault-specific config lives in the DB):
  - `DATABASE_URL`, `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_API_VERSION`, `EMBEDDING_DEPLOYMENT`, `EMBEDDING_DIM`, `REPO_CACHE_DIR`, `CHUNK_MAX_TOKENS`
  - `AUTO_SEED_VAULTS` (bool, default `true`) — seed default vault(s) from `seed_vaults.json` on first startup
  - Load from environment / `.env`
- [ ] **3.1.3** Create `backend/seed_vaults.json` — default vault definitions seeded on first start:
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
- [ ] **3.1.4** Create `backend/app/api/dependencies.py` — composition root:
  - `Depends()` factories wiring concrete adapters to domain protocols
  - `get_settings()`, `get_db_session()`, **`get_vault_repo()`**, **`get_vault_service()`**, `get_document_repo()`, `get_embedder()`, `get_search_service()`, `get_indexing_service()`, etc.
- [ ] **3.1.5** Create `backend/app/api/__init__.py` — register all route modules (including `vaults.py`)
- [ ] **3.1.6** Create `backend/app/api/health.py` — `GET /api/health` returns DB status, **vault count**, index status
- [ ] **3.1.7** Verify backend starts, default vault is seeded, and `/api/health` responds on `docker compose up`

### Story 3.2: Search API

- [ ] **3.2.1** Create `backend/app/application/search_service.py` — `SearchService` use case:
  - Constructor receives `DocumentRepository` and `EmbeddingPort` (protocols)
  - `search(query, top_k, vault_ids?, filters)` — embed query, delegate to repository for cosine similarity with optional **vault scoping** and faceted filters
- [ ] **3.2.2** Create `backend/app/api/search.py` — thin HTTP route `POST /api/search`:
  - Request body: `{ query: str, top_k: int = 10, vault_ids?: UUID[], filters: { product?: str[], capability?: str[], platform?: str[], content_type?: str[] } }`
  - `vault_ids = null` means search **all enabled vaults** (cross-vault search)
  - Inject `SearchService` via `Depends(get_search_service)`
  - Return ranked results with: `id`, `title`, `content`, `file_path`, `score`, **`vault_id`**, **`vault_name`**, `product`, `capability`, `platform`, `content_type`, `metadata`
- [ ] **3.2.3** Add faceted filtering on indexed columns: `vault_id`, `product`, `capability`, `platform`, `content_type`
- [ ] **3.2.4** Add `GET /api/search/facets` — return distinct values for each filter dimension, **including vault names** (for populating UI dropdowns)
- [ ] **3.2.5** Create Pydantic response models: `SearchResult`, `SearchResponse`, `SearchFacets`
- [ ] **3.2.6** Add `GET /api/search/suggest` — lightweight prefix search on document titles (optionally scoped by vault)
- [ ] **3.2.7** Add integration tests for search endpoint (including cross-vault and single-vault scenarios)

### Story 3.3: Document Management API

- [ ] **3.3.1** Create `backend/app/application/document_service.py` — `DocumentService` use case:
  - Constructor receives `DocumentRepository` (protocol)
  - `list_documents(offset, limit, vault_id?)`, `get_document(id)`, `delete_document(id)`, `get_stats(vault_id?)`
- [ ] **3.3.2** Create `backend/app/api/documents.py` — thin HTTP routes:
  - `GET /api/documents` — paginated list of indexed documents (grouped by file), **filterable by `vault_id`**
  - `GET /api/documents/{id}` — get single document chunk with full metadata (includes vault context)
  - `DELETE /api/documents/{id}` — soft-delete a document chunk
  - Inject `DocumentService` via `Depends(get_document_service)`
- [ ] **3.3.3** Add `GET /api/documents/stats` — return total documents, total chunks, **vault count**, last index time, index status (optionally filtered by `vault_id`)
- [ ] **3.3.4** Add Pydantic request/response models for all document endpoints

### Story 3.4: Knowledge Management API

- [ ] **3.4.1** Create `backend/app/application/knowledge_service.py` — `KnowledgeService` use case:
  - Constructor receives `DocumentRepository`, `EmbeddingPort`, and **`VaultRepository`** (protocols)
  - `add_knowledge(vault_id, title, content, metadata)` — embed content, store with `source_repo = "manual"` and the given `vault_id`
  - `update_knowledge(id, title, content, metadata)` — re-embed on content change
  - `delete_knowledge(id)` — delete manual entry
- [ ] **3.4.2** Create `backend/app/api/knowledge.py` — thin HTTP routes:
  - `POST /api/knowledge` — request: `{ vault_id, title, content, metadata }` — manual entries are assigned to a vault
  - `PUT /api/knowledge/{id}` — update a manual knowledge entry
  - `DELETE /api/knowledge/{id}` — delete a manual entry
  - Inject `KnowledgeService` via `Depends(get_knowledge_service)`
- [ ] **3.4.3** Add validation: title required, content min 10 chars, **vault_id must reference an existing vault**
- [ ] **3.4.4** Add Pydantic models for knowledge endpoints

### Story 3.5: Vault Management API

- [ ] **3.5.1** Create `backend/app/application/vault_service.py` — `VaultService` use case:
  - Constructor receives `VaultRepository` (protocol)
  - `register_vault(vault)` — create a new vault definition
  - `list_vaults(enabled_only)` — list all registered vaults
  - `get_vault(vault_id)` — get vault details including last index status
  - `update_vault(vault_id, **updates)` — update vault configuration
  - `disable_vault(vault_id)` — soft-disable (stops indexing, excludes from search)
  - `delete_vault(vault_id)` — delete vault and all associated documents
- [ ] **3.5.2** Create `backend/app/api/vaults.py` — thin HTTP routes:
  - `GET /api/vaults` — list all vaults with status summary
  - `POST /api/vaults` — register a new vault: `{ name, description, source_type, repo_url, branch, file_extensions, exclude_patterns, version_aware, metadata_extraction }`
  - `GET /api/vaults/{vault_id}` — get vault details
  - `PUT /api/vaults/{vault_id}` — update vault configuration
  - `DELETE /api/vaults/{vault_id}` — delete vault and its documents
  - `POST /api/vaults/{vault_id}/index` — trigger indexing for a specific vault
  - `GET /api/vaults/{vault_id}/status` — get indexing status for a vault
- [ ] **3.5.3** Add Pydantic models: `CreateVaultRequest`, `UpdateVaultRequest`, `VaultResponse`, `VaultListResponse`
- [ ] **3.5.4** Add validation: unique vault name, repo_url required for git-type vaults
- [ ] **3.5.5** Add integration tests for vault CRUD

### Story 3.6: Indexing Trigger API

- [ ] **3.6.1** Create `backend/app/api/indexing.py`:
  - `POST /api/vaults/{vault_id}/index` — start background indexing job **for a specific vault**, return job ID
  - `GET /api/indexing/status` — return current/last job status (across all vaults)
  - `GET /api/indexing/jobs` — paginated list of past indexing jobs (filterable by `vault_id`)
- [ ] **3.6.2** Create `backend/app/workers/indexing_worker.py`:
  - Use `BackgroundTasks` or `asyncio.create_task` to run indexing without blocking
  - Prevent concurrent indexing runs **per vault** (multiple vaults can index concurrently)
- [ ] **3.6.3** Add auto-index on first startup: seed default vaults, then trigger indexing for each enabled vault with `source_type = git`
- [ ] **3.6.4** Add integration tests for indexing trigger (single vault and concurrent multi-vault)

---

## Phase 4 — MCP Server

### Story 4.1: MCP Server Setup with fastapi-mcp

- [ ] **4.1.1** Add `fastapi-mcp` to `requirements.txt`
- [ ] **4.1.2** Create `backend/app/adapters/mcp/server.py`:
  - Import FastAPI app
  - Create `FastApiMCP(app, name="knowledge-vault", description="RnD Knowledge Vault — multi-vault knowledge platform")`
  - Mount with `mcp.mount_http()` — exposes at `/mcp`
- [ ] **4.1.3** Verify MCP endpoint is accessible at `http://localhost:8000/mcp`

### Story 4.2: MCP Tools Implementation

- [ ] **4.2.1** Create `backend/app/adapters/mcp/tools.py` — define custom MCP tools (thin wrappers calling application services):
  - `search_knowledge(query: str, top_k: int = 5, vault_names?: list[str], product?: str, capability?: str)` — semantic search with optional **vault scoping** and faceted filters; defaults to all enabled vaults
  - `get_document(document_id: str)` — retrieve full chunk content by ID (includes vault context)
  - **`list_vaults()`** — list all registered vaults with document counts and last index status
  - `list_products(vault_name?: str)` — list all indexed products with document counts, optionally filtered by vault
  - `list_sources(vault_name?: str, product?: str)` — list all indexed source files with chunk counts
  - `get_indexing_status(vault_name?: str)` — return indexing status (for a vault, or across all vaults)
- [ ] **4.2.2** Register tools with the MCP server
- [ ] **4.2.3** Add MCP client config example for Cursor IDE in `docs/mcp-config.json`:
  ```json
  {
    "mcpServers": {
      "knowledge-vault": {
        "url": "http://localhost:8000/mcp"
      }
    }
  }
  ```
- [ ] **4.2.4** Test MCP tools using an MCP client or curl (verify cross-vault and single-vault search)

---

## Phase 5 — React Frontend

### Story 5.1: Frontend Foundation

- [ ] **5.1.1** Initialise Vite + React + TypeScript project in `frontend/`
- [ ] **5.1.2** Install and configure TailwindCSS v4
- [ ] **5.1.3** Create `frontend/src/api/client.ts` — Axios/fetch wrapper for backend API
- [ ] **5.1.4** Create `frontend/src/api/types.ts` — TypeScript interfaces matching backend Pydantic models (**including `Vault` type**)
- [ ] **5.1.5** Set up React Router with routes: `/` (search), **`/vaults`** (vault management), `/documents`, `/knowledge`, `/indexing`
- [ ] **5.1.6** Create `frontend/src/components/Layout.tsx` — shared layout with sidebar navigation (includes vault context)

### Story 5.2: Search Page

- [ ] **5.2.1** Create `frontend/src/pages/SearchPage.tsx`:
  - **Vault scope selector** at the top: "All Vaults" (default) or select specific vault(s)
  - Search input with debounced query
  - Results list showing: title, content snippet (highlighted), file path, **vault badge**, product badge, relevance score
  - Empty state and loading spinner
- [ ] **5.2.2** Create `frontend/src/components/SearchResultCard.tsx` — individual result display with **vault name**, product/capability/platform tags
- [ ] **5.2.3** Create `frontend/src/components/FilterPanel.tsx` — faceted filter sidebar:
  - **Vault selector** (multi-select)
  - Dropdowns populated from `GET /api/search/facets`: product, capability, platform, content type
  - `top_k` slider (5–50)
  - Active filter chips with clear button
- [ ] **5.2.4** Add keyboard navigation (Enter to search, arrow keys for results)

### Story 5.3: Vaults Management Page

- [ ] **5.3.1** Create `frontend/src/pages/VaultsPage.tsx`:
  - Card grid showing all registered vaults with: name, description, source type, document count, last index status, enabled/disabled badge
  - "Register New Vault" button → opens `CreateVaultDialog`
  - Click a vault card → expand `VaultDetailPanel` for editing settings and triggering indexing
- [ ] **5.3.2** Create `frontend/src/components/CreateVaultDialog.tsx` — form to register a new vault:
  - Fields: name, description, source type (git/local/manual), repo URL, branch, file extensions, exclude patterns, version-aware toggle, metadata extraction strategy
  - Sensible defaults for common vault types
- [ ] **5.3.3** Create `frontend/src/components/VaultDetailPanel.tsx`:
  - Edit vault configuration
  - Enable/disable toggle
  - "Trigger Re-index" button
  - Delete vault with confirmation
  - Show last indexing job status and history
- [ ] **5.3.4** Add vault status polling (auto-refresh when indexing is in progress)

### Story 5.4: Documents Page

- [ ] **5.4.1** Create `frontend/src/pages/DocumentsPage.tsx`:
  - **Vault filter dropdown** at the top
  - Table/list of all indexed files with: file path, chunk count, **vault name**, last indexed date
  - Pagination controls
  - Click to expand and see individual chunks
- [ ] **5.4.2** Create `frontend/src/components/DocumentDetail.tsx` — chunk viewer with metadata (including vault provenance)
- [ ] **5.4.3** Add stats banner at top (total docs, total chunks, **vault count**, last index time)

### Story 5.5: Knowledge Management Page

- [ ] **5.5.1** Create `frontend/src/pages/KnowledgePage.tsx`:
  - **Vault selector** — choose which vault to assign manual knowledge to (or create entries in a dedicated "manual" vault)
  - Form to add new knowledge: title (input), content (textarea), metadata (JSON editor)
  - List of manually added knowledge entries (filterable by vault)
- [ ] **5.5.2** Add edit and delete functionality for manual entries
- [ ] **5.5.3** Add confirmation dialog for delete actions
- [ ] **5.5.4** Show success/error toast notifications for all operations

### Story 5.6: Indexing Dashboard Page

- [ ] **5.6.1** Create `frontend/src/pages/IndexingPage.tsx`:
  - **Vault selector** — choose which vault to index (or "index all")
  - "Trigger Re-index" button with confirmation dialog
  - Current job status display per vault (status badge, progress, start time)
  - History table of past indexing jobs (**filterable by vault**)
- [ ] **5.6.2** Add auto-refresh (polling every 5s) when a job is running
- [ ] **5.6.3** Disable trigger button for a vault while its indexing job is running (other vaults remain triggerable)

---

## Phase 6 — Integration, Polish & Hardening

### Story 6.1: End-to-End Integration Testing

- [ ] **6.1.1** Write a docker-compose based integration test:
  - Start all services
  - Verify default vault (Backbase.io) is seeded
  - **Register a second test vault** via the API
  - Trigger indexing for both vaults
  - Wait for completion
  - Run a **cross-vault search** query and verify results from both vaults
  - Run a **single-vault search** and verify results are scoped correctly
- [ ] **6.1.2** Add `scripts/test-e2e.sh` for running the integration test
- [ ] **6.1.3** Test with Podman Compose and verify compatibility

### Story 6.2: Error Handling & Logging

- [ ] **6.2.1** Add structured logging (JSON) with `structlog` or `python-json-logger` across all backend services
- [ ] **6.2.2** Add global exception handler in FastAPI returning consistent error responses
- [ ] **6.2.3** Add request ID middleware for tracing
- [ ] **6.2.4** Add frontend error boundary component

### Story 6.3: Configuration & Documentation

- [ ] **6.3.1** Finalise `.env.example` with all platform-level variables documented inline (vault-specific config is in the DB / `seed_vaults.json`)
- [ ] **6.3.2** Create `README.md`:
  - Quick start (3 commands)
  - Architecture diagram (multi-vault)
  - **How to add a new vault** (API example + UI walkthrough)
  - Environment variables reference (platform-level)
  - `seed_vaults.json` format reference
  - MCP client configuration
  - API endpoints summary
- [ ] **6.3.3** Add `scripts/reset-db.sh` — drop and recreate database
- [ ] **6.3.4** Add `scripts/reindex.sh` — trigger reindex via API (**accepts optional vault name argument**)

### Story 6.4: Performance Optimisation

- [ ] **6.4.1** Add pgVector HNSW index on `embedding` column for faster similarity search
- [ ] **6.4.2** Add database connection pooling configuration
- [ ] **6.4.3** Add batch embedding (process up to 2048 texts per OpenAI API call, chunked internally)
- [ ] **6.4.4** Add API response caching for frequently searched queries (TTL-based)
- [ ] **6.4.5** Frontend: add search result caching and optimistic UI updates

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
```

**Key multi-vault dependency**: The `Vault` entity and `vaults` table (Phase 1, Story 1.3) must be in place before any other phase, since `documents` and `indexing_jobs` both carry a `vault_id` foreign key.

**Estimated effort per story**: Each story (1.1, 1.2, 2.1, etc.) is scoped to fit within a single AI LLM context window (~8K–16K tokens of generated code). Sub-steps within a story can be implemented sequentially in one session.
