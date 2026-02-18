import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { MemoryContext, SearchResult, SearchResponse, Vault } from "../api/types";
import FilterPanel from "../components/FilterPanel";
import SearchResultCard from "../components/SearchResultCard";
import { useDebounce } from "../hooks/useDebounce";
import { useSearchCache } from "../hooks/useSearchCache";

// Helper to get/set user ID from localStorage
const getUserId = () => {
  const stored = localStorage.getItem("knowledge-vault-user-id");
  if (stored) return stored;
  
  // Generate a simple fingerprint-like ID based on browser info
  const id = `user-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
  localStorage.setItem("knowledge-vault-user-id", id);
  return id;
};

const getMemoryEnabled = () => {
  return localStorage.getItem("knowledge-vault-memory-enabled") === "true";
};

const setMemoryEnabled = (enabled: boolean) => {
  localStorage.setItem("knowledge-vault-memory-enabled", enabled.toString());
};

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [memoryContext, setMemoryContext] = useState<MemoryContext[]>([]);
  const [loading, setLoading] = useState(false);
  const [topK, setTopK] = useState(10);
  const [filters, setFilters] = useState<Record<string, string[]>>({});
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVaultIds, setSelectedVaultIds] = useState<string[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const [userId, setUserId] = useState(getUserId());
  const [memoryEnabled, setMemoryEnabledState] = useState(getMemoryEnabled());
  const resultRefs = useRef<(HTMLDivElement | null)[]>([]);
  const { get: getCached, set: setCached } = useSearchCache<SearchResponse>();

  const debouncedQuery = useDebounce(query, 300);

  useEffect(() => {
    api.listVaults(true).then(setVaults).catch(() => {});
  }, []);

  const toggleMemory = () => {
    const newState = !memoryEnabled;
    setMemoryEnabledState(newState);
    setMemoryEnabled(newState);
  };

  const doSearch = useCallback(async () => {
    if (!debouncedQuery.trim()) {
      setResults([]);
      setMemoryContext([]);
      return;
    }

    const vaultIds = selectedVaultIds.length > 0 ? selectedVaultIds : undefined;
    const activeFilters = Object.fromEntries(
      Object.entries(filters).filter(([, v]) => v.length > 0),
    );
    const filtersArg =
      Object.keys(activeFilters).length > 0 ? activeFilters : undefined;
    const userIdArg = memoryEnabled ? userId : undefined;

    const cacheKey = JSON.stringify({ q: debouncedQuery, topK, vaultIds, filters: filtersArg, userId: userIdArg });
    const cached = getCached(cacheKey);
    if (cached) {
      setResults(cached.results);
      setMemoryContext(cached.memory_context || []);
      setSelectedIndex(-1);
      return;
    }

    setLoading(true);
    try {
      const response = await api.search(debouncedQuery, topK, vaultIds, filtersArg, userIdArg);
      setCached(cacheKey, response);
      setResults(response.results);
      setMemoryContext(response.memory_context || []);
      setSelectedIndex(-1);
    } catch {
      setResults([]);
      setMemoryContext([]);
    } finally {
      setLoading(false);
    }
  }, [debouncedQuery, topK, selectedVaultIds, filters, memoryEnabled, userId, getCached, setCached]);

  useEffect(() => {
    doSearch();
  }, [doSearch]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (results.length === 0) return;

    if (e.key === "ArrowDown") {
      e.preventDefault();
      const next = Math.min(selectedIndex + 1, results.length - 1);
      setSelectedIndex(next);
      resultRefs.current[next]?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      const prev = Math.max(selectedIndex - 1, 0);
      setSelectedIndex(prev);
      resultRefs.current[prev]?.scrollIntoView({ block: "nearest" });
    }
  };

  return (
    <div className="flex h-full" onKeyDown={handleKeyDown}>
      <div className="w-64 border-r border-border-primary bg-surface-secondary p-5 overflow-y-auto">
        <h2 className="text-sm font-semibold text-text-primary mb-4">Filters</h2>

        {/* Memory toggle (Story 8.1.3) */}
        <div className="mb-5 pb-4 border-b border-border-primary">
          <label className="flex items-center justify-between cursor-pointer">
            <span className="text-xs font-medium text-text-muted uppercase tracking-wider">
              AI Memory
            </span>
            <div className="relative">
              <input
                type="checkbox"
                checked={memoryEnabled}
                onChange={toggleMemory}
                className="sr-only peer"
              />
              <div className="w-9 h-5 bg-surface-tertiary rounded-full peer peer-checked:bg-accent transition-colors border border-border-primary"></div>
              <div className="absolute left-0.5 top-0.5 w-4 h-4 bg-text-muted rounded-full transition-transform peer-checked:translate-x-4 peer-checked:bg-white"></div>
            </div>
          </label>
          {memoryEnabled && (
            <div className="mt-2">
              <input
                type="text"
                value={userId}
                onChange={(e) => {
                  setUserId(e.target.value);
                  localStorage.setItem("knowledge-vault-user-id", e.target.value);
                }}
                placeholder="User ID"
                className="w-full text-xs px-2 py-1 border border-border-primary bg-surface-tertiary text-text-primary rounded focus:ring-1 focus:ring-accent"
              />
              <p className="text-xs text-text-muted mt-1">
                Your identity for persistent memory
              </p>
            </div>
          )}
        </div>

        <div className="mb-5">
          <p className="text-xs font-medium text-text-muted uppercase tracking-wider mb-2">
            Vault Scope
          </p>
          <select
            multiple
            value={selectedVaultIds}
            onChange={(e) =>
              setSelectedVaultIds(Array.from(e.target.selectedOptions, (o) => o.value))
            }
            className="w-full text-sm border border-border-primary bg-surface-tertiary text-text-primary rounded-lg p-2 focus:ring-1 focus:ring-accent focus:border-accent"
          >
            {vaults.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
          <p className="text-xs text-text-muted mt-1">
            {selectedVaultIds.length === 0
              ? "All vaults"
              : `${selectedVaultIds.length} selected`}
          </p>
        </div>

        <FilterPanel
          filters={filters}
          onFiltersChange={setFilters}
          topK={topK}
          onTopKChange={setTopK}
        />
      </div>

      <div className="flex-1 p-6 overflow-y-auto">
        <div className="max-w-3xl mx-auto">
          <div className="mb-6">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search the knowledge vault..."
              className="w-full text-lg px-5 py-3 border border-border-primary bg-surface-secondary text-text-primary rounded-xl shadow-sm focus:outline-none focus:ring-2 focus:ring-accent focus:border-accent placeholder:text-text-muted"
              autoFocus
            />
          </div>

          {/* Memory context section (Story 8.1.1) */}
          {memoryEnabled && memoryContext.length > 0 && (
            <div className="mb-6 p-4 bg-accent/10 border border-accent/30 rounded-lg">
              <div className="flex items-start gap-2 mb-3">
                <svg className="w-5 h-5 text-accent flex-shrink-0 mt-0.5" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
                </svg>
                <div className="flex-1">
                  <h3 className="text-sm font-semibold text-text-primary mb-1">
                    Memory Context
                  </h3>
                  <p className="text-xs text-text-secondary mb-2">
                    Relevant memories that may help inform your search
                  </p>
                  <div className="space-y-1.5">
                    {memoryContext.map((mem, i) => (
                      <div
                        key={i}
                        className="text-sm text-text-primary bg-surface-secondary/50 rounded px-3 py-2 border border-border-primary/50"
                      >
                        <p>{mem.memory}</p>
                        {mem.score > 0 && (
                          <span className="text-xs text-text-muted mt-1 inline-block">
                            Relevance: {(mem.score * 100).toFixed(0)}%
                          </span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {loading && (
            <div className="flex justify-center py-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-accent" />
            </div>
          )}

          {!loading && results.length === 0 && debouncedQuery && (
            <div className="text-center py-12 text-text-muted">
              <p className="text-lg">No results found</p>
              <p className="text-sm mt-1">Try a different search query or adjust your filters</p>
            </div>
          )}

          {!loading && results.length === 0 && !debouncedQuery && (
            <div className="text-center py-12 text-text-muted">
              <svg className="w-12 h-12 mx-auto mb-3 opacity-40" fill="none" viewBox="0 0 24 24" strokeWidth={1} stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" />
              </svg>
              <p className="text-lg">Search across your knowledge vaults</p>
              <p className="text-sm mt-1">
                Type a query above to find relevant documentation
              </p>
            </div>
          )}

          <div className="space-y-3">
            {results.map((r, i) => (
              <div
                key={r.id}
                ref={(el) => { resultRefs.current[i] = el; }}
              >
                <SearchResultCard 
                  result={r} 
                  isSelected={i === selectedIndex}
                  memoryInformed={memoryEnabled && memoryContext.length > 0}
                />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
