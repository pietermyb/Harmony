import { useState } from "react";
import type { CreateVaultRequest } from "../api/types";

interface Props {
  open: boolean;
  onClose: () => void;
  onCreate: (data: CreateVaultRequest) => Promise<void>;
}

const DEFAULTS: CreateVaultRequest = {
  name: "",
  description: "",
  source_type: "git",
  repo_url: "",
  branch: "main",
  file_extensions: [".adoc"],
  exclude_patterns: [],
  version_aware: false,
  metadata_extraction: "none",
};

export default function CreateVaultDialog({ open, onClose, onCreate }: Props) {
  const [form, setForm] = useState<CreateVaultRequest>({ ...DEFAULTS });
  const [extInput, setExtInput] = useState("");
  const [excludeInput, setExcludeInput] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (!open) return null;

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      await onCreate(form);
      setForm({ ...DEFAULTS });
      onClose();
    } finally {
      setSubmitting(false);
    }
  };

  const addExtension = () => {
    const ext = extInput.trim();
    if (ext && !form.file_extensions?.includes(ext)) {
      setForm({ ...form, file_extensions: [...(form.file_extensions || []), ext] });
    }
    setExtInput("");
  };

  const removeExtension = (ext: string) => {
    setForm({ ...form, file_extensions: (form.file_extensions || []).filter((e) => e !== ext) });
  };

  const addExclude = () => {
    const pattern = excludeInput.trim();
    if (pattern && !form.exclude_patterns?.includes(pattern)) {
      setForm({ ...form, exclude_patterns: [...(form.exclude_patterns || []), pattern] });
    }
    setExcludeInput("");
  };

  const removeExclude = (pattern: string) => {
    setForm({ ...form, exclude_patterns: (form.exclude_patterns || []).filter((p) => p !== pattern) });
  };

  const fieldClass = "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} />
      <div className="relative bg-surface-secondary border border-border-primary rounded-xl p-6 w-full max-w-2xl shadow-2xl max-h-[90vh] overflow-y-auto">
        <h2 className="text-lg font-semibold text-text-primary mb-5">Register New Vault</h2>

        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Name</label>
            <input
              type="text"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className={fieldClass}
              placeholder="my-vault"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Source Type</label>
            <select
              value={form.source_type}
              onChange={(e) => setForm({ ...form, source_type: e.target.value })}
              className={fieldClass}
            >
              <option value="git">Git Repository</option>
              <option value="local">Local Directory</option>
              <option value="manual">Manual Only</option>
            </select>
          </div>
          <div className="col-span-2">
            <label className="block text-sm font-medium text-text-secondary mb-1">Description</label>
            <input
              type="text"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
              className={fieldClass}
              placeholder="Brief description of this knowledge source"
            />
          </div>

          {form.source_type === "git" && (
            <>
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">Repo URL</label>
                <input
                  type="text"
                  value={form.repo_url}
                  onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
                  className={fieldClass}
                  placeholder="git@github.com:org/repo.git"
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
            </>
          )}

          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">File Extensions</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={extInput}
                onChange={(e) => setExtInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addExtension())}
                className={fieldClass}
                placeholder=".md"
              />
              <button onClick={addExtension} className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary">
                Add
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {form.file_extensions?.map((ext) => (
                <span key={ext} className="inline-flex items-center gap-1 bg-accent-muted text-accent-hover text-xs px-2 py-0.5 rounded-md">
                  {ext}
                  <button onClick={() => removeExtension(ext)} className="hover:text-white">&times;</button>
                </span>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Exclude Patterns</label>
            <div className="flex gap-2">
              <input
                type="text"
                value={excludeInput}
                onChange={(e) => setExcludeInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addExclude())}
                className={fieldClass}
                placeholder="**/test/**"
              />
              <button onClick={addExclude} className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary">
                Add
              </button>
            </div>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {form.exclude_patterns?.map((p) => (
                <span key={p} className="inline-flex items-center gap-1 bg-warning-muted text-warning text-xs px-2 py-0.5 rounded-md">
                  {p}
                  <button onClick={() => removeExclude(p)} className="hover:text-white">&times;</button>
                </span>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Metadata Extraction</label>
            <select
              value={form.metadata_extraction}
              onChange={(e) => setForm({ ...form, metadata_extraction: e.target.value })}
              className={fieldClass}
            >
              <option value="none">None</option>
              <option value="path_based">Path-based</option>
              <option value="frontmatter">Frontmatter (YAML)</option>
            </select>
          </div>
          <div className="flex items-center gap-3 pt-6">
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

        <div className="flex justify-end gap-3 mt-6 pt-4 border-t border-border-primary">
          <button
            onClick={onClose}
            className="px-4 py-2 text-sm font-medium text-text-secondary bg-surface-tertiary rounded-lg hover:bg-surface-hover"
          >
            Cancel
          </button>
          <button
            onClick={handleSubmit}
            disabled={!form.name.trim() || submitting}
            className="px-4 py-2 text-sm font-medium text-white bg-accent rounded-lg hover:bg-accent-hover disabled:opacity-50"
          >
            {submitting ? "Creating..." : "Create Vault"}
          </button>
        </div>
      </div>
    </div>
  );
}
