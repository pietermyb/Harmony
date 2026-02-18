import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentStats, HealthResponse, IndexingJob, Vault } from "../api/types";
import { useToast } from "../components/Toast";
import ConfirmDialog from "../components/ConfirmDialog";

export default function IndexingPage() {
  const { toast } = useToast();
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [jobs, setJobs] = useState<IndexingJob[]>([]);
  const [selectedVault, setSelectedVault] = useState("");
  const [indexTarget, setIndexTarget] = useState<Vault | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<IndexingJob | null>(null);
  const [stats, setStats] = useState<DocumentStats | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);

  useEffect(() => {
    api.listVaults().then(setVaults).catch(() => {});
    api.getDocumentStats().then(setStats).catch(() => {});
    api.health().then(setHealth).catch(() => {});
  }, []);

  const loadJobs = () => {
    api.listIndexingJobs(selectedVault || undefined).then(setJobs).catch(() => {});
  };

  useEffect(() => {
    loadJobs();
    const interval = setInterval(loadJobs, 5000);
    return () => clearInterval(interval);
  }, [selectedVault]);

  const handleIndex = async () => {
    if (!indexTarget) return;
    try {
      await api.triggerIndex(indexTarget.id);
      toast("Indexing started", "success");
      setIndexTarget(null);
      loadJobs();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to start indexing", "error");
    }
  };

  const handleCancelJob = async (jobId: string) => {
    try {
      await api.cancelIndexingJob(jobId);
      toast("Job cancelled", "success");
      loadJobs();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to cancel job", "error");
    }
  };

  const handleDeleteJob = async () => {
    if (!deleteTarget) return;
    try {
      await api.deleteIndexingJob(deleteTarget.id);
      toast("Job deleted", "success");
      setDeleteTarget(null);
      loadJobs();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to delete job", "error");
    }
  };

  const handleResumeJob = async (vaultId: string) => {
    try {
      await api.resumeIndexing(vaultId);
      toast("Indexing resumed", "success");
      loadJobs();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to resume indexing", "error");
    }
  };

  const statusColors: Record<string, string> = {
    pending: "bg-warning-muted text-warning",
    running: "bg-info-muted text-info",
    completed: "bg-success-muted text-success",
    failed: "bg-danger-muted text-danger",
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-text-primary mb-1">Indexing</h1>
      <p className="text-sm text-text-secondary mb-6">Trigger and monitor indexing jobs</p>

      {/* Stats section (Story 8.3.4) */}
      {(stats || health) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
          {stats && (
            <>
              <div className="bg-surface-secondary border border-border-primary rounded-lg p-4">
                <p className="text-xs text-text-muted uppercase tracking-wider mb-1">
                  Total Documents
                </p>
                <p className="text-2xl font-bold text-text-primary">
                  {stats.total_chunks.toLocaleString()}
                </p>
              </div>
              <div className="bg-surface-secondary border border-border-primary rounded-lg p-4">
                <p className="text-xs text-text-muted uppercase tracking-wider mb-1">
                  Indexed Files
                </p>
                <p className="text-2xl font-bold text-text-primary">
                  {stats.total_files.toLocaleString()}
                </p>
              </div>
            </>
          )}
          {health?.mem0_enabled && (
            <div className="bg-surface-secondary border border-accent/30 rounded-lg p-4">
              <div className="flex items-center gap-2 mb-1">
                <svg className="w-4 h-4 text-accent" fill="none" viewBox="0 0 24 24" strokeWidth={1.5} stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
                </svg>
                <p className="text-xs text-text-muted uppercase tracking-wider">
                  AI Memories
                </p>
              </div>
              <p className="text-2xl font-bold text-accent">
                {health.memory_count !== undefined 
                  ? health.memory_count.toLocaleString() 
                  : "Active"}
              </p>
            </div>
          )}
          <div className="bg-surface-secondary border border-border-primary rounded-lg p-4">
            <p className="text-xs text-text-muted uppercase tracking-wider mb-1">
              Active Vaults
            </p>
            <p className="text-2xl font-bold text-text-primary">
              {health?.vault_count || stats?.vault_count || 0}
            </p>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        {vaults
          .filter((v) => v.source_type !== "manual" && v.enabled)
          .map((vault) => {
            const isRunning = jobs.some(
              (j) => j.vault_id === vault.id && (j.status === "running" || j.status === "pending"),
            );
            return (
              <div
                key={vault.id}
                className="bg-surface-secondary border border-border-primary rounded-xl p-4"
              >
                <h3 className="font-semibold text-text-primary">{vault.name}</h3>
                <p className="text-xs text-text-muted mt-1 truncate">{vault.repo_url}</p>
                <button
                  onClick={() => setIndexTarget(vault)}
                  disabled={isRunning}
                  className="mt-3 w-full bg-accent text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
                >
                  {isRunning ? "Indexing..." : "Trigger Re-index"}
                </button>
              </div>
            );
          })}
      </div>

      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-text-primary">Job History</h2>
        <select
          aria-label="Filter jobs by vault"
          value={selectedVault}
          onChange={(e) => setSelectedVault(e.target.value)}
          className="border border-border-primary bg-surface-secondary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent"
        >
          <option value="">All Vaults</option>
          {vaults.map((v) => (
            <option key={v.id} value={v.id}>{v.name}</option>
          ))}
        </select>
      </div>

      <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
        <table className="w-full text-sm table-fixed">
          <colgroup>
            <col className="w-24" />
            <col className="w-32" />
            <col className="w-40" />
            <col />
            <col className="w-20" />
            <col className="w-32" />
          </colgroup>
          <thead className="bg-surface-tertiary border-b border-border-primary">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Status</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Vault</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Started</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Progress</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Commit</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-primary">
            {jobs.map((job) => (
              <tr key={job.id} className="hover:bg-surface-hover transition-colors">
                <td className="px-4 py-3">
                  <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${statusColors[job.status] || ""}`}>
                    {job.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-text-primary truncate">
                  {vaults.find((v) => v.id === job.vault_id)?.name || job.vault_id.slice(0, 8)}
                </td>
                <td className="px-4 py-3 text-text-muted text-xs">
                  {job.started_at ? new Date(job.started_at).toLocaleString() : "-"}
                </td>
                <td className="px-4 py-3">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 text-text-muted">
                      <span>{job.documents_processed} docs</span>
                      {job.files_total > 0 && (
                        <>
                          <span className="text-text-tertiary">•</span>
                          <span>{job.files_total} files</span>
                        </>
                      )}
                    </div>
                    {/* Progress bar is always rendered to hold its space */}
                    <div className="w-full bg-surface-tertiary rounded-full h-1.5">
                      <div
                        className="bg-accent h-1.5 rounded-full transition-all duration-300"
                        style={{
                          width: job.status === "running" && job.files_total > 0
                            ? `${Math.min(100, (job.documents_processed / job.files_total) * 100)}%`
                            : job.status === "completed" ? "100%" : "0%",
                          opacity: job.status === "running" || job.status === "completed" ? 1 : 0,
                        }}
                      />
                    </div>
                    {/* Current file — always occupies one line to prevent layout shift */}
                    <div className="flex items-center gap-1 text-xs min-h-[1rem]">
                      {job.current_file && job.status === "running" ? (
                        <>
                          <svg className="w-3 h-3 animate-spin shrink-0 text-accent" fill="none" viewBox="0 0 24 24">
                            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                          </svg>
                          <span className="truncate text-accent" title={job.current_file}>
                            {job.current_file.split("/").pop()}
                          </span>
                        </>
                      ) : job.error_message ? (
                        <span className="truncate text-danger" title={job.error_message}>
                          {job.error_message}
                        </span>
                      ) : null}
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-text-muted font-mono text-xs">
                  {job.commit_sha ? job.commit_sha.slice(0, 7) : "-"}
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2 flex-wrap">
                    {job.status === "running" && (
                      <button
                        onClick={() => handleCancelJob(job.id)}
                        className="text-xs text-danger hover:text-danger-hover font-medium transition-colors"
                        title="Cancel job"
                      >
                        Cancel
                      </button>
                    )}
                    {(job.status === "failed" || (job.status === "running" && job.documents_processed === 0 && job.files_total > 0)) && (
                      <button
                        onClick={() => handleResumeJob(job.vault_id)}
                        className="text-xs text-accent hover:text-accent-hover font-medium transition-colors"
                        title="Resume/retry indexing"
                      >
                        Retry
                      </button>
                    )}
                    {(job.status === "completed" || job.status === "failed") && (
                      <button
                        onClick={() => setDeleteTarget(job)}
                        className="text-xs text-text-muted hover:text-danger font-medium transition-colors"
                        title="Delete job record"
                      >
                        Delete
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {jobs.length === 0 && (
          <div className="text-center py-12 text-text-muted">No indexing jobs yet</div>
        )}
      </div>

      <ConfirmDialog
        open={!!indexTarget}
        title="Trigger Re-index"
        message={`Start re-indexing "${indexTarget?.name}"? This will pull the latest changes and re-process all documents.`}
        confirmLabel="Start Indexing"
        onConfirm={handleIndex}
        onCancel={() => setIndexTarget(null)}
      />

      <ConfirmDialog
        open={!!deleteTarget}
        title="Delete Job Record"
        message={`Delete this ${deleteTarget?.status} job record from ${deleteTarget?.started_at ? new Date(deleteTarget.started_at).toLocaleString() : "unknown time"}? This cannot be undone.`}
        confirmLabel="Delete"
        onConfirm={handleDeleteJob}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
