import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentItem } from "../api/types";
import { useToast } from "./Toast";

interface Props {
  document: DocumentItem;
  vaultName?: string;
  onClose: () => void;
  onClassified?: () => void;
}

export default function DocumentPanel({ document, vaultName, onClose, onClassified }: Props) {
  const { toast } = useToast();
  const [product, setProduct] = useState(document.product || "");
  const [capability, setCapability] = useState(document.capability || "");
  const [platform, setPlatform] = useState(document.platform || "");
  const [contentType, setContentType] = useState(document.content_type || "");
  const [saving, setSaving] = useState(false);
  const [dirty, setDirty] = useState(false);

  useEffect(() => {
    setProduct(document.product || "");
    setCapability(document.capability || "");
    setPlatform(document.platform || "");
    setContentType(document.content_type || "");
    setDirty(false);
  }, [document.id]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.updateDocumentClassification(document.id, {
        product,
        capability,
        platform,
        content_type: contentType,
      });
      toast("Classification saved for all chunks of this file", "success");
      setDirty(false);
      onClassified?.();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to save classification", "error");
    } finally {
      setSaving(false);
    }
  };

  const fieldClass =
    "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-1.5 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

  const metaRow = (label: string, value: string) =>
    value ? (
      <div className="flex gap-2 text-xs">
        <span className="text-text-muted w-24 shrink-0">{label}</span>
        <span className="text-text-primary break-all">{value}</span>
      </div>
    ) : null;

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-30 bg-black/20"
        onClick={onClose}
        aria-hidden="true"
      />

      {/* Panel */}
      <div className="fixed right-0 top-0 bottom-0 z-40 w-[420px] bg-surface-primary border-l border-border-primary flex flex-col shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-border-primary shrink-0">
          <div className="flex-1 min-w-0">
            <h2 className="font-semibold text-text-primary truncate text-sm">
              {document.title || "Untitled"}
            </h2>
            <p className="text-xs text-text-muted truncate mt-0.5">{document.file_path}</p>
          </div>
          <button
            onClick={onClose}
            className="ml-3 shrink-0 p-1.5 rounded-lg hover:bg-surface-hover text-text-muted hover:text-text-primary transition-colors"
            aria-label="Close panel"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Scrollable body */}
        <div className="flex-1 overflow-y-auto px-5 py-4 space-y-5">
          {/* Metadata */}
          <section>
            <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider mb-2">
              Details
            </h3>
            <div className="space-y-1.5 bg-surface-secondary border border-border-primary rounded-lg p-3">
              {metaRow("Vault", vaultName || "")}
              {metaRow("Chunk", `#${document.chunk_index}`)}
              {metaRow("Version", document.version)}
              {metaRow("Created", document.created_at ? new Date(document.created_at).toLocaleString() : "")}
            </div>
          </section>

          {/* Classification */}
          <section>
            <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider mb-2">
              Classification
            </h3>
            <div className="space-y-2.5 bg-surface-secondary border border-border-primary rounded-lg p-3">
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Product</label>
                <input
                  type="text"
                  value={product}
                  onChange={(e) => { setProduct(e.target.value); setDirty(true); }}
                  className={fieldClass}
                  placeholder="e.g. Backbase Platform"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Capability</label>
                <input
                  type="text"
                  value={capability}
                  onChange={(e) => { setCapability(e.target.value); setDirty(true); }}
                  className={fieldClass}
                  placeholder="e.g. Authentication"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Platform</label>
                <input
                  type="text"
                  value={platform}
                  onChange={(e) => { setPlatform(e.target.value); setDirty(true); }}
                  className={fieldClass}
                  placeholder="e.g. web, mobile, iOS"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-text-secondary mb-1">Content Type</label>
                <select
                  value={contentType}
                  onChange={(e) => { setContentType(e.target.value); setDirty(true); }}
                  aria-label="Content type"
                  className={fieldClass}
                >
                  <option value="">— Select type —</option>
                  {[
                    "guide",
                    "api-reference",
                    "tutorial",
                    "overview",
                    "release-notes",
                    "specification",
                    "documentation",
                    "data",
                    "presentation",
                    "other",
                  ].map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
              </div>

              {dirty && (
                <button
                  onClick={handleSave}
                  disabled={saving}
                  className="w-full bg-accent text-white text-xs font-medium px-3 py-2 rounded-lg hover:bg-accent-hover disabled:opacity-50 transition-colors"
                >
                  {saving ? "Saving…" : "Save Classification"}
                </button>
              )}
            </div>
          </section>

          {/* Content preview */}
          <section>
            <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider mb-2">
              Content Preview
            </h3>
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-secondary whitespace-pre-wrap leading-relaxed line-clamp-[20]">
                {document.content}
              </p>
            </div>
          </section>

          {/* Metadata JSON */}
          {document.metadata && Object.keys(document.metadata).length > 0 && (
            <section>
              <h3 className="text-xs font-semibold text-text-muted uppercase tracking-wider mb-2">
                Raw Metadata
              </h3>
              <pre className="bg-surface-secondary border border-border-primary rounded-lg p-3 text-xs text-text-muted overflow-x-auto">
                {JSON.stringify(document.metadata, null, 2)}
              </pre>
            </section>
          )}
        </div>
      </div>
    </>
  );
}
