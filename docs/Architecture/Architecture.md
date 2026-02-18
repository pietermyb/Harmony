# Knowledge Vault — Solution Architecture

## 1. Guiding Principles

| Principle | Rationale |
|---|---|
| **Clean / Onion Architecture** | Domain logic has zero knowledge of frameworks, databases, or transport. Dependencies point inward. |
| **Dependency Inversion** | Every service depends on abstractions (protocols / interfaces), never concrete implementations. |
| **Single Responsibility** | Each module, class, and container owns exactly one reason to change. |
| **Multi-Vault by Design** | Every data path is scoped to a Vault. Backbase.io is one vault; additional vaults (internal wikis, Confluence exports, API specs, etc.) can be registered at runtime without code changes. |
| **12-Factor App** | Config from environment, stateless processes, disposable containers, dev/prod parity. |
| **Explicit over Implicit** | No magic globals; all dependencies are injected via FastAPI's `Depends()` and constructor args. |

---

## 2. High-Level System View

The platform manages one or more **Vaults** — independent knowledge sources that are indexed, searched, and administered separately (or together, via cross-vault search). Backbase.io documentation is the first vault; additional vaults (e.g., internal wikis, Confluence spaces, API specifications, runbooks) are added through the API or UI at any time.

```
                        ┌─────────────────────────────────────────────────┐
                        │              Docker / Podman Network            │
                        │                                                 │
  ┌────────────┐        │  ┌────────────┐    ┌───────────┐               │
  │            │  :3000  │  │            │    │           │               │
  │  Browser   │────────▶│  │  frontend  │    │  backend  │──────────┐   │
  │            │         │  │  (nginx)   │───▶│  (uvicorn)│          │   │
  └────────────┘        │  └────────────┘    └─────┬─────┘          │   │
                        │                          │                │   │
  ┌────────────┐        │                     :8000│           :5432│   │
  │ MCP Client │────────│──── /mcp ────────────────┘                │   │
  │ (Cursor,   │        │                                           ▼   │
  │  Claude)   │        │                                    ┌──────────┐│
  └────────────┘        │                                    │PostgreSQL││
                        │                                    │+ pgVector││
                        │                                    └──────────┘│
                        │                                                 │
                        │       Volumes                                   │
                        │       ├── pgdata      (database persistence)    │
                        │       └── repo-cache  (cloned repos per vault)  │
                        └─────────────────────────────────────────────────┘
```

### Multi-Vault Concept

```
                          ┌──────────────────────────┐
                          │     Knowledge Vault       │
                          │       Platform            │
                          └──────────┬───────────────┘
                                     │
              ┌──────────────────────┼──────────────────────┐
              │                      │                      │
     ┌────────▼────────┐   ┌────────▼────────┐   ┌────────▼────────┐
     │ Vault:           │   │ Vault:           │   │ Vault:           │
     │ backbase-io      │   │ internal-wiki    │   │ api-specs        │
     │                  │   │                  │   │                  │
     │ type: git        │   │ type: git        │   │ type: git        │
     │ format: asciidoc │   │ format: markdown │   │ format: openapi  │
     │ repo: docs.git   │   │ repo: wiki.git   │   │ repo: specs.git  │
     └─────────────────┘   └─────────────────┘   └─────────────────┘
```

Each vault is an independent, configurable knowledge source with its own:
- **Source** (git repository URL, branch, credentials)
- **Processing rules** (file extensions, exclusion patterns, version-aware filtering)
- **Metadata extraction** strategy (path-based, frontmatter-based, or custom)
- **Indexing schedule** and state (last commit SHA, job history)

### Container Responsibilities

| Container | Image Base | Port | Role |
|---|---|---|---|
| `db` | `pgvector/pgvector:pg16` | 5432 | Persistent vector store & relational data |
| `backend` | `python:3.12-slim` | 8000 | API, MCP server, background workers |
| `frontend` | `node:20-alpine` → `nginx:alpine` | 3000 | Static SPA served by nginx, proxied API calls |

---

## 3. Backend — Clean / Onion Architecture

The backend follows a strict layered model. Each ring may only depend on the rings inside it — never outward.

```
┌─────────────────────────────────────────────────────────────┐
│                     Infrastructure Ring                      │
│  Dockerfiles, docker-compose, uvicorn, environment config    │
│                                                              │
│  ┌────────────────────────────────────────────────────────┐  │
│  │                   Adapters Ring                         │  │
│  │  FastAPI routes, SQLAlchemy repos, Docling adapter,     │  │
│  │  OpenAI embeddings adapter, git subprocess adapter,     │  │
│  │  MCP server mount                                       │  │
│  │                                                         │  │
│  │  ┌──────────────────────────────────────────────────┐   │  │
│  │  │               Application Ring                    │   │  │
│  │  │  Use cases / service orchestrators:               │   │  │
│  │  │  SearchService, IndexingService,                  │   │  │
│  │  │  KnowledgeService, DocumentService                │   │  │
│  │  │                                                   │   │  │
│  │  │  ┌────────────────────────────────────────────┐   │   │  │
│  │  │  │            Domain Ring (core)               │   │   │  │
│  │  │  │  Entities: Document, IndexingJob            │   │   │  │
│  │  │  │  Value Objects: Chunk, Embedding, Score     │   │   │  │
│  │  │  │  Protocols: DocumentRepo, EmbeddingPort,    │   │   │  │
│  │  │  │            GitPort, DocProcessorPort        │   │   │  │
│  │  │  │  Exceptions: domain-specific errors         │   │   │  │
│  │  │  └────────────────────────────────────────────┘   │   │  │
│  │  └──────────────────────────────────────────────────┘   │  │
│  └────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

### 3.1 Directory Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                     # FastAPI app factory, lifespan, middleware
│   ├── config.py                   # pydantic-settings: Settings class
│   │
│   ├── domain/                     # ── DOMAIN RING (pure Python, no deps) ──
│   │   ├── __init__.py
│   │   ├── entities.py             # Document, IndexingJob dataclasses
│   │   ├── value_objects.py        # Chunk, EmbeddingVector, SearchScore
│   │   ├── protocols.py            # Protocol classes (interfaces)
│   │   └── exceptions.py           # DomainError, DocumentNotFound, etc.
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
│   │   │   ├── models.py           # SQLAlchemy ORM models (table mapping)
│   │   │   └── document_repo.py    # DocumentRepository implements Protocol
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
│   │   ├── dependencies.py         # Depends() factories for injecting services
│   │   ├── health.py               # GET  /api/health
│   │   ├── vaults.py               # CRUD /api/vaults (vault registry)
│   │   ├── search.py               # POST /api/search, GET /api/search/suggest
│   │   ├── documents.py            # CRUD /api/documents
│   │   ├── knowledge.py            # CRUD /api/knowledge
│   │   └── indexing.py             # POST /api/vaults/{id}/index, GET /api/indexing/status
│   │
│   └── workers/                    # ── Background task runners ──
│       ├── __init__.py
│       └── indexing_worker.py      # asyncio task wrapping IndexingService
│
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   ├── application/
│   │   └── adapters/
│   └── integration/
│       ├── conftest.py             # test DB, fixtures
│       └── test_indexing_pipeline.py
│
├── alembic/                        # optional: DB migrations
│   └── versions/
├── alembic.ini
├── requirements.txt
├── pyproject.toml
└── Dockerfile
```

### 3.2 Domain Ring — Entities & Protocols

The domain ring is **pure Python** with zero third-party imports. It defines what the system *is*.

```python
# domain/entities.py

@dataclass
class Vault:
    """A distinct knowledge source — the top-level organisational unit."""
    id: UUID
    name: str                         # e.g. "backbase-io", "internal-wiki"
    description: str
    source_type: VaultSourceType      # enum: GIT, LOCAL, MANUAL
    repo_url: str | None              # git clone URL (None for MANUAL vaults)
    branch: str                       # default "main"
    file_extensions: list[str]        # e.g. [".adoc"], [".md", ".mdx"]
    exclude_patterns: list[str]       # glob patterns to skip
    version_aware: bool               # enable per-product version filtering
    metadata_extraction: str          # strategy key: "path_based", "frontmatter", "none"
    enabled: bool                     # can be disabled without deletion
    created_at: datetime
    updated_at: datetime

@dataclass
class Document:
    id: UUID
    vault_id: UUID                    # FK → Vault
    source_repo: str
    file_path: str
    title: str
    content: str
    chunk_index: int
    metadata: dict
    embedding: list[float]
    created_at: datetime
    updated_at: datetime

@dataclass
class IndexingJob:
    id: UUID
    vault_id: UUID                    # FK → Vault
    status: IndexingStatus            # enum: PENDING, RUNNING, COMPLETED, FAILED
    started_at: datetime | None
    completed_at: datetime | None
    documents_processed: int
    error_message: str | None
```

```python
# domain/protocols.py

class VaultRepository(Protocol):
    async def create(self, vault: Vault) -> Vault: ...
    async def find_by_id(self, vault_id: UUID) -> Vault | None: ...
    async def find_by_name(self, name: str) -> Vault | None: ...
    async def list_all(self, enabled_only: bool = True) -> list[Vault]: ...
    async def update(self, vault: Vault) -> Vault: ...
    async def delete(self, vault_id: UUID) -> None: ...

class DocumentRepository(Protocol):
    async def save_batch(self, documents: list[Document]) -> None: ...
    async def find_by_id(self, doc_id: UUID) -> Document | None: ...
    async def semantic_search(
        self, vector: list[float], top_k: int,
        vault_ids: list[UUID] | None = None,     # None = search all vaults
    ) -> list[tuple[Document, float]]: ...
    async def delete_by_file_path(self, file_path: str, vault_id: UUID) -> int: ...
    async def delete_by_vault(self, vault_id: UUID) -> int: ...
    async def list_paginated(self, offset: int, limit: int, vault_id: UUID | None = None) -> list[Document]: ...

class EmbeddingPort(Protocol):
    def embed_text(self, text: str) -> list[float]: ...
    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...

class DocProcessorPort(Protocol):
    def process_file(self, file_path: Path) -> list[Chunk]: ...

class GitPort(Protocol):
    async def clone_or_pull(self, repo_url: str, target: Path, branch: str = "main") -> str: ...
    async def list_files(self, target: Path, extensions: list[str]) -> list[Path]: ...
```

### 3.3 Application Ring — Use Cases

Each service class receives its dependencies via constructor injection. The application ring imports only from `domain/`. All data operations are scoped to one or more **Vaults**.

```python
# application/vault_service.py
class VaultService:
    """CRUD for vault definitions — the registry of knowledge sources."""
    def __init__(self, vault_repo: VaultRepository):
        self._vault_repo = vault_repo

    async def register_vault(self, vault: Vault) -> Vault: ...
    async def get_vault(self, vault_id: UUID) -> Vault: ...
    async def list_vaults(self, enabled_only: bool = True) -> list[Vault]: ...
    async def update_vault(self, vault_id: UUID, **updates) -> Vault: ...
    async def disable_vault(self, vault_id: UUID) -> None: ...
    async def delete_vault(self, vault_id: UUID) -> None: ...
```

```python
# application/search_service.py
class SearchService:
    def __init__(self, repo: DocumentRepository, embedder: EmbeddingPort):
        self._repo = repo
        self._embedder = embedder

    async def search(
        self, query: str, top_k: int = 10,
        vault_ids: list[UUID] | None = None,   # None = search all enabled vaults
    ) -> list[SearchResult]:
        vector = self._embedder.embed_text(query)
        results = await self._repo.semantic_search(vector, top_k, vault_ids=vault_ids)
        return [SearchResult(doc=doc, score=score) for doc, score in results]
```

```python
# application/indexing_service.py
class IndexingService:
    def __init__(
        self,
        git: GitPort,
        processor: DocProcessorPort,
        embedder: EmbeddingPort,
        repo: DocumentRepository,
        vault_repo: VaultRepository,
    ):
        self._git = git
        self._processor = processor
        self._embedder = embedder
        self._repo = repo
        self._vault_repo = vault_repo

    async def run_full_index(self, vault_id: UUID) -> IndexingJob:
        vault = await self._vault_repo.find_by_id(vault_id)
        cache_dir = Path(REPO_CACHE_DIR) / vault.name
        commit_sha = await self._git.clone_or_pull(vault.repo_url, cache_dir, vault.branch)
        files = await self._git.list_files(cache_dir, vault.file_extensions)
        for file_path in files:
            chunks = self._processor.process_file(file_path)
            texts = [c.text for c in chunks]
            embeddings = self._embedder.embed_batch(texts)
            documents = [
                self._to_document(c, e, file_path, vault)
                for c, e in zip(chunks, embeddings)
            ]
            await self._repo.save_batch(documents)
        ...
```

### 3.4 Adapters Ring — Concrete Implementations

Adapters implement the domain protocols and are the only layer that touches third-party libraries.

| Adapter | Implements | External Dependency |
|---|---|---|
| `DocumentRepositoryPG` | `DocumentRepository` | SQLAlchemy + asyncpg + pgvector |
| `AzureOpenAIEmbedder` | `EmbeddingPort` | openai Python SDK (`AzureOpenAI` client) via BackbaseGPT Model Proxy |
| `DoclingProcessor` | `DocProcessorPort` | docling, docling-core |
| `GitClient` | `GitPort` | asyncio subprocess (git CLI) |

> **Embedding provider**: Azure OpenAI via **BackbaseGPT Model Proxy** (`https://oai.stg.azure.backbase.eu`). Available deployments: `text-embedding-3-small` (1536-dim, default), `text-embedding-ada-002` (1536-dim). The adapter uses the `AzureOpenAI` client from the `openai` Python SDK — not direct OpenAI.

### 3.5 API Layer — Thin Transport

Routes are deliberately thin. They parse HTTP, resolve dependencies, call the application layer, and serialize the response. No business logic lives here.

```python
# api/vaults.py — vault registry management
router = APIRouter(prefix="/api/vaults", tags=["vaults"])

@router.get("", response_model=list[VaultResponse])
async def list_vaults(service: VaultService = Depends(get_vault_service)): ...

@router.post("", response_model=VaultResponse, status_code=201)
async def create_vault(body: CreateVaultRequest, service: VaultService = Depends(get_vault_service)): ...

@router.get("/{vault_id}", response_model=VaultResponse)
async def get_vault(vault_id: UUID, service: VaultService = Depends(get_vault_service)): ...

@router.put("/{vault_id}", response_model=VaultResponse)
async def update_vault(vault_id: UUID, body: UpdateVaultRequest, ...): ...

@router.delete("/{vault_id}", status_code=204)
async def delete_vault(vault_id: UUID, ...): ...

@router.post("/{vault_id}/index", response_model=IndexingJobResponse)
async def trigger_index(vault_id: UUID, ...): ...
```

```python
# api/search.py — search accepts optional vault scoping
router = APIRouter(prefix="/api/search", tags=["search"])

@router.post("", response_model=SearchResponse)
async def search(
    body: SearchRequest,    # includes optional vault_ids: list[UUID] | None
    service: SearchService = Depends(get_search_service),
):
    results = await service.search(body.query, body.top_k, vault_ids=body.vault_ids)
    return SearchResponse(results=results)
```

### 3.6 Dependency Injection Wiring

All wiring happens in `api/dependencies.py`. This is the **composition root** — the single place where concrete adapters are bound to abstract protocols.

```python
# api/dependencies.py
from functools import lru_cache

@lru_cache
def get_settings() -> Settings:
    return Settings()

async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session

def get_vault_repo(session: AsyncSession = Depends(get_db_session)) -> VaultRepository:
    return VaultRepositoryPG(session)

def get_document_repo(session: AsyncSession = Depends(get_db_session)) -> DocumentRepository:
    return DocumentRepositoryPG(session)

def get_embedder(settings: Settings = Depends(get_settings)) -> EmbeddingPort:
    return AzureOpenAIEmbedder(
        endpoint=settings.AZURE_OPENAI_ENDPOINT,
        api_key=settings.AZURE_OPENAI_API_KEY,
        api_version=settings.AZURE_OPENAI_API_VERSION,
        deployment=settings.EMBEDDING_DEPLOYMENT,
    )

def get_vault_service(
    vault_repo: VaultRepository = Depends(get_vault_repo),
) -> VaultService:
    return VaultService(vault_repo)

def get_search_service(
    repo: DocumentRepository = Depends(get_document_repo),
    embedder: EmbeddingPort = Depends(get_embedder),
) -> SearchService:
    return SearchService(repo, embedder)

def get_indexing_service(
    git: GitPort = Depends(get_git_client),
    processor: DocProcessorPort = Depends(get_processor),
    embedder: EmbeddingPort = Depends(get_embedder),
    repo: DocumentRepository = Depends(get_document_repo),
    vault_repo: VaultRepository = Depends(get_vault_repo),
) -> IndexingService:
    return IndexingService(git, processor, embedder, repo, vault_repo)
```

---

## 4. Data Architecture

### 4.1 Database Schema

```
┌──────────────────────────────────────────────────────────────┐
│                     PostgreSQL + pgVector                      │
│                                                                │
│  ┌──────────────────────────────────────────────────────┐     │
│  │ vaults                                                │     │
│  │──────────────────────────────────────────────────────│     │
│  │ id                  UUID         PK                    │     │
│  │ name                TEXT         UNIQUE NOT NULL        │     │
│  │ description         TEXT         NOT NULL               │     │
│  │ source_type         TEXT         NOT NULL               │     │
│  │   -- enum: 'git', 'local', 'manual'                    │     │
│  │ repo_url            TEXT                                │     │
│  │ branch              TEXT         DEFAULT 'main'         │     │
│  │ file_extensions     TEXT[]       DEFAULT '{".adoc"}'    │     │
│  │ exclude_patterns    TEXT[]       DEFAULT '{}'           │     │
│  │ version_aware       BOOLEAN      DEFAULT false          │     │
│  │ metadata_extraction TEXT         DEFAULT 'none'         │     │
│  │   -- strategy: 'path_based', 'frontmatter', 'none'    │     │
│  │ enabled             BOOLEAN      DEFAULT true           │     │
│  │ created_at          TIMESTAMPTZ  DEFAULT now()          │     │
│  │ updated_at          TIMESTAMPTZ  DEFAULT now()          │     │
│  └──────────────────────────────────────────────────────┘     │
│                        │ 1                                     │
│                        │                                       │
│              ┌─────────┴─────────┐                             │
│              │ *                 │ *                            │
│  ┌───────────▼──────────────────────────────────────────┐     │
│  │ documents                                             │     │
│  │──────────────────────────────────────────────────────│     │
│  │ id            UUID         PK                         │     │
│  │ vault_id      UUID         FK → vaults(id) NOT NULL   │     │
│  │ source_repo   TEXT         NOT NULL                   │     │
│  │ file_path     TEXT         NOT NULL                   │     │
│  │ title         TEXT         NOT NULL                   │     │
│  │ content       TEXT         NOT NULL                   │     │
│  │ chunk_index   INTEGER      NOT NULL                   │     │
│  │ product       TEXT                                    │     │
│  │ version       TEXT                                    │     │
│  │ capability    TEXT                                    │     │
│  │ platform      TEXT                                    │     │
│  │ content_type  TEXT                                    │     │
│  │ metadata      JSONB        DEFAULT '{}'               │     │
│  │ embedding     VECTOR(1536) NOT NULL                   │     │
│  │ created_at    TIMESTAMPTZ  DEFAULT now()              │     │
│  │ updated_at    TIMESTAMPTZ  DEFAULT now()              │     │
│  └──────────────────────────────────────────────────────┘     │
│              │                                                 │
│  Indexes:    ├── UNIQUE (vault_id, file_path, chunk_index)   │
│              ├── HNSW  (embedding vector_cosine_ops)          │
│              ├── BTREE (vault_id)                             │
│              ├── BTREE (product)                              │
│              ├── BTREE (capability)                           │
│              ├── BTREE (platform)                             │
│              ├── BTREE (content_type)                         │
│              └── GIN   (metadata)                             │
│                                                                │
│  ┌───────────▼──────────────────────────────────────────┐     │
│  │ indexing_jobs                                         │     │
│  │──────────────────────────────────────────────────────│     │
│  │ id                  UUID         PK                   │     │
│  │ vault_id            UUID         FK → vaults(id)      │     │
│  │ status              TEXT         NOT NULL              │     │
│  │ commit_sha          TEXT                               │     │
│  │ started_at          TIMESTAMPTZ                        │     │
│  │ completed_at        TIMESTAMPTZ                        │     │
│  │ documents_processed INTEGER      DEFAULT 0             │     │
│  │ files_total         INTEGER      DEFAULT 0             │     │
│  │ error_message       TEXT                               │     │
│  └──────────────────────────────────────────────────────┘     │
└──────────────────────────────────────────────────────────────┘
```

### 4.2 Vector Search Strategy

```
Query: "How do I configure identity?"  +  vault_ids: [<backbase-io-uuid>] (optional)
  │
  ▼
EmbeddingPort.embed_text(query)  →  [0.12, -0.34, ..., 0.07]  (1536-dim via OpenAI)
  │
  ▼
SQL:
  SELECT d.id, d.title, d.content, d.file_path, d.metadata,
         v.name AS vault_name,
         1 - (d.embedding <=> $1) AS score
  FROM   documents d
  JOIN   vaults v ON v.id = d.vault_id
  WHERE  ($2::uuid[] IS NULL OR d.vault_id = ANY($2))   -- vault scope (NULL = all)
  AND    v.enabled = true
  ORDER  BY d.embedding <=> $1                            -- cosine distance
  LIMIT  $3
  │
  ▼
Ranked results returned to caller (with vault context)
```

The HNSW index provides approximate nearest neighbour search with sub-linear query time, suitable for up to millions of vectors. Cross-vault search is the default; clients can narrow to specific vaults via `vault_ids`.

---

## 5. Document Processing Pipeline

Each indexing run is scoped to a single **Vault**. The vault definition provides the repo URL, branch, file extensions, exclusion patterns, and metadata extraction strategy.

```
 ┌──────────┐  ┌──────────┐  ┌─────────────┐  ┌─────────────┐  ┌────────────┐  ┌────────────┐  ┌──────────┐
 │  Vault   │─▶│  GitPort  │─▶│  File       │─▶│ DocProcessor│─▶│  Chunker   │─▶│  Embedder  │─▶│  DB Repo │
 │ Registry │  │ clone/pull│  │  Discovery  │  │  (Docling)  │  │ (Hybrid)   │  │  (OpenAI)  │  │ save_batch│
 └──────────┘  └──────────┘  └─────────────┘  └─────────────┘  └────────────┘  └────────────┘  └──────────┘
       │              │              │                │                │                │              │
  vault.repo_url git clone/pull version-aware  file → Docling  HybridChunker   embed_batch()  bulk INSERT
  vault.branch   to per-vault   filtering per  DocumentConvert  token-aware      1536-dim       w/ vault_id
  vault.extensions cache dir    vault config   (format-aware)   → Chunk[]        via OpenAI     + ON CONFLICT
                                                                                                upsert
```

### Processing Rules

These are **per-vault configurable** — each vault defines its own file extensions, exclusion patterns, and metadata strategy. The defaults below describe the **Backbase.io vault**:

- **Primary format**: AsciiDoc (`.adoc`) — the Backbase.io repo contains ~34,300 `.adoc` files
- **Version filtering**: Only the latest version per product is indexed (enabled when `vault.version_aware = true`)
- **File exclusion**: Driven by `vault.exclude_patterns` — Backbase.io defaults: `_config.adoc`, `_navigation.adoc`, `images/`, `archive/`, `.vale/`, `dependency-component-versions/`
- **Metadata extraction**: Driven by `vault.metadata_extraction` strategy — Backbase.io uses `path_based`: parse `product`, `version`, `capability`, `platform`, `content_type` from file path (`{product}/{version}/{capability}/{platform}/{file}`). Other vaults may use `frontmatter` (YAML front matter) or `none`.
- **AsciiDoc handling**: If Docling lacks native `.adoc` support, pre-convert to HTML via `asciidoctor` before processing
- **`include::` directives**: Resolve relative includes from `partials/` or process files standalone with graceful fallback
- **Chunk sizing**: HybridChunker with max 512 tokens (aligned to embedding model tokenizer)
- **Deduplication**: `ON CONFLICT (vault_id, file_path, chunk_index) DO UPDATE` — re-indexing overwrites stale chunks
- **Stale cleanup**: After indexing a vault, delete chunks for file paths no longer present in that vault's repo or for superseded versions
- **Error isolation**: A single file failure is logged and skipped; it does not abort the pipeline

---

## 6. MCP Server Architecture

```
┌──────────────────────────────────────────────────────────────┐
│                    FastAPI Application                         │
│                                                               │
│   /api/*  ─── standard REST routes                            │
│                                                               │
│   /mcp    ─── FastApiMCP (streamable-http)                    │
│            │                                                  │
│            ├── search_knowledge(query, top_k, vault_names?)   │
│            ├── get_document(document_id)                       │
│            ├── list_vaults()                                   │
│            ├── list_sources(vault_name?)                       │
│            └── get_indexing_status(vault_name?)                │
│                                                               │
│   Tools reuse the same Application Services                   │
│   as the REST API — no logic duplication.                      │
└──────────────────────────────────────────────────────────────┘
```

MCP tools are thin wrappers that call the same `VaultService`, `SearchService`, `DocumentService`, and `IndexingService` used by the REST routes. This guarantees behavioural parity between the API and MCP interfaces. All search tools default to cross-vault search; callers can narrow scope by passing `vault_names`.

---

## 7. Frontend Architecture

### 7.1 Component Hierarchy

```
<App>
 └── <BrowserRouter>
      └── <Layout>                         # sidebar nav + top bar + vault selector
           ├── <VaultsPage>                # route: /vaults
           │    ├── <VaultCard>[]          # list registered vaults with status
           │    ├── <CreateVaultDialog>    # register a new vault
           │    └── <VaultDetailPanel>     # edit vault settings, trigger index
           │
           ├── <SearchPage>                # route: /
           │    ├── <VaultScopeSelector>   # choose: all vaults, or specific vault(s)
           │    ├── <SearchBar>
           │    ├── <FilterPanel>
           │    └── <SearchResultCard>[]   # results include vault badge
           │
           ├── <DocumentsPage>             # route: /documents
           │    ├── <VaultFilter>          # filter by vault
           │    ├── <StatsBar>
           │    ├── <DocumentTable>
           │    └── <DocumentDetail>
           │
           ├── <KnowledgePage>             # route: /knowledge
           │    ├── <KnowledgeForm>        # vault selector for manual entries
           │    ├── <KnowledgeList>
           │    └── <ConfirmDialog>
           │
           └── <IndexingPage>              # route: /indexing
                ├── <VaultSelector>        # pick vault to index
                ├── <TriggerButton>
                ├── <JobStatusBadge>
                └── <JobHistoryTable>      # filterable by vault
```

### 7.2 State & Data Flow

```
                    ┌────────────────┐
   User Action ───▶│  React State   │
                    │  (useState /   │
                    │   useReducer)  │
                    └───────┬────────┘
                            │
                    ┌───────▼────────┐
                    │  Custom Hooks  │    useSearch(), useDocuments(),
                    │                │    useKnowledge(), useIndexing()
                    └───────┬────────┘
                            │
                    ┌───────▼────────┐
                    │  API Client    │    fetch() wrapper with base URL,
                    │  (api/client)  │    error handling, auth headers
                    └───────┬────────┘
                            │
                    ┌───────▼────────┐
                    │  FastAPI       │
                    │  Backend :8000 │
                    └────────────────┘
```

### 7.3 Standards

| Concern | Approach |
|---|---|
| Styling | TailwindCSS utility classes, no CSS-in-JS |
| HTTP | `fetch` with typed wrapper (no Axios needed) |
| Routing | React Router v7 |
| Forms | Controlled components, inline validation |
| Error handling | Error boundary at `<Layout>`, toast for operational errors |
| Build | Vite, TypeScript strict mode |
| Production serve | Multi-stage Docker build → nginx serving static assets |

---

## 8. Container & Deployment Architecture

### 8.1 Docker Compose Topology

```yaml
# Logical service graph
services:
  db:
    image: pgvector/pgvector:pg16
    volumes: [pgdata:/var/lib/postgresql/data]
    healthcheck: pg_isready

  backend:
    build: docker/Dockerfile.backend
    depends_on: { db: { condition: service_healthy } }
    volumes: [repo-cache:/data/repo-cache]
    environment: [from .env]

  frontend:
    build: docker/Dockerfile.frontend
    depends_on: [backend]
    ports: ["3000:80"]
```

### 8.2 Dockerfile Standards

**Backend (multi-stage)**
```
Stage 1 — builder:
  python:3.12-slim
  install build deps (gcc, libpq-dev, git)
  pip install --no-cache-dir -r requirements.txt

Stage 2 — runtime:
  python:3.12-slim
  install runtime deps only (libpq5, git)
  COPY --from=builder site-packages
  COPY app/ app/
  non-root user (uid 1000)
  CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Frontend (multi-stage)**
```
Stage 1 — build:
  node:20-alpine
  npm ci
  npm run build

Stage 2 — serve:
  nginx:alpine
  COPY --from=build dist/ /usr/share/nginx/html
  COPY nginx.conf
  non-root nginx user
```

### 8.3 Podman Compatibility

- No `docker` CLI-specific features in compose file
- No `platform:` directives (Podman handles natively)
- Named volumes instead of bind mounts where possible
- `podman-compose up --build` tested as first-class citizen

---

## 9. Security Considerations

| Area | Measure |
|---|---|
| Container runtime | Non-root users in all containers |
| Secrets | All credentials (`OPENAI_API_KEY`, DB password) via environment variables, never in images |
| CORS | Restricted to frontend origin in production |
| Input validation | Pydantic models validate all API inputs |
| SQL injection | SQLAlchemy parameterised queries only |
| Git access | SSH key or token mounted as read-only secret |
| Network | Only `frontend` port exposed; `backend` and `db` are internal |

---

## 10. Observability

```
┌─────────┐     ┌───────────────┐     ┌─────────────────┐
│ Request  │────▶│ Middleware:    │────▶│ structlog JSON  │
│          │     │ request_id,   │     │ → stdout        │
│          │     │ timing         │     │ (docker logs)   │
└─────────┘     └───────────────┘     └─────────────────┘

Health:   GET /api/health  →  { db: "ok", index: "idle", uptime: 3600 }
Metrics:  Indexing job table tracks throughput and failure rates
Tracing:  X-Request-ID header propagated through all log entries
```

---

## 11. Configuration Matrix

All configuration is externalised via environment variables loaded through `pydantic-settings`.

### 11.1 Platform-Level Settings

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://vault:vault@db:5432/knowledgevault` | Async DB connection |
| `AZURE_OPENAI_ENDPOINT` | `https://oai.stg.azure.backbase.eu` | BackbaseGPT Model Proxy endpoint (Azure OpenAI compatible) |
| `AZURE_OPENAI_API_KEY` | *(required)* | API key for the Azure OpenAI proxy |
| `AZURE_OPENAI_API_VERSION` | `2023-05-15` | Azure OpenAI API version |
| `EMBEDDING_DEPLOYMENT` | `text-embedding-3-small` | Azure deployment name (`text-embedding-3-small` or `text-embedding-ada-002`) |
| `EMBEDDING_DIM` | `1536` | Must match chosen deployment |
| `CHUNK_MAX_TOKENS` | `512` | HybridChunker token limit |
| `REPO_CACHE_DIR` | `/data/repo-cache` | Root mount point for cloned repos (each vault gets a subdirectory) |
| `AUTO_SEED_VAULTS` | `true` | Seed default vault(s) on first startup if the `vaults` table is empty |
| `CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed origins |
| `LOG_LEVEL` | `INFO` | Python log level |
| `LOG_FORMAT` | `json` | `json` or `console` |

### 11.2 Vault-Level Settings (per vault, stored in DB)

Individual vault configuration is managed through the API / UI, not environment variables. This allows vaults to be added at runtime without restarts.

| Field | Example (Backbase.io vault) | Description |
|---|---|---|
| `name` | `backbase-io` | Unique vault identifier |
| `source_type` | `git` | `git`, `local`, or `manual` |
| `repo_url` | `git@github.com:backbase-rnd/documentation.git` | Repository to clone |
| `branch` | `main` | Branch to track |
| `file_extensions` | `[".adoc"]` | File types to index |
| `exclude_patterns` | `["_config.adoc", "_navigation.adoc", "images/", ...]` | Patterns to skip |
| `version_aware` | `true` | Enable per-product version filtering |
| `metadata_extraction` | `path_based` | Strategy: `path_based`, `frontmatter`, `none` |

### 11.3 Default Vault Seed

On first startup (when `AUTO_SEED_VAULTS=true` and the `vaults` table is empty), the platform creates the **Backbase.io** vault with the settings above. Additional default vaults can be defined in a `seed_vaults.json` file mounted into the backend container.

---

## 12. Dependency Flow Diagram

This diagram confirms the onion rule: arrows always point inward.

```
  ┌─────────────────────────────────────────────────────────────────┐
  │                                                                 │
  │   docker-compose.yml   seed_vaults.json                         │
  │   Dockerfiles          nginx.conf                               │
  │                          INFRASTRUCTURE                          │
  │   ┌──────────────────────────────────────────────────────────┐  │
  │   │                                                          │  │
  │   │  api/vaults.py          adapters/persistence/            │  │
  │   │  api/search.py          adapters/docling/                │  │
  │   │  api/documents.py       adapters/embeddings/             │  │
  │   │  api/knowledge.py       adapters/git/                    │  │
  │   │  api/indexing.py        adapters/mcp/                    │  │
  │   │  api/dependencies.py                                     │  │
  │   │                                                          │  │
  │   │                      ADAPTERS                             │  │
  │   │   ┌───────────────────────────────────────────────────┐  │  │
  │   │   │                                                   │  │  │
  │   │   │  application/vault_service.py                     │  │  │
  │   │   │  application/search_service.py                    │  │  │
  │   │   │  application/indexing_service.py                  │  │  │
  │   │   │  application/knowledge_service.py                 │  │  │
  │   │   │  application/document_service.py                  │  │  │
  │   │   │                                                   │  │  │
  │   │   │               APPLICATION                          │  │  │
  │   │   │   ┌────────────────────────────────────────────┐  │  │  │
  │   │   │   │                                            │  │  │  │
  │   │   │   │  domain/entities.py  (Vault, Document, …)  │  │  │  │
  │   │   │   │  domain/value_objects.py                   │  │  │  │
  │   │   │   │  domain/protocols.py (VaultRepository, …)  │  │  │  │
  │   │   │   │  domain/exceptions.py                      │  │  │  │
  │   │   │   │                                            │  │  │  │
  │   │   │   │              DOMAIN (core)                  │  │  │  │
  │   │   │   └────────────────────────────────────────────┘  │  │  │
  │   │   └───────────────────────────────────────────────────┘  │  │
  │   └──────────────────────────────────────────────────────────┘  │
  └─────────────────────────────────────────────────────────────────┘

  Arrow rule:  INFRASTRUCTURE → ADAPTERS → APPLICATION → DOMAIN
               (outer depends on inner, never the reverse)
```
