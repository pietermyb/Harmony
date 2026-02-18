import { useState } from "react";
import type { MemoryItem } from "../api/types";

interface Props {
  memory: MemoryItem;
  onDelete: (id: string) => Promise<void>;
}

export default function MemoryCard({ memory, onDelete }: Props) {
  const [isDeleting, setIsDeleting] = useState(false);

  const handleDelete = async () => {
    if (!confirm("Delete this memory? This action cannot be undone.")) {
      return;
    }
    setIsDeleting(true);
    try {
      await onDelete(memory.id);
    } catch (error) {
      alert("Failed to delete memory");
      setIsDeleting(false);
    }
  };

  const formatDate = (dateString?: string) => {
    if (!dateString) return "Unknown";
    try {
      return new Date(dateString).toLocaleString();
    } catch {
      return dateString;
    }
  };

  return (
    <div className="bg-surface-secondary border border-border-primary rounded-lg p-4 hover:border-border-secondary transition-colors">
      <div className="flex items-start justify-between gap-3">
        <div className="flex-1 min-w-0">
          <p className="text-sm text-text-primary whitespace-pre-wrap break-words">
            {memory.memory || "(Empty memory)"}
          </p>
          
          {/* Metadata tags */}
          <div className="mt-3 flex flex-wrap gap-1.5">
            {memory.score !== undefined && memory.score > 0 && (
              <span className="inline-flex items-center rounded-md bg-accent-muted px-2 py-0.5 text-xs font-medium text-accent-hover">
                Score: {(memory.score * 100).toFixed(0)}%
              </span>
            )}
            {memory.metadata?.session_id ? (
              <span className="inline-flex items-center rounded-md bg-info-muted px-2 py-0.5 text-xs text-info">
                Session: {String(memory.metadata.session_id).substring(0, 8)}
              </span>
            ) : null}
            {memory.metadata?.type ? (
              <span className="inline-flex items-center rounded-md bg-success-muted px-2 py-0.5 text-xs text-success">
                {String(memory.metadata.type)}
              </span>
            ) : null}
          </div>

          {/* Timestamp */}
          <p className="text-xs text-text-muted mt-2">
            {memory.created_at ? (
              <>Created: {formatDate(memory.created_at)}</>
            ) : (
              <>No timestamp</>
            )}
          </p>
        </div>

        {/* Delete button */}
        <button
          onClick={handleDelete}
          disabled={isDeleting}
          className="flex-shrink-0 p-2 text-text-muted hover:text-error hover:bg-error-muted rounded-lg transition-colors disabled:opacity-50"
          title="Delete memory"
        >
          {isDeleting ? (
            <div className="animate-spin rounded-full h-4 w-4 border-b-2 border-error" />
          ) : (
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
            </svg>
          )}
        </button>
      </div>
    </div>
  );
}
