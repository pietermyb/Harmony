import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentItem, DocumentStats, Vault } from "../api/types";
import DocumentPanel from "../components/DocumentPanel";

export default function DocumentsPage() {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [stats, setStats] = useState<DocumentStats | null>(null);
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVault, setSelectedVault] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedDoc, setSelectedDoc] = useState<DocumentItem | null>(null);
  const limit = 50;

  const vaultNameMap = Object.fromEntries(vaults.map((v) => [v.id, v.name]));

  const loadDocs = () => {
    const vaultId = selectedVault || undefined;
    api.listDocuments(offset, limit, vaultId).then(setDocs).catch(() => {});
    api.getDocumentStats(vaultId).then(setStats).catch(() => {});
  };

  useEffect(() => {
    api.listVaults().then(setVaults).catch(() => {});
  }, []);

  useEffect(() => {
    loadDocs();
  }, [selectedVault, offset]);

  return (
    <div className="p-6">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-text-primary">Documents</h1>
          <p className="text-sm text-text-secondary mt-1">Browse indexed content</p>
        </div>
        <select
          value={selectedVault}
          onChange={(e) => {
            setSelectedVault(e.target.value);
            setOffset(0);
            setSelectedDoc(null);
          }}
          aria-label="Filter by vault"
          className="border border-border-primary bg-surface-secondary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent"
        >
          <option value="">All Vaults</option>
          {vaults.map((v) => (
            <option key={v.id} value={v.id}>{v.name}</option>
          ))}
        </select>
      </div>

      {stats && (
        <div className="grid grid-cols-3 gap-4 mb-6">
          <div className="bg-surface-secondary border border-border-primary rounded-xl p-4">
            <p className="text-2xl font-bold text-text-primary">{stats.total_files.toLocaleString()}</p>
            <p className="text-sm text-text-muted">Files</p>
          </div>
          <div className="bg-surface-secondary border border-border-primary rounded-xl p-4">
            <p className="text-2xl font-bold text-text-primary">{stats.total_chunks.toLocaleString()}</p>
            <p className="text-sm text-text-muted">Chunks</p>
          </div>
          <div className="bg-surface-secondary border border-border-primary rounded-xl p-4">
            <p className="text-2xl font-bold text-text-primary">{stats.vault_count}</p>
            <p className="text-sm text-text-muted">Vaults</p>
          </div>
        </div>
      )}

      <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-surface-tertiary border-b border-border-primary">
            <tr>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Title</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">File Path</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Vault</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Product</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Content Type</th>
              <th className="text-left px-4 py-3 font-medium text-text-muted">Chunk</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border-primary">
            {docs.map((doc) => (
              <tr
                key={doc.id}
                className={`cursor-pointer transition-colors ${
                  selectedDoc?.id === doc.id
                    ? "bg-accent-muted"
                    : "hover:bg-surface-hover"
                }`}
                onClick={() => setSelectedDoc(selectedDoc?.id === doc.id ? null : doc)}
              >
                <td className="px-4 py-3 font-medium text-text-primary truncate max-w-[200px]">
                  {doc.title || "Untitled"}
                </td>
                <td className="px-4 py-3 text-text-muted truncate max-w-[220px]">
                  {doc.file_path}
                </td>
                <td className="px-4 py-3">
                  <span className="text-xs bg-accent-muted text-accent-hover px-2 py-0.5 rounded-md">
                    {vaultNameMap[doc.vault_id] || doc.vault_id.slice(0, 8)}
                  </span>
                </td>
                <td className="px-4 py-3 text-text-muted truncate max-w-[120px]">{doc.product}</td>
                <td className="px-4 py-3">
                  {doc.content_type && (
                    <span className="text-xs bg-surface-tertiary text-text-secondary px-2 py-0.5 rounded-md">
                      {doc.content_type}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 text-text-muted">#{doc.chunk_index}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {docs.length === 0 && (
          <div className="text-center py-12 text-text-muted">No documents found</div>
        )}
      </div>

      <div className="flex justify-between mt-4">
        <button
          onClick={() => { setOffset(Math.max(0, offset - limit)); setSelectedDoc(null); }}
          disabled={offset === 0}
          className="px-4 py-2 text-sm bg-surface-secondary border border-border-primary text-text-secondary rounded-lg disabled:opacity-50 hover:bg-surface-hover"
        >
          Previous
        </button>
        <span className="text-sm text-text-muted py-2">
          Showing {offset + 1}–{offset + docs.length}
        </span>
        <button
          onClick={() => { setOffset(offset + limit); setSelectedDoc(null); }}
          disabled={docs.length < limit}
          className="px-4 py-2 text-sm bg-surface-secondary border border-border-primary text-text-secondary rounded-lg disabled:opacity-50 hover:bg-surface-hover"
        >
          Next
        </button>
      </div>

      {selectedDoc && (
        <DocumentPanel
          document={selectedDoc}
          vaultName={vaultNameMap[selectedDoc.vault_id]}
          onClose={() => setSelectedDoc(null)}
          onClassified={loadDocs}
        />
      )}
    </div>
  );
}
