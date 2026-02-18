import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type {
  ClassificationResult,
  DocumentItem,
  IndexingJob,
  Vault,
  VaultUploadListing,
} from "../api/types";
import ConfirmDialog from "../components/ConfirmDialog";
import { useToast } from "../components/Toast";

// ─── Shared helpers ──────────────────────────────────────────────────────────

const fieldClass =
  "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    pending: "bg-warning-muted text-warning",
    running: "bg-info-muted text-info",
    completed: "bg-success-muted text-success",
    failed: "bg-danger-muted text-danger",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
        colors[status] || "bg-surface-tertiary text-text-muted"
      }`}
    >
      {status}
    </span>
  );
}

// ─── Git / GitHub panel ───────────────────────────────────────────────────────

function GitVaultPanel({ vault }: { vault: Vault }) {
  const { toast } = useToast();
  const [job, setJob] = useState<IndexingJob | null>(null);
  const [triggering, setTriggering] = useState(false);

  const loadJob = () => {
    api.listIndexingJobs(vault.id, 0, 1).then((jobs) => setJob(jobs[0] ?? null)).catch(() => {});
  };

  useEffect(() => {
    loadJob();
    const interval = setInterval(loadJob, 5000);
    return () => clearInterval(interval);
  }, [vault.id]);

  const isRunning = job?.status === "running" || job?.status === "pending";

  const handlePull = async () => {
    setTriggering(true);
    try {
      await api.triggerIndex(vault.id);
      toast("Pull & re-index started", "success");
      loadJob();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to start indexing", "error");
    } finally {
      setTriggering(false);
    }
  };

  return (
    <div className="bg-surface-secondary border border-border-primary rounded-xl p-5 space-y-4">
      <div className="flex items-start justify-between">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <svg className="w-4 h-4 text-text-muted" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M3 7.5 7.5 3m0 0L12 7.5M7.5 3v13.5m13.5 0L16.5 21m0 0L12 16.5m4.5 4.5V7.5" />
            </svg>
            <span className="text-sm font-medium text-text-primary">
              {vault.source_type === "github" ? "GitHub" : "Git"} Repository
            </span>
          </div>
          {vault.repo_url && (
            <p className="text-xs text-text-muted truncate max-w-md">{vault.repo_url}</p>
          )}
          <p className="text-xs text-text-muted">Branch: {vault.branch}</p>
        </div>
        {job && <StatusBadge status={job.status} />}
      </div>

      {isRunning && job && (
        <div className="space-y-1">
          {job.files_total > 0 && (
            <div className="w-full bg-surface-tertiary rounded-full h-1.5">
              <div
                className="bg-accent h-1.5 rounded-full transition-all duration-300"
                style={{
                  width: `${Math.min(100, (job.documents_processed / job.files_total) * 100)}%`,
                }}
              />
            </div>
          )}
          <p className="text-xs text-accent">
            {job.current_file
              ? `Processing: ${job.current_file.split("/").pop()}`
              : "Preparing…"}
          </p>
        </div>
      )}

      {job?.status === "failed" && job.error_message && (
        <p className="text-xs text-danger bg-danger-muted/30 rounded-lg px-3 py-2">
          {job.error_message}
        </p>
      )}

      {job?.status === "completed" && job.completed_at && (
        <p className="text-xs text-text-muted">
          Last indexed: {new Date(job.completed_at).toLocaleString()} — {job.documents_processed} chunks
        </p>
      )}

      <button
        onClick={handlePull}
        disabled={isRunning || triggering}
        className="w-full bg-accent text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {isRunning ? "Indexing in progress…" : "Pull & Re-index"}
      </button>
    </div>
  );
}

// ─── Upload panel ─────────────────────────────────────────────────────────────

const ACCEPTED_TYPES =
  ".md,.adoc,.html,.htm,.txt,.pdf,.docx,.doc,.csv,.pptx,.xlsx";

const CONTENT_TYPES = [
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
];

function UploadVaultPanel({ vault }: { vault: Vault }) {
  const { toast } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<VaultUploadListing | null>(null);
  const [job, setJob] = useState<IndexingJob | null>(null);
  const [uploading, setUploading] = useState(false);

  // Classification
  const [autoClassify, setAutoClassify] = useState(true);
  const [classifying, setClassifying] = useState(false);
  const [product, setProduct] = useState("");
  const [capability, setCapability] = useState("");
  const [platform, setPlatform] = useState("");
  const [contentType, setContentType] = useState("");
  const [classifySource, setClassifySource] = useState<"llm" | "heuristic" | null>(null);

  const loadUploads = () => {
    api.listUploads(vault.id).then(setUploads).catch(() => {});
  };

  const loadJob = () => {
    api.listIndexingJobs(vault.id, 0, 1).then((jobs) => setJob(jobs[0] ?? null)).catch(() => {});
  };

  useEffect(() => {
    loadUploads();
    loadJob();
    const interval = setInterval(loadJob, 5000);
    return () => clearInterval(interval);
  }, [vault.id]);

  const addFiles = (incoming: FileList | null) => {
    if (!incoming) return;
    setFiles((prev) => {
      const names = new Set(prev.map((f) => f.name));
      const next = [...prev, ...Array.from(incoming).filter((f) => !names.has(f.name))];
      if (autoClassify && next.length > 0 && !product && !contentType) {
        runAutoClassify(next[0]);
      }
      return next;
    });
  };

  const removeFile = (name: string) => setFiles((prev) => prev.filter((f) => f.name !== name));

  const runAutoClassify = async (file: File) => {
    setClassifying(true);
    try {
      const result: ClassificationResult = await api.classifyDocument({
        title: file.name.replace(/\.[^/.]+$/, "").replace(/[-_]/g, " "),
        file_path: file.name,
      });
      if (result.product) setProduct(result.product);
      if (result.capability) setCapability(result.capability);
      if (result.platform) setPlatform(result.platform);
      if (result.content_type) setContentType(result.content_type);
      setClassifySource(result.source as "llm" | "heuristic");
    } catch {
      // Non-critical — user can fill manually
    } finally {
      setClassifying(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragging(false);
    addFiles(e.dataTransfer.files);
  };

  const handleUpload = async () => {
    if (files.length === 0) return;
    setUploading(true);
    try {
      const result = await api.uploadDocuments(
        vault.id,
        files,
        { product, capability, platform, content_type: contentType },
        true,
      );
      const count = result.uploaded.length;
      const skipped = result.skipped.length;
      toast(
        `Uploaded ${count} file${count !== 1 ? "s" : ""}${skipped ? `, skipped ${skipped}` : ""}. Indexing started.`,
        "success",
      );
      setFiles([]);
      setProduct("");
      setCapability("");
      setPlatform("");
      setContentType("");
      setClassifySource(null);
      loadUploads();
      loadJob();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Upload failed", "error");
    } finally {
      setUploading(false);
    }
  };

  const isRunning = job?.status === "running" || job?.status === "pending";

  return (
    <div className="space-y-4">
      {/* Drop zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
          dragging
            ? "border-accent bg-accent/5"
            : "border-border-primary hover:border-accent/50 hover:bg-surface-hover"
        }`}
      >
        <input
          ref={fileInputRef}
          type="file"
          multiple
          accept={ACCEPTED_TYPES}
          aria-label="Upload documents"
          className="hidden"
          onChange={(e) => addFiles(e.target.files)}
        />
        <svg className="w-8 h-8 mx-auto mb-2 text-text-muted" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
        </svg>
        <p className="text-sm font-medium text-text-primary">
          Drop files here or click to browse
        </p>
        <p className="text-xs text-text-muted mt-1">
          PDF, DOCX, MD, HTML, ADOC, TXT, CSV, PPTX, XLSX
        </p>
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
          <div className="px-4 py-2 border-b border-border-primary bg-surface-tertiary flex justify-between items-center">
            <span className="text-xs font-medium text-text-muted">
              {files.length} file{files.length !== 1 ? "s" : ""} selected
            </span>
            <button
              onClick={(e) => { e.stopPropagation(); setFiles([]); }}
              className="text-xs text-danger hover:text-danger-hover"
            >
              Clear all
            </button>
          </div>
          <ul className="divide-y divide-border-primary max-h-40 overflow-y-auto">
            {files.map((f) => (
              <li key={f.name} className="flex items-center justify-between px-4 py-2">
                <span className="text-sm text-text-primary truncate max-w-xs">{f.name}</span>
                <div className="flex items-center gap-3 ml-3 shrink-0">
                  <span className="text-xs text-text-muted">
                    {(f.size / 1024).toFixed(0)} KB
                  </span>
                  <button
                    onClick={() => removeFile(f.name)}
                    aria-label={`Remove ${f.name}`}
                    className="text-text-muted hover:text-danger transition-colors"
                  >
                    <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
                      <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                    </svg>
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Classification */}
      <div className="bg-surface-secondary border border-border-primary rounded-xl p-4 space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-text-primary">Classification</h3>
          <label className="flex items-center gap-2 cursor-pointer">
            <span className="text-xs text-text-muted">Auto-classify</span>
            <div
              onClick={() => {
                const next = !autoClassify;
                setAutoClassify(next);
                if (next && files.length > 0 && !product && !contentType) {
                  runAutoClassify(files[0]);
                }
              }}
              className={`relative w-8 h-4 rounded-full transition-colors cursor-pointer ${
                autoClassify ? "bg-accent" : "bg-surface-tertiary border border-border-primary"
              }`}
            >
              <span
                className={`absolute top-0.5 w-3 h-3 rounded-full bg-white shadow transition-transform ${
                  autoClassify ? "translate-x-4" : "translate-x-0.5"
                }`}
              />
            </div>
          </label>
        </div>

        {classifySource && (
          <p className="text-xs text-text-muted">
            Auto-classified via{" "}
            <span className={classifySource === "llm" ? "text-accent" : "text-text-secondary"}>
              {classifySource === "llm" ? "AI" : "heuristics"}
            </span>
            {" "}— edit below if needed
          </p>
        )}

        {classifying && (
          <p className="text-xs text-accent animate-pulse">Classifying…</p>
        )}

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Product</label>
            <input
              type="text"
              value={product}
              onChange={(e) => setProduct(e.target.value)}
              className={fieldClass}
              placeholder="e.g. My Product"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Capability</label>
            <input
              type="text"
              value={capability}
              onChange={(e) => setCapability(e.target.value)}
              className={fieldClass}
              placeholder="e.g. Authentication"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Platform</label>
            <input
              type="text"
              value={platform}
              onChange={(e) => setPlatform(e.target.value)}
              className={fieldClass}
              placeholder="e.g. web, mobile"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Content Type</label>
            <select
              value={contentType}
              onChange={(e) => setContentType(e.target.value)}
              aria-label="Content type"
              className={fieldClass}
            >
              <option value="">— Select —</option>
              {CONTENT_TYPES.map((t) => (
                <option key={t} value={t}>{t}</option>
              ))}
            </select>
          </div>
        </div>
        <p className="text-xs text-text-muted">
          Classification applies to all uploaded files in this batch.
          {vault.metadata_extraction === "ai" && " AI auto-classification will also run during indexing."}
        </p>
      </div>

      {/* Upload button */}
      <button
        onClick={handleUpload}
        disabled={files.length === 0 || uploading}
        className="w-full bg-accent text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {uploading ? "Uploading…" : `Upload & Index ${files.length > 0 ? `(${files.length} file${files.length !== 1 ? "s" : ""})` : ""}`}
      </button>

      {/* Indexing progress */}
      {isRunning && job && (
        <div className="bg-surface-secondary border border-border-primary rounded-xl p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-text-primary">Indexing in progress</span>
            <StatusBadge status={job.status} />
          </div>
          {job.files_total > 0 && (
            <div className="w-full bg-surface-tertiary rounded-full h-1.5">
              <div
                className="bg-accent h-1.5 rounded-full transition-all duration-300"
                style={{
                  width: `${Math.min(100, (job.documents_processed / job.files_total) * 100)}%`,
                }}
              />
            </div>
          )}
          {job.current_file && (
            <p className="text-xs text-accent truncate">
              Processing: {job.current_file.split("/").pop()}
            </p>
          )}
        </div>
      )}

      {/* Existing uploads */}
      {uploads && uploads.total > 0 && (
        <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
          <div className="px-4 py-2 border-b border-border-primary bg-surface-tertiary">
            <span className="text-xs font-medium text-text-muted">
              {uploads.total} file{uploads.total !== 1 ? "s" : ""} in vault
            </span>
          </div>
          <ul className="divide-y divide-border-primary max-h-48 overflow-y-auto">
            {uploads.files.map((f) => (
              <li key={f.filename} className="flex items-center justify-between px-4 py-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="text-xs bg-surface-tertiary text-text-muted px-1.5 py-0.5 rounded">
                    {f.suffix}
                  </span>
                  <span className="text-sm text-text-primary truncate">{f.filename}</span>
                </div>
                <span className="text-xs text-text-muted ml-3 shrink-0">
                  {(f.size / 1024).toFixed(0)} KB
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// ─── Manual entry panel ───────────────────────────────────────────────────────

function ManualVaultPanel({ vault }: { vault: Vault }) {
  const { toast } = useToast();
  const [entries, setEntries] = useState<DocumentItem[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null);

  const loadEntries = () => {
    api.listDocuments(0, 100, vault.id).then((docs) => {
      setEntries(docs.filter((d) => d.file_path.startsWith("manual/")));
    });
  };

  useEffect(() => { loadEntries(); }, [vault.id]);

  const handleAdd = async () => {
    if (!title.trim() || content.length < 10) return;
    try {
      await api.addKnowledge({ vault_id: vault.id, title, content });
      setTitle("");
      setContent("");
      toast("Knowledge entry added", "success");
      loadEntries();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to add knowledge", "error");
    }
  };

  const handleSaveEdit = async () => {
    if (!editingId) return;
    try {
      await api.updateKnowledge(editingId, { title: editTitle || undefined, content: editContent || undefined });
      toast("Entry updated", "success");
      setEditingId(null);
      loadEntries();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update entry", "error");
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteKnowledge(deleteTarget.id);
      toast("Entry deleted", "success");
      setDeleteTarget(null);
      loadEntries();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to delete", "error");
    }
  };

  return (
    <div className="space-y-4">
      <div className="bg-surface-secondary border border-border-primary rounded-xl p-5">
        <h3 className="font-semibold text-text-primary mb-4">Add Knowledge Entry</h3>
        <div className="space-y-3">
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Title</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className={fieldClass}
              placeholder="Knowledge entry title"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Content</label>
            <textarea
              value={content}
              onChange={(e) => setContent(e.target.value)}
              rows={5}
              className={fieldClass}
              placeholder="Knowledge content (min 10 characters)..."
            />
          </div>
          <button
            onClick={handleAdd}
            disabled={!title.trim() || content.length < 10}
            className="bg-accent text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50"
          >
            Add Entry
          </button>
        </div>
      </div>

      <div className="space-y-3">
        {entries.map((entry) => (
          <div key={entry.id} className="bg-surface-secondary border border-border-primary rounded-xl p-4">
            {editingId === entry.id ? (
              <div className="space-y-3">
                <input
                  type="text"
                  value={editTitle}
                  onChange={(e) => setEditTitle(e.target.value)}
                  className={fieldClass}
                  placeholder="Title"
                />
                <textarea
                  value={editContent}
                  onChange={(e) => setEditContent(e.target.value)}
                  rows={4}
                  className={fieldClass}
                  placeholder="Content (min 10 characters)"
                />
                <div className="flex gap-2">
                  <button
                    onClick={handleSaveEdit}
                    disabled={editContent.length < 10}
                    className="text-xs bg-accent text-white px-3 py-1.5 rounded-lg hover:bg-accent-hover disabled:opacity-50"
                  >
                    Save
                  </button>
                  <button
                    onClick={() => setEditingId(null)}
                    className="text-xs bg-surface-tertiary text-text-secondary px-3 py-1.5 rounded-lg hover:bg-surface-hover"
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex justify-between items-start">
                <div className="flex-1 min-w-0">
                  <h3 className="font-medium text-text-primary">{entry.title}</h3>
                  <p className="text-sm text-text-muted mt-1 line-clamp-2">{entry.content}</p>
                </div>
                <div className="flex gap-2 ml-3 shrink-0">
                  <button
                    onClick={() => { setEditingId(entry.id); setEditTitle(entry.title); setEditContent(entry.content); }}
                    className="text-xs bg-accent-muted text-accent-hover px-3 py-1.5 rounded-lg hover:bg-accent-muted/80"
                  >
                    Edit
                  </button>
                  <button
                    onClick={() => setDeleteTarget({ id: entry.id, title: entry.title })}
                    className="text-xs bg-danger-muted text-danger px-3 py-1.5 rounded-lg hover:bg-danger-muted/80"
                  >
                    Delete
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
        {entries.length === 0 && (
          <div className="text-center py-12 text-text-muted">No manual knowledge entries yet</div>
        )}
      </div>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Knowledge Entry"
        message={`Are you sure you want to delete "${deleteTarget?.title}"? This action cannot be undone.`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function KnowledgePage() {
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVaultId, setSelectedVaultId] = useState("");

  useEffect(() => {
    api.listVaults().then((v) => {
      setVaults(v);
      if (v.length > 0 && !selectedVaultId) setSelectedVaultId(v[0].id);
    });
  }, []);

  const selectedVault = vaults.find((v) => v.id === selectedVaultId) ?? null;

  const vaultTypeLabel = selectedVault
    ? selectedVault.source_type === "git" || selectedVault.source_type === "github"
      ? "Git Repository"
      : selectedVault.source_type === "upload"
      ? "Document Vault"
      : selectedVault.source_type === "manual"
      ? "Manual Entries"
      : selectedVault.source_type
    : "";

  return (
    <div className="p-6 max-w-3xl">
      <h1 className="text-2xl font-bold text-text-primary mb-1">Knowledge</h1>
      <p className="text-sm text-text-secondary mb-6">
        Select a vault to manage its knowledge content
      </p>

      {/* Vault selector */}
      <div className="flex items-center gap-4 mb-6">
        <div className="flex-1">
          <select
            value={selectedVaultId}
            onChange={(e) => setSelectedVaultId(e.target.value)}
            aria-label="Select vault"
            className="w-full border border-border-primary bg-surface-secondary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent"
          >
            {vaults.length === 0 && <option value="">No vaults configured</option>}
            {vaults.map((v) => (
              <option key={v.id} value={v.id}>{v.name}</option>
            ))}
          </select>
        </div>
        {selectedVault && (
          <span className="text-xs bg-surface-tertiary text-text-secondary px-2.5 py-1 rounded-lg border border-border-primary shrink-0">
            {vaultTypeLabel}
          </span>
        )}
      </div>

      {!selectedVault && (
        <div className="text-center py-16 text-text-muted">
          No vaults available. Create one on the Vaults page.
        </div>
      )}

      {selectedVault &&
        (selectedVault.source_type === "git" || selectedVault.source_type === "github") && (
          <GitVaultPanel vault={selectedVault} />
        )}

      {selectedVault && selectedVault.source_type === "upload" && (
        <UploadVaultPanel vault={selectedVault} />
      )}

      {selectedVault && selectedVault.source_type === "manual" && (
        <ManualVaultPanel vault={selectedVault} />
      )}

      {selectedVault &&
        selectedVault.source_type !== "git" &&
        selectedVault.source_type !== "github" &&
        selectedVault.source_type !== "upload" &&
        selectedVault.source_type !== "manual" && (
          <div className="text-center py-16 text-text-muted">
            Local vaults are indexed from the server filesystem. Use the Indexing page to trigger re-indexing.
          </div>
        )}
    </div>
  );
}
