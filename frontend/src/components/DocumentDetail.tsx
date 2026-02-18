import type { DocumentItem } from "../api/types";

interface Props {
  document: DocumentItem;
  vaultName?: string;
  onClose: () => void;
}

export default function DocumentDetail({ document: doc, vaultName, onClose }: Props) {
  return (
    <div className="bg-surface-secondary border border-border-primary rounded-xl p-5 mt-4">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h3 className="font-semibold text-text-primary">{doc.title || "Untitled"}</h3>
          <p className="text-xs text-text-muted mt-0.5">{doc.file_path}</p>
        </div>
        <button onClick={onClose} className="text-text-muted hover:text-text-primary p-1">
          <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      <div className="flex flex-wrap gap-2 mb-4">
        {vaultName && (
          <span className="text-xs bg-accent-muted text-accent-hover px-2 py-0.5 rounded-md">
            {vaultName}
          </span>
        )}
        {doc.product && (
          <span className="text-xs bg-info-muted text-info px-2 py-0.5 rounded-md">
            {doc.product}
          </span>
        )}
        {doc.version && (
          <span className="text-xs bg-warning-muted text-warning px-2 py-0.5 rounded-md">
            v{doc.version}
          </span>
        )}
        {doc.capability && (
          <span className="text-xs bg-success-muted text-success px-2 py-0.5 rounded-md">
            {doc.capability}
          </span>
        )}
        {doc.platform && (
          <span className="text-xs bg-warning-muted text-warning px-2 py-0.5 rounded-md">
            {doc.platform}
          </span>
        )}
        <span className="text-xs bg-surface-tertiary text-text-muted px-2 py-0.5 rounded-md">
          Chunk #{doc.chunk_index}
        </span>
      </div>

      <pre className="text-sm text-text-secondary whitespace-pre-wrap bg-surface-tertiary p-4 rounded-lg leading-relaxed max-h-96 overflow-y-auto">
        {doc.content}
      </pre>

      {Object.keys(doc.metadata).length > 0 && (
        <details className="mt-3">
          <summary className="text-xs text-text-muted cursor-pointer hover:text-text-secondary">
            Metadata
          </summary>
          <pre className="text-xs text-text-muted bg-surface-tertiary p-3 rounded-lg mt-2 overflow-x-auto">
            {JSON.stringify(doc.metadata, null, 2)}
          </pre>
        </details>
      )}
    </div>
  );
}
