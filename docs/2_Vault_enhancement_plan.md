# Knowledge Vault: Document Upload, Classification & Graph Enhancement

> **Status:** Implemented — Feb 2026

## Overview

Repurposed the Knowledge page into a vault-aware ingestion hub (git pull vs. document upload with LLM+heuristic auto-classification), moved document detail to a right-side panel in the Documents page, and made the Graph page generic for any vault structure.

## Architecture

```mermaid
flowchart TD
    KP[Knowledge Page\nRepurposed] --> VS[Vault Selector]
    VS -->|git/github| GP[Pull & Re-index action]
    VS -->|upload| UP[Upload Panel]
    VS -->|manual| ME[Manual Entry form\nexisting]
    UP --> UE[Upload endpoint\nwith classification]
    UE --> AC[Auto-classify\nLLM + heuristics]
    AC --> IX[Auto-trigger indexing]
    IX --> GR[Graph updated\nwith new docs]

    DP[Documents Page] --> RP[Right Panel\nDocumentPanel.tsx]
    GR --> GG[Graph Page\ngeneric node types]
```

---

## 1. Backend Changes

### `backend/app/domain/entities.py`

- Added `MetadataExtraction.AI = "ai"` enum value — enables LLM-based auto-classification during indexing

### `backend/app/config.py`

- Added `CLASSIFICATION_DEPLOYMENT` (default: `gpt-4o-mini`)
- Added `CLASSIFICATION_API_VERSION` (default: `2024-12-01-preview`)

### `backend/app/application/classification_service.py` (new)

- `ClassificationResult` dataclass with `product`, `capability`, `platform`, `content_type`, `source`, `confidence`
- `ClassificationService.classify_document()`:
  - Step 1: Call Azure OpenAI chat completion with structured JSON prompt
  - Step 2: If LLM fails or returns empty, fall back to heuristics (file extension → content_type, keyword matching on title)
- Heuristic mapping: `.pdf`/`.docx` → `document`, `.md`/`.adoc` → `documentation`, `.csv`/`.xlsx` → `data`, `.pptx` → `presentation`, etc.

### `backend/app/api/classify.py` (new)

- `POST /api/classify` — accepts `{title, content, file_path}`, returns `ClassificationResult`
- Fetches known products/capabilities from the DB to guide the LLM prompt

### `backend/app/api/vaults.py`

- Extended `POST /api/vaults/{vault_id}/upload`:
  - New Form fields: `product`, `capability`, `platform`, `content_type` (all optional)
  - New Form field: `auto_index: bool = False` — if true, fires `start_indexing_task` after upload
  - Writes a `.classify.json` sidecar file alongside each uploaded file so the indexer picks up manual overrides
  - Response includes `auto_index_triggered` flag

### `backend/app/api/documents.py`

- Added `PUT /api/documents/{document_id}/classify`:
  - Accepts `{product, capability, platform, content_type}`
  - Updates **all chunks** sharing the same `file_path` + `vault_id`
  - Returns `{updated_chunks, vault_id, file_path}`

### `backend/app/adapters/persistence/document_repo.py`

- Added `update_classification_by_file()` — bulk UPDATE by vault + file_path
- Added `list_distinct_files()` — returns one row per file (not per chunk) with aggregated metadata; used by the graph endpoint for efficient rendering

### `backend/app/application/indexing_service.py`

- Reads `.classify.json` sidecar before processing each file; merges values into metadata (sidecar takes precedence)
- When `vault.metadata_extraction == MetadataExtraction.AI` and no sidecar exists: calls `ClassificationService.classify_document()` on the first chunk of each file, fills in any empty fields
- Accepts optional `classification_service: ClassificationService | None` in constructor

### `backend/app/workers/indexing_worker.py`

- `_build_indexing_service()` now instantiates and passes `ClassificationService` to `IndexingService`

### `backend/app/api/graph.py`

- Fully rewritten to use file-level aggregation (`list_distinct_files`) instead of chunk-level
- New `vault_view` relationship type: Vault → Content Type → Document hierarchy (works for any vault without product/capability/platform metadata)
- Generic fallback in `all` mode: documents without product/capability/platform are grouped under their vault node
- New node types: `vault` (amber diamond), `content_type` (teal ellipse), `document` (green dot)
- `GET /api/graph/stats` now includes `vault_names` list
- Added `vault_repo` dependency to graph endpoint for vault name resolution

---

## 2. Frontend Changes

### `frontend/src/api/types.ts`

- Added `ClassificationResult` interface
- Added `ClassifyRequest` and `ClassifyDocumentRequest` interfaces
- Extended `GraphNode.type` union: added `"vault"`, `"content_type"`, `"document"`
- Extended `GraphEdge.type` union: added `"has_content_type"`
- Added `vault_names: string[]` to `GraphStats`

### `frontend/src/api/client.ts`

- `uploadDocuments()` — extended with `classification?` and `autoIndex?` params; appends Form fields
- `classifyDocument(data)` — calls `POST /api/classify`
- `updateDocumentClassification(documentId, data)` — calls `PUT /api/documents/{id}/classify`

### `frontend/src/components/DocumentPanel.tsx` (new)

Right-side fixed-width drawer (420px) triggered when a document row is clicked:

- Header: document title + file path + close button (X)
- Details section: vault, chunk index, version, created date
- Classification section: editable Product, Capability, Platform, Content Type fields; "Save Classification" button appears when dirty; saves to all chunks of the file
- Content preview: first ~20 lines of chunk text
- Raw metadata: collapsible JSON view

### `frontend/src/pages/DocumentsPage.tsx`

- Replaced bottom-inline `DocumentDetail` with `DocumentPanel` right-side drawer
- Clicking a row opens the panel; clicking the backdrop or X closes it
- Selected row is highlighted with `bg-accent-muted`
- Added Content Type column to the table
- Panel `onClassified` callback reloads the document list after a save

### `frontend/src/pages/KnowledgePage.tsx` (repurposed)

Three-mode layout driven by the selected vault's `source_type`:

**Git / GitHub mode (`GitVaultPanel`):**
- Vault info: repo URL, branch, last job status badge
- Live job progress bar + current file indicator (5s polling)
- "Pull & Re-index" button → `api.triggerIndex(vaultId)` (existing pipeline clones/pulls then indexes)
- Error message display for failed jobs

**Upload mode (`UploadVaultPanel`):**
- Drag-and-drop dropzone (click to browse); accepts PDF, DOCX, MD, HTML, ADOC, TXT, CSV, PPTX, XLSX
- Selected file list with per-file remove buttons and KB sizes
- Classification panel with Auto-classify toggle:
  - On file selection: calls `POST /api/classify` with the filename as title
  - Pre-fills Product, Capability, Platform, Content Type fields
  - Shows whether classification came from AI or heuristics
  - All fields remain manually editable
- "Upload & Index" button → `api.uploadDocuments(..., autoIndex=true)`
- Live indexing progress bar (5s polling)
- Existing files list (from `GET /api/vaults/{id}/uploads`)

**Manual mode (`ManualVaultPanel`):**
- Preserves the existing manual entry form (title + content textarea + Add button)
- Existing entries list with Edit / Delete per entry

### `frontend/src/pages/GraphPage.tsx`

- New node colors/shapes: `vault` → amber diamond, `content_type` → teal ellipse, `document` → green dot
- New relationship type option: "Vault → Content Type → Document" (`vault_view`)
- Stats cards adapt: when `unique_products === 0`, shows vault count instead
- Legend updated with vault, content_type, and document/file entries
- Dashed edges for `has_content_type` relationships

### `frontend/src/components/CreateVaultDialog.tsx`

- Added "AI Auto-classify" option to the Metadata Extraction dropdown (value: `ai`)

---

## Files Changed Summary

| File | Change |
|------|--------|
| `backend/app/domain/entities.py` | Add `MetadataExtraction.AI` |
| `backend/app/config.py` | Add classification deployment settings |
| `backend/app/application/classification_service.py` | **New** — LLM + heuristic classifier |
| `backend/app/api/classify.py` | **New** — `POST /api/classify` endpoint |
| `backend/app/api/__init__.py` | Register classify router |
| `backend/app/api/dependencies.py` | Add `get_classification_service()` factory |
| `backend/app/adapters/persistence/document_repo.py` | Add `update_classification_by_file()` + `list_distinct_files()` |
| `backend/app/api/documents.py` | Add `PUT /documents/{id}/classify` |
| `backend/app/api/vaults.py` | Extend upload endpoint with classification + auto_index |
| `backend/app/application/indexing_service.py` | Sidecar + AI classification hooks |
| `backend/app/workers/indexing_worker.py` | Pass `ClassificationService` to background task |
| `backend/app/api/graph.py` | vault_view + generic fallback + file-level aggregation |
| `frontend/src/api/types.ts` | New classification + graph types |
| `frontend/src/api/client.ts` | New API methods |
| `frontend/src/components/DocumentPanel.tsx` | **New** — right-side document detail + classification editor |
| `frontend/src/pages/DocumentsPage.tsx` | Right panel swap, Content Type column |
| `frontend/src/pages/KnowledgePage.tsx` | Full repurpose — Git / Upload / Manual modes |
| `frontend/src/pages/GraphPage.tsx` | Generic node types + vault_view relationship |
| `frontend/src/components/CreateVaultDialog.tsx` | Add AI Auto-classify option |
