import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { Vault, VaultStatusResponse } from "../api/types";
import { useToast } from "./Toast";
import ConfirmDialog from "./ConfirmDialog";

interface Props {
  vault: Vault;
  onClose: () => void;
  onUpdated: () => void;
  onDeleted: () => void;
}

export default function VaultDetailPanel({ vault, onClose, onUpdated, onDeleted }: Props) {
  const { toast } = useToast();
  const [status, setStatus] = useState<VaultStatusResponse | null>(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({
    name: vault.name,
    description: vault.description,
    branch: vault.branch,
    enabled: vault.enabled,
  });
  const [confirmDelete, setConfirmDelete] = useState(false);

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
      await api.updateVault(vault.id, form);
      toast("Vault updated", "success");
      setEditing(false);
      onUpdated();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to update vault", "error");
    }
  };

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
            <button onClick={onClose} className="text-text-muted hover:text-text-primary p-1">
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
                {(vault.source_type === "git" || vault.source_type === "github") && (
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Branch</label>
                    <input
                      type="text"
                      value={form.branch}
                      onChange={(e) => setForm({ ...form, branch: e.target.value })}
                      className={fieldClass}
                    />
                  </div>
                )}
                <div className="flex gap-3">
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
                  onClick={() => setEditing(true)}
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
