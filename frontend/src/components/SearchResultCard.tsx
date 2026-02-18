import type { SearchResult } from "../api/types";

interface Props {
  result: SearchResult;
  isSelected?: boolean;
}

export default function SearchResultCard({ result, isSelected }: Props) {
  return (
    <div
      className={`bg-surface-secondary border rounded-xl p-5 hover:border-border-secondary transition-all ${
        isSelected ? "border-accent ring-1 ring-accent/30" : "border-border-primary"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <h3 className="font-semibold text-text-primary truncate">
            {result.title || "Untitled"}
          </h3>
          <p className="text-xs text-text-muted mt-0.5 truncate">{result.file_path}</p>
        </div>
        <span className="inline-flex items-center rounded-full bg-accent-muted px-2.5 py-0.5 text-xs font-medium text-accent-hover whitespace-nowrap">
          {(result.score * 100).toFixed(1)}%
        </span>
      </div>

      <p className="mt-3 text-sm text-text-secondary line-clamp-3">{result.content}</p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {result.vault_name && (
          <span className="inline-flex items-center rounded-md bg-accent-muted px-2 py-0.5 text-xs font-medium text-accent-hover">
            {result.vault_name}
          </span>
        )}
        {result.product && (
          <span className="inline-flex items-center rounded-md bg-info-muted px-2 py-0.5 text-xs text-info">
            {result.product}
          </span>
        )}
        {result.capability && (
          <span className="inline-flex items-center rounded-md bg-success-muted px-2 py-0.5 text-xs text-success">
            {result.capability}
          </span>
        )}
        {result.platform && (
          <span className="inline-flex items-center rounded-md bg-warning-muted px-2 py-0.5 text-xs text-warning">
            {result.platform}
          </span>
        )}
        {result.content_type && (
          <span className="inline-flex items-center rounded-md bg-[rgba(168,85,247,0.15)] px-2 py-0.5 text-xs text-purple-400">
            {result.content_type}
          </span>
        )}
      </div>
    </div>
  );
}
