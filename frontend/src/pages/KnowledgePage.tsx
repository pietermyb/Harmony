import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentItem, Vault } from "../api/types";

export default function KnowledgePage() {
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [entries, setEntries] = useState<DocumentItem[]>([]);
  const [selectedVault, setSelectedVault] = useState("");

  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [vaultId, setVaultId] = useState("");

  useEffect(() => {
    api.listVaults().then((v) => {
      setVaults(v);
      if (v.length > 0 && !vaultId) setVaultId(v[0].id);
    });
  }, []);

  const loadEntries = () => {
    api.listDocuments(0, 100, selectedVault || undefined).then((docs) => {
      setEntries(docs.filter((d) => d.file_path.startsWith("manual/")));
    });
  };

  useEffect(() => {
    loadEntries();
  }, [selectedVault]);

  const handleAdd = async () => {
    if (!title.trim() || content.length < 10 || !vaultId) return;
    try {
      await api.addKnowledge({ vault_id: vaultId, title, content });
      setTitle("");
      setContent("");
      loadEntries();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to add knowledge");
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Delete this knowledge entry?")) return;
    try {
      await api.deleteKnowledge(id);
      loadEntries();
    } catch (err) {
      alert(err instanceof Error ? err.message : "Failed to delete");
    }
  };

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-1">Knowledge</h1>
      <p className="text-sm text-gray-500 mb-6">Add and manage manual knowledge entries</p>

      <div className="bg-white border border-gray-200 rounded-xl p-6 mb-6">
        <h2 className="font-semibold text-gray-900 mb-4">Add Knowledge</h2>
        <div className="grid grid-cols-2 gap-4 mb-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Vault</label>
            <select
              value={vaultId}
              onChange={(e) => setVaultId(e.target.value)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
            >
              {vaults.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Title</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              placeholder="Knowledge entry title"
            />
          </div>
        </div>
        <div className="mb-4">
          <label className="block text-sm font-medium text-gray-700 mb-1">Content</label>
          <textarea
            value={content}
            onChange={(e) => setContent(e.target.value)}
            rows={5}
            className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
            placeholder="Knowledge content (min 10 characters)..."
          />
        </div>
        <button
          onClick={handleAdd}
          disabled={!title.trim() || content.length < 10}
          className="bg-indigo-600 text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-indigo-700 disabled:opacity-50"
        >
          Add Entry
        </button>
      </div>

      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-gray-900">Manual Entries</h2>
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

      <div className="space-y-3">
        {entries.map((entry) => (
          <div
            key={entry.id}
            className="bg-white border border-gray-200 rounded-xl p-4 flex justify-between items-start"
          >
            <div className="flex-1 min-w-0">
              <h3 className="font-medium text-gray-900">{entry.title}</h3>
              <p className="text-sm text-gray-500 mt-1 line-clamp-2">{entry.content}</p>
            </div>
            <button
              onClick={() => handleDelete(entry.id)}
              className="text-xs bg-red-50 text-red-700 px-3 py-1.5 rounded-lg hover:bg-red-100 ml-3"
            >
              Delete
            </button>
          </div>
        ))}

        {entries.length === 0 && (
          <div className="text-center py-12 text-gray-400">
            No manual knowledge entries yet
          </div>
        )}
      </div>
    </div>
  );
}
