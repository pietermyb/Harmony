export type VaultSourceType = "git" | "github" | "upload" | "local" | "manual" | "api";

export type ApiAuthType = "none" | "basic" | "bearer";

export interface Vault {
  id: string;
  name: string;
  description: string;
  source_type: VaultSourceType;
  repo_url: string | null;
  branch: string;
  file_extensions: string[];
  exclude_patterns: string[];
  version_aware: boolean;
  metadata_extraction: "path_based" | "frontmatter" | "none" | "ai";
  enabled: boolean;
  docs_base_url: string | null;
  github_token_set: boolean;
  local_path: string;
  api_base_url: string | null;
  api_spec_url: string | null;
  api_auth_type: ApiAuthType | null;
  api_auth_token_set: boolean;
  api_auth_username: string | null;
  api_endpoints: string[] | null;
  api_exclude_endpoints: string[] | null;
  api_timeout: number;
  created_at: string;
  updated_at: string;
}

export interface VaultStatusResponse {
  vault_id: string;
  vault_name: string;
  enabled: boolean;
  indexing_in_progress: boolean;
  last_job: {
    id: string;
    status: string;
    commit_sha: string;
    started_at: string | null;
    completed_at: string | null;
    documents_processed: number;
    files_total: number;
    current_file: string;
    error_message: string;
  } | null;
}

export interface CreateVaultRequest {
  name: string;
  description?: string;
  source_type?: VaultSourceType;
  repo_url?: string;
  branch?: string;
  file_extensions?: string[];
  exclude_patterns?: string[];
  version_aware?: boolean;
  metadata_extraction?: string;
  docs_base_url?: string;
  github_token?: string;
  local_path?: string;
  api_base_url?: string;
  api_spec_url?: string;
  api_auth_type?: ApiAuthType;
  api_auth_username?: string;
  api_auth_password?: string;
  api_auth_token?: string;
  api_endpoints?: string[];
}

export interface UploadedFile {
  filename: string;
  size: number;
}

export interface UploadResult {
  vault_id: string;
  vault_name: string;
  uploaded: UploadedFile[];
  skipped: string[];
  upload_dir: string;
}

export interface VaultUploadListing {
  vault_id: string;
  files: Array<{ filename: string; size: number; suffix: string }>;
  total: number;
}

export interface SearchResult {
  id: string;
  vault_id: string;
  vault_name: string;
  title: string;
  content: string;
  file_path: string;
  score: number;
  product: string;
  capability: string;
  platform: string;
  content_type: string;
  metadata: Record<string, unknown>;
}

export interface SearchResponse {
  results: SearchResult[];
  query: string;
  total: number;
  memory_context?: MemoryContext[];
}

export interface SearchFacets {
  product: string[];
  capability: string[];
  platform: string[];
  content_type: string[];
  vaults: string[];
}

export interface SuggestItem {
  title: string;
  file_path: string;
  vault_id: string;
}

export interface DocumentItem {
  id: string;
  vault_id: string;
  file_path: string;
  title: string;
  content: string;
  chunk_index: number;
  product: string;
  version: string;
  capability: string;
  platform: string;
  content_type: string;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface DocumentStats {
  total_chunks: number;
  total_files: number;
  vault_count: number;
}

export interface IndexingJob {
  id: string;
  vault_id: string;
  status: "pending" | "running" | "completed" | "failed" | "paused";
  commit_sha: string;
  started_at: string | null;
  completed_at: string | null;
  documents_processed: number;
  files_total: number;
  files_processed: number;
  current_file: string;
  error_message: string;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  database: "connected" | "disconnected";
  vault_count: number;
  last_index: {
    status: string;
    vault_id: string;
    started_at: string | null;
    completed_at: string | null;
    documents_processed: number;
  } | null;
  backend_port: number;
  mem0_enabled?: boolean;
  memory_count?: number;
}

// Memory-related types (Phase 8)
export interface MemoryItem {
  id: string;
  memory: string;
  metadata: Record<string, unknown>;
  score?: number;
  created_at?: string;
  updated_at?: string;
}

export interface AddMemoryRequest {
  user_id: string;
  messages: Array<{ role: string; content: string }>;
  session_id?: string;
  metadata?: Record<string, unknown>;
}

export interface MemorySearchResponse {
  user_id: string;
  total: number;
  memories: MemoryItem[];
}

export interface MemoryStatsResponse {
  mem0_enabled: boolean;
  total_memories?: number;
  note: string;
}

export interface MemoryContext {
  memory: string;
  score: number;
}

// Graph types
export interface GraphNode {
  id: string;
  label: string;
  type: "product" | "capability" | "platform" | "file" | "folder" | "vault" | "content_type" | "document";
  count?: number;
  product?: string;
  full_path?: string;
}

export interface GraphEdge {
  from: string;
  to: string;
  type: "has_capability" | "supports_platform" | "contains" | "related" | "has_content_type";
}

export interface GraphRelationships {
  nodes: GraphNode[];
  edges: GraphEdge[];
  total_documents: number;
  relationship_type: string;
}

export interface GraphStats {
  total_documents: number;
  unique_products: number;
  unique_capabilities: number;
  unique_platforms: number;
  unique_content_types: number;
  products: string[];
  capabilities: string[];
  platforms: string[];
  content_types: string[];
  vault_names: string[];
}

// AI Provider types
export type ProviderSlot = "embedding" | "ai";
export type ProviderType = "openai" | "openrouter" | "ollama";

export interface AIProviderConfig {
  slot: ProviderSlot;
  provider_type: ProviderType;
  api_base: string;
  api_key: string | null;
  model: string;
  embedding_dim: number | null;
  enabled: boolean;
}

export interface ModelInfo {
  id: string;
  name: string;
  context_length: number | null;
  is_free: boolean;
  capabilities: string[];
}

export interface ModelListResponse {
  provider: string;
  models: ModelInfo[];
}

export interface TestResult {
  success: boolean;
  message: string;
  latency_ms: number | null;
}

// Classification
export interface ClassificationResult {
  product: string;
  capability: string;
  platform: string;
  content_type: string;
  source: "llm" | "heuristic";
  confidence: number;
}

export interface ClassifyRequest {
  title: string;
  content?: string;
  file_path?: string;
}

export interface ClassifyDocumentRequest {
  product: string;
  capability: string;
  platform: string;
  content_type: string;
}
