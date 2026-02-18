import type {
  AddMemoryRequest,
  CreateVaultRequest,
  DocumentItem,
  DocumentStats,
  GraphRelationships,
  GraphStats,
  HealthResponse,
  IndexingJob,
  MemorySearchResponse,
  MemoryStatsResponse,
  SearchFacets,
  SearchResponse,
  SuggestItem,
  Vault,
  VaultStatusResponse,
} from "./types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status}: ${body}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  // Vaults
  listVaults: (enabledOnly = false) =>
    request<Vault[]>(`/vaults?enabled_only=${enabledOnly}`),
  createVault: (data: CreateVaultRequest) =>
    request<Vault>("/vaults", { method: "POST", body: JSON.stringify(data) }),
  getVault: (id: string) => request<Vault>(`/vaults/${id}`),
  getVaultStatus: (id: string) =>
    request<VaultStatusResponse>(`/vaults/${id}/status`),
  updateVault: (id: string, data: Partial<Vault>) =>
    request<Vault>(`/vaults/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteVault: (id: string) =>
    request<void>(`/vaults/${id}`, { method: "DELETE" }),
  triggerIndex: (vaultId: string) =>
    request<{ message: string }>(`/vaults/${vaultId}/index`, { method: "POST" }),

  // Search
  search: (query: string, topK = 10, vaultIds?: string[], filters?: Record<string, string[]>, userId?: string) =>
    request<SearchResponse>("/search", {
      method: "POST",
      body: JSON.stringify({ query, top_k: topK, vault_ids: vaultIds, filters, user_id: userId }),
    }),
  getFacets: () => request<SearchFacets>("/search/facets"),
  suggest: (q: string, vaultId?: string, limit = 5) => {
    const params = new URLSearchParams({ q, limit: String(limit) });
    if (vaultId) params.set("vault_id", vaultId);
    return request<SuggestItem[]>(`/search/suggest?${params}`);
  },

  // Documents
  listDocuments: (offset = 0, limit = 50, vaultId?: string) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (vaultId) params.set("vault_id", vaultId);
    return request<DocumentItem[]>(`/documents?${params}`);
  },
  getDocument: (id: string) => request<DocumentItem>(`/documents/${id}`),
  deleteDocument: (id: string) =>
    request<void>(`/documents/${id}`, { method: "DELETE" }),
  getDocumentStats: (vaultId?: string) => {
    const params = vaultId ? `?vault_id=${vaultId}` : "";
    return request<DocumentStats>(`/documents/stats${params}`);
  },

  // Knowledge
  addKnowledge: (data: { vault_id: string; title: string; content: string; metadata?: Record<string, unknown> }) =>
    request<{ id: string; title: string }>("/knowledge", { method: "POST", body: JSON.stringify(data) }),
  updateKnowledge: (id: string, data: { title?: string; content?: string; metadata?: Record<string, unknown> }) =>
    request<{ id: string; title: string }>(`/knowledge/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteKnowledge: (id: string) =>
    request<void>(`/knowledge/${id}`, { method: "DELETE" }),

  // Indexing
  getIndexingStatus: () => request<IndexingJob[]>("/indexing/status"),
  listIndexingJobs: (vaultId?: string, offset = 0, limit = 20) => {
    const params = new URLSearchParams({ offset: String(offset), limit: String(limit) });
    if (vaultId) params.set("vault_id", vaultId);
    return request<IndexingJob[]>(`/indexing/jobs?${params}`);
  },
  cancelIndexingJob: (jobId: string) =>
    request<{ message: string; job_id: string }>(`/indexing/jobs/${jobId}/cancel`, { method: "POST" }),
  resumeIndexing: (vaultId: string) =>
    request<{ message: string; vault_id: string }>(`/vaults/${vaultId}/index/resume`, { method: "POST" }),

  // Memory (Phase 8)
  addMemory: (data: AddMemoryRequest) =>
    request<{ status: string; result: Record<string, unknown> }>("/memory", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  listMemories: (userId: string, sessionId?: string) => {
    const params = sessionId ? `?session_id=${sessionId}` : "";
    return request<MemorySearchResponse>(`/memory/${userId}${params}`);
  },
  searchMemories: (userId: string, query: string, limit = 5) => {
    const params = new URLSearchParams({ query, limit: String(limit) });
    return request<MemorySearchResponse>(`/memory/${userId}/search?${params}`);
  },
  deleteMemory: (userId: string, memoryId?: string) =>
    request<{ status: string; deleted: string }>(
      memoryId ? `/memory/${userId}/${memoryId}` : `/memory/${userId}`,
      { method: "DELETE" },
    ),
  getMemoryStats: () => request<MemoryStatsResponse>("/memory/stats"),

  // Graph
  getGraphRelationships: (vaultId?: string, relationshipType = "all", limit = 500) => {
    const params = new URLSearchParams({ relationship_type: relationshipType, limit: String(limit) });
    if (vaultId) params.set("vault_id", vaultId);
    return request<GraphRelationships>(`/graph/relationships?${params}`);
  },
  getGraphStats: (vaultId?: string) => {
    const params = vaultId ? `?vault_id=${vaultId}` : "";
    return request<GraphStats>(`/graph/stats${params}`);
  },
};
