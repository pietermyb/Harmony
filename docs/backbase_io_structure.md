# Backbase.io Documentation Repository — Structure Analysis

> **Repository**: `git@github.com:backbase-rnd/documentation.git`
> **Local clone**: `documentation/`
> **Total files**: ~34,300 `.adoc` files
> **Format**: AsciiDoc (`.adoc`) — not Markdown
> **Build system**: Likely Antora or custom AsciiDoc pipeline (no framework config in repo)

---

## 1. Overall Repository Layout

```
documentation/
├── _config.adoc files          # Per-product metadata (title, keywords, flags)
├── _navigation.adoc files      # Per-version navigation trees (149 total)
├── catalog-info.yaml           # Backstage service catalog entry
├── .vale.ini                   # Prose linting (Google + Backbase styles)
├── .vale/                      # Custom linting rules
├── images/                     # Shared images/diagrams (PlantUML, PNG, SVG)
├── partials/                   # Shared reusable content fragments
│
├── ── Product Documentation ──────────────────────────────
│   ├── retail-banking-universal/
│   ├── retail-banking-usa/
│   ├── business-banking-universal/
│   ├── business-banking-usa/
│   ├── wealth-management-universal/
│   ├── digital-assist/
│   ├── digital-engage/
│   ├── digital-investing/
│   ├── digital-lending/
│   ├── digital-onboarding/
│   ├── onboarding-origination/
│
├── ── Platform & Banking Services ─────────────────────────
│   ├── banking-services/
│   ├── foundation-services/
│   ├── identity/
│   ├── identity-entitlements/
│   ├── identity-mobile-sdk/
│   ├── security/
│   ├── remote-config/
│   ├── flow-foundation/
│   ├── flow-2/
│
├── ── Developer Kits ──────────────────────────────────────
│   ├── backend-devkit/
│   ├── web-devkit/
│   ├── mobile-devkit/
│   ├── runtime-devkit/
│   ├── qa-devkit/
│
├── ── Integration & Connectors ────────────────────────────
│   ├── gc-connectors/
│   ├── gc-ipaas/
│   ├── ebp-connectors/
│   ├── ebp-overview/
│   ├── api-sandbox/
│
├── ── Deployment & Operations ─────────────────────────────
│   ├── deploy-modelbank/
│   ├── deploy-self-hosted/
│   ├── managed-hosting/
│
├── ── Support & Release ───────────────────────────────────
│   ├── release-notes/
│   ├── upgrade/
│   ├── support/
│   ├── community-accelerators/
│
└── ── Archive ─────────────────────────────────────────────
    └── archive/
```

---

## 2. Versioning Convention

Every product directory contains version subdirectories. Most content lives inside a specific version.

```
{product}/
├── _config.adoc              # Product-level metadata
├── 2024.09-LTS/              # Long-term support release
├── 2025.03-LTS/
├── 2025.09-LTS/
├── 2025.10/                  # Latest feature release
└── no-version/               # Version-agnostic content (some products)
```

**Version formats**:
- `YYYY.MM-LTS` — Long-term support (e.g., `2025.09-LTS`)
- `YYYY.MM` — Feature release (e.g., `2025.10`)
- `X.Y.Z` — Semver for devkits (e.g., `20.0.3` for backend-devkit)
- `no-version/` — Evergreen content

**For ingestion**: Index only the **latest version** per product to avoid duplicating content across versions. The latest versions as of this snapshot:

| Product | Latest Version |
|---|---|
| retail-banking-universal | `2025.10` |
| retail-banking-usa | `2025.10` |
| business-banking-universal | `2025.10` |
| business-banking-usa | `2025.10` |
| wealth-management-universal | `2025.09-LTS` |
| digital-assist | `2025.10` |
| digital-engage | `2025.10` |
| digital-investing | `2025.10` |
| digital-lending | `2025.10` |
| digital-onboarding | `2025.10` |
| onboarding-origination | `2026.01` |
| banking-services | `2026.01` |
| foundation-services | `2026.01` |
| identity | `2025.10` |
| identity-entitlements | `2025.03-LTS` |
| identity-mobile-sdk | `10.0` |
| remote-config | `2025.10` |
| flow-foundation | `2025.10` |
| backend-devkit | `20.0.3` |
| web-devkit | `no-version` |
| mobile-devkit | `no-version` |
| runtime-devkit | `no-version` |
| deploy-modelbank | `2025.10` |
| gc-connectors | `2025.12` |
| gc-ipaas | `2025.12` |

---

## 3. File & Metadata Conventions

### AsciiDoc Attributes (in `_config.adoc`)

Every product/version has a `_config.adoc` defining metadata:

```asciidoc
:docset-title: Wealth Management Universal
:docset-description: Customers use the mobile or web app...
:docset-keywords: product-set/engagement-banking-platform, product-line/digital-banking, product/wealth-management, edition/universal
:REPOFOLDER: wealth-banking-universal-app
:IS_WEALTH:
:IS_UNIVERSAL:
:IS_APP:
```

**Key attributes for taxonomy**:
- `:docset-title:` — Human-readable product name
- `:docset-keywords:` — Hierarchical taxonomy (`product-set/`, `product-line/`, `product/`, `edition/`)
- Boolean flags: `:IS_RETAIL:`, `:IS_WEALTH:`, `:IS_UNIVERSAL:`, `:IS_US:`, `:IS_APP:`, `:IS_WEB:`, `:IS_MOBILE:`

### Navigation Trees (`_navigation.adoc`)

Each version has a `_navigation.adoc` using AsciiDoc list syntax with `xref:` cross-references. These define the sidebar navigation on backbase.io and are valuable for understanding content hierarchy.

### File Naming Conventions

| Suffix | Content Type | Example |
|---|---|---|
| `*-understand.adoc` | Technical deep-dive / concept explanation | `initiate-payment-understand.adoc` |
| `*-reference.adoc` | API / configuration reference | `payments-reference.adoc` |
| `*-configure.adoc` | Setup & configuration guide | `payments-configure.adoc` |
| `*-manage.adoc` | Operational management guide | `payments-manage.adoc` |
| `*-communicate-journey.adoc` | Journey communication flow | `initiate-payment-communicate-journey.adoc` |
| `*-client-api-overview.adoc` | Client API documentation | `payments-client-api-overview.adoc` |
| `*-options.adoc` | Configuration options reference | `payments-options.adoc` |
| `index.adoc` | Section entry point / overview | `index.adoc` |

---

## 4. Product Documentation (Functional / Business Side)

These directories contain journey-level documentation — what end users see and how features work.

### Structure Pattern

```
{product}/{version}/
├── _config.adoc
├── _navigation.adoc
├── index.adoc                      # Product overview
├── overview/
│   └── journeys-services.adoc      # Master list of all journeys & services
│
├── {capability}/                    # Feature area (e.g., payments, loans)
│   ├── web/                         # Web journey documentation
│   │   ├── *-understand.adoc        # How the journey works
│   │   ├── *-reference.adoc         # Component/API reference
│   │   └── *-communicate-journey.adoc
│   ├── mobile/                      # Mobile journey documentation
│   │   ├── *-understand.adoc
│   │   └── *-reference.adoc
│   └── services/                    # Backend services for this capability
│       ├── *-reference.adoc         # Service API reference
│       ├── *-manage.adoc            # Operational guide
│       ├── *-configure.adoc         # Configuration guide
│       └── *-client-api-overview.adoc
│
├── system-wide/                     # Cross-cutting concerns
│   ├── architecture/
│   │   ├── backend-architecture.adoc
│   │   └── mobile-journey-architecture-understand.adoc
│   ├── references/
│   │   └── dbs-apis.adoc            # Database Services API refs
│   └── developer-guides/
│       ├── web/
│       └── mobile/
│
└── shared/                          # Shared content for this product
    ├── architecture/
    └── developer-guides/
```

### Product Directories & Their Capabilities

#### `retail-banking-universal/` — Retail Banking Universal

Capabilities: `account-statements`, `accounts-transactions`, `appointments`, `authentication`, `calendar`, `card-management`, `contacts`, `credit-cards`, `dashboard`, `digital-investing-dashboard`, `digital-investing-portfolio-reporting`, `family-banking`, `financial-advice`, `financial-insights`, `identity-access-management`, `loans`, `marketing-preferences`, `messages`, `notifications`, `payments`, `places`, `product-explorer`, `product-shopping`, `real-time-communication`, `retail-deposits`, `self-enrollment`, `tailored-value-proposition`, `trading`, `user-management`

#### `retail-banking-usa/` — Retail Banking USA Edition

Inherits most capabilities from universal, with USA-specific additions.

#### `business-banking-universal/` — Business Banking Universal

Capabilities: `access-control`, `account-statements`, `accounts-transactions`, `app-foundation`, `appointments`, `approvals`, `audit`, `authentication`, `batches`, `calendar`, `card-management`, `contacts`, `dashboard`, `direct-debits`, `forex`, `information-reporting`, `limits`, `loans`, `marketing-preferences`, `messages`, `notifications`, `payments`, `places`, `product-explorer`, `product-shopping`, `real-time-communication`, `scheduler`, `self-enrollment`, `trade-finance`, `user-management`

#### `business-banking-usa/` — Business Banking USA Edition

Extends universal with: `bill-pay`, `certificates-of-deposit`, `comments`, `credit-cards`, `credit-score`, `direct-deposit`, `employee`, `external-authorization`, `family-banking`, `financial-insights`, `positive-pay`, `remote-deposit-capture`, `tailored-value-proposition`

#### `wealth-management-universal/` — Wealth Management Universal

Capabilities: `notifications`, `payments`, `portfolio` (web, mobile, services)

#### `digital-assist/` — Digital Assist (Employee Workspace)

Capabilities: `access-control`, `account-statements`, `accounts-transactions`, `activity-timeline`, `agent-inbox-workspace`, `appointments`, `approvals`, `assist-area`, `audit`, `authentication`, `bank-admin-workspace`, `card-management`, `case-manager-workspace`, `cases`, `comments`, `conversation`

#### `digital-engage/` — Digital Engage (Marketing)

Capabilities: `approvals`, `audiences`, `channels-and-content`, `digital-engage`, `engagements`, `metrics`, `recommendations`, `user-roles-and-permissions`

#### `digital-investing/` — Digital Investing

Capabilities: `dashboard`, `portfolio-reporting`, `portfolio-selection`, `risk-assessment`, `savings-plan`, `services`, `trading`

#### `digital-lending/` — Digital Lending

Capabilities: `application-center`, `application-management-service`, `business-lending`, `retail-lending`, `third-party-connectors`

#### `digital-onboarding/` — Digital Onboarding

Capabilities: `application-center`, `application-management-service`, `onboarding-flows`, `onboarding-journeys-steps`

#### `onboarding-origination/` — Onboarding & Origination

Versions: `2025.09`, `2025.10`, `2026.01`

---

## 5. Technical Documentation (Platform / Developer Side)

### `banking-services/` — Banking Microservices

Shared backend service documentation used across all products.

Capabilities: `access-control`, `account-statements`, `accounts-transactions`, `appointments`, `approvals`, `batches`, `bill-pay`, `calendar`, `card-management`, `certificates-of-deposit`, `comments`, `contacts`, `credit-cards`, `credit-score`, `dashboard`, `direct-deposit`, `employee`, `external-authorization`, `family-banking`, `financial-insights`, `forex`, `information-reporting`, `limits`, `loans`, `messages`, `notifications`, `payments`, `positive-pay`, `product-shopping`, `real-time-communication`, `remote-deposit-capture`, `scheduler`, `tailored-value-proposition`

Each service subdirectory contains `services/` with `*-reference.adoc`, `*-manage.adoc`, `*-configure.adoc`, `*-client-api-overview.adoc`.

### `foundation-services/` — Platform Foundation

Core infrastructure services:

| Service | Description |
|---|---|
| `audit/` | Audit logging service |
| `customer-profile/` | Customer profile management |
| `doc-storage/` | Document storage service |
| `edge/` | API gateway / edge service (CORS, routing) |
| `engagements/` | Engagement service |
| `message-delivery/` | Message delivery (push, email, SMS) |
| `provisioning/` | Service provisioning |
| `references/` | Reference data |
| `remote-config/` | Remote configuration service |
| `service-discovery/` | Service registry & discovery |

### `identity/` — Identity & Authentication

| Area | Content |
|---|---|
| `authentication/` | Auth flows, SSO, MFA |
| `fraud-detection/` | Fraud detection integration |
| `impersonation/` | Employee impersonation |
| `self-enrollment/` | User self-enrollment (with `services/integration/` subdirectory) |
| `step-up/` | Step-up authentication |
| `transaction-signing/` | Transaction signing flows |
| `user-lifecycle/` | User lifecycle management |
| `user-management/` | User CRUD, with `integration/` subdirectory |
| `platform-wide-references/` | Cross-cutting identity references |

### `backend-devkit/` — Backend Development Kit (latest: `20.0.3`)

```
backend-devkit/20.0.3/
├── getting-started/               # Dev environment setup, Maven config
├── core-concepts/                 # Backend architecture, service model
├── creating-services/             # How to build new microservices
├── http-communication/            # Service-to-service comms, OpenAPI client gen
├── messaging/                     # Event-driven messaging
├── multi-tenancy/                 # Multi-tenant architecture
├── security/                      # Security configuration
├── development-guidelines/
│   └── database/                  # Database guidelines, schema management
├── build/                         # Build & CI configuration
├── debugging/                     # Debugging techniques
├── developer-tooling/             # IDE setup, tooling
├── observability/                 # Logging, metrics, tracing
├── reference/                     # API references
└── upgrades/                      # Version upgrade guides
```

### `web-devkit/` — Web Development Kit (`no-version`)

```
web-devkit/no-version/
├── getting-started/               # Set up web development
├── core-concepts/                 # Angular architecture, modules
├── app-development/               # Application development guide
├── app-deployment/                # Deployment configuration
├── journey-development-basics/    # Building journeys
├── journey-development-advanced/  # Advanced journey patterns
├── data-modules-rest-apis/        # Data modules, REST API integration, OpenAPI
├── routing/                       # Routing configuration
├── theme-an-app/                  # Theming & styling
├── production-optimization/       # Performance optimization
├── reference/                     # Component & API reference
├── releases/                      # Release information
└── upgrades/                      # Version upgrade guides
```

### `mobile-devkit/` — Mobile Development Kit (`no-version`)

iOS and Android development guides, SDK references.

### `runtime-devkit/` — Runtime Development Kit (`no-version`)

Runtime configuration, deployment settings, non-dataset configuration.

---

## 6. Integration & Connectors

### `gc-connectors/` — Global Connectors

Monthly releases (`2024.12` through `2025.12`). Pre-built connectors for third-party system integration.

### `gc-ipaas/` — Integration Platform as a Service

Monthly releases. Integration flow platform documentation.

### `ebp-connectors/` — EBP Connectors (`no-version`)

Engagement Banking Platform connector documentation.

### `api-sandbox/` — API Sandbox (`no-version`)

```
api-sandbox/no-version/
├── retail-banking-usa/
│   ├── web-apps-guide.adoc
│   ├── ios-guide.adoc
│   ├── android-guide.adoc
│   └── retail-user-credentials.adoc
├── business-banking-usa/
│   ├── web-apps-guide.adoc
│   ├── ios-guide.adoc
│   ├── android-guide.adoc
│   └── business-user-credentials.adoc
└── common-files/
    └── backend-services-guide.adoc
```

---

## 7. Deployment & Operations

### `deploy-modelbank/` — ModelBank Deployment (latest: `2025.10`)

```
deploy-modelbank/2025.10/
├── backend-engineer/              # Backend deployment guide
├── frontend-engineer/             # Frontend deployment guide
├── mobile-engineer-ios/           # iOS deployment
├── mobile-engineer-android/       # Android deployment
├── qa-engineer/                   # QA setup
├── qa-checklists/                 # QA verification checklists
├── baas-devops-admin/             # DevOps / BaaS admin
└── reference/                     # Deployment reference
```

### `deploy-self-hosted/` — Self-Hosted Deployment (`no-version`)

On-premise / self-hosted deployment documentation.

### `managed-hosting/` — Managed Hosting (`no-version`)

Backbase-managed hosting documentation.

---

## 8. Support & Release Documentation

### `release-notes/` — Release Notes (`no-version`)

Organized by product, contains release-specific changelogs and migration notes.

### `upgrade/` — Upgrade Guides (`no-version`)

Version-to-version upgrade instructions, organized by product and component.

### `support/` — Support (`no-version`)

Support processes, SLA information, troubleshooting guides.

### `community-accelerators/` — Community Accelerators (`no-version`)

Community-contributed extensions and accelerators.

---

## 9. Shared Content

### `partials/` — Reusable Content Fragments

```
partials/
├── banking/                       # Shared banking service content
│   └── 2025.09-LTS/
│       └── {capability}/          # Per-capability shared content
├── backend-devkit/                # Shared devkit content
│   └── development-guidelines/
│       └── database/
├── shared/
│   └── architecture/
│       └── service-architecture.adoc
├── templates/
│   └── journeys/
│       ├── journey-understand-template.adoc
│       └── journey-reference-template.adoc
└── release-notes/                 # Shared release note fragments
```

### `images/` — Shared Images & Diagrams

Contains PlantUML source files, PNG screenshots, SVG diagrams. Organized by product area.

Notably includes integration pattern diagrams:
- `images/backend-devkit/integration-patterns/*.puml` (upstream-push, upstream-pull, downstream-push, downstream-pull, webhook, trigger-process patterns)

---

## 10. Ingestion Strategy for the Knowledge Vault

### High-Value Content to Index

| Priority | Content Area | Path Pattern | Why |
|---|---|---|---|
| **P0** | Product journey docs | `{product}/{latest-version}/{capability}/web/*.adoc` | Core product knowledge |
| **P0** | Service references | `{product}/{latest-version}/{capability}/services/*.adoc` | API & config reference |
| **P0** | Banking services | `banking-services/{latest}/**/services/*.adoc` | Backend service docs |
| **P0** | Architecture docs | `**/architecture/*.adoc` | System design knowledge |
| **P1** | Backend DevKit | `backend-devkit/20.0.3/**/*.adoc` | Developer platform guides |
| **P1** | Web DevKit | `web-devkit/no-version/**/*.adoc` | Frontend development |
| **P1** | Mobile DevKit | `mobile-devkit/no-version/**/*.adoc` | Mobile development |
| **P1** | Identity | `identity/2025.10/**/*.adoc` | Auth & security |
| **P1** | Foundation Services | `foundation-services/2026.01/**/*.adoc` | Platform infrastructure |
| **P1** | Integration docs | `**/integration/*.adoc` | System integration |
| **P2** | Deployment guides | `deploy-modelbank/2025.10/**/*.adoc` | Deployment knowledge |
| **P2** | Connectors | `gc-connectors/2025.12/**/*.adoc` | Integration connectors |
| **P2** | API Sandbox | `api-sandbox/no-version/**/*.adoc` | API usage guides |
| **P2** | Remote Config | `remote-config/2025.10/**/*.adoc` | Feature flags / config |
| **P3** | Release notes | `release-notes/no-version/**/*.adoc` | Change history |
| **P3** | Upgrade guides | `upgrade/no-version/**/*.adoc` | Migration knowledge |
| **P3** | Support docs | `support/no-version/**/*.adoc` | Troubleshooting |

### Files to Skip

| Pattern | Reason |
|---|---|
| `_config.adoc` | Metadata only, no useful content |
| `_navigation.adoc` | Navigation structure, not content |
| `dependency-component-versions/` | Version matrices, not prose |
| `images/**` | Binary files / PlantUML source |
| `.vale/**` | Linting rules |
| `archive/**` | Deprecated content |
| Older versions (non-latest) | Duplicate / outdated content |

### Metadata to Extract per Document

From the file path and AsciiDoc attributes, extract:

| Field | Source | Example |
|---|---|---|
| `product` | Top-level directory name | `retail-banking-universal` |
| `version` | Version directory | `2025.10` |
| `capability` | Capability subdirectory | `payments` |
| `platform` | Platform subdirectory | `web`, `mobile`, `services` |
| `content_type` | File name suffix | `understand`, `reference`, `configure`, `manage` |
| `file_path` | Relative path from repo root | `retail-banking-universal/2025.10/payments/web/initiate-payment-understand.adoc` |

### Docling Consideration

Docling supports AsciiDoc conversion. The entire repository is `.adoc`, so the `DoclingProcessor` adapter must be configured to handle AsciiDoc as its primary input format. Test with a representative sample of files including:
- Files with `include::` directives (shared partials)
- Files with AsciiDoc tables, code blocks, and cross-references (`xref:`)
- Files with embedded images and PlantUML references
