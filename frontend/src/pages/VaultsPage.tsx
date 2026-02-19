import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api/client";
import type {
  ApiAuthType,
  ClassificationResult,
  CreateVaultRequest,
  DocumentItem,
  IndexingJob,
  Vault,
  VaultStatusResponse,
  VaultUploadListing,
} from "../api/types";
import ConfirmDialog from "../components/ConfirmDialog";
import CreateVaultDialog from "../components/CreateVaultDialog";
import { useToast } from "../components/Toast";

// ─── Shared helpers ───────────────────────────────────────────────────────────

const fieldClass =
  "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, string> = {
    pending: "bg-warning-muted text-warning",
    running: "bg-info-muted text-info",
    completed: "bg-success-muted text-success",
    failed: "bg-danger-muted text-danger",
    paused: "bg-surface-tertiary text-text-muted",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
        colors[status] ?? "bg-surface-tertiary text-text-muted"
      }`}
    >
      {status}
    </span>
  );
}

// ─── Indexing status panel ────────────────────────────────────────────────────

function IndexingStatusPanel({
  vaultId,
  sourceType,
  onJobLoaded,
  onIndexStarted,
}: {
  vaultId: string;
  sourceType: string;
  onJobLoaded?: (job: IndexingJob | null) => void;
  onIndexStarted?: () => void;
}) {
  const { toast } = useToast();
  const [job, setJob] = useState<IndexingJob | null>(null);
  const [triggering, setTriggering] = useState(false);

  const loadJob = useCallback(() => {
    api
      .listIndexingJobs(vaultId, 0, 1)
      .then((jobs) => {
        const j = jobs[0] ?? null;
        setJob(j);
        onJobLoaded?.(j);
      })
      .catch(() => {});
  }, [vaultId, onJobLoaded]);

  useEffect(() => {
    loadJob();
    const interval = setInterval(loadJob, 5000);
    return () => clearInterval(interval);
  }, [loadJob]);

  const isRunning = job?.status === "running" || job?.status === "pending";

  const handleTrigger = async () => {
    setTriggering(true);
    try {
      await api.triggerIndex(vaultId);
      toast("Indexing started", "success");
      onIndexStarted?.();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to start indexing", "error");
    } finally {
      setTriggering(false);
    }
  };

  const handlePause = async () => {
    if (!job) return;
    try {
      await api.pauseIndexingJob(job.id);
      toast("Job paused — resume it any time", "success");
      loadJob();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to pause job", "error");
    }
  };

  const handleResume = async () => {
    try {
      await api.resumeIndexing(vaultId);
      toast("Indexing resumed", "success");
      onIndexStarted?.();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to resume indexing", "error");
    }
  };

  const progressPct =
    job && job.files_total > 0
      ? Math.min(100, (job.files_processed / job.files_total) * 100)
      : 0;

  return (
    <div className="bg-surface-tertiary rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <h3 className="text-sm font-semibold text-text-primary">Indexing Status</h3>
        <div className="flex items-center gap-2">
          {job && <StatusBadge status={job.status} />}
          {isRunning && (
            <button
              onClick={handlePause}
              className="text-xs text-warning font-medium hover:opacity-80 transition-opacity"
            >
              Pause
            </button>
          )}
          {job?.status === "paused" && (
            <button
              onClick={handleResume}
              className="text-xs text-accent font-medium hover:opacity-80 transition-opacity"
            >
              Resume
            </button>
          )}
          {sourceType !== "manual" && !isRunning && job?.status !== "paused" && (
            <button
              onClick={handleTrigger}
              disabled={triggering}
              className="text-xs text-accent font-medium hover:opacity-80 disabled:opacity-50 transition-opacity"
            >
              {triggering ? "Starting…" : job ? "Re-index" : "Index now"}
            </button>
          )}
        </div>
      </div>

      {/* Progress bar */}
      {(isRunning || job?.status === "paused") && job && (
        <div className="space-y-1">
          <div className="w-full bg-surface-secondary rounded-full h-1.5">
            <div
              className="bg-accent h-1.5 rounded-full transition-all duration-300"
              style={{ width: `${progressPct}%` }}
            />
          </div>
          <div className="flex items-center justify-between text-xs text-text-muted">
            <span>
              {job.files_processed.toLocaleString()}
              {job.files_total > 0 && ` of ${job.files_total.toLocaleString()}`} files
              {job.documents_processed > 0 && ` • ${job.documents_processed.toLocaleString()} chunks`}
            </span>
            {job.files_total > 0 && <span>{Math.round(progressPct)}%</span>}
          </div>
          {job.current_file && isRunning && (
            <div className="flex items-center gap-1.5 text-xs text-accent">
              <svg className="w-3 h-3 animate-spin shrink-0" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
              </svg>
              <span className="truncate" title={job.current_file}>
                {job.current_file.split("/").pop()}
              </span>
            </div>
          )}
        </div>
      )}

      {/* Summary row */}
      {job && !isRunning && job.status !== "paused" && (
        <div className="grid grid-cols-3 gap-3 text-xs">
          <div>
            <p className="text-text-muted">Documents</p>
            <p className="font-medium text-text-primary">{job.documents_processed.toLocaleString()}</p>
          </div>
          <div>
            <p className="text-text-muted">Files</p>
            <p className="font-medium text-text-primary">{job.files_total.toLocaleString()}</p>
          </div>
          <div>
            <p className="text-text-muted">Commit</p>
            <p className="font-mono text-text-primary">{job.commit_sha ? job.commit_sha.slice(0, 7) : "—"}</p>
          </div>
          {job.completed_at && (
            <div className="col-span-3">
              <p className="text-text-muted">Completed</p>
              <p className="text-text-primary">{new Date(job.completed_at).toLocaleString()}</p>
            </div>
          )}
        </div>
      )}

      {job?.error_message && (
        <p className="text-xs text-danger bg-danger-muted/30 rounded-lg px-3 py-2">
          {job.error_message}
        </p>
      )}

      {!job && (
        <p className="text-xs text-text-muted">No indexing jobs yet</p>
      )}
    </div>
  );
}

// ─── Edit form ────────────────────────────────────────────────────────────────

function VaultEditForm({
  vault,
  onSaved,
  onCancel,
}: {
  vault: Vault;
  onSaved: (updated: Vault) => void;
  onCancel: () => void;
}) {
  const { toast } = useToast();
  const [form, setForm] = useState({
    name: vault.name,
    description: vault.description,
    branch: vault.branch,
    repo_url: vault.repo_url ?? "",
    file_extensions: vault.file_extensions.join(", "),
    exclude_patterns: vault.exclude_patterns.join(", "),
    docs_base_url: vault.docs_base_url ?? "",
    local_path: vault.local_path ?? "",
    metadata_extraction: vault.metadata_extraction,
    version_aware: vault.version_aware,
    enabled: vault.enabled,
    github_token: "",
    api_base_url: vault.api_base_url ?? "",
    api_spec_url: vault.api_spec_url ?? "/openapi.json",
    api_auth_type: vault.api_auth_type ?? "none",
    api_auth_username: vault.api_auth_username ?? "",
    api_auth_password: "",
    api_auth_token: "",
    api_endpoints: (vault.api_endpoints ?? []).join(", "),
    api_exclude_endpoints: (vault.api_exclude_endpoints ?? []).join(", "),
    api_timeout: vault.api_timeout ?? 30,
  });
  const [saving, setSaving] = useState(false);
  const [showToken, setShowToken] = useState(false);

  const handleSave = async () => {
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        name: form.name,
        description: form.description,
        enabled: form.enabled,
      };

      if (vault.source_type === "api") {
        payload.api_base_url = form.api_base_url;
        payload.api_spec_url = form.api_spec_url;
        payload.api_auth_type = form.api_auth_type;
        payload.api_auth_username = form.api_auth_username;
        const endpoints = form.api_endpoints.split(",").map((s) => s.trim()).filter(Boolean);
        payload.api_endpoints = endpoints.length ? endpoints : null;
        const excludeEndpoints = form.api_exclude_endpoints.split(",").map((s) => s.trim()).filter(Boolean);
        payload.api_exclude_endpoints = excludeEndpoints;
        payload.api_timeout = form.api_timeout;
        if (form.api_auth_password) payload.api_auth_password = form.api_auth_password;
        if (form.api_auth_token) payload.api_auth_token = form.api_auth_token;
      } else {
        payload.branch = form.branch;
        payload.file_extensions = form.file_extensions.split(",").map((s) => s.trim()).filter(Boolean);
        payload.exclude_patterns = form.exclude_patterns.split(",").map((s) => s.trim()).filter(Boolean);
        payload.docs_base_url = form.docs_base_url || undefined;
        payload.local_path = form.local_path || undefined;
        payload.metadata_extraction = form.metadata_extraction;
        payload.version_aware = form.version_aware;
        if (vault.source_type === "git" || vault.source_type === "github") {
          payload.repo_url = form.repo_url;
        }
        if (form.github_token) payload.github_token = form.github_token;
      }

      const updated = await api.updateVault(vault.id, payload as Partial<Vault>);
      toast("Vault updated", "success");
      onSaved(updated);
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update vault", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4">
        <div className="col-span-2">
          <label className="block text-xs font-medium text-text-secondary mb-1">Name</label>
          <input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className={fieldClass} placeholder="Vault name" />
        </div>
        <div className="col-span-2">
          <label className="block text-xs font-medium text-text-secondary mb-1">Description</label>
          <input type="text" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className={fieldClass} placeholder="Optional description" />
        </div>

        {/* ── Git / GitHub fields ── */}
        {(vault.source_type === "git" || vault.source_type === "github") && (
          <>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Repository URL</label>
              <input type="text" value={form.repo_url} onChange={(e) => setForm({ ...form, repo_url: e.target.value })} className={fieldClass} placeholder={vault.source_type === "github" ? "https://github.com/org/repo" : "git@github.com:org/repo.git"} />
            </div>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Branch</label>
              <input type="text" value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} className={fieldClass} placeholder="e.g. main" />
            </div>
          </>
        )}
        {vault.source_type === "github" && (
          <div className="col-span-2">
            <label className="block text-xs font-medium text-text-secondary mb-1">
              Personal Access Token
              {vault.github_token_set && <span className="ml-1.5 text-text-muted font-normal">(set — leave blank to keep)</span>}
            </label>
            <div className="relative">
              <input
                type={showToken ? "text" : "password"}
                value={form.github_token}
                onChange={(e) => setForm({ ...form, github_token: e.target.value })}
                className={`${fieldClass} pr-16`}
                placeholder={vault.github_token_set ? "••••••" : "ghp_xxxxxxxxxxxx"}
                autoComplete="off"
              />
              <button type="button" onClick={() => setShowToken((v) => !v)} className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5">
                {showToken ? "Hide" : "Show"}
              </button>
            </div>
          </div>
        )}

        {/* ── API source fields ── */}
        {vault.source_type === "api" && (
          <>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Base URL</label>
              <input type="url" value={form.api_base_url} onChange={(e) => setForm({ ...form, api_base_url: e.target.value })} className={fieldClass} placeholder="https://api.example.com" />
            </div>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">OpenAPI Spec Path</label>
              <input type="text" value={form.api_spec_url} onChange={(e) => setForm({ ...form, api_spec_url: e.target.value })} className={fieldClass} placeholder="/openapi.json" />
            </div>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Authentication</label>
              <select value={form.api_auth_type} onChange={(e) => setForm({ ...form, api_auth_type: e.target.value as ApiAuthType })} aria-label="API authentication type" className={fieldClass}>
                <option value="none">None</option>
                <option value="basic">Basic (username / password)</option>
                <option value="bearer">Bearer token</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Timeout (seconds)</label>
              <input type="number" value={form.api_timeout} onChange={(e) => setForm({ ...form, api_timeout: parseFloat(e.target.value) || 30 })} className={fieldClass} min={1} max={300} placeholder="30" />
            </div>
            {form.api_auth_type === "basic" && (
              <>
                <div>
                  <label className="block text-xs font-medium text-text-secondary mb-1">Username</label>
                  <input type="text" value={form.api_auth_username} onChange={(e) => setForm({ ...form, api_auth_username: e.target.value })} className={fieldClass} autoComplete="off" />
                </div>
                <div>
                  <label className="block text-xs font-medium text-text-secondary mb-1">
                    Password
                    {vault.api_auth_token_set && <span className="ml-1.5 text-text-muted font-normal">(set — leave blank to keep)</span>}
                  </label>
                  <div className="relative">
                    <input type={showToken ? "text" : "password"} value={form.api_auth_password} onChange={(e) => setForm({ ...form, api_auth_password: e.target.value })} className={`${fieldClass} pr-16`} autoComplete="new-password" />
                    <button type="button" onClick={() => setShowToken((v) => !v)} className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5">
                      {showToken ? "Hide" : "Show"}
                    </button>
                  </div>
                </div>
              </>
            )}
            {form.api_auth_type === "bearer" && (
              <div className="col-span-2">
                <label className="block text-xs font-medium text-text-secondary mb-1">
                  Bearer Token
                  {vault.api_auth_token_set && <span className="ml-1.5 text-text-muted font-normal">(set — leave blank to keep)</span>}
                </label>
                <div className="relative">
                  <input type={showToken ? "text" : "password"} value={form.api_auth_token} onChange={(e) => setForm({ ...form, api_auth_token: e.target.value })} className={`${fieldClass} pr-16`} placeholder="eyJ..." autoComplete="off" />
                  <button type="button" onClick={() => setShowToken((v) => !v)} className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5">
                    {showToken ? "Hide" : "Show"}
                  </button>
                </div>
              </div>
            )}
            <div className="col-span-2">
              <label className="block text-xs font-medium text-text-secondary mb-1">Endpoint Allowlist <span className="text-text-muted font-normal">(comma-separated, empty = all)</span></label>
              <input type="text" value={form.api_endpoints} onChange={(e) => setForm({ ...form, api_endpoints: e.target.value })} className={fieldClass} placeholder="/products, /features" />
            </div>
            <div className="col-span-2">
              <label className="block text-xs font-medium text-text-secondary mb-1">Endpoint Excludes <span className="text-text-muted font-normal">(comma-separated)</span></label>
              <input type="text" value={form.api_exclude_endpoints} onChange={(e) => setForm({ ...form, api_exclude_endpoints: e.target.value })} className={fieldClass} placeholder="/api/search, /api/internal" />
            </div>
          </>
        )}

        {/* ── File-based vault fields (non-API) ── */}
        {vault.source_type !== "api" && vault.source_type !== "manual" && (
          <>
            <div className="col-span-2">
              <label className="block text-xs font-medium text-text-secondary mb-1">File Extensions (comma-separated)</label>
              <input type="text" value={form.file_extensions} onChange={(e) => setForm({ ...form, file_extensions: e.target.value })} className={fieldClass} placeholder=".md, .adoc, .html" />
            </div>
            <div className="col-span-2">
              <label className="block text-xs font-medium text-text-secondary mb-1">Exclude Patterns (comma-separated)</label>
              <input type="text" value={form.exclude_patterns} onChange={(e) => setForm({ ...form, exclude_patterns: e.target.value })} className={fieldClass} placeholder="node_modules, .git" />
            </div>
          </>
        )}
        {vault.source_type !== "api" && vault.source_type !== "manual" && (
          <div className="col-span-2">
            <label className="block text-xs font-medium text-text-secondary mb-1">Docs Base URL</label>
            <input type="text" value={form.docs_base_url} onChange={(e) => setForm({ ...form, docs_base_url: e.target.value })} className={fieldClass} placeholder="https://docs.example.com" />
          </div>
        )}
        {vault.source_type !== "api" && vault.source_type !== "manual" && (
          <div className="col-span-2">
            <label className="block text-xs font-medium text-text-secondary mb-1">Local Path</label>
            <input type="text" value={form.local_path} onChange={(e) => setForm({ ...form, local_path: e.target.value })} className={fieldClass} placeholder="/data/repo-cache/my-vault  (overrides name-based path)" />
            <p className="text-xs text-text-muted mt-1">
              Set this to the absolute path inside the container where this vault's files live.
              Once set, renaming the vault will not affect which directory is used — making docker-compose volume mounts stable.
            </p>
          </div>
        )}
        {vault.source_type !== "api" && vault.source_type !== "manual" && (
          <>
            <div>
              <label className="block text-xs font-medium text-text-secondary mb-1">Metadata Extraction</label>
              <select value={form.metadata_extraction} onChange={(e) => setForm({ ...form, metadata_extraction: e.target.value as Vault["metadata_extraction"] })} aria-label="Metadata extraction" className={fieldClass}>
                <option value="none">None</option>
                <option value="path_based">Path Based</option>
                <option value="frontmatter">Frontmatter</option>
                <option value="ai">AI</option>
              </select>
            </div>
            <div className="flex flex-col gap-3 pt-1">
              <label className="flex items-center gap-2 cursor-pointer">
                <input aria-label="Version Aware" type="checkbox" checked={form.version_aware} onChange={(e) => setForm({ ...form, version_aware: e.target.checked })} className="rounded border-border-primary text-accent" />
                <span className="text-xs text-text-secondary">Version Aware</span>
              </label>
            </div>
          </>
        )}
        <div className="flex flex-col gap-3 pt-1">
          <label className="flex items-center gap-2 cursor-pointer">
            <input aria-label="Enabled" type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} className="rounded border-border-primary text-accent" />
            <span className="text-xs text-text-secondary">Enabled</span>
          </label>
        </div>
      </div>
      <div className="flex gap-3 pt-2">
        <button onClick={handleSave} disabled={saving || !form.name.trim()} className="px-4 py-2 text-sm font-medium text-white bg-accent rounded-lg hover:bg-accent-hover disabled:opacity-50">
          {saving ? "Saving…" : "Save Changes"}
        </button>
        <button onClick={onCancel} className="px-4 py-2 text-sm font-medium text-text-secondary bg-surface-tertiary rounded-lg hover:bg-surface-hover">
          Cancel
        </button>
      </div>
    </div>
  );
}

// ─── Git / GitHub content panel ───────────────────────────────────────────────

function GitContentPanel({ vault }: { vault: Vault }) {
  return (
    <div className="bg-surface-tertiary rounded-xl p-4 space-y-2">
      <div className="flex items-center gap-2">
        <svg className="w-4 h-4 text-text-muted shrink-0" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 7.5 7.5 3m0 0L12 7.5M7.5 3v13.5m13.5 0L16.5 21m0 0L12 16.5m4.5 4.5V7.5" />
        </svg>
        <span className="text-sm font-medium text-text-primary">
          {vault.source_type === "github" ? "GitHub" : "Git"} Repository
        </span>
      </div>
      {vault.repo_url && (
        <p className="text-xs text-text-muted font-mono break-all">{vault.repo_url}</p>
      )}
      <p className="text-xs text-text-muted">
        Branch: <span className="text-text-primary">{vault.branch}</span>
      </p>
      <p className="text-xs text-text-muted">
        This vault is indexed directly from the repository. Use the re-index button above to pull the latest changes.
      </p>
    </div>
  );
}

// ─── Upload content panel ─────────────────────────────────────────────────────

const ACCEPTED_TYPES = ".md,.adoc,.html,.htm,.txt,.pdf,.docx,.doc,.csv,.pptx,.xlsx";
const CONTENT_TYPES = [
  "guide", "api-reference", "tutorial", "overview", "release-notes",
  "specification", "documentation", "data", "presentation", "other",
];

function UploadContentPanel({ vault }: { vault: Vault }) {
  const { toast } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [files, setFiles] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [uploads, setUploads] = useState<VaultUploadListing | null>(null);
  const [uploading, setUploading] = useState(false);

  // Classification
  const [autoClassify, setAutoClassify] = useState(true);
  const [classifying, setClassifying] = useState(false);
  const [product, setProduct] = useState("");
  const [capability, setCapability] = useState("");
  const [platform, setPlatform] = useState("");
  const [contentType, setContentType] = useState("");
  const [classifySource, setClassifySource] = useState<"llm" | "heuristic" | null>(null);

  const loadUploads = useCallback(() => {
    api.listUploads(vault.id).then(setUploads).catch(() => {});
  }, [vault.id]);

  useEffect(() => {
    loadUploads();
  }, [loadUploads]);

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
      // non-critical
    } finally {
      setClassifying(false);
    }
  };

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
      setProduct(""); setCapability(""); setPlatform(""); setContentType(""); setClassifySource(null);
      loadUploads();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Upload failed", "error");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Drop zone */}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current?.click()}
        className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
          dragging ? "border-accent bg-accent/5" : "border-border-primary hover:border-accent/50 hover:bg-surface-hover"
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
        <p className="text-sm font-medium text-text-primary">Drop files here or click to browse</p>
        <p className="text-xs text-text-muted mt-1">PDF, DOCX, MD, HTML, ADOC, TXT, CSV, PPTX, XLSX</p>
      </div>

      {/* File list */}
      {files.length > 0 && (
        <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
          <div className="px-4 py-2 border-b border-border-primary bg-surface-tertiary flex justify-between items-center">
            <span className="text-xs font-medium text-text-muted">{files.length} file{files.length !== 1 ? "s" : ""} selected</span>
            <button onClick={() => setFiles([])} className="text-xs text-danger hover:text-danger-hover">Clear all</button>
          </div>
          <ul className="divide-y divide-border-primary max-h-36 overflow-y-auto">
            {files.map((f) => (
              <li key={f.name} className="flex items-center justify-between px-4 py-2">
                <span className="text-sm text-text-primary truncate max-w-xs">{f.name}</span>
                <div className="flex items-center gap-3 ml-3 shrink-0">
                  <span className="text-xs text-text-muted">{(f.size / 1024).toFixed(0)} KB</span>
                  <button onClick={() => removeFile(f.name)} aria-label={`Remove ${f.name}`} className="text-text-muted hover:text-danger">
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
                if (next && files.length > 0 && !product && !contentType) runAutoClassify(files[0]);
              }}
              className={`relative w-8 h-4 rounded-full transition-colors cursor-pointer ${
                autoClassify ? "bg-accent" : "bg-surface-tertiary border border-border-primary"
              }`}
            >
              <span className={`absolute top-0.5 w-3 h-3 rounded-full bg-white shadow transition-transform ${autoClassify ? "translate-x-4" : "translate-x-0.5"}`} />
            </div>
          </label>
        </div>
        {classifySource && (
          <p className="text-xs text-text-muted">
            Auto-classified via{" "}
            <span className={classifySource === "llm" ? "text-accent" : "text-text-secondary"}>
              {classifySource === "llm" ? "AI" : "heuristics"}
            </span>{" "}
            — edit below if needed
          </p>
        )}
        {classifying && <p className="text-xs text-accent animate-pulse">Classifying…</p>}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Product</label>
            <input type="text" value={product} onChange={(e) => setProduct(e.target.value)} className={fieldClass} placeholder="e.g. My Product" />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Capability</label>
            <input type="text" value={capability} onChange={(e) => setCapability(e.target.value)} className={fieldClass} placeholder="e.g. Authentication" />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Platform</label>
            <input type="text" value={platform} onChange={(e) => setPlatform(e.target.value)} className={fieldClass} placeholder="e.g. web, mobile" />
          </div>
          <div>
            <label className="block text-xs font-medium text-text-secondary mb-1">Content Type</label>
            <select value={contentType} onChange={(e) => setContentType(e.target.value)} aria-label="Content type" className={fieldClass}>
              <option value="">— Select —</option>
              {CONTENT_TYPES.map((t) => (<option key={t} value={t}>{t}</option>))}
            </select>
          </div>
        </div>
      </div>

      <button
        onClick={handleUpload}
        disabled={files.length === 0 || uploading}
        className="w-full bg-accent text-white px-4 py-2.5 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
      >
        {uploading ? "Uploading…" : `Upload & Index${files.length > 0 ? ` (${files.length} file${files.length !== 1 ? "s" : ""})` : ""}`}
      </button>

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
                  <span className="text-xs bg-surface-tertiary text-text-muted px-1.5 py-0.5 rounded">{f.suffix}</span>
                  <span className="text-sm text-text-primary truncate">{f.filename}</span>
                </div>
                <span className="text-xs text-text-muted ml-3 shrink-0">{(f.size / 1024).toFixed(0)} KB</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

// ─── Manual knowledge panel ───────────────────────────────────────────────────

function ManualContentPanel({ vault }: { vault: Vault }) {
  const { toast } = useToast();
  const [entries, setEntries] = useState<DocumentItem[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");
  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null);

  const loadEntries = useCallback(() => {
    api.listDocuments(0, 100, vault.id).then((docs) => {
      setEntries(docs.filter((d) => d.file_path.startsWith("manual/")));
    }).catch(() => {});
  }, [vault.id]);

  useEffect(() => { loadEntries(); }, [loadEntries]);

  const handleAdd = async () => {
    if (!title.trim() || content.length < 10) return;
    try {
      await api.addKnowledge({ vault_id: vault.id, title, content });
      setTitle(""); setContent("");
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
      <div className="bg-surface-secondary border border-border-primary rounded-xl p-4 space-y-3">
        <h3 className="text-sm font-semibold text-text-primary">Add Knowledge Entry</h3>
        <div>
          <label className="block text-xs font-medium text-text-secondary mb-1">Title</label>
          <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} className={fieldClass} placeholder="Knowledge entry title" />
        </div>
        <div>
          <label className="block text-xs font-medium text-text-secondary mb-1">Content</label>
          <textarea value={content} onChange={(e) => setContent(e.target.value)} rows={4} className={fieldClass} placeholder="Knowledge content (min 10 characters)…" />
        </div>
        <button onClick={handleAdd} disabled={!title.trim() || content.length < 10} className="bg-accent text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50">
          Add Entry
        </button>
      </div>

      <div className="space-y-3">
        {entries.map((entry) => (
          <div key={entry.id} className="bg-surface-secondary border border-border-primary rounded-xl p-4">
            {editingId === entry.id ? (
              <div className="space-y-3">
                <input type="text" value={editTitle} onChange={(e) => setEditTitle(e.target.value)} className={fieldClass} placeholder="Title" />
                <textarea value={editContent} onChange={(e) => setEditContent(e.target.value)} rows={4} className={fieldClass} placeholder="Content (min 10 characters)" />
                <div className="flex gap-2">
                  <button onClick={handleSaveEdit} disabled={editContent.length < 10} className="text-xs bg-accent text-white px-3 py-1.5 rounded-lg hover:bg-accent-hover disabled:opacity-50">Save</button>
                  <button onClick={() => setEditingId(null)} className="text-xs bg-surface-tertiary text-text-secondary px-3 py-1.5 rounded-lg hover:bg-surface-hover">Cancel</button>
                </div>
              </div>
            ) : (
              <div className="flex justify-between items-start">
                <div className="flex-1 min-w-0">
                  <h3 className="font-medium text-text-primary">{entry.title}</h3>
                  <p className="text-sm text-text-muted mt-1 line-clamp-2">{entry.content}</p>
                </div>
                <div className="flex gap-2 ml-3 shrink-0">
                  <button onClick={() => { setEditingId(entry.id); setEditTitle(entry.title); setEditContent(entry.content); }} className="text-xs bg-accent-muted text-accent-hover px-3 py-1.5 rounded-lg hover:bg-accent-muted/80">Edit</button>
                  <button onClick={() => setDeleteTarget({ id: entry.id, title: entry.title })} className="text-xs bg-danger-muted text-danger px-3 py-1.5 rounded-lg hover:bg-danger-muted/80">Delete</button>
                </div>
              </div>
            )}
          </div>
        ))}
        {entries.length === 0 && (
          <div className="text-center py-8 text-text-muted text-sm">No manual knowledge entries yet</div>
        )}
      </div>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Knowledge Entry"
        message={`Delete "${deleteTarget?.title}"? This cannot be undone.`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}

// ─── Vault detail view ────────────────────────────────────────────────────────

function VaultDetail({
  vault,
  onUpdated,
  onDeleted,
}: {
  vault: Vault;
  onUpdated: (updated: Vault) => void;
  onDeleted: () => void;
}) {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [currentVault, setCurrentVault] = useState<Vault>(vault);

  // Keep in sync if parent re-selects same vault with updated data
  useEffect(() => { setCurrentVault(vault); setEditing(false); }, [vault.id]);

  const handleDelete = async () => {
    try {
      await api.deleteVault(currentVault.id);
      toast("Vault deleted", "success");
      setConfirmDelete(false);
      onDeleted();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to delete vault", "error");
    }
  };

  const sourceLabel: Record<string, string> = {
    git: "Git",
    github: "GitHub",
    upload: "Documents",
    manual: "Manual",
    local: "Local",
  };

  return (
    <div className="flex flex-col h-full overflow-y-auto">
      {/* Header */}
      <div className="px-6 py-5 border-b border-border-primary flex items-start justify-between gap-4 shrink-0">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-xl font-bold text-text-primary truncate">{currentVault.name}</h2>
            <span className="text-xs bg-surface-tertiary text-text-secondary px-2 py-0.5 rounded-full border border-border-primary shrink-0">
              {sourceLabel[currentVault.source_type] ?? currentVault.source_type}
            </span>
            <span className={`text-xs px-2 py-0.5 rounded-full font-medium shrink-0 ${
              currentVault.enabled ? "bg-success-muted text-success" : "bg-danger-muted text-danger"
            }`}>
              {currentVault.enabled ? "Active" : "Disabled"}
            </span>
          </div>
          {currentVault.description && (
            <p className="text-sm text-text-muted mt-1">{currentVault.description}</p>
          )}
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {!editing && (
            <button
              onClick={() => setEditing(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-text-secondary bg-surface-tertiary rounded-lg hover:bg-surface-hover border border-border-primary transition-colors"
            >
              <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" d="M16.862 4.487l1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
              </svg>
              Edit
            </button>
          )}
          <button
            onClick={() => setConfirmDelete(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-danger bg-danger-muted rounded-lg hover:bg-danger-muted/80 transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M14.74 9l-.346 9m-4.788 0L9.26 9m9.968-3.21c.342.052.682.107 1.022.166m-1.022-.165L18.16 19.673a2.25 2.25 0 01-2.244 2.077H8.084a2.25 2.25 0 01-2.244-2.077L4.772 5.79m14.456 0a48.108 48.108 0 00-3.478-.397m-12 .562c.34-.059.68-.114 1.022-.165m0 0a48.11 48.11 0 013.478-.397m7.5 0v-.916c0-1.18-.91-2.164-2.09-2.201a51.964 51.964 0 00-3.32 0c-1.18.037-2.09 1.022-2.09 2.201v.916m7.5 0a48.667 48.667 0 00-7.5 0" />
            </svg>
            Delete
          </button>
        </div>
      </div>

      <div className="p-6 space-y-6 flex-1">
        {/* Edit form */}
        {editing && (
          <VaultEditForm
            vault={currentVault}
            onSaved={(updated) => {
              setCurrentVault(updated);
              setEditing(false);
              onUpdated(updated);
            }}
            onCancel={() => setEditing(false)}
          />
        )}

        {/* Vault config summary (read-only) */}
        {!editing && (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-x-4 gap-y-3 text-xs">
            {currentVault.repo_url && (
              <div className="col-span-2 sm:col-span-3">
                <p className="text-text-muted">Repository</p>
                <p className="text-text-primary font-mono break-all">{currentVault.repo_url}</p>
              </div>
            )}
            {currentVault.source_type === "api" ? (
              <>
                {currentVault.api_base_url && (
                  <div className="col-span-2 sm:col-span-3">
                    <p className="text-text-muted">Base URL</p>
                    <p className="text-text-primary font-mono break-all">{currentVault.api_base_url}</p>
                  </div>
                )}
                {currentVault.api_spec_url && (
                  <div>
                    <p className="text-text-muted">OpenAPI Spec</p>
                    <p className="text-text-primary font-mono">{currentVault.api_spec_url}</p>
                  </div>
                )}
                <div>
                  <p className="text-text-muted">Auth</p>
                  <p className="text-text-primary capitalize">{currentVault.api_auth_type ?? "none"}</p>
                </div>
                {currentVault.api_endpoints && currentVault.api_endpoints.length > 0 && (
                  <div className="col-span-2 sm:col-span-3">
                    <p className="text-text-muted">Endpoint Allowlist</p>
                    <div className="flex flex-wrap gap-1 mt-0.5">
                      {currentVault.api_endpoints.map((p) => (
                        <span key={p} className="bg-accent-muted text-accent-hover px-1.5 py-0.5 rounded text-xs font-mono">{p}</span>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : (
              <>
                <div className="col-span-2 sm:col-span-3">
                  <p className="text-text-muted">Local Path</p>
                  <p className="text-text-primary font-mono break-all">
                    {currentVault.local_path || <span className="text-text-muted italic">auto ({currentVault.name})</span>}
                  </p>
                </div>
                <div>
                  <p className="text-text-muted">Extensions</p>
                  <div className="flex flex-wrap gap-1 mt-0.5">
                    {currentVault.file_extensions.map((ext) => (
                      <span key={ext} className="bg-accent-muted text-accent-hover px-1.5 py-0.5 rounded text-xs">{ext}</span>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="text-text-muted">Metadata</p>
                  <p className="text-text-primary capitalize">{currentVault.metadata_extraction.replace("_", " ")}</p>
                </div>
                <div>
                  <p className="text-text-muted">Version Aware</p>
                  <p className="text-text-primary">{currentVault.version_aware ? "Yes" : "No"}</p>
                </div>
              </>
            )}
          </div>
        )}

        {/* Indexing status — always visible */}
        {!editing && (
          <IndexingStatusPanel
            vaultId={currentVault.id}
            sourceType={currentVault.source_type}
            onIndexStarted={() => navigate("/indexing")}
          />
        )}

        {/* Type-specific content */}
        {!editing && (currentVault.source_type === "git" || currentVault.source_type === "github") && (
          <GitContentPanel vault={currentVault} />
        )}

        {!editing && currentVault.source_type === "upload" && (
          <UploadContentPanel vault={currentVault} />
        )}

        {!editing && currentVault.source_type === "manual" && (
          <ManualContentPanel vault={currentVault} />
        )}
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete Vault"
        message={`Delete "${currentVault.name}" and all its documents? This cannot be undone.`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </div>
  );
}

// ─── Main page ────────────────────────────────────────────────────────────────

export default function VaultsPage() {
  const { toast } = useToast();
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [statuses, setStatuses] = useState<Record<string, VaultStatusResponse>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);

  const loadVaults = useCallback(() => {
    api.listVaults().then((v) => {
      setVaults(v);
      if (v.length > 0 && !selectedId) setSelectedId(v[0].id);
    }).catch(() => {});
  }, [selectedId]);

  useEffect(() => {
    loadVaults();
  }, []);

  useEffect(() => {
    if (vaults.length === 0) return;
    const loadStatuses = () => {
      vaults.forEach((v) => {
        api.getVaultStatus(v.id).then((s) => {
          setStatuses((prev) => ({ ...prev, [v.id]: s }));
        }).catch(() => {});
      });
    };
    loadStatuses();
    const interval = setInterval(loadStatuses, 5000);
    return () => clearInterval(interval);
  }, [vaults]);

  const handleCreate = async (data: CreateVaultRequest) => {
    const created = await api.createVault(data);
    toast("Vault created", "success");
    loadVaults();
    setSelectedId(created.id);
  };

  const selectedVault = vaults.find((v) => v.id === selectedId) ?? null;

  const statusDot: Record<string, string> = {
    running: "bg-info",
    pending: "bg-warning",
    paused: "bg-text-muted",
    completed: "bg-success",
    failed: "bg-danger",
  };

  return (
    <div className="flex h-full">
      {/* ── Left: vault list ── */}
      <aside className="w-64 shrink-0 border-r border-border-primary flex flex-col bg-surface-secondary">
        <div className="px-4 py-4 border-b border-border-primary flex items-center justify-between">
          <div>
            <h1 className="text-base font-bold text-text-primary">Vaults</h1>
            <p className="text-xs text-text-muted mt-0.5">{vaults.length} configured</p>
          </div>
          <button
            onClick={() => setShowCreate(true)}
            title="Register new vault"
            className="flex items-center justify-center w-7 h-7 bg-accent text-white rounded-lg hover:bg-accent-hover transition-colors"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" strokeWidth={2} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" />
            </svg>
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto py-2">
          {vaults.map((vault) => {
            const vs = statuses[vault.id];
            const jobStatus = vs?.last_job?.status;
            const isSelected = vault.id === selectedId;
            return (
              <button
                key={vault.id}
                onClick={() => setSelectedId(vault.id)}
                className={`w-full text-left px-4 py-3 flex items-start gap-3 transition-colors ${
                  isSelected
                    ? "bg-accent/10 border-r-2 border-accent"
                    : "hover:bg-surface-hover border-r-2 border-transparent"
                }`}
              >
                <div className="flex-1 min-w-0">
                  <p className={`text-sm font-medium truncate ${isSelected ? "text-accent" : "text-text-primary"}`}>
                    {vault.name}
                  </p>
                  <p className="text-xs text-text-muted capitalize mt-0.5">{vault.source_type}</p>
                </div>
                <div className="flex flex-col items-end gap-1.5 shrink-0 pt-0.5">
                  {!vault.enabled && (
                    <span className="text-xs text-danger">off</span>
                  )}
                  {jobStatus && (
                    <span
                      className={`w-2 h-2 rounded-full shrink-0 ${statusDot[jobStatus] ?? "bg-surface-tertiary"} ${
                        (jobStatus === "running" || jobStatus === "pending") ? "animate-pulse" : ""
                      }`}
                      title={`Last job: ${jobStatus}`}
                    />
                  )}
                </div>
              </button>
            );
          })}

          {vaults.length === 0 && (
            <div className="px-4 py-8 text-center">
              <p className="text-sm text-text-muted">No vaults yet</p>
              <button
                onClick={() => setShowCreate(true)}
                className="mt-2 text-xs text-accent hover:underline"
              >
                Register your first vault
              </button>
            </div>
          )}
        </nav>
      </aside>

      {/* ── Right: detail ── */}
      <main className="flex-1 overflow-hidden">
        {selectedVault ? (
          <VaultDetail
            key={selectedVault.id}
            vault={selectedVault}
            onUpdated={(updated) => {
              setVaults((prev) => prev.map((v) => (v.id === updated.id ? updated : v)));
            }}
            onDeleted={() => {
              setVaults((prev) => {
                const remaining = prev.filter((v) => v.id !== selectedId);
                setSelectedId(remaining[0]?.id ?? null);
                return remaining;
              });
            }}
          />
        ) : (
          <div className="flex items-center justify-center h-full text-text-muted">
            <div className="text-center">
              <svg className="w-12 h-12 mx-auto mb-3 opacity-30" fill="none" viewBox="0 0 24 24" strokeWidth={1} stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" d="M20.25 6.375c0 2.278-3.694 4.125-8.25 4.125S3.75 8.653 3.75 6.375m16.5 0c0-2.278-3.694-4.125-8.25-4.125S3.75 4.097 3.75 6.375m16.5 0v11.25c0 2.278-3.694 4.125-8.25 4.125s-8.25-1.847-8.25-4.125V6.375" />
              </svg>
              <p className="text-sm">Select a vault to view details</p>
              <button onClick={() => setShowCreate(true)} className="mt-3 text-sm text-accent hover:underline">
                Or register a new vault
              </button>
            </div>
          </div>
        )}
      </main>

      <CreateVaultDialog
        open={showCreate}
        onClose={() => setShowCreate(false)}
        onCreate={handleCreate}
      />
    </div>
  );
}
