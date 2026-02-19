# API Vault Integration

## Overview

Adds a new `api` source type to the Vault. When configured, the vault fetches data from REST API endpoints described by an OpenAPI spec, supports none/basic/bearer authentication, and indexes the JSON responses as searchable documents using the existing pipeline.

## Architecture

```mermaid
flowchart TD
    User["User (POST /api/vaults)"] -->|"source_type=api, base_url, spec_url, auth"| VaultAPI["Vault API"]
    VaultAPI --> VaultDB["vaults table (new columns)"]

    IndexTrigger["POST /api/vaults/{id}/index"] --> Worker["indexing_worker.py"]
    Worker -->|"source_type == api"| ApiIndexing["ApiIndexingService"]

    ApiIndexing --> SpecFetcher["ApiSpecFetcher"]
    SpecFetcher -->|"GET {spec_url}"| ExternalAPI["External API"]
    ExternalAPI -->|"OpenAPI JSON"| SpecFetcher

    ApiIndexing -->|"iterate GET endpoints"| EndpointFetcher["ApiSpecFetcher.fetch_endpoint()"]
    EndpointFetcher -->|"auth header injected"| ExternalAPI
    ExternalAPI -->|"JSON response"| EndpointFetcher

    EndpointFetcher --> Transformer["ResponseTransformer"]
    Transformer -->|"Document per item/object"| Embedder["AzureOpenAIEmbedder"]
    Embedder --> DocRepo["DocumentRepositoryPG.save_batch()"]
    DocRepo --> JobTracker["IndexingJob (progress)"]
```

## Usage

### Create an API vault

```http
POST /api/vaults
Content-Type: application/json

{
  "name": "Products API",
  "description": "Backbase Products Journeys, Features, Components and Teams",
  "source_type": "api",
  "api_base_url": "http://localhost:8000",
  "api_spec_url": "/openapi.json",
  "api_auth_type": "none"
}
```

Supported `api_auth_type` values:

| Value | Required fields |
|-------|----------------|
| `none` | — |
| `basic` | `api_auth_username`, `api_auth_password` |
| `bearer` | `api_auth_token` |

Use `api_endpoints` (list of path prefixes) to crawl only a subset of the spec, e.g. `["/products", "/features"]`. If omitted, all eligible GET endpoints are crawled.

### Trigger indexing

```http
POST /api/vaults/{vault_id}/index
```

The existing index trigger works unchanged. The worker detects `source_type == "api"` and routes to `ApiIndexingService` instead of the file-based `IndexingService`.

## Files Changed

| File | Change |
|------|--------|
| `backend/app/domain/entities.py` | `SourceType.API`, `ApiAuthType` enum, 7 new `Vault` fields |
| `backend/app/adapters/persistence/models.py` | 7 new nullable columns on `VaultModel` |
| `backend/app/adapters/persistence/database.py` | Idempotent `ADD COLUMN IF NOT EXISTS` migrations |
| `backend/app/adapters/persistence/vault_repo.py` | `_to_model`, `_to_entity`, `update()` carry new fields |
| `backend/app/adapters/api/fetcher.py` | **New** — `ApiSpecFetcher` (auth, spec fetch, path discovery, endpoint fetch) |
| `backend/app/application/api_indexing_service.py` | **New** — `ApiIndexingService` + `ResponseTransformer` |
| `backend/app/workers/indexing_worker.py` | Dispatches to `ApiIndexingService` for `api` source type |
| `backend/app/api/vaults.py` | Extended request/response schemas; `api_base_url` required for `api` type |

## ResponseTransformer Logic

The transformer converts raw JSON responses to `Document` entities:

- **Array response** — one `Document` per item; `file_path = "{endpoint_path}/{item_id}"`, `title` resolved from `name`/`title`/`label`/`id` fields, classification fields (`product`, `capability`, `platform`, `version`, `content_type`) mapped from common key names
- **Object response with envelope** — unwraps `data`/`items`/`results`/`content`/`records` arrays and applies the array logic above
- **Plain object** — single `Document` with `file_path = endpoint_path`

## Path Discovery

`ApiSpecFetcher.get_indexable_paths()` selects GET operations from the spec that:

1. Declare a `200` response
2. Have no required path parameters (paths like `/products/{id}` are skipped — they cannot be enumerated without prior knowledge of IDs)
3. Do not start with `/openapi`, `/docs`, `/redoc`, or `/health`

## Security Note

`api_auth_password` and `api_auth_token` are stored as plaintext, consistent with how `github_token` is handled for GitHub vaults. Encryption at rest can be introduced as a follow-up.
