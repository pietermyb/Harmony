import { useRef, useState } from "react";
import type { ApiAuthType, CreateVaultRequest, VaultSourceType } from "../api/types";

interface Props {
  open: boolean;
  onClose: () => void;
  onCreate: (data: CreateVaultRequest) => Promise<void>;
}

interface VaultTypeOption {
  value: VaultSourceType;
  label: string;
  icon: string;
  description: string;
  defaultExtensions: string[];
}

const VAULT_TYPES: VaultTypeOption[] = [
  {
    value: "github",
    label: "GitHub Repository",
    icon: "⬡",
    description: "Index docs from a GitHub repo. Supports public repos and private repos with a Personal Access Token.",
    defaultExtensions: [".md"],
  },
  {
    value: "git",
    label: "Git Repository",
    icon: "⎇",
    description: "Index docs from any Git repo via SSH or HTTPS. Requires the repo to be pre-cloned to the server cache.",
    defaultExtensions: [".adoc"],
  },
  {
    value: "upload",
    label: "Document Upload",
    icon: "↑",
    description: "Upload documents (.md, .pdf, .docx, .txt …) directly. Ideal for runbooks, specs, and reference docs.",
    defaultExtensions: [".md", ".pdf", ".docx", ".txt"],
  },
  {
    value: "manual",
    label: "Manual Only",
    icon: "✎",
    description: "A vault with no automated source. Add knowledge entries by hand from the Knowledge page.",
    defaultExtensions: [],
  },
  {
    value: "api",
    label: "REST API",
    icon: "⇄",
    description: "Index data from a REST API. Provide a Base URL and OpenAPI spec — the vault crawls all GET endpoints and indexes the responses.",
    defaultExtensions: [],
  },
];

const STEP_TYPE = 0;
const STEP_CONFIG = 1;

const BASE_FORM: CreateVaultRequest = {
  name: "",
  description: "",
  source_type: "github",
  repo_url: "",
  branch: "main",
  file_extensions: [".md"],
  exclude_patterns: [],
  version_aware: false,
  metadata_extraction: "none",
  github_token: "",
  api_base_url: "",
  api_spec_url: "/openapi.json",
  api_auth_type: "none",
  api_auth_username: "",
  api_auth_password: "",
  api_auth_token: "",
  api_endpoints: [],
};

export default function CreateVaultDialog({ open, onClose, onCreate }: Props) {
  const [step, setStep] = useState(STEP_TYPE);
  const [form, setForm] = useState<CreateVaultRequest>({ ...BASE_FORM });
  const [extInput, setExtInput] = useState("");
  const [excludeInput, setExcludeInput] = useState("");
  const [endpointInput, setEndpointInput] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [showToken, setShowToken] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);

  if (!open) return null;

  const selectedType = VAULT_TYPES.find((t) => t.value === form.source_type)!;

  const handleTypeSelect = (type: VaultTypeOption) => {
    setForm({
      ...BASE_FORM,
      source_type: type.value,
      file_extensions: [...type.defaultExtensions],
    });
    setShowAdvanced(false);
    setShowToken(false);
    setExtInput("");
    setExcludeInput("");
    setStep(STEP_CONFIG);
  };

  const handleBack = () => {
    setStep(STEP_TYPE);
  };

  const handleClose = () => {
    setStep(STEP_TYPE);
    setForm({ ...BASE_FORM });
    setShowAdvanced(false);
    setShowToken(false);
    setEndpointInput("");
    onClose();
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const payload: CreateVaultRequest = { ...form };
      if (!payload.github_token) delete payload.github_token;
      if (!payload.repo_url) delete payload.repo_url;
      // Strip unused API auth fields based on selected auth type
      if (payload.source_type === "api") {
        if (payload.api_auth_type !== "basic") {
          delete payload.api_auth_username;
          delete payload.api_auth_password;
        }
        if (payload.api_auth_type !== "bearer") delete payload.api_auth_token;
        if (!payload.api_endpoints?.length) delete payload.api_endpoints;
        if (!payload.api_spec_url) delete payload.api_spec_url;
      } else {
        delete payload.api_base_url;
        delete payload.api_spec_url;
        delete payload.api_auth_type;
        delete payload.api_auth_username;
        delete payload.api_auth_password;
        delete payload.api_auth_token;
        delete payload.api_endpoints;
      }
      await onCreate(payload);
      handleClose();
    } finally {
      setSubmitting(false);
    }
  };

  const addExtension = () => {
    const ext = extInput.trim();
    if (ext && !form.file_extensions?.includes(ext)) {
      const normalised = ext.startsWith(".") ? ext : `.${ext}`;
      setForm({ ...form, file_extensions: [...(form.file_extensions ?? []), normalised] });
    }
    setExtInput("");
  };

  const removeExtension = (ext: string) =>
    setForm({ ...form, file_extensions: (form.file_extensions ?? []).filter((e) => e !== ext) });

  const addExclude = () => {
    const pattern = excludeInput.trim();
    if (pattern && !form.exclude_patterns?.includes(pattern)) {
      setForm({ ...form, exclude_patterns: [...(form.exclude_patterns ?? []), pattern] });
    }
    setExcludeInput("");
  };

  const removeExclude = (p: string) =>
    setForm({ ...form, exclude_patterns: (form.exclude_patterns ?? []).filter((x) => x !== p) });

  const addEndpoint = () => {
    const path = endpointInput.trim();
    if (path && !form.api_endpoints?.includes(path)) {
      const normalised = path.startsWith("/") ? path : `/${path}`;
      setForm({ ...form, api_endpoints: [...(form.api_endpoints ?? []), normalised] });
    }
    setEndpointInput("");
  };

  const removeEndpoint = (p: string) =>
    setForm({ ...form, api_endpoints: (form.api_endpoints ?? []).filter((x) => x !== p) });

  const isValid =
    form.name.trim().length > 0 &&
    (form.source_type !== "git" && form.source_type !== "github" || !!form.repo_url?.trim()) &&
    (form.source_type !== "api" || !!form.api_base_url?.trim());

  const fieldClass =
    "w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent focus:border-accent placeholder:text-text-muted";

  return (
    <div className="fixed inset-0 z-40 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/60" onClick={handleClose} />
      <div
        ref={dialogRef}
        className="relative bg-surface-secondary border border-border-primary rounded-xl p-6 w-full max-w-2xl shadow-2xl max-h-[90vh] overflow-y-auto"
      >
        {/* Header */}
        <div className="flex items-center justify-between mb-5">
          <div>
            <h2 className="text-lg font-semibold text-text-primary">
              {step === STEP_TYPE ? "Create New Vault" : `Configure ${selectedType.label}`}
            </h2>
            {step === STEP_CONFIG && (
              <p className="text-xs text-text-muted mt-0.5">{selectedType.description}</p>
            )}
          </div>
          {step === STEP_CONFIG && (
            <button
              onClick={handleBack}
              className="text-xs text-text-muted hover:text-text-secondary flex items-center gap-1 px-2 py-1 rounded-md hover:bg-surface-hover"
            >
              ← Back
            </button>
          )}
        </div>

        {/* Step 1 — Vault type cards */}
        {step === STEP_TYPE && (
          <div className="grid grid-cols-2 gap-3">
            {VAULT_TYPES.map((type) => (
              <button
                key={type.value}
                onClick={() => handleTypeSelect(type)}
                className="text-left p-4 rounded-xl border border-border-primary bg-surface-tertiary hover:border-accent hover:bg-accent-muted transition-colors group"
              >
                <div className="flex items-center gap-2 mb-2">
                  <span className="text-xl text-accent group-hover:scale-110 transition-transform">
                    {type.icon}
                  </span>
                  <span className="text-sm font-semibold text-text-primary">{type.label}</span>
                </div>
                <p className="text-xs text-text-muted leading-relaxed">{type.description}</p>
              </button>
            ))}
          </div>
        )}

        {/* Step 2 — Configuration form */}
        {step === STEP_CONFIG && (
          <div className="space-y-4">
            {/* Name + Description */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">
                  Vault Name <span className="text-error">*</span>
                </label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className={fieldClass}
                  placeholder={
                    form.source_type === "github"
                      ? "my-github-docs"
                      : form.source_type === "upload"
                      ? "runbooks"
                      : form.source_type === "api"
                      ? "products-api"
                      : "my-vault"
                  }
                  autoFocus
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">
                  Description
                </label>
                <input
                  type="text"
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className={fieldClass}
                  placeholder="Brief description of this knowledge source"
                />
              </div>
            </div>

            {/* GitHub-specific fields */}
            {form.source_type === "github" && (
              <>
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">
                    GitHub Repository URL <span className="text-error">*</span>
                  </label>
                  <input
                    type="url"
                    value={form.repo_url}
                    onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
                    className={fieldClass}
                    placeholder="https://github.com/org/repo"
                  />
                  <p className="text-xs text-text-muted mt-1">
                    Use the HTTPS URL. Leave the token blank for public repos.
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">Branch</label>
                    <input
                      type="text"
                      value={form.branch}
                      onChange={(e) => setForm({ ...form, branch: e.target.value })}
                      className={fieldClass}
                      placeholder="main"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">
                      Personal Access Token
                      <span className="ml-1.5 text-xs font-normal text-text-muted">(private repos)</span>
                    </label>
                    <div className="relative">
                      <input
                        type={showToken ? "text" : "password"}
                        value={form.github_token}
                        onChange={(e) => setForm({ ...form, github_token: e.target.value })}
                        className={`${fieldClass} pr-16`}
                        placeholder="ghp_xxxxxxxxxxxx"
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
                </div>
              </>
            )}

            {/* Generic Git fields */}
            {form.source_type === "git" && (
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">
                    Repo URL <span className="text-error">*</span>
                  </label>
                  <input
                    type="text"
                    value={form.repo_url}
                    onChange={(e) => setForm({ ...form, repo_url: e.target.value })}
                    className={fieldClass}
                    placeholder="git@github.com:org/repo.git"
                  />
                  <p className="text-xs text-text-muted mt-1">
                    SSH or HTTPS. The repo must be pre-cloned to the server's cache directory.
                  </p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">Branch</label>
                  <input
                    type="text"
                    value={form.branch}
                    onChange={(e) => setForm({ ...form, branch: e.target.value })}
                    className={fieldClass}
                    placeholder="main"
                  />
                </div>
              </div>
            )}

            {/* Upload-type info banner */}
            {form.source_type === "upload" && (
              <div className="rounded-lg border border-accent-muted bg-accent-muted/30 px-4 py-3 text-sm text-text-secondary">
                <p className="font-medium text-text-primary mb-1">How document upload works</p>
                <ol className="list-decimal list-inside space-y-0.5 text-xs text-text-muted">
                  <li>Create the vault here.</li>
                  <li>Upload files from the vault detail panel (or via the API).</li>
                  <li>Trigger indexing — files are processed by Docling and embedded.</li>
                </ol>
                <p className="mt-2 text-xs text-text-muted">
                  Supported formats: .md · .txt · .pdf · .docx · .html · .adoc · .csv · .xlsx · .pptx
                </p>
              </div>
            )}

            {/* Manual-type info */}
            {form.source_type === "manual" && (
              <div className="rounded-lg border border-border-primary bg-surface-tertiary px-4 py-3 text-sm text-text-secondary">
                No source configuration needed. Add knowledge entries manually from the{" "}
                <span className="font-medium text-text-primary">Knowledge</span> page after creation.
              </div>
            )}

            {/* API source fields */}
            {form.source_type === "api" && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">
                      Base URL <span className="text-error">*</span>
                    </label>
                    <input
                      type="url"
                      value={form.api_base_url}
                      onChange={(e) => setForm({ ...form, api_base_url: e.target.value })}
                      className={fieldClass}
                      placeholder="https://api.example.com"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-text-secondary mb-1">
                      OpenAPI Spec Path / URL
                    </label>
                    <input
                      type="text"
                      value={form.api_spec_url}
                      onChange={(e) => setForm({ ...form, api_spec_url: e.target.value })}
                      className={fieldClass}
                      placeholder="/openapi.json"
                    />
                    <p className="text-xs text-text-muted mt-1">
                      Relative path or absolute URL. Defaults to <code>/openapi.json</code>.
                    </p>
                  </div>
                </div>

                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">
                    Authentication
                  </label>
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

                {form.api_auth_type === "basic" && (
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-medium text-text-secondary mb-1">
                        Username
                      </label>
                      <input
                        type="text"
                        value={form.api_auth_username}
                        onChange={(e) => setForm({ ...form, api_auth_username: e.target.value })}
                        className={fieldClass}
                        placeholder="user"
                        autoComplete="off"
                      />
                    </div>
                    <div>
                      <label className="block text-sm font-medium text-text-secondary mb-1">
                        Password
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

                <div>
                  <label className="block text-sm font-medium text-text-secondary mb-1">
                    Endpoint Allowlist
                    <span className="ml-1.5 text-xs font-normal text-text-muted">(optional — leave empty to crawl all GET endpoints)</span>
                  </label>
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={endpointInput}
                      onChange={(e) => setEndpointInput(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addEndpoint())}
                      className={fieldClass}
                      placeholder="/products"
                    />
                    <button
                      onClick={addEndpoint}
                      className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                    >
                      Add
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5 mt-2">
                    {form.api_endpoints?.map((p) => (
                      <span
                        key={p}
                        className="inline-flex items-center gap-1 bg-accent-muted text-accent-hover text-xs px-2 py-0.5 rounded-md"
                      >
                        {p}
                        <button onClick={() => removeEndpoint(p)} className="hover:text-white">
                          &times;
                        </button>
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            )}

            {/* File extensions — shown for git, github, upload */}
            {form.source_type !== "manual" && form.source_type !== "api" && (
              <div>
                <label className="block text-sm font-medium text-text-secondary mb-1">
                  File Extensions to Index
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={extInput}
                    onChange={(e) => setExtInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addExtension())}
                    className={fieldClass}
                    placeholder=".md"
                  />
                  <button
                    onClick={addExtension}
                    className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                  >
                    Add
                  </button>
                </div>
                <div className="flex flex-wrap gap-1.5 mt-2">
                  {form.file_extensions?.map((ext) => (
                    <span
                      key={ext}
                      className="inline-flex items-center gap-1 bg-accent-muted text-accent-hover text-xs px-2 py-0.5 rounded-md"
                    >
                      {ext}
                      <button onClick={() => removeExtension(ext)} className="hover:text-white">
                        &times;
                      </button>
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Advanced options toggle */}
            {form.source_type !== "manual" && form.source_type !== "api" && (
              <div>
                <button
                  type="button"
                  onClick={() => setShowAdvanced((v) => !v)}
                  className="text-xs text-text-muted hover:text-text-secondary flex items-center gap-1"
                >
                  <span>{showAdvanced ? "▾" : "▸"}</span>
                  Advanced options
                </button>

                {showAdvanced && (
                  <div className="mt-3 space-y-4 pl-3 border-l-2 border-border-primary">
                    <div>
                      <label className="block text-sm font-medium text-text-secondary mb-1">
                        Exclude Patterns
                      </label>
                      <div className="flex gap-2">
                        <input
                          type="text"
                          value={excludeInput}
                          onChange={(e) => setExcludeInput(e.target.value)}
                          onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addExclude())}
                          className={fieldClass}
                          placeholder="images/ or **/test/**"
                        />
                        <button
                          onClick={addExclude}
                          className="px-3 py-2 text-sm bg-surface-hover text-text-secondary rounded-lg hover:text-text-primary whitespace-nowrap"
                        >
                          Add
                        </button>
                      </div>
                      <div className="flex flex-wrap gap-1.5 mt-2">
                        {form.exclude_patterns?.map((p) => (
                          <span
                            key={p}
                            className="inline-flex items-center gap-1 bg-warning-muted text-warning text-xs px-2 py-0.5 rounded-md"
                          >
                            {p}
                            <button onClick={() => removeExclude(p)} className="hover:text-white">
                              &times;
                            </button>
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-4">
                      <div>
                        <label className="block text-sm font-medium text-text-secondary mb-1">
                          Metadata Extraction
                        </label>
                        <select
                          value={form.metadata_extraction}
                          onChange={(e) => setForm({ ...form, metadata_extraction: e.target.value })}
                          className={fieldClass}
                          title="Metadata Extraction"
                        >
                          <option value="none">None</option>
                          <option value="path_based">Path-based</option>
                          <option value="frontmatter">Frontmatter (YAML)</option>
                          <option value="ai">AI Auto-classify</option>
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
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Footer */}
        <div className="flex justify-end gap-3 mt-6 pt-4 border-t border-border-primary">
          <button
            onClick={handleClose}
            className="px-4 py-2 text-sm font-medium text-text-secondary bg-surface-tertiary rounded-lg hover:bg-surface-hover"
          >
            Cancel
          </button>
          {step === STEP_CONFIG && (
            <button
              onClick={handleSubmit}
              disabled={!isValid || submitting}
              className="px-4 py-2 text-sm font-medium text-white bg-accent rounded-lg hover:bg-accent-hover disabled:opacity-50"
            >
              {submitting ? "Creating…" : "Create Vault"}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
