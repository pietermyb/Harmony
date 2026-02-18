import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { SearchResult, SearchResponse, Vault } from "../api/types";
import FilterPanel from "../components/FilterPanel";
import SearchResultCard from "../components/SearchResultCard";
import { useDebounce } from "../hooks/useDebounce";
import { useSearchCache } from "../hooks/useSearchCache";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [topK, setTopK] = useState(10);
  const [filters, setFilters] = useState<Record<string, string[]>>({});
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVaultIds, setSelectedVaultIds] = useState<string[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const resultRefs = useRef<(HTMLDivElement | null)[]>([]);
  const { get: getCached, set: setCached } = useSearchCache<SearchResponse>();

  const debouncedQuery = useDebounce(query, 300);

  useEffect(() => {
    api.listVaults(true).then(setVaults).catch(() => {});
  }, []);

  const doSearch = useCallback(async () => {
    if (!debouncedQuery.trim()) {
      setResults([]);
      return;
    }

    const vaultIds = selectedVaultIds.length > 0 ? selectedVaultIds : undefined;
    const activeFilters = Object.fromEntries(
      Object.entries(filters).filter(([, v]) => v.length > 0),
    );
    const filtersArg =
      Object.keys(activeFilters).length > 0 ? activeFilters : undefined;

    const cacheKey = JSON.stringify({ q: debouncedQuery, topK, vaultIds, filters: filtersArg });
    const cached = getCached(cacheKey);
    if (cached) {
      setResults(cached.results);
      setSelectedIndex(-1);
      return;
    }

    setLoading(true);
    try {
      const response = await api.search(debouncedQuery, topK, vaultIds, filtersArg);
      setCached(cacheKey, response);
      setResults(response.results);
      setSelectedIndex(-1);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, [debouncedQuery, topK, selectedVaultIds, filters, getCached, setCached]);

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
                <SearchResultCard result={r} isSelected={i === selectedIndex} />
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
