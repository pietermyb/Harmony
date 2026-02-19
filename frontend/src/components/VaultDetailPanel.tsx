import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { ApiAuthType, Vault, VaultStatusResponse } from "../api/types";
import { useToast } from "./Toast";
import ConfirmDialog from "./ConfirmDialog";

interface Props {
  vault: Vault;
  onClose: () => void;
  onUpdated: () => void;
  onDeleted: () => void;
}

function buildFormState(vault: Vault) {
  return {
    name: vault.name,
    description: vault.description,
    branch: vault.branch,
    enabled: vault.enabled,
    repo_url: vault.repo_url ?? "",
    file_extensions: [...vault.file_extensions],
    exclude_patterns: [...vault.exclude_patterns],
    version_aware: vault.version_aware,
    metadata_extraction: vault.metadata_extraction,
    github_token: "",
    api_base_url: vault.api_base_url ?? "",
    api_spec_url: vault.api_spec_url ?? "/openapi.json",
    api_auth_type: (vault.api_auth_type ?? "none") as ApiAuthType,
    api_auth_username: vault.api_auth_username ?? "",
    api_auth_password: "",
    api_auth_token: "",
    api_endpoints: [...(vault.api_endpoints ?? [])],
    api_exclude_endpoints: [...(vault.api_exclude_endpoints ?? [])],
    api_timeout: vault.api_timeout ?? 30,
  };
}

export default function VaultDetailPanel({ vault, onClose, onUpdated, onDeleted }: Props) {
  const { toast } = useToast();
  const [status, setStatus] = useState<VaultStatusResponse | null>(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState(() => buildFormState(vault));
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [extInput, setExtInput] = useState("");
  const [excludeInput, setExcludeInput] = useState("");
  const [endpointInput, setEndpointInput] = useState("");
  const [excludeEndpointInput, setExcludeEndpointInput] = useState("");
  const [showToken, setShowToken] = useState(false);

  const loadStatus = useCallback(() => {
    api.getVaultStatus(vault.id).then(setStatus).catch(() => {});
  }, [vault.id]);

  useEffect(() => {
    loadStatus();
    const interval = setInterval(loadStatus, 5000);
    return () => clearInterval(interval);
  }, [loadStatus]);

  const handleSave = async () => {
    try {
      const payload: Record<string, unknown> = {
        name: form.name,
        description: form.description,
        enabled: form.enabled,
      };

      if (vault.source_type === "git" || vault.source_type === "github") {
        payload.repo_url = form.repo_url;
        payload.branch = form.branch;
        payload.file_extensions = form.file_extensions;
        payload.exclude_patterns = form.exclude_patterns;
        payload.version_aware = form.version_aware;
        payload.metadata_extraction = form.metadata_extraction;
        if (form.github_token) payload.github_token = form.github_token;
      } else if (vault.source_type === "upload") {
        payload.file_extensions = form.file_extensions;
      } else if (vault.source_type === "api") {
        payload.api_base_url = form.api_base_url;
        payload.api_spec_url = form.api_spec_url;
        payload.api_auth_type = form.api_auth_type;
        payload.api_endpoints = form.api_endpoints.length ? form.api_endpoints : null;
        payload.api_exclude_endpoints = form.api_exclude_endpoints;
        payload.api_timeout = form.api_timeout;
        if (form.api_auth_type === "basic") {
          payload.api_auth_username = form.api_auth_username;
          if (form.api_auth_password) payload.api_auth_password = form.api_auth_password;
        }
        if (form.api_auth_type === "bearer" && form.api_auth_token) {
          payload.api_auth_token = form.api_auth_token;
        }
      }

      await api.updateVault(vault.id, payload as Partial<Vault>);
      toast("Vault updated", "success");
      setEditing(false);
      onUpdated();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update vault", "error");
    }
  };

  const startEditing = () => {
    setForm(buildFormState(vault));
    setEditing(true);
    setShowToken(false);
    setExtInput("");
    setExcludeInput("");
    setEndpointInput("");
    setExcludeEndpointInput("");
  };

  const addChip = (
    key: "file_extensions" | "exclude_patterns" | "api_endpoints" | "api_exclude_endpoints",
    value: string,
    prefix?: string,
  ) => {
    const trimmed = value.trim();
    if (!trimmed) return;
    const normalised = prefix && !trimmed.startsWith(prefix) ? `${prefix}${trimmed}` : trimmed;
    if (!form[key].includes(normalised)) {
      setForm({ ...form, [key]: [...form[key], normalised] });
    }
  };

  const removeChip = (
    key: "file_extensions" | "exclude_patterns" | "api_endpoints" | "api_exclude_endpoints",
    value: string,
  ) => setForm({ ...form, [key]: form[key].filter((x) => x !== value) });

  const handleToggleEnabled = async () => {
    try {
      await api.updateVault(vault.id, { enabled: !vault.enabled });
      toast(vault.enabled ? "Vault disabled" : "Vault enabled", "success");
      onUpdated();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to toggle vault", "error");
    }
  };

  const handleIndex = async () => {
    try {
      await api.triggerIndex(vault.id);
      toast("Indexing started", "success");
      loadStatus();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to start indexing", "error");
    }
  };

  const handleDelete = async () => {
    try {
      await api.deleteVault(vault.id);
      toast("Vault deleted", "success");
      setConfirmDelete(false);
      onDeleted();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to delete vault", "error");
    }
  };

  const fieldClass = "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent";

  const statusColors: Record<string, string> = {
    pending: "bg-warning-muted text-warning",
    running: "bg-info-muted text-info",
    completed: "bg-success-muted text-success",
    failed: "bg-danger-muted text-danger",
  };

  return (
    <>
      <div className="fixed inset-0 z-40 flex items-center justify-center">
        <div className="absolute inset-0 bg-black/60" onClick={onClose} />
        <div className="relative bg-surface-secondary border border-border-primary rounded-xl w-full max-w-2xl shadow-2xl max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between px-6 py-4 border-b border-border-primary">
            <h2 className="text-lg font-semibold text-text-primary">{vault.name}</h2>
            <button onClick={onClose} title="Close" className="text-text-muted hover:text-text-primary p-1">
              <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          <div className="p-6 space-y-6">
            {/* Status Section */}
            <div className="bg-surface-tertiary rounded-lg p-4">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-sm font-semibold text-text-primary">Status</h3>
                <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
                  vault.enabled ? "bg-success-muted text-success" : "bg-danger-muted text-danger"
                }`}>
                  {vault.enabled ? "Active" : "Disabled"}
                </span>
              </div>
              {status?.last_job && (
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="text-text-muted text-xs">Last Index Status</p>
                    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium mt-1 ${statusColors[status.last_job.status] || ""}`}>
                      {status.last_job.status}
                    </span>
                  </div>
                  <div>
                    <p className="text-text-muted text-xs">Documents Processed</p>
                    <p className="text-text-primary font-medium">{status.last_job.documents_processed}</p>
                  </div>
                  <div>
                    <p className="text-text-muted text-xs">Files Total</p>
                    <p className="text-text-primary font-medium">{status.last_job.files_total}</p>
                  </div>
                  <div>
                    <p className="text-text-muted text-xs">Commit</p>
                    <p className="text-text-primary font-mono text-xs">
                      {status.last_job.commit_sha ? status.last_job.commit_sha.slice(0, 7) : "-"}
                    </p>
                  </div>
                  {status.last_job.completed_at && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Completed</p>
                      <p className="text-text-primary text-xs">{new Date(status.last_job.completed_at).toLocaleString()}</p>
                    </div>
                  )}
                  {status.last_job.error_message && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Error</p>
                      <p className="text-danger text-xs">{status.last_job.error_message}</p>
                    </div>
                  )}
                </div>
              )}
              {!status?.last_job && (
                <p className="text-sm text-text-muted">No indexing jobs yet</p>
              )}
            </div>

            {/* Configuration */}
            {editing ? (
              <div className="space-y-4">
                {/* Name + Description — all vault types */}
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Name</label>
                    <input
                      type="text"
                      value={form.name}
                      onChange={(e) => setForm({ ...form, name: e.target.value })}
                      className={fieldClass}
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Description</label>
                    <input
                      type="text"
                      value={form.description}
                      onChange={(e) => setForm({ ...form, description: e.target.value })}
                      className={fieldClass}
                    />
                  </div>
                </div>

                {/* Git / GitHub fields */}
                {(vault.source_type === "git" || vault.source_type === "github") && (
                  <>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Repository URL</label>
                        <input
                          type="text"
                          value={form.repo_url}
                          onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
                          className={fieldClass}
                          placeholder={vault.source_type === "github" ? "https://github.com/org/repo" : "git@github.com:org/repo.git"}
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Branch</label>
                        <input
                          type="text"
                          value={form.branch}
                          onChange={(e) => setForm({ ...form, branch: e.target.value })}
                          className={fieldClass}
                        />
                      </div>
                    </div>
                    {vault.source_type === "github" && (
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">
                          Personal Access Token
                          {vault.github_token_set && <span className="ml-1.5 text-xs font-normal text-text-muted">(currently set — leave blank to keep)</span>}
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
                          <button
                            type="button"
                            onClick={() => setShowToken((v) => !v)}
                            className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5"
                          >
                            {showToken ? "Hide" : "Show"}
                          </button>
                        </div>
                      </div>
                    )}
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Metadata Extraction</label>
                        <select
                          value={form.metadata_extraction}
                          onChange={(e) => setForm({ ...form, metadata_extraction: e.target.value as typeof form.metadata_extraction })}
                          className={fieldClass}
                          title="Metadata extraction"
                        >
                          <option value="none">None</option>
                          <option value="path_based">Path-based</option>
                          <option value="frontmatter">Frontmatter (YAML)</option>
                          <option value="ai">AI Auto-classify</option>
                        </select>
                      </div>
                      <div className="flex items-center pt-6">
                        <label className="flex items-center gap-2 text-sm text-text-secondary cursor-pointer">
                          <input
                            type="checkbox"
                            checked={form.version_aware}
                            onChange={(e) => setForm({ ...form, version_aware: e.target.checked })}
                            className="rounded border-border-secondary bg-surface-tertiary text-accent focus:ring-accent"
                          />
                          Version-aware indexing
                        </label>
                      </div>
                    </div>
                  </>
                )}

                {/* API source fields */}
                {vault.source_type === "api" && (
                  <>
                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Base URL</label>
                        <input
                          type="url"
                          value={form.api_base_url}
                          onChange={(e) => setForm({ ...form, api_base_url: e.target.value })}
                          className={fieldClass}
                          placeholder="https://api.example.com"
                        />
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">OpenAPI Spec Path</label>
                        <input
                          type="text"
                          value={form.api_spec_url}
                          onChange={(e) => setForm({ ...form, api_spec_url: e.target.value })}
                          className={fieldClass}
                          placeholder="/openapi.json"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Authentication</label>
                        <select
                          value={form.api_auth_type}
                          onChange={(e) => setForm({ ...form, api_auth_type: e.target.value as ApiAuthType })}
                          className={fieldClass}
                          title="Authentication type"
                        >
                          <option value="none">None</option>
                          <option value="basic">Basic (username / password)</option>
                          <option value="bearer">Bearer token</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">Timeout (seconds)</label>
                        <input
                          type="number"
                          value={form.api_timeout}
                          onChange={(e) => setForm({ ...form, api_timeout: parseFloat(e.target.value) || 30 })}
                          className={fieldClass}
                          min={1}
                          max={300}
                        />
                      </div>
                    </div>

                    {form.api_auth_type === "basic" && (
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <label className="block text-sm font-medium text-text-secondary mb-1">Username</label>
                          <input
                            type="text"
                            value={form.api_auth_username}
                            onChange={(e) => setForm({ ...form, api_auth_username: e.target.value })}
                            className={fieldClass}
                            autoComplete="off"
                          />
                        </div>
                        <div>
                          <label className="block text-sm font-medium text-text-secondary mb-1">
                            Password
                            {vault.api_auth_token_set && <span className="ml-1.5 text-xs font-normal text-text-muted">(set — leave blank to keep)</span>}
                          </label>
                          <div className="relative">
                            <input
                              type={showToken ? "text" : "password"}
                              value={form.api_auth_password}
                              onChange={(e) => setForm({ ...form, api_auth_password: e.target.value })}
                              className={`${fieldClass} pr-16`}
                              autoComplete="new-password"
                            />
                            <button
                              type="button"
                              onClick={() => setShowToken((v) => !v)}
                              className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5"
                            >
                              {showToken ? "Hide" : "Show"}
                            </button>
                          </div>
                        </div>
                      </div>
                    )}

                    {form.api_auth_type === "bearer" && (
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">
                          Bearer Token
                          {vault.api_auth_token_set && <span className="ml-1.5 text-xs font-normal text-text-muted">(set — leave blank to keep)</span>}
                        </label>
                        <div className="relative">
                          <input
                            type={showToken ? "text" : "password"}
                            value={form.api_auth_token}
                            onChange={(e) => setForm({ ...form, api_auth_token: e.target.value })}
                            className={`${fieldClass} pr-16`}
                            placeholder="eyJ..."
                            autoComplete="off"
                          />
                          <button
                            type="button"
                            onClick={() => setShowToken((v) => !v)}
                            className="absolute right-2 top-1/2 -translate-y-1/2 text-xs text-text-muted hover:text-text-secondary px-1 py-0.5"
                          >
                            {showToken ? "Hide" : "Show"}
                          </button>
                        </div>
                      </div>
                    )}

                    {/* Endpoint allowlist */}
                    <div>
                      <label className="block text-sm font-medium text-text-secondary mb-1">
                        Endpoint Allowlist
                        <span className="ml-1.5 text-xs font-normal text-text-muted">(empty = crawl all)</span>
                      </label>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={endpointInput}
                          onChange={(e) => setEndpointInput(e.target.value)}
                          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addChip("api_endpoints", endpointInput, "/"); setEndpointInput(""); } }}
                          className={fieldClass}
                          placeholder="/products"
                        />
                        <button
                          onClick={() => { addChip("api_endpoints", endpointInput, "/"); setEndpointInput(""); }}
                          className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                        >
                          Add
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {form.api_endpoints.map((p) => (
                          <span key={p} className="inline-flex items-center gap-1 bg-accent-muted text-accent-hover text-xs px-2 py-0.5 rounded-md">
                            {p}
                            <button onClick={() => removeChip("api_endpoints", p)} className="hover:text-white">&times;</button>
                          </span>
                        ))}
                      </div>
                    </div>

                    {/* Endpoint exclude list */}
                    <div>
                      <label className="block text-sm font-medium text-text-secondary mb-1">
                        Endpoint Exclude List
                      </label>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={excludeEndpointInput}
                          onChange={(e) => setExcludeEndpointInput(e.target.value)}
                          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addChip("api_exclude_endpoints", excludeEndpointInput, "/"); setExcludeEndpointInput(""); } }}
                          className={fieldClass}
                          placeholder="/api/internal"
                        />
                        <button
                          onClick={() => { addChip("api_exclude_endpoints", excludeEndpointInput, "/"); setExcludeEndpointInput(""); }}
                          className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                        >
                          Add
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {form.api_exclude_endpoints.map((p) => (
                          <span key={p} className="inline-flex items-center gap-1 bg-warning-muted text-warning text-xs px-2 py-0.5 rounded-md">
                            {p}
                            <button onClick={() => removeChip("api_exclude_endpoints", p)} className="hover:text-white">&times;</button>
                          </span>
                        ))}
                      </div>
                    </div>
                  </>
                )}

                {/* File extensions — git, github, upload */}
                {(vault.source_type === "git" || vault.source_type === "github" || vault.source_type === "upload") && (
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">File Extensions</label>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={extInput}
                        onChange={(e) => setExtInput(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addChip("file_extensions", extInput, "."); setExtInput(""); } }}
                        className={fieldClass}
                        placeholder=".md"
                      />
                      <button
                        onClick={() => { addChip("file_extensions", extInput, "."); setExtInput(""); }}
                        className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                      >
                        Add
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {form.file_extensions.map((ext) => (
                        <span key={ext} className="inline-flex items-center gap-1 bg-accent-muted text-accent-hover text-xs px-2 py-0.5 rounded-md">
                          {ext}
                          <button onClick={() => removeChip("file_extensions", ext)} className="hover:text-white">&times;</button>
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                {/* Exclude patterns — git, github */}
                {(vault.source_type === "git" || vault.source_type === "github") && (
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Exclude Patterns</label>
                    <div className="flex gap-2">
                      <input
                        type="text"
                        value={excludeInput}
                        onChange={(e) => setExcludeInput(e.target.value)}
                        onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addChip("exclude_patterns", excludeInput); setExcludeInput(""); } }}
                        className={fieldClass}
                        placeholder="images/ or **/test/**"
                      />
                      <button
                        onClick={() => { addChip("exclude_patterns", excludeInput); setExcludeInput(""); }}
                        className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                      >
                        Add
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {form.exclude_patterns.map((p) => (
                        <span key={p} className="inline-flex items-center gap-1 bg-warning-muted text-warning text-xs px-2 py-0.5 rounded-md">
                          {p}
                          <button onClick={() => removeChip("exclude_patterns", p)} className="hover:text-white">&times;</button>
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="flex gap-3 pt-2">
                  <button onClick={handleSave} className="px-4 py-2 text-sm font-medium text-white bg-accent rounded-lg hover:bg-accent-hover">
                    Save Changes
                  </button>
                  <button onClick={() => setEditing(false)} className="px-4 py-2 text-sm font-medium text-text-secondary bg-surface-tertiary rounded-lg hover:bg-surface-hover">
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-3 text-sm">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <p className="text-text-muted text-xs">Source Type</p>
                    <p className="text-text-primary capitalize">{vault.source_type}</p>
                  </div>
                  <div>
                    <p className="text-text-muted text-xs">Branch</p>
                    <p className="text-text-primary">{vault.branch}</p>
                  </div>
                  {vault.repo_url && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Repository URL</p>
                      <p className="text-text-primary font-mono text-xs break-all">{vault.repo_url}</p>
                    </div>
                  )}
                  {vault.source_type === "api" && vault.api_base_url && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Base URL</p>
                      <p className="text-text-primary font-mono text-xs break-all">{vault.api_base_url}</p>
                    </div>
                  )}
                  {vault.source_type === "api" && vault.api_spec_url && (
                    <div>
                      <p className="text-text-muted text-xs">OpenAPI Spec</p>
                      <p className="text-text-primary font-mono text-xs">{vault.api_spec_url}</p>
                    </div>
                  )}
                  {vault.source_type === "api" && (
                    <div>
                      <p className="text-text-muted text-xs">Auth</p>
                      <p className="text-text-primary capitalize">{vault.api_auth_type ?? "none"}</p>
                    </div>
                  )}
                  {vault.source_type === "api" && (
                    <div>
                      <p className="text-text-muted text-xs">Timeout</p>
                      <p className="text-text-primary">{vault.api_timeout ?? 30}s</p>
                    </div>
                  )}
                  {vault.source_type === "api" && vault.api_endpoints && vault.api_endpoints.length > 0 && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Endpoint Allowlist</p>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {vault.api_endpoints.map((p) => (
                          <span key={p} className="bg-accent-muted text-accent-hover text-xs px-1.5 py-0.5 rounded font-mono">{p}</span>
                        ))}
                      </div>
                    </div>
                  )}
                  {vault.source_type === "api" && vault.api_exclude_endpoints && vault.api_exclude_endpoints.length > 0 && (
                    <div className="col-span-2">
                      <p className="text-text-muted text-xs">Endpoint Excludes</p>
                      <div className="flex flex-wrap gap-1 mt-1">
                        {vault.api_exclude_endpoints.map((p) => (
                          <span key={p} className="bg-warning-muted text-warning text-xs px-1.5 py-0.5 rounded font-mono">{p}</span>
                        ))}
                      </div>
                    </div>
                  )}
                  {vault.source_type !== "api" && (
                    <>
                      <div>
                        <p className="text-text-muted text-xs">File Extensions</p>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {vault.file_extensions.map((ext) => (
                            <span key={ext} className="bg-accent-muted text-accent-hover text-xs px-1.5 py-0.5 rounded">{ext}</span>
                          ))}
                        </div>
                      </div>
                      <div>
                        <p className="text-text-muted text-xs">Metadata Extraction</p>
                        <p className="text-text-primary capitalize">{vault.metadata_extraction.replace("_", " ")}</p>
                      </div>
                      <div>
                        <p className="text-text-muted text-xs">Version Aware</p>
                        <p className="text-text-primary">{vault.version_aware ? "Yes" : "No"}</p>
                      </div>
                    </>
                  )}
                </div>
              </div>
            )}

            {/* Actions */}
            <div className="flex flex-wrap gap-3 pt-4 border-t border-border-primary">
              {!editing && (
                <button
                  onClick={startEditing}
                  className="px-4 py-2 text-sm font-medium text-text-primary bg-surface-tertiary rounded-lg hover:bg-surface-hover"
                >
                  Edit Settings
                </button>
              )}
              <button
                onClick={handleToggleEnabled}
                className={`px-4 py-2 text-sm font-medium rounded-lg ${
                  vault.enabled
                    ? "bg-warning-muted text-warning hover:bg-warning-muted/80"
                    : "bg-success-muted text-success hover:bg-success-muted/80"
                }`}
              >
                {vault.enabled ? "Disable" : "Enable"}
              </button>
              {vault.source_type !== "manual" && (
                <button
                  onClick={handleIndex}
                  disabled={status?.indexing_in_progress}
                  className="px-4 py-2 text-sm font-medium text-white bg-accent rounded-lg hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {status?.indexing_in_progress ? "Indexing…" : "Trigger Re-index"}
                </button>
              )}
              <button
                onClick={() => setConfirmDelete(true)}
                className="px-4 py-2 text-sm font-medium text-danger bg-danger-muted rounded-lg hover:bg-danger-muted/80 ml-auto"
              >
                Delete Vault
              </button>
            </div>
          </div>
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        title="Delete Vault"
        message={`Are you sure you want to delete "${vault.name}" and all its documents? This action cannot be undone.`}
        confirmLabel="Delete"
        danger
        onConfirm={handleDelete}
        onCancel={() => setConfirmDelete(false)}
      />
    </>
  );
}
