import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { SearchFacets } from "../api/types";

interface Props {
  filters: Record<string, string[]>;
  onFiltersChange: (filters: Record<string, string[]>) => void;
  topK: number;
  onTopKChange: (k: number) => void;
}

const FACET_LABELS: Record<string, string> = {
  product: "Product",
  capability: "Capability",
  platform: "Platform",
  content_type: "Content Type",
};

export default function FilterPanel({ filters, onFiltersChange, topK, onTopKChange }: Props) {
  const [facets, setFacets] = useState<SearchFacets | null>(null);

  useEffect(() => {
    api.getFacets().then(setFacets).catch(() => {});
  }, []);

  const toggleFilter = (key: string, value: string) => {
    const current = filters[key] || [];
    const updated = current.includes(value)
      ? current.filter((v) => v !== value)
      : [...current, value];
    onFiltersChange({ ...filters, [key]: updated });
  };

  const clearAll = () => onFiltersChange({});

  const hasActiveFilters = Object.values(filters).some((v) => v.length > 0);

  return (
    <div className="space-y-5">
      <div>
        <label className="text-xs font-medium text-text-muted uppercase tracking-wider">
          Results: {topK}
        </label>
        <input
          type="range"
          min={5}
          max={50}
          step={5}
          value={topK}
          onChange={(e) => onTopKChange(Number(e.target.value))}
          className="w-full mt-1"
        />
      </div>

      {hasActiveFilters && (
        <button
          onClick={clearAll}
          className="text-xs text-accent hover:text-accent-hover font-medium"
        >
          Clear all filters
        </button>
      )}

      {facets &&
        Object.entries(FACET_LABELS).map(([key, label]) => {
          const values = facets[key as keyof SearchFacets] as string[] | undefined;
          if (!values?.length) return null;
          return (
            <div key={key}>
              <p className="text-xs font-medium text-text-muted uppercase tracking-wider mb-2">
                {label}
              </p>
              <div className="space-y-1 max-h-40 overflow-y-auto">
                {values.map((val) => (
                  <label key={val} className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer hover:text-text-primary">
                    <input
                      type="checkbox"
                      checked={(filters[key] || []).includes(val)}
                      onChange={() => toggleFilter(key, val)}
                      className="rounded border-border-secondary bg-surface-tertiary text-accent focus:ring-accent"
                    />
                    <span className="truncate">{val}</span>
                  </label>
                ))}
              </div>
            </div>
          );
        })}
    </div>
  );
}
