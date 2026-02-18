import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DocumentItem, Vault } from "../api/types";
import { useToast } from "../components/Toast";
import ConfirmDialog from "../components/ConfirmDialog";

export default function KnowledgePage() {
  const { toast } = useToast();
  const [vaults, setVaults] = useState<Vault[]>([]);
  const [entries, setEntries] = useState<DocumentItem[]>([]);
  const [selectedVault, setSelectedVault] = useState("");

  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [vaultId, setVaultId] = useState("");

  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [editContent, setEditContent] = useState("");

  const [deleteTarget, setDeleteTarget] = useState<{ id: string; title: string } | null>(null);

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
      toast("Knowledge entry added", "success");
      loadEntries();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Failed to add knowledge", "error");
    }
  };

  const handleEdit = (entry: DocumentItem) => {
    setEditingId(entry.id);
    setEditTitle(entry.title);
    setEditContent(entry.content);
  };

  const handleSaveEdit = async () => {
    if (!editingId) return;
    try {
      await api.updateKnowledge(editingId, {
        title: editTitle || undefined,
        content: editContent || undefined,
      });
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

  const fieldClass = "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-text-primary mb-1">Knowledge</h1>
      <p className="text-sm text-text-secondary mb-6">Add and manage manual knowledge entries</p>

      <div className="bg-surface-secondary border border-border-primary rounded-xl p-6 mb-6">
        <h2 className="font-semibold text-text-primary mb-4">Add Knowledge</h2>
        <div className="grid grid-cols-2 gap-4 mb-4">
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Vault</label>
            <select
              value={vaultId}
              onChange={(e) => setVaultId(e.target.value)}
              className={fieldClass}
            >
              {vaults.map((v) => (
                <option key={v.id} value={v.id}>{v.name}</option>
              ))}
            </select>
          </div>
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
        </div>
        <div className="mb-4">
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

      <div className="flex items-center justify-between mb-4">
        <h2 className="font-semibold text-text-primary">Manual Entries</h2>
        <select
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

      <div className="space-y-3">
        {entries.map((entry) => (
          <div
            key={entry.id}
            className="bg-surface-secondary border border-border-primary rounded-xl p-4"
          >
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
                    onClick={() => handleEdit(entry)}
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
          <div className="text-center py-12 text-text-muted">
            No manual knowledge entries yet
          </div>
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
