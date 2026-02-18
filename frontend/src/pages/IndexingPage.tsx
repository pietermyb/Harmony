import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { IndexingJob, Vault } from "../api/types";

export default function IndexingPage() {
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [jobs, setJobs] = useState<IndexingJob[]>([]);
  const [selectedVault, setSelectedVault] = useState("");

  useEffect(() => {
    api.listVaults().then(setVaults).catch(() => {});
  }, []);

  const loadJobs = () => {
    api
      .listIndexingJobs(selectedVault || undefined)
      .then(setJobs)
      .catch(() => {});
  };

  useEffect(() => {
    loadJobs();
    const interval = setInterval(loadJobs, 5000);
    return () => clearInterval(interval);
  }, [selectedVault]);

  const handleIndex = async (vaultId: string) => {
    try {
      await api.triggerIndex(vaultId);
      loadJobs();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to start indexing");
    }
  };

  const statusColor: Record<string, string> = {
    pending: "bg-yellow-50 text-yellow-700",
    running: "bg-blue-50 text-blue-700",
    completed: "bg-green-50 text-green-700",
    failed: "bg-red-50 text-red-700",
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Indexing</h1>
      <p className="text-sm text-gray-500 mb-6">Trigger and monitor indexing jobs</p>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-8">
        {vaults
          .filter((v) => v.source_type === "git" && v.enabled)
          .map((vault) => {
            const isRunning = jobs.some(
              (j) => j.vault_id === vault.id && j.status === "running",
            );
            return (
              <div
                key={vault.id}
                className="bg-white border border-gray-200 rounded-xl p-4"
              >
                <h3 className="font-semibold text-gray-900">{vault.name}</h3>
                <p className="text-xs text-gray-500 mt-1 truncate">
                  {vault.repo_url}
                </p>
                <button
                  onClick={() => handleIndex(vault.id)}
                  disabled={isRunning}
                  className="mt-3 w-full bg-indigo-600 text-white px-3 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {isRunning ? "Indexing..." : "Trigger Re-index"}
                </button>
              </div>
            );
          })}
      </div>

      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-gray-900">Job History</h2>
        <select
          value={selectedVault}
          onChange={(e) => setSelectedVault(e.target.value)}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm"
        >
          <option value="">All Vaults</option>
          {vaults.map((v) => (
            <option key={v.id} value={v.id}>
              {v.name}
            </option>
          ))}
        </select>
      </div>

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Status</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Vault</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Started</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Docs</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Files</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Commit</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {jobs.map((job) => (
              <tr key={job.id} className="hover:bg-gray-50">
                <td className="px-4 py-3">
                  <span
                    className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${statusColor[job.status] || ""}`}
                  >
                    {job.status}
                  </span>
                </td>
                <td className="px-4 py-3 text-gray-700">
                  {vaults.find((v) => v.id === job.vault_id)?.name || job.vault_id.slice(0, 8)}
                </td>
                <td className="px-4 py-3 text-gray-500">
                  {job.started_at ? new Date(job.started_at).toLocaleString() : "-"}
                </td>
                <td className="px-4 py-3 text-gray-500">{job.documents_processed}</td>
                <td className="px-4 py-3 text-gray-500">{job.files_total}</td>
                <td className="px-4 py-3 text-gray-500 font-mono text-xs">
                  {job.commit_sha ? job.commit_sha.slice(0, 7) : "-"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {jobs.length === 0 && (
          <div className="text-center py-12 text-gray-400">
            No indexing jobs yet
          </div>
        )}
      </div>
    </div>
  );
}
