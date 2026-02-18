import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { CreateVaultRequest, Vault } from "../api/types";

export default function VaultsPage() {
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState<CreateVaultRequest>({
    name: "",
    description: "",
    source_type: "git",
    repo_url: "",
    branch: "main",
    file_extensions: [".adoc"],
    exclude_patterns: [],
    version_aware: false,
    metadata_extraction: "none",
  });

  const loadVaults = () => api.listVaults().then(setVaults).catch(() => {});

  useEffect(() => {
    loadVaults();
  }, []);

  const handleCreate = async () => {
    try {
      await api.createVault(form);
      setShowCreate(false);
      setForm({
        name: "",
        description: "",
        source_type: "git",
        repo_url: "",
        branch: "main",
        file_extensions: [".adoc"],
        exclude_patterns: [],
        version_aware: false,
        metadata_extraction: "none",
      });
      loadVaults();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to create vault");
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Delete vault "${name}" and all its documents?`)) return;
    try {
      await api.deleteVault(id);
      loadVaults();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to delete");
    }
  };

  const handleIndex = async (id: string) => {
    try {
      await api.triggerIndex(id);
      alert("Indexing started");
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to start indexing");
    }
  };

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Vaults</h1>
          <p className="text-sm text-gray-500 mt-1">
            Manage your knowledge sources
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 transition-colors"
        >
          Register New Vault
        </button>
      </div>

      {showCreate && (
        <div className="bg-white border border-gray-200 rounded-xl p-6 mb-6">
          <h2 className="font-semibold text-gray-900 mb-4">Register New Vault</h2>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Name</label>
              <input
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                placeholder="my-vault"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Source Type</label>
              <select
                value={form.source_type}
                onChange={(e) => setForm({ ...form, source_type: e.target.value })}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              >
                <option value="git">Git Repository</option>
                <option value="local">Local Directory</option>
                <option value="manual">Manual Only</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className="block text-sm font-medium text-gray-700 mb-1">Description</label>
              <input
                type="text"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              />
            </div>
            {form.source_type === "git" && (
              <>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Repo URL</label>
                  <input
                    type="text"
                    value={form.repo_url}
                    onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                    placeholder="git@github.com:org/repo.git"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Branch</label>
                  <input
                    type="text"
                    value={form.branch}
                    onChange={(e) => setForm({ ...form, branch: e.target.value })}
                    className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
                  />
                </div>
              </>
            )}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Metadata Extraction</label>
              <select
                value={form.metadata_extraction}
                onChange={(e) => setForm({ ...form, metadata_extraction: e.target.value })}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              >
                <option value="none">None</option>
                <option value="path_based">Path-based</option>
                <option value="frontmatter">Frontmatter (YAML)</option>
              </select>
            </div>
            <div className="flex items-center gap-3 pt-6">
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.version_aware}
                  onChange={(e) => setForm({ ...form, version_aware: e.target.checked })}
                  className="rounded border-gray-300 text-indigo-600"
                />
                Version-aware indexing
              </label>
            </div>
          </div>
          <div className="flex gap-3 mt-5">
            <button
              onClick={handleCreate}
              className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700"
            >
              Create Vault
            </button>
            <button
              onClick={() => setShowCreate(false)}
              className="bg-gray-100 text-gray-700 px-4 py-2 rounded-lg text-sm font-medium hover:bg-gray-200"
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {vaults.map((vault) => (
          <div
            key={vault.id}
            className="bg-white border border-gray-200 rounded-xl p-5 hover:shadow-md transition-shadow"
          >
            <div className="flex items-start justify-between">
              <div>
                <h3 className="font-semibold text-gray-900">{vault.name}</h3>
                <p className="text-sm text-gray-500 mt-0.5">
                  {vault.description || "No description"}
                </p>
              </div>
              <span
                className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${
                  vault.enabled
                    ? "bg-green-50 text-green-700"
                    : "bg-gray-100 text-gray-500"
                }`}
              >
                {vault.enabled ? "Active" : "Disabled"}
              </span>
            </div>
            <div className="mt-3 space-y-1 text-xs text-gray-500">
              <p>Type: {vault.source_type}</p>
              <p>Extensions: {vault.file_extensions.join(", ")}</p>
              {vault.repo_url && <p className="truncate">Repo: {vault.repo_url}</p>}
            </div>
            <div className="mt-4 flex gap-2">
              {vault.source_type === "git" && (
                <button
                  onClick={() => handleIndex(vault.id)}
                  className="text-xs bg-indigo-50 text-indigo-700 px-3 py-1.5 rounded-lg hover:bg-indigo-100"
                >
                  Re-index
                </button>
              )}
              <button
                onClick={() => handleDelete(vault.id, vault.name)}
                className="text-xs bg-red-50 text-red-700 px-3 py-1.5 rounded-lg hover:bg-red-100"
              >
                Delete
              </button>
            </div>
          </div>
        ))}

        {vaults.length === 0 && (
          <div className="col-span-full text-center py-12 text-gray-400">
            <p className="text-lg">No vaults registered</p>
            <p className="text-sm mt-1">Click "Register New Vault" to get started</p>
          </div>
        )}
      </div>
    </div>
  );
}
