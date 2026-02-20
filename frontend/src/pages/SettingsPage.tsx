import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import type { AIProviderConfig, ModelInfo, ProviderSlot, ProviderType, TestResult } from "../api/types";

const MCP_SERVER_NAME = "knowledge-vault";

function CursorIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M50 0L93.3 25V75L50 100L6.7 75V25L50 0Z" fill="currentColor" />
      <path d="M35 35L65 50L35 65V35Z" fill="#161923" />
    </svg>
  );
}

function VSCodeIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M71.6 99.1L95 87.5V12.5L71.6.9 28.5 39.7 11.8 27.1 3 31.7v36.6l8.8 4.6 16.7-12.6L71.6 99.1zM71.6 70L47.4 50l24.2-20v40zM28.5 50L11.8 63.3V36.7L28.5 50z" fill="currentColor"/>
    </svg>
  );
}

function AntiGravityIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M12 2C6.48 2 2 6.48 2 12s4.48 10 10 10 10-4.48 10-10S17.52 2 12 2z" fill="currentColor" opacity="0.15"/>
      <path d="M12 2L2 22h20L12 2zm0 5.5L17.5 19h-11L12 7.5z" fill="currentColor"/>
    </svg>
  );
}


const PROVIDER_TYPES: { value: ProviderType; label: string }[] = [
  { value: "openai", label: "OpenAI" },
  { value: "openrouter", label: "OpenRouter" },
  { value: "ollama", label: "Ollama" },
];

const DEFAULT_BASES: Record<ProviderType, string> = {
  openai: "https://api.openai.com/v1",
  openrouter: "https://openrouter.ai/api/v1",
  ollama: "http://host.docker.internal:11434",
};

interface ProviderFormState {
  provider_type: ProviderType;
  api_base: string;
  api_key: string;
  model: string;
  embedding_dim: string;
}

const emptyForm = (pt: ProviderType = "openai"): ProviderFormState => ({
  provider_type: pt,
  api_base: DEFAULT_BASES[pt],
  api_key: "",
  model: "",
  embedding_dim: "",
});

function ProviderConfigCard({
  slot,
  config,
  onSaved,
}: {
  slot: ProviderSlot;
  config: AIProviderConfig | null;
  onSaved: () => void;
}) {
  const [form, setForm] = useState<ProviderFormState>(() => {
    if (config) {
      return {
        provider_type: config.provider_type,
        api_base: config.api_base,
        api_key: "",
        model: config.model,
        embedding_dim: config.embedding_dim?.toString() ?? "",
      };
    }
    return emptyForm();
  });

  const [models, setModels] = useState<ModelInfo[]>([]);
  const [loadingModels, setLoadingModels] = useState(false);
  const [freeOnly, setFreeOnly] = useState(false);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  useEffect(() => {
    if (config) {
      setForm({
        provider_type: config.provider_type,
        api_base: config.api_base,
        api_key: "",
        model: config.model,
        embedding_dim: config.embedding_dim?.toString() ?? "",
      });
    }
  }, [config]);

  const showToast = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3000);
  };

  const handleProviderTypeChange = (pt: ProviderType) => {
    setForm({ ...emptyForm(pt), model: "" });
    setModels([]);
    setTestResult(null);
  };

  const handleLoadModels = useCallback(async () => {
    setLoadingModels(true);
    try {
      // We need to save first so the backend knows the config
      await api.saveProvider(slot, {
        provider_type: form.provider_type,
        api_base: form.api_base,
        api_key: form.api_key || null,
        model: form.model,
        embedding_dim: form.embedding_dim ? parseInt(form.embedding_dim) : null,
      });
      const resp = await api.fetchModels(slot, freeOnly);
      setModels(resp.models);
    } catch (e: any) {
      showToast(`Failed to load models: ${e.message}`);
    } finally {
      setLoadingModels(false);
    }
  }, [slot, form, freeOnly]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.saveProvider(slot, {
        provider_type: form.provider_type,
        api_base: form.api_base,
        api_key: form.api_key || null,
        model: form.model,
        embedding_dim: form.embedding_dim ? parseInt(form.embedding_dim) : null,
      });
      showToast("Provider saved successfully");
      onSaved();
    } catch (e: any) {
      showToast(`Save failed: ${e.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      await api.saveProvider(slot, {
        provider_type: form.provider_type,
        api_base: form.api_base,
        api_key: form.api_key || null,
        model: form.model,
        embedding_dim: form.embedding_dim ? parseInt(form.embedding_dim) : null,
      });
      const result = await api.testProvider(slot);
      setTestResult(result);
    } catch (e: any) {
      setTestResult({ success: false, message: e.message, latency_ms: null });
    } finally {
      setTesting(false);
    }
  };

  const handleRemove = async () => {
    if (!confirm(`Remove the ${slot} provider configuration?`)) return;
    try {
      await api.deleteProvider(slot);
      showToast("Provider removed");
      onSaved();
    } catch (e: any) {
      showToast(`Remove failed: ${e.message}`);
    }
  };

  const isOllama = form.provider_type === "ollama";
  const isOpenRouter = form.provider_type === "openrouter";

  return (
    <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
      <div className="border-b border-border-primary px-6 py-4 flex items-center justify-between">
        <div>
          <h3 className="text-base font-semibold text-text-primary capitalize">
            {slot} Provider
          </h3>
          <p className="text-xs text-text-muted mt-0.5">
            {slot === "embedding"
              ? "Used for semantic search, indexing, and knowledge embeddings"
              : "Used for document classification, memory, and LLM features"}
          </p>
        </div>
        {config && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-green-500/15 px-2.5 py-1 text-xs font-medium text-green-400">
            <span className="h-1.5 w-1.5 rounded-full bg-green-400" />
            Configured
          </span>
        )}
        {!config && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-yellow-500/15 px-2.5 py-1 text-xs font-medium text-yellow-400">
            <span className="h-1.5 w-1.5 rounded-full bg-yellow-400" />
            Not configured
          </span>
        )}
      </div>

      <div className="p-6 space-y-4">
        {/* Provider type */}
        <div>
          <label className="block text-sm font-medium text-text-secondary mb-1">Provider Type</label>
          <select
            value={form.provider_type}
            onChange={(e) => handleProviderTypeChange(e.target.value as ProviderType)}
            aria-label="Provider type"
            className="w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-accent focus:border-accent outline-none"
          >
            {PROVIDER_TYPES.map((pt) => (
              <option key={pt.value} value={pt.value}>{pt.label}</option>
            ))}
          </select>
        </div>

        {/* API Base URL */}
        <div>
          <label className="block text-sm font-medium text-text-secondary mb-1">API Base URL</label>
          <input
            type="url"
            value={form.api_base}
            onChange={(e) => setForm({ ...form, api_base: e.target.value })}
            className="w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-accent focus:border-accent outline-none"
            placeholder={DEFAULT_BASES[form.provider_type]}
          />
        </div>

        {/* API Key (hidden for Ollama) */}
        {!isOllama && (
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">
              API Key
              {config?.api_key && <span className="text-text-muted ml-1">(leave blank to keep existing)</span>}
            </label>
            <input
              type="password"
              value={form.api_key}
              onChange={(e) => setForm({ ...form, api_key: e.target.value })}
              className="w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-accent focus:border-accent outline-none"
              placeholder={config?.api_key ? "••••••" : "sk-..."}
            />
          </div>
        )}

        {/* Model selector */}
        <div>
          <label className="block text-sm font-medium text-text-secondary mb-1">Model</label>
          <div className="flex gap-2">
            {models.length > 0 ? (
              <select
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                aria-label="Model"
                className="flex-1 border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-accent focus:border-accent outline-none"
              >
                <option value="">Select a model...</option>
                {models.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                    {m.is_free ? " (free)" : ""}
                    {m.context_length ? ` — ${(m.context_length / 1000).toFixed(0)}k ctx` : ""}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={form.model}
                onChange={(e) => setForm({ ...form, model: e.target.value })}
                className="flex-1 border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-accent focus:border-accent outline-none"
                placeholder="e.g. text-embedding-3-small"
              />
            )}
            <button
              onClick={handleLoadModels}
              disabled={loadingModels}
              className="rounded-lg border border-border-primary bg-surface-tertiary px-4 py-2 text-sm font-medium text-text-primary hover:bg-surface-hover transition-colors disabled:opacity-50"
            >
              {loadingModels ? "Loading..." : "Load Models"}
            </button>
          </div>
          {isOpenRouter && (
            <label className="flex items-center gap-2 mt-2 text-xs text-text-muted cursor-pointer">
              <input
                type="checkbox"
                checked={freeOnly}
                onChange={(e) => setFreeOnly(e.target.checked)}
                className="rounded border-border-primary"
              />
              Show free models only
            </label>
          )}
        </div>

        {/* Embedding dim (only for embedding slot) */}
        {slot === "embedding" && (
          <div>
            <label className="block text-sm font-medium text-text-secondary mb-1">Embedding Dimension</label>
            <input
              type="number"
              value={form.embedding_dim}
              onChange={(e) => setForm({ ...form, embedding_dim: e.target.value })}
              className="w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-accent focus:border-accent outline-none"
              placeholder="e.g. 1536"
            />
          </div>
        )}

        {/* Test result */}
        {testResult && (
          <div
            className={`rounded-lg border px-4 py-3 text-sm ${
              testResult.success
                ? "border-green-500/30 bg-green-500/10 text-green-400"
                : "border-red-500/30 bg-red-500/10 text-red-400"
            }`}
          >
            <span className="font-medium">{testResult.success ? "Connected" : "Failed"}</span>
            {" — "}
            {testResult.message}
            {testResult.latency_ms != null && (
              <span className="text-text-muted ml-2">({testResult.latency_ms.toFixed(0)} ms)</span>
            )}
          </div>
        )}

        {/* Toast */}
        {toast && (
          <div className="rounded-lg border border-accent/30 bg-accent/10 px-4 py-2 text-sm text-accent">
            {toast}
          </div>
        )}

        {/* Actions */}
        <div className="flex gap-3 pt-2">
          <button
            onClick={handleSave}
            disabled={saving || !form.model}
            className="rounded-lg bg-accent px-5 py-2 text-sm font-medium text-white hover:bg-accent/90 transition-colors disabled:opacity-50"
          >
            {saving ? "Saving..." : "Save"}
          </button>
          <button
            onClick={handleTest}
            disabled={testing || !form.model}
            className="rounded-lg border border-border-primary bg-surface-tertiary px-5 py-2 text-sm font-medium text-text-primary hover:bg-surface-hover transition-colors disabled:opacity-50"
          >
            {testing ? "Testing..." : "Test Connection"}
          </button>
          {config && (
            <button
              onClick={handleRemove}
              className="rounded-lg border border-red-500/30 px-5 py-2 text-sm font-medium text-red-400 hover:bg-red-500/10 transition-colors ml-auto"
            >
              Remove
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  const [mcpUrl, setMcpUrl] = useState("");
  const [copied, setCopied] = useState<string | null>(null);
  const [providers, setProviders] = useState<AIProviderConfig[]>([]);

  const loadProviders = useCallback(async () => {
    try {
      const configs = await api.fetchProviders();
      setProviders(configs);
    } catch {
      // Not configured yet — that's fine
    }
  }, []);

  useEffect(() => {
    api.health().then((h) => {
      const host = window.location.hostname || "localhost";
      setMcpUrl(`http://${host}:${h.backend_port}/mcp`);
    }).catch(() => {
      setMcpUrl(`http://${window.location.hostname || "localhost"}:8001/mcp`);
    });
    loadProviders();
  }, [loadProviders]);

  const embeddingConfig = providers.find((p) => p.slot === "embedding") ?? null;
  const aiConfig = providers.find((p) => p.slot === "ai") ?? null;

  const cursorLink = useMemo(() => {
    const config = JSON.stringify({ type: "http", url: mcpUrl });
    const encoded = btoa(config);
    return `cursor://anysphere.cursor-deeplink/mcp/install?name=${MCP_SERVER_NAME}&config=${encoded}`;
  }, [mcpUrl]);

  const vscodeLink = useMemo(() => {
    const config = JSON.stringify({
      name: MCP_SERVER_NAME,
      type: "http",
      url: mcpUrl,
    });
    return `vscode:mcp/install?${encodeURIComponent(config)}`;
  }, [mcpUrl]);

  const manualConfig = useMemo(
    () => JSON.stringify({ mcpServers: { [MCP_SERVER_NAME]: { type: "http", url: mcpUrl } } }, null, 2),
    [mcpUrl],
  );

  const claudeConfig = useMemo(
    () => JSON.stringify({ mcpServers: { [MCP_SERVER_NAME]: { command: "npx", args: ["-y", "mcp-remote", mcpUrl.replace(/\/mcp$/, "/sse")] } } }, null, 2),
    [mcpUrl],
  );

  const antigravityConfig = useMemo(
    () => JSON.stringify({ mcpServers: { [MCP_SERVER_NAME]: { type: "http", url: mcpUrl } } }, null, 2),
    [mcpUrl],
  );

  const copyToClipboard = async (text: string, key: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 2000);
  };

  return (
    <div className="p-6 max-w-5xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-text-primary">Settings</h1>
        <p className="text-sm text-text-secondary mt-1">Configure AI providers and integrations</p>
      </div>

      {/* AI Provider Configuration */}
      <div>
        <h2 className="text-lg font-semibold text-text-primary mb-1">AI Providers</h2>
        <p className="text-sm text-text-muted mb-4">
          Configure the AI providers used for embeddings and chat completion. Each slot can use a different provider.
        </p>
        <div className="space-y-6">
          <ProviderConfigCard slot="embedding" config={embeddingConfig} onSaved={loadProviders} />
          <ProviderConfigCard slot="ai" config={aiConfig} onSaved={loadProviders} />
        </div>
      </div>

      {/* MCP Integration */}
      <div className="bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
        <div className="border-b border-border-primary bg-gradient-to-r from-accent/10 to-purple-500/10 px-6 py-5">
          <h2 className="text-lg font-semibold text-text-primary">
            Connect with the Knowledge Vault MCP
          </h2>
          <p className="text-sm text-text-secondary mt-1">
            Connect your AI tools to search documentation directly from your editor.
          </p>
        </div>

        <div className="grid md:grid-cols-5 divide-y md:divide-y-0 md:divide-x divide-border-primary">
          <div className="md:col-span-2 p-6">
            <h3 className="text-sm font-semibold text-text-primary mb-4">
              Once connected, your AI assistant can:
            </h3>
            <ul className="space-y-3">
              {[
                { title: "Search documentation", desc: "Find API references, product docs, and SDK details across all vaults" },
                { title: "Explain complex concepts", desc: "Get summaries and step-by-step explanations of architectures and flows" },
                { title: "Accelerate development", desc: "Resolve integration blockers by querying the latest technical docs" },
                { title: "Generate code snippets", desc: "Get context-aware code examples, pre-formatted and ready to use" },
              ].map((item) => (
                <li key={item.title} className="flex gap-3">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-accent-muted text-accent text-xs font-bold">
                    ✓
                  </span>
                  <div>
                    <p className="text-sm font-medium text-text-primary">{item.title}</p>
                    <p className="text-xs text-text-muted mt-0.5">{item.desc}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className="md:col-span-3 p-6 space-y-6">
            <div>
              <h3 className="text-sm font-semibold text-text-primary mb-1">Instantly connect</h3>
              <p className="text-xs text-text-muted mb-4">
                Click a button to install the MCP server directly in your editor.
              </p>
              <div className="flex flex-wrap gap-3">
                <a
                  href={cursorLink}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-border-primary bg-surface-tertiary px-5 py-2.5 text-sm font-medium text-text-primary shadow-sm hover:bg-surface-hover hover:border-border-secondary transition-all"
                >
                  <CursorIcon />
                  Add to Cursor
                </a>
                <a
                  href={vscodeLink}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-border-primary bg-surface-tertiary px-5 py-2.5 text-sm font-medium text-text-primary shadow-sm hover:bg-surface-hover hover:border-border-secondary transition-all"
                >
                  <VSCodeIcon />
                  Add to VS Code
                </a>
                <button
                  onClick={() => copyToClipboard(antigravityConfig, "antigravity")}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-border-primary bg-surface-tertiary px-5 py-2.5 text-sm font-medium text-text-primary shadow-sm hover:bg-surface-hover hover:border-border-secondary transition-all"
                >
                  <AntiGravityIcon />
                  {copied === "antigravity" ? "Copied! Paste in mcp_config.json" : "Add to AntiGravity"}
                </button>
              </div>
            </div>

            <div>
              <label htmlFor="mcp-url" className="block text-sm font-semibold text-text-primary mb-1">
                MCP Server URL
              </label>
              <p className="text-xs text-text-muted mb-2">
                Change this if your backend runs on a different host or port.
              </p>
              <input
                id="mcp-url"
                type="url"
                value={mcpUrl}
                onChange={(e) => setMcpUrl(e.target.value)}
                className="w-full border border-border-primary bg-surface-tertiary text-text-primary rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-accent focus:border-accent outline-none"
              />
            </div>

            <div>
              <h3 className="text-sm font-semibold text-text-primary mb-1">Cursor / VS Code / Windsurf</h3>
              <p className="text-xs text-text-muted mb-3">
                Add this JSON to your editor's MCP configuration file.
              </p>
              <div className="relative">
                <pre className="bg-surface-primary border border-border-primary text-text-secondary rounded-lg p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                  {manualConfig}
                </pre>
                <button
                  onClick={() => copyToClipboard(manualConfig, "manual")}
                  className="absolute top-2 right-2 rounded-md bg-surface-tertiary px-2.5 py-1 text-xs text-text-muted hover:bg-surface-hover hover:text-text-primary transition-colors"
                >
                  {copied === "manual" ? "Copied!" : "Copy"}
                </button>
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold text-text-primary mb-1">Google AntiGravity</h3>
              <p className="text-xs text-text-muted mb-3">
                Open the <strong>...</strong> menu in the Agent panel, select <strong>Manage MCP Servers</strong> &rarr; <strong>View raw config</strong>, then paste this into <code className="text-text-secondary">mcp_config.json</code>.
              </p>
              <div className="relative">
                <pre className="bg-surface-primary border border-border-primary text-text-secondary rounded-lg p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                  {antigravityConfig}
                </pre>
                <button
                  onClick={() => copyToClipboard(antigravityConfig, "antigravity-config")}
                  className="absolute top-2 right-2 rounded-md bg-surface-tertiary px-2.5 py-1 text-xs text-text-muted hover:bg-surface-hover hover:text-text-primary transition-colors"
                >
                  {copied === "antigravity-config" ? "Copied!" : "Copy"}
                </button>
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold text-text-primary mb-1">Claude Desktop</h3>
              <p className="text-xs text-text-muted mb-3">
                Add this to <code className="text-text-secondary">claude_desktop_config.json</code>.
                Claude Desktop requires <code className="text-text-secondary">mcp-remote</code> for HTTP-based MCP servers.
              </p>
              <div className="relative">
                <pre className="bg-surface-primary border border-border-primary text-text-secondary rounded-lg p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                  {claudeConfig}
                </pre>
                <button
                  onClick={() => copyToClipboard(claudeConfig, "claude")}
                  className="absolute top-2 right-2 rounded-md bg-surface-tertiary px-2.5 py-1 text-xs text-text-muted hover:bg-surface-hover hover:text-text-primary transition-colors"
                >
                  {copied === "claude" ? "Copied!" : "Copy"}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
