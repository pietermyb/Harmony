import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { SearchResult, Vault } from "../api/types";
import FilterPanel from "../components/FilterPanel";
import SearchResultCard from "../components/SearchResultCard";
import { useDebounce } from "../hooks/useDebounce";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [topK, setTopK] = useState(10);
  const [filters, setFilters] = useState<Record<string, string[]>>({});
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVaultIds, setSelectedVaultIds] = useState<string[]>([]);

  const debouncedQuery = useDebounce(query, 300);

  useEffect(() => {
    api.listVaults(true).then(setVaults).catch(() => {});
  }, []);

  const doSearch = useCallback(async () => {
    if (!debouncedQuery.trim()) {
      setResults([]);
      return;
    }
    setLoading(true);
    try {
      const vaultIds = selectedVaultIds.length > 0 ? selectedVaultIds : undefined;
      const activeFilters = Object.fromEntries(
        Object.entries(filters).filter(([_, v]) => v.length > 0),
      );
      const response = await api.search(
        debouncedQuery,
        topK,
        vaultIds,
        Object.keys(activeFilters).length > 0 ? activeFilters : undefined,
      );
      setResults(response.results);
    } catch {
      setResults([]);
    } finally {
      setLoading(false);
    }
  }, [debouncedQuery, topK, selectedVaultIds, filters]);

  useEffect(() => {
    doSearch();
  }, [doSearch]);

  return (
    <div className="flex h-full">
      <div className="w-64 border-r border-gray-200 bg-white p-5 overflow-y-auto">
        <h2 className="text-sm font-semibold text-gray-900 mb-4">Filters</h2>

        <div className="mb-5">
          <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
            Vault Scope
          </p>
          <select
            multiple
            value={selectedVaultIds}
            onChange={(e) =>
              setSelectedVaultIds(
                Array.from(e.target.selectedOptions, (o) => o.value),
              )
            }
            className="w-full text-sm border border-gray-300 rounded-lg p-2"
          >
            {vaults.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name}
              </option>
            ))}
          </select>
          <p className="text-xs text-gray-400 mt-1">
            {selectedVaultIds.length === 0 ? "All vaults" : `${selectedVaultIds.length} selected`}
          </p>
        </div>

        <FilterPanel
          filters={filters}
          onFiltersChange={setFilters}
          topK={topK}
          onTopKChange={setTopK}
        />
      </div>

      <div className="flex-1 p-6">
        <div className="max-w-3xl mx-auto">
          <div className="mb-6">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search the knowledge vault..."
              className="w-full text-lg px-5 py-3 border border-gray-300 rounded-xl shadow-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
              autoFocus
            />
          </div>

          {loading && (
            <div className="flex justify-center py-12">
              <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-indigo-600" />
            </div>
          )}

          {!loading && results.length === 0 && debouncedQuery && (
            <div className="text-center py-12 text-gray-500">
              <p className="text-lg">No results found</p>
              <p className="text-sm mt-1">Try a different search query or adjust your filters</p>
            </div>
          )}

          {!loading && results.length === 0 && !debouncedQuery && (
            <div className="text-center py-12 text-gray-400">
              <p className="text-4xl mb-3">🔍</p>
              <p className="text-lg">Search across your knowledge vaults</p>
              <p className="text-sm mt-1">
                Type a query above to find relevant documentation
              </p>
            </div>
          )}

          <div className="space-y-3">
            {results.map((r) => (
              <SearchResultCard key={r.id} result={r} />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
