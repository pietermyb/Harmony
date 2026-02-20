# Harmony — Dynamic AI-Driven Knowledge Graph

## Overview

**Replace the hardcoded Product/Capability/Platform classification** — originally designed for Backbase.io documentation — with a **dynamic, AI-driven tagging system**. During indexing the LLM extracts **topics, technologies, entities, and domains** from each document. The knowledge graph is then driven by these tags, using **tag co-occurrence** and shared concepts to form edges between documents.

This makes the graph meaningful for **any** content — CVs, REST APIs, markdown notes, code documentation — not just product-oriented docs.

---

## 1 — Dynamic Tagging Architecture

### System overview

```mermaid
flowchart TD
    subgraph indexing [Indexing Pipeline]
        DocChunk[Document Chunk] --> ClassifySvc[ClassificationService]
        ClassifySvc --> LLM[AI Provider]
        LLM --> Tags["Tags: topics, technologies, entities, domains"]
        ClassifySvc --> Heuristic[Heuristic Fallback]
        Heuristic --> Tags
    end

    subgraph storage [Storage]
        Tags --> TagTable[document_tags table]
        DocChunk --> DocTable[documents table]
    end

    subgraph graphApi [Graph API]
        TagTable --> CoOccurrence[Co-occurrence Engine]
        DocTable --> CoOccurrence
        CoOccurrence --> Nodes[Tag Nodes + Doc Nodes]
        CoOccurrence --> Edges[Shared-tag Edges]
    end

    subgraph frontend [Frontend]
        Nodes --> VisNetwork[vis-network Graph]
        Edges --> VisNetwork
    end
```

### Tag types

| Tag Type | Description | Example Values |
|---|---|---|
| `topic` | Subject, theme, or concept the document covers | "Authentication", "OAuth 2.0", "Fitness Tracking" |
| `technology` | Technologies, tools, frameworks, or languages mentioned | "Python", "PostgreSQL", "React", "Kubernetes" |
| `entity` | Named entities: organisations, products, people, frameworks | "Backbase", "AWS", "FastAPI" |
| `domain` | Business or knowledge domain | "Banking", "Healthcare", "DevOps", "Finance" |
| `content_type` | Type of content (replaces the old fixed column) | "guide", "api-reference", "tutorial", "overview" |

### Graph views

| View | Hub Nodes | Leaf Nodes | Edges | Description |
|---|---|---|---|---|
| `topic_map` (default) | topic tags | documents | doc → topic | Topics as hubs, documents as leaves |
| `technology_map` | technology tags | documents | doc → technology | Technologies as hubs |
| `concept_network` | all tags | — | tag ↔ tag (weighted) | Tags connected by co-occurrence; organic concept clusters |
| `vault_view` | vault nodes | tag nodes | vault → tags | High-level vault overview |
| `files` | folders | files | filesystem hierarchy | Keep existing file hierarchy view |

The **concept network** view is the most powerful — tags are nodes, edges connect tags that appear on the same documents, edge weight = number of shared documents:

```mermaid
graph LR
    Auth[Authentication] --- OAuth["OAuth 2.0"]
    Auth --- Security
    Auth --- FastAPI
    OAuth --- Security
    FastAPI --- Python
    FastAPI --- REST["REST API"]
    Python --- PostgreSQL
    REST --- OpenAPI
    Banking --- Auth
    Banking --- Payments
```

---

## 2 — Data Model

### New table: `document_tags`

```sql
CREATE TABLE document_tags (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    tag_type    VARCHAR(50) NOT NULL,   -- 'topic', 'technology', 'entity', 'domain', 'content_type'
    tag_value   VARCHAR(255) NOT NULL,
    confidence  FLOAT DEFAULT 0.5,
    source      VARCHAR(20) DEFAULT 'heuristic', -- 'llm' or 'heuristic'
    created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_document_tags_doc    ON document_tags (document_id);
CREATE INDEX idx_document_tags_type   ON document_tags (tag_type, tag_value);
CREATE UNIQUE INDEX uq_document_tag   ON document_tags (document_id, tag_type, tag_value);
```

### Backward compatibility

The existing `product`, `capability`, `platform`, `content_type` columns on `documents` are **kept** and populated from tags during indexing:

| Old Column | Populated From |
|---|---|
| `product` | first `entity` tag (or first `domain` tag) |
| `capability` | first `topic` tag |
| `platform` | first `technology` tag matching known platforms |
| `content_type` | first `content_type` tag |

This means search facets, filters, and any existing API consumers continue to work.

---

## 3 — AI Classification Prompt

### Current prompt (fixed fields)

Returns: `{ "product": "", "capability": "", "platform": "", "content_type": "" }`

### New prompt (dynamic tags)

```
Analyze this document and extract classification tags.
Return ONLY a JSON object with these fields:
- "topics": list of 1-5 subjects or themes (e.g. "Authentication", "Data Modelling")
- "technologies": list of 0-5 technologies, tools, or languages mentioned (e.g. "Python", "Kafka")
- "entities": list of 0-3 key named entities: organisations, products, frameworks (e.g. "AWS", "Backbase")
- "domain": a single business/knowledge domain (e.g. "Banking", "DevOps", "Fitness") or ""
- "content_type": one of "guide", "api-reference", "tutorial", "overview", "release-notes",
  "specification", "data", "presentation", "documentation", "cv", "other"

Document title: {title}
Content excerpt:
{content[:800]}

Respond with ONLY the JSON object:
```

Returns:
```json
{
  "topics": ["Authentication", "OAuth 2.0", "Security"],
  "technologies": ["Python", "FastAPI", "PostgreSQL"],
  "entities": ["Backbase", "AWS"],
  "domain": "Banking",
  "content_type": "api-reference"
}
```

### Heuristic fallback

When no AI provider is configured, the heuristic classifier still produces:

- `content_type` from file extension mapping (`.md` → `documentation`, `.pdf` → `document`)
- `content_type` from keyword matching in title ("api" → `api-reference`, "tutorial" → `tutorial`)
- `topic` from the document title (sanitised stem)

---

## Implementation Phases

---

### Phase 1 — Data Model & Repository

#### Story 1.1: DocumentTag model and migration

**New file: `backend/app/adapters/persistence/tag_models.py`**

- [x] **1.1.1** Create `DocumentTagModel` with columns: `id` (UUID PK), `document_id` (UUID FK → documents.id ON DELETE CASCADE), `tag_type` (VARCHAR 50), `tag_value` (VARCHAR 255), `confidence` (FLOAT), `source` (VARCHAR 20), `created_at` (TIMESTAMPTZ)
- [x] **1.1.2** Add `__table_args__` with `UniqueConstraint("document_id", "tag_type", "tag_value", name="uq_document_tag")`

**File: `backend/app/adapters/persistence/database.py`**

- [x] **1.1.3** Add startup migration: `CREATE TABLE IF NOT EXISTS document_tags` with all columns and indexes (`idx_document_tags_doc`, `idx_document_tags_type`, `uq_document_tag`)
- [x] **1.1.4** Ensure `Base.metadata.create_all` picks up the new model by importing `tag_models` in the database init path

---

#### Story 1.2: Tag domain entity

**File: `backend/app/domain/entities.py`**

- [x] **1.2.1** Add a `Tag` dataclass: `tag_type: str`, `tag_value: str`, `confidence: float = 0.5`, `source: str = "heuristic"`
- [x] **1.2.2** Add `TagType` enum with values: `TOPIC = "topic"`, `TECHNOLOGY = "technology"`, `ENTITY = "entity"`, `DOMAIN = "domain"`, `CONTENT_TYPE = "content_type"`

---

#### Story 1.3: Tag repository

**New file: `backend/app/adapters/persistence/tag_repo.py`**

- [x] **1.3.1** Create `TagRepository` class accepting an `AsyncSession`
- [x] **1.3.2** Implement `save_tags(document_id: UUID, tags: list[Tag])` — bulk insert with ON CONFLICT DO NOTHING for the unique constraint
- [x] **1.3.3** Implement `get_tags_for_documents(doc_ids: list[UUID]) -> dict[UUID, list[Tag]]` — bulk fetch tags keyed by document_id
- [x] **1.3.4** Implement `delete_tags_for_document(document_id: UUID)` — cascade helper for re-indexing
- [x] **1.3.5** Implement `get_top_tags(vault_id: UUID | None, tag_type: str | None, limit: int = 50) -> list[dict]` — returns `{tag_type, tag_value, count}` for the most frequent tags, optionally filtered by vault and type
- [x] **1.3.6** Implement `get_tag_co_occurrences(vault_id: UUID | None, min_count: int = 2, limit: int = 200) -> list[dict]` — returns `{tag_a_type, tag_a_value, tag_b_type, tag_b_value, shared_count}` for tag pairs appearing on the same document
- [x] **1.3.7** Implement `get_documents_by_tag(tag_type: str, tag_value: str, vault_id: UUID | None) -> list[UUID]` — returns document IDs matching a specific tag

**File: `backend/app/api/dependencies.py`**

- [x] **1.3.8** Add `get_tag_repo()` dependency factory returning a `TagRepository` bound to the current session

---

### Phase 2 — Classification Service Rewrite

#### Story 2.1: Update ClassificationResult to return tags

**File: `backend/app/application/classification_service.py`**

- [x] **2.1.1** Add `tags: list[Tag] = field(default_factory=list)` to `ClassificationResult`
- [x] **2.1.2** Keep the existing `product`, `capability`, `platform`, `content_type` fields on `ClassificationResult` for backward compatibility — they will be derived from tags

---

#### Story 2.2: Rewrite LLM classification prompt

**File: `backend/app/application/classification_service.py`**

- [x] **2.2.1** Replace the `_classify_with_llm` prompt with the new dynamic tag prompt (extract topics, technologies, entities, domain, content_type)
- [x] **2.2.2** Parse the LLM JSON response into a list of `Tag` objects: one tag per item in `topics`, `technologies`, `entities` arrays; one tag for `domain` (if non-empty); one tag for `content_type`
- [x] **2.2.3** Set `confidence=0.9` and `source="llm"` on all LLM-produced tags
- [x] **2.2.4** Backfill the legacy `ClassificationResult` fields from tags: `product` ← first entity or domain tag; `capability` ← first topic tag; `content_type` ← content_type tag
- [x] **2.2.5** Keep `known_products` / `known_capabilities` parameters but rename to `known_entities` / `known_topics` for the LLM hint

---

#### Story 2.3: Update heuristic fallback

**File: `backend/app/application/classification_service.py`**

- [x] **2.3.1** Update `_classify_with_heuristics` to return `Tag` objects: a `content_type` tag from file extension or keyword matching, and a `topic` tag from the sanitised document title stem
- [x] **2.3.2** Set `confidence=0.4` and `source="heuristic"` on heuristic tags
- [x] **2.3.3** Backfill the legacy `ClassificationResult.content_type` from the heuristic tags

---

### Phase 3 — Indexing Pipeline Integration

#### Story 3.1: Save tags during indexing

**File: `backend/app/application/indexing_service.py`**

- [x] **3.1.1** Add `tag_repo: TagRepository` as a constructor parameter to `IndexingService`
- [x] **3.1.2** After AI classification (lines ~450-473), extract `tags` from `ClassificationResult` and save them via `tag_repo.save_tags(doc.id, tags)` for each document
- [x] **3.1.3** Before re-indexing a file, call `tag_repo.delete_tags_for_document(doc_id)` to clear stale tags from previous runs
- [x] **3.1.4** Also produce tags from heuristic classification when no AI provider is configured — every document should have at least a `content_type` tag

---

#### Story 3.2: Auto-enable AI classification

**File: `backend/app/application/indexing_service.py`**

- [x] **3.2.1** Change the classification guard (line ~452) from `vault.metadata_extraction == MetadataExtraction.AI` to simply checking `self._classification_service is not None` — always classify when an AI provider is available
- [x] **3.2.2** Always run heuristic classification as a baseline, then overlay LLM tags on top (LLM tags take precedence by higher confidence)

---

#### Story 3.3: Wire TagRepository into indexing worker

**File: `backend/app/workers/indexing_worker.py`**

- [x] **3.3.1** Instantiate `TagRepository` in `_build_indexing_service` and pass it to `IndexingService`
- [x] **3.3.2** Same for `_build_api_indexing_service` if it exists

**File: `backend/app/api/dependencies.py`**

- [x] **3.3.3** Update `get_indexing_service` dependency to include the `TagRepository`

---

### Phase 4 — Graph API Rewrite

#### Story 4.1: New graph data builders

**File: `backend/app/api/graph.py`**

- [x] **4.1.1** Add new `relationship_type` options to `_RELATIONSHIP_TYPES`: `topic_map`, `technology_map`, `concept_network`
- [x] **4.1.2** Add `tag_repo: TagRepository` as a dependency parameter to `get_relationships` and `get_graph_stats`

---

#### Story 4.2: Topic map view

**File: `backend/app/api/graph.py`**

- [x] **4.2.1** Implement `_build_topic_map(tag_repo, vault_id, add_node, add_edge)`: fetch top `topic` tags as hub nodes, fetch documents per topic as leaf nodes, add doc → topic edges
- [x] **4.2.2** Size topic nodes by document count (log scale)
- [x] **4.2.3** Limit to top 30 topics and 200 documents to keep the graph performant

---

#### Story 4.3: Technology map view

**File: `backend/app/api/graph.py`**

- [x] **4.3.1** Implement `_build_technology_map(tag_repo, vault_id, add_node, add_edge)`: same pattern as topic map but for `technology` tags

---

#### Story 4.4: Concept network view

**File: `backend/app/api/graph.py`**

- [x] **4.4.1** Implement `_build_concept_network(tag_repo, vault_id, add_node, add_edge)`: fetch tag co-occurrences from `tag_repo.get_tag_co_occurrences()`, create a node per unique tag, create weighted edges between co-occurring tags
- [x] **4.4.2** Edge width proportional to `shared_count`
- [x] **4.4.3** Filter to co-occurrences with `min_count >= 2` to avoid noise
- [x] **4.4.4** Limit to 100 tag nodes and 300 edges

---

#### Story 4.5: Update vault view

**File: `backend/app/api/graph.py`**

- [x] **4.5.1** Rewrite `_build_vault_view` to show `vault → domain tags → topic tags` instead of `vault → content_type → document`
- [x] **4.5.2** Fall back to `vault → content_type → document` when no tags are available

---

#### Story 4.6: Update graph stats

**File: `backend/app/api/graph.py`**

- [x] **4.6.1** Replace the stats endpoint to return tag-based counts: `unique_topics`, `unique_technologies`, `unique_entities`, `unique_domains`, `unique_content_types`, `total_tags`, `total_documents`
- [x] **4.6.2** Include top-5 lists for each tag type for display in the stats panel

---

#### Story 4.7: Default view selection

**File: `backend/app/api/graph.py`**

- [x] **4.7.1** Change the default `relationship_type` from `"all"` to `"topic_map"`
- [x] **4.7.2** Remove the old `_build_classification_hierarchy` function (Product → Capability → Platform)
- [x] **4.7.3** Keep `_build_file_hierarchy` unchanged

---

### Phase 5 — Frontend Graph Rewrite

#### Story 5.1: Update TypeScript types

**File: `frontend/src/api/types.ts`**

- [x] **5.1.1** Update `GraphStats` to include: `unique_topics`, `unique_technologies`, `unique_entities`, `unique_domains`, `unique_content_types`, `total_tags`, `top_topics`, `top_technologies`, `top_entities`, `top_domains`
- [x] **5.1.2** Update `GraphNode` type field to accept new tag types: `topic`, `technology`, `entity`, `domain`, `content_type`, `document`, `vault`, `folder`, `file`

---

#### Story 5.2: Update node colors and shapes (Dracula theme)

**File: `frontend/src/pages/GraphPage.tsx`**

- [x] **5.2.1** Update `getNodeColor` to use Dracula palette:
  - `topic` → Purple (`#BD93F9`)
  - `technology` → Cyan (`#8BE9FD`)
  - `entity` → Orange (`#FFB86C`)
  - `domain` → Green (`#50FA7B`)
  - `content_type` → Yellow (`#F1FA8C`)
  - `document` → Comment (`#6272A4`)
  - `vault` → Pink (`#FF79C6`)
  - `folder` → Selection (`#44475A`)
  - `file` → Foreground dimmed (`#6272A4`)
- [x] **5.2.2** Update `getNodeShape`:
  - `topic` → `dot`
  - `technology` → `diamond`
  - `entity` → `triangle`
  - `domain` → `box`
  - `content_type` → `ellipse`
  - `document` → `dot` (smaller)
  - `vault` → `diamond`
- [x] **5.2.3** Update `getEdgeColor` for new edge types: `has_topic`, `uses_technology`, `co_occurs`, `in_domain`

---

#### Story 5.3: Update relationship type dropdown

**File: `frontend/src/pages/GraphPage.tsx`**

- [x] **5.3.1** Replace the dropdown options:
  - `topic_map` → "Topic Map" (default)
  - `technology_map` → "Technology Map"
  - `concept_network` → "Concept Network"
  - `vault_view` → "Vault Overview"
  - `files` → "File Hierarchy"
- [x] **5.3.2** Remove old options: "Product → Capability → Platform", "Products Only", "Capabilities Only", "Platforms Only"
- [x] **5.3.3** Update default `relationshipType` state from `"all"` to `"topic_map"`

---

#### Story 5.4: Update stats panel

**File: `frontend/src/pages/GraphPage.tsx`**

- [x] **5.4.1** Replace Product/Capability/Platform stat cards with: Topics, Technologies, Entities, Domains
- [x] **5.4.2** Keep the Documents count card
- [x] **5.4.3** Show tag counts from the updated `GraphStats` response

---

#### Story 5.5: Update legend

**File: `frontend/src/pages/GraphPage.tsx`**

- [x] **5.5.1** Replace the legend items with the new node types and their Dracula colors:
  - Topic (Purple dot), Technology (Cyan diamond), Entity (Orange triangle), Domain (Green box), Content Type (Yellow ellipse), Document (Comment dot), Vault (Pink diamond), Folder (Selection box)
- [x] **5.5.2** Remove old legend items: Product, Capability, Platform

---

### Phase 6 — Polish & Testing

#### Story 6.1: Rebuild and end-to-end verification

- [ ] **6.1.1** Rebuild all containers with `podman compose up -d --build`
- [ ] **6.1.2** Re-index the existing "Documents" vault and verify tags are stored in `document_tags` table
- [ ] **6.1.3** Re-index the "ShapeShift" API vault and verify tags are extracted from API content
- [ ] **6.1.4** Verify all five graph views render correctly in the UI
- [ ] **6.1.5** Verify the concept network view shows meaningful tag clusters

---

#### Story 6.2: Search facets backward compatibility

- [ ] **6.2.1** Verify the `/api/search/facets` endpoint still returns facets populated from the legacy columns
- [ ] **6.2.2** Verify search filtering by product/capability/platform still works for existing documents

---

## Implementation Order & Dependencies

```
Phase 1 ─── Story 1.1 ──> Story 1.2 ──> Story 1.3
                                            │
Phase 2 ─── Story 2.1 ──> Story 2.2 ──> Story 2.3
                              │
Phase 3 ─── Story 3.1 ◄──────┘
                │
             Story 3.2 ──> Story 3.3
                              │
Phase 4 ─── Story 4.1 ──> Story 4.2 ──> Story 4.3 ──> Story 4.4 ──> Story 4.5 ──> Story 4.6 ──> Story 4.7
                                                                                                    │
Phase 5 ─── Story 5.1 ──> Story 5.2 ──> Story 5.3 ──> Story 5.4 ──> Story 5.5 ◄───────────────────┘
                                                                                    │
Phase 6 ─── Story 6.1 ──> Story 6.2 ◄──────────────────────────────────────────────┘
```

**Key dependencies:**
- Phase 1 is foundational — the tag model and repository are needed by everything else
- Phase 2 requires Phase 1 (classification returns `Tag` objects)
- Phase 3 requires Phase 1 + 2 (indexing saves tags using the repo and classification service)
- Phase 4 requires Phase 1 (graph API queries the tag repo)
- Phase 5 requires Phase 4 (frontend renders the new graph views)
- Phase 6 requires all previous phases

**Estimated scope per story:** Each story produces ~50-200 lines of new/modified code, fitting within a single AI context window.

---

## Files Changed Summary

| Action | File | Description |
|---|---|---|
| **New** | `backend/app/adapters/persistence/tag_models.py` | DocumentTagModel SQLAlchemy model |
| **New** | `backend/app/adapters/persistence/tag_repo.py` | Tag repository with co-occurrence queries |
| **Modified** | `backend/app/adapters/persistence/database.py` | Startup migration for document_tags table |
| **Modified** | `backend/app/domain/entities.py` | Tag dataclass and TagType enum |
| **Modified** | `backend/app/application/classification_service.py` | New LLM prompt, return Tag objects |
| **Modified** | `backend/app/application/indexing_service.py` | Save tags, auto-classify, wire tag repo |
| **Modified** | `backend/app/workers/indexing_worker.py` | Instantiate and pass TagRepository |
| **Modified** | `backend/app/api/dependencies.py` | get_tag_repo() factory |
| **Modified** | `backend/app/api/graph.py` | Rewrite graph builders to use tags and co-occurrence |
| **Modified** | `frontend/src/api/types.ts` | Updated GraphStats and GraphNode types |
| **Modified** | `frontend/src/pages/GraphPage.tsx` | New views, Dracula colors, tag-based legend/stats |
