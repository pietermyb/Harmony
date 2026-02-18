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

```mermaid
graph TB
    subgraph network["Docker / Podman Network"]
        subgraph volumes["Volumes"]
            pgdata["pgdata<br/>(database persistence)"]
            cache["repo-cache<br/>(cloned repos per vault)"]
        end
        
        frontend["frontend<br/>(nginx)"]
        backend["backend<br/>(uvicorn)<br/>:8000"]
        db[("PostgreSQL<br/>+ pgVector<br/>:5432")]
        
        frontend -->|proxy| backend
        backend --> db
    end
    
    browser["Browser"] -->|:3000| frontend
    mcp["MCP Client<br/>(Cursor, Claude)"] -->|/mcp| backend
    
    style network fill:#f0f0f0,stroke:#333,stroke-width:2px
    style volumes fill:#e8e8e8,stroke:#666,stroke-dasharray: 5 5
```

### Multi-Vault Concept

```mermaid
graph TD
    platform["Knowledge Vault Platform"]
    
    vault1["Vault: backbase-io<br/>━━━━━━━━━━━━━<br/>type: git<br/>format: asciidoc<br/>repo: docs.git"]
    vault2["Vault: internal-wiki<br/>━━━━━━━━━━━━━<br/>type: git<br/>format: markdown<br/>repo: wiki.git"]
    vault3["Vault: api-specs<br/>━━━━━━━━━━━━━<br/>type: git<br/>format: openapi<br/>repo: specs.git"]
    
    platform --> vault1
    platform --> vault2
    platform --> vault3
    
    style platform fill:#4a90e2,stroke:#2e5c8a,color:#fff
    style vault1 fill:#e8f4f8,stroke:#4a90e2
    style vault2 fill:#e8f4f8,stroke:#4a90e2
    style vault3 fill:#e8f4f8,stroke:#4a90e2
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

```mermaid
graph TB
    subgraph infra["Infrastructure Ring"]
        infraDesc["Dockerfiles, docker-compose, uvicorn, environment config"]
        
        subgraph adapters["Adapters Ring"]
            adaptersDesc["FastAPI routes, SQLAlchemy repos, Docling adapter,<br/>OpenAI embeddings adapter, git subprocess adapter,<br/>MCP server mount"]
            
            subgraph application["Application Ring"]
                appDesc["Use cases / service orchestrators:<br/>SearchService, IndexingService,<br/>KnowledgeService, DocumentService"]
                
                subgraph domain["Domain Ring (core)"]
                    domainDesc["Entities: Document, IndexingJob<br/>Value Objects: Chunk, Embedding, Score<br/>Protocols: DocumentRepo, EmbeddingPort,<br/>GitPort, DocProcessorPort<br/>Exceptions: domain-specific errors"]
                end
            end
        end
    end
    
    style infra fill:#f9f9f9,stroke:#333,stroke-width:3px
    style adapters fill:#e8f4f8,stroke:#4a90e2,stroke-width:2px
    style application fill:#d4edda,stroke:#28a745,stroke-width:2px
    style domain fill:#fff3cd,stroke:#ffc107,stroke-width:2px
    style infraDesc fill:none,stroke:none
    style adaptersDesc fill:none,stroke:none
    style appDesc fill:none,stroke:none
    style domainDesc fill:none,stroke:none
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

```mermaid
erDiagram
    vaults ||--o{ documents : "contains"
    vaults ||--o{ indexing_jobs : "tracks"
    
    vaults {
        UUID id PK
        TEXT name UK "UNIQUE NOT NULL"
        TEXT description "NOT NULL"
        TEXT source_type "enum: git, local, manual"
        TEXT repo_url
        TEXT branch "DEFAULT main"
        TEXT_ARRAY file_extensions "DEFAULT {.adoc}"
        TEXT_ARRAY exclude_patterns "DEFAULT {}"
        BOOLEAN version_aware "DEFAULT false"
        TEXT metadata_extraction "path_based, frontmatter, none"
        BOOLEAN enabled "DEFAULT true"
        TIMESTAMPTZ created_at "DEFAULT now()"
        TIMESTAMPTZ updated_at "DEFAULT now()"
    }
    
    documents {
        UUID id PK
        UUID vault_id FK "NOT NULL"
        TEXT source_repo "NOT NULL"
        TEXT file_path "NOT NULL"
        TEXT title "NOT NULL"
        TEXT content "NOT NULL"
        INTEGER chunk_index "NOT NULL"
        TEXT product
        TEXT version
        TEXT capability
        TEXT platform
        TEXT content_type
        JSONB metadata "DEFAULT {}"
        VECTOR_1536 embedding "NOT NULL"
        TIMESTAMPTZ created_at "DEFAULT now()"
        TIMESTAMPTZ updated_at "DEFAULT now()"
    }
    
    indexing_jobs {
        UUID id PK
        UUID vault_id FK
        TEXT status "PENDING, RUNNING, COMPLETED, FAILED"
        TEXT commit_sha
        TIMESTAMPTZ started_at
        TIMESTAMPTZ completed_at
        INTEGER documents_processed "DEFAULT 0"
        INTEGER files_total "DEFAULT 0"
        TEXT error_message
    }
```

**Indexes on documents:**
- UNIQUE (vault_id, file_path, chunk_index)
- HNSW (embedding vector_cosine_ops)
- BTREE (vault_id, product, capability, platform, content_type)
- GIN (metadata)

### 4.2 Vector Search Strategy

```mermaid
flowchart TD
    A["Query: 'How do I configure identity?'<br/>+ vault_ids: [&lt;backbase-io-uuid&gt;] (optional)"]
    B["EmbeddingPort.embed_text(query)"]
    C["Vector: [0.12, -0.34, ..., 0.07]<br/>(1536-dim via OpenAI)"]
    D["SQL Query:<br/>SELECT d.id, d.title, d.content, d.file_path, d.metadata,<br/>v.name AS vault_name,<br/>1 - (d.embedding &lt;=&gt; $1) AS score<br/>FROM documents d<br/>JOIN vaults v ON v.id = d.vault_id<br/>WHERE ($2::uuid[] IS NULL OR d.vault_id = ANY($2))<br/>AND v.enabled = true<br/>ORDER BY d.embedding &lt;=&gt; $1<br/>LIMIT $3"]
    E["Ranked results returned to caller<br/>(with vault context)"]
    
    A --> B
    B --> C
    C --> D
    D --> E
    
    style A fill:#e8f4f8,stroke:#4a90e2
    style C fill:#d4edda,stroke:#28a745
    style E fill:#d4edda,stroke:#28a745
```

The HNSW index provides approximate nearest neighbour search with sub-linear query time, suitable for up to millions of vectors. Cross-vault search is the default; clients can narrow to specific vaults via `vault_ids`.

---

## 5. Document Processing Pipeline

Each indexing run is scoped to a single **Vault**. The vault definition provides the repo URL, branch, file extensions, exclusion patterns, and metadata extraction strategy.

```mermaid
flowchart LR
    A["Vault Registry<br/>━━━━━━━━━<br/>vault.repo_url<br/>vault.branch<br/>vault.extensions"]
    B["GitPort<br/>━━━━━━━━━<br/>git clone/pull<br/>to per-vault<br/>cache dir"]
    C["File Discovery<br/>━━━━━━━━━<br/>version-aware<br/>filtering per<br/>vault config"]
    D["DocProcessor<br/>(Docling)<br/>━━━━━━━━━<br/>file → Docling<br/>DocumentConvert<br/>(format-aware)"]
    E["Chunker<br/>(Hybrid)<br/>━━━━━━━━━<br/>HybridChunker<br/>token-aware<br/>→ Chunk[]"]
    F["Embedder<br/>(OpenAI)<br/>━━━━━━━━━<br/>embed_batch()<br/>1536-dim<br/>via OpenAI"]
    G["DB Repo<br/>━━━━━━━━━<br/>bulk INSERT<br/>w/ vault_id<br/>+ ON CONFLICT<br/>upsert"]
    
    A --> B --> C --> D --> E --> F --> G
    
    style A fill:#e8f4f8,stroke:#4a90e2
    style G fill:#d4edda,stroke:#28a745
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

```mermaid
graph TB
    subgraph fastapi["FastAPI Application"]
        rest["/api/*<br/>━━━━━━━━━<br/>standard REST routes"]
        
        subgraph mcp["/mcp — FastApiMCP (streamable-http)"]
            tool1["search_knowledge(query, top_k, vault_names?)"]
            tool2["get_document(document_id)"]
            tool3["list_vaults()"]
            tool4["list_sources(vault_name?)"]
            tool5["get_indexing_status(vault_name?)"]
        end
        
        services["Application Services<br/>━━━━━━━━━<br/>VaultService, SearchService,<br/>DocumentService, IndexingService"]
        
        rest -.->|reuses| services
        mcp -.->|reuses| services
    end
    
    note["Tools reuse the same Application Services<br/>as the REST API — no logic duplication."]
    
    style fastapi fill:#f9f9f9,stroke:#333,stroke-width:2px
    style mcp fill:#e8f4f8,stroke:#4a90e2
    style services fill:#d4edda,stroke:#28a745
    style note fill:#fff3cd,stroke:#ffc107
```

MCP tools are thin wrappers that call the same `VaultService`, `SearchService`, `DocumentService`, and `IndexingService` used by the REST routes. This guarantees behavioural parity between the API and MCP interfaces. All search tools default to cross-vault search; callers can narrow scope by passing `vault_names`.

---

## 7. Frontend Architecture

### 7.1 Component Hierarchy

```mermaid
graph TB
    App["&lt;App&gt;"]
    Router["&lt;BrowserRouter&gt;"]
    Layout["&lt;Layout&gt;<br/>sidebar nav + top bar + vault selector"]
    
    VaultsPage["&lt;VaultsPage&gt;<br/>route: /vaults"]
    VaultCard["&lt;VaultCard&gt;[]<br/>list registered vaults"]
    CreateDialog["&lt;CreateVaultDialog&gt;<br/>register new vault"]
    DetailPanel["&lt;VaultDetailPanel&gt;<br/>edit settings, trigger index"]
    
    SearchPage["&lt;SearchPage&gt;<br/>route: /"]
    ScopeSelector["&lt;VaultScopeSelector&gt;<br/>choose vaults"]
    SearchBar["&lt;SearchBar&gt;"]
    FilterPanel["&lt;FilterPanel&gt;"]
    ResultCard["&lt;SearchResultCard&gt;[]<br/>with vault badge"]
    
    DocsPage["&lt;DocumentsPage&gt;<br/>route: /documents"]
    VaultFilter["&lt;VaultFilter&gt;"]
    StatsBar["&lt;StatsBar&gt;"]
    DocTable["&lt;DocumentTable&gt;"]
    DocDetail["&lt;DocumentDetail&gt;"]
    
    KnowPage["&lt;KnowledgePage&gt;<br/>route: /knowledge"]
    KnowForm["&lt;KnowledgeForm&gt;"]
    KnowList["&lt;KnowledgeList&gt;"]
    ConfirmDlg["&lt;ConfirmDialog&gt;"]
    
    IndexPage["&lt;IndexingPage&gt;<br/>route: /indexing"]
    VaultSel["&lt;VaultSelector&gt;"]
    TriggerBtn["&lt;TriggerButton&gt;"]
    JobBadge["&lt;JobStatusBadge&gt;"]
    JobTable["&lt;JobHistoryTable&gt;"]
    
    App --> Router --> Layout
    Layout --> VaultsPage & SearchPage & DocsPage & KnowPage & IndexPage
    VaultsPage --> VaultCard & CreateDialog & DetailPanel
    SearchPage --> ScopeSelector & SearchBar & FilterPanel & ResultCard
    DocsPage --> VaultFilter & StatsBar & DocTable & DocDetail
    KnowPage --> KnowForm & KnowList & ConfirmDlg
    IndexPage --> VaultSel & TriggerBtn & JobBadge & JobTable
    
    style App fill:#4a90e2,stroke:#2e5c8a,color:#fff
    style Layout fill:#e8f4f8,stroke:#4a90e2
```

### 7.2 State & Data Flow

```mermaid
flowchart TD
    A["User Action"]
    B["React State<br/>━━━━━━━━━<br/>useState /<br/>useReducer"]
    C["Custom Hooks<br/>━━━━━━━━━<br/>useSearch(), useDocuments(),<br/>useKnowledge(), useIndexing()"]
    D["API Client<br/>(api/client)<br/>━━━━━━━━━<br/>fetch() wrapper with base URL,<br/>error handling, auth headers"]
    E["FastAPI Backend<br/>:8000"]
    
    A --> B --> C --> D --> E
    
    style A fill:#e8f4f8,stroke:#4a90e2
    style B fill:#d4edda,stroke:#28a745
    style C fill:#fff3cd,stroke:#ffc107
    style E fill:#4a90e2,stroke:#2e5c8a,color:#fff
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

```mermaid
graph LR
    subgraph volumes["Volumes"]
        pgdata["pgdata"]
        cache["repo-cache"]
    end
    
    db["db<br/>━━━━━━━━━<br/>pgvector/pgvector:pg16<br/>healthcheck: pg_isready"]
    backend["backend<br/>━━━━━━━━━<br/>build: Dockerfile.backend<br/>env from .env"]
    frontend["frontend<br/>━━━━━━━━━<br/>build: Dockerfile.frontend<br/>ports: 3000:80"]
    
    db -.->|uses| pgdata
    backend -.->|uses| cache
    backend -->|depends_on<br/>service_healthy| db
    frontend -->|depends_on| backend
    
    style volumes fill:#e8e8e8,stroke:#666,stroke-dasharray: 5 5
    style db fill:#e8f4f8,stroke:#4a90e2
    style backend fill:#d4edda,stroke:#28a745
    style frontend fill:#fff3cd,stroke:#ffc107
```

**YAML:**
```yaml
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

```mermaid
flowchart LR
    A["Request"]
    B["Middleware<br/>━━━━━━━━━<br/>request_id<br/>timing"]
    C["structlog JSON<br/>→ stdout<br/>(docker logs)"]
    
    A --> B --> C
    
    style A fill:#e8f4f8,stroke:#4a90e2
    style B fill:#d4edda,stroke:#28a745
    style C fill:#fff3cd,stroke:#ffc107
```

**Observability Features:**
- **Health:** `GET /api/health` → `{ db: "ok", index: "idle", uptime: 3600 }`
- **Metrics:** Indexing job table tracks throughput and failure rates
- **Tracing:** X-Request-ID header propagated through all log entries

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

```mermaid
graph TB
    subgraph infra["INFRASTRUCTURE"]
        infraFiles["docker-compose.yml, Dockerfiles<br/>seed_vaults.json, nginx.conf"]
        
        subgraph adapters["ADAPTERS"]
            adaptersFiles["api/vaults.py, api/search.py, api/documents.py<br/>api/knowledge.py, api/indexing.py, api/dependencies.py<br/>adapters/persistence/, adapters/docling/<br/>adapters/embeddings/, adapters/git/, adapters/mcp/"]
            
            subgraph application["APPLICATION"]
                appFiles["application/vault_service.py<br/>application/search_service.py<br/>application/indexing_service.py<br/>application/knowledge_service.py<br/>application/document_service.py"]
                
                subgraph domain["DOMAIN (core)"]
                    domainFiles["domain/entities.py (Vault, Document, …)<br/>domain/value_objects.py<br/>domain/protocols.py (VaultRepository, …)<br/>domain/exceptions.py"]
                end
            end
        end
    end
    
    note["Arrow rule: INFRASTRUCTURE → ADAPTERS → APPLICATION → DOMAIN<br/>(outer depends on inner, never the reverse)"]
    
    style infra fill:#f9f9f9,stroke:#333,stroke-width:3px
    style adapters fill:#e8f4f8,stroke:#4a90e2,stroke-width:2px
    style application fill:#d4edda,stroke:#28a745,stroke-width:2px
    style domain fill:#fff3cd,stroke:#ffc107,stroke-width:2px
    style note fill:#ffebee,stroke:#c62828
    style infraFiles fill:none,stroke:none
    style adaptersFiles fill:none,stroke:none
    style appFiles fill:none,stroke:none
    style domainFiles fill:none,stroke:none
```
