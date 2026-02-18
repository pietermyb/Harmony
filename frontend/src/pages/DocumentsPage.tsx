import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentItem, DocumentStats, Vault } from "../api/types";

export default function DocumentsPage() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [stats, setStats] = useState<DocumentStats | null>(null);
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVault, setSelectedVault] = useState("");
  const [offset, setOffset] = useState(0);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const limit = 50;

  useEffect(() => {
    api.listVaults().then(setVaults).catch(() => {});
  }, []);

  useEffect(() => {
    const vaultId = selectedVault || undefined;
    api.listDocuments(offset, limit, vaultId).then(setDocs).catch(() => {});
    api.getDocumentStats(vaultId).then(setStats).catch(() => {});
  }, [selectedVault, offset]);

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Documents</h1>
          <p className="text-sm text-gray-500 mt-1">Browse indexed content</p>
        </div>
        <select
          value={selectedVault}
          onChange={(e) => {
            setSelectedVault(e.target.value);
            setOffset(0);
          }}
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

      {stats && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="bg-white border border-gray-200 rounded-xl p-4">
            <p className="text-2xl font-bold text-gray-900">{stats.total_files.toLocaleString()}</p>
            <p className="text-sm text-gray-500">Files</p>
          </div>
          <div className="bg-white border border-gray-200 rounded-xl p-4">
            <p className="text-2xl font-bold text-gray-900">{stats.total_chunks.toLocaleString()}</p>
            <p className="text-sm text-gray-500">Chunks</p>
          </div>
          <div className="bg-white border border-gray-200 rounded-xl p-4">
            <p className="text-2xl font-bold text-gray-900">{stats.vault_count}</p>
            <p className="text-sm text-gray-500">Vaults</p>
          </div>
        </div>
      )}

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Title</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">File Path</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Product</th>
              <th className="text-left px-4 py-3 font-medium text-gray-500">Chunk</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {docs.map((doc) => (
              <tr
                key={doc.id}
                className="hover:bg-gray-50 cursor-pointer"
                onClick={() =>
                  setExpandedId(expandedId === doc.id ? null : doc.id)
                }
              >
                <td className="px-4 py-3 font-medium text-gray-900 truncate max-w-[200px]">
                  {doc.title || "Untitled"}
                </td>
                <td className="px-4 py-3 text-gray-500 truncate max-w-[300px]">
                  {doc.file_path}
                </td>
                <td className="px-4 py-3 text-gray-500">{doc.product}</td>
                <td className="px-4 py-3 text-gray-500">#{doc.chunk_index}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {docs.length === 0 && (
          <div className="text-center py-12 text-gray-400">
            No documents found
          </div>
        )}
      </div>

      {expandedId && (
        <div className="mt-4 bg-white border border-gray-200 rounded-xl p-5">
          <h3 className="font-semibold text-gray-900 mb-2">Chunk Detail</h3>
          <pre className="text-sm text-gray-600 whitespace-pre-wrap bg-gray-50 p-4 rounded-lg">
            {docs.find((d) => d.id === expandedId)?.content}
          </pre>
        </div>
      )}

      <div className="flex justify-between mt-4">
        <button
          onClick={() => setOffset(Math.max(0, offset - limit))}
          disabled={offset === 0}
          className="px-4 py-2 text-sm bg-white border border-gray-300 rounded-lg disabled:opacity-50"
        >
          Previous
        </button>
        <span className="text-sm text-gray-500 py-2">
          Showing {offset + 1}–{offset + docs.length}
        </span>
        <button
          onClick={() => setOffset(offset + limit)}
          disabled={docs.length < limit}
          className="px-4 py-2 text-sm bg-white border border-gray-300 rounded-lg disabled:opacity-50"
        >
          Next
        </button>
      </div>
    </div>
  );
}
