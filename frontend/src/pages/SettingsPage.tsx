import { useEffect, useMemo, useState } from "react";
import { api } from "../api/client";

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

export default function SettingsPage() {
  const [mcpUrl, setMcpUrl] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.health().then((h) => {
      const host = window.location.hostname || "localhost";
      setMcpUrl(`http://${host}:${h.backend_port}/mcp`);
    }).catch(() => {
      setMcpUrl(`http://${window.location.hostname || "localhost"}:8001/mcp`);
    });
  }, []);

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

  const copyConfig = async () => {
    await navigator.clipboard.writeText(manualConfig);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-text-primary">Settings</h1>
        <p className="text-sm text-text-secondary mt-1">Configure integrations and preferences</p>
      </div>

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
              <h3 className="text-sm font-semibold text-text-primary mb-1">Manual setup</h3>
              <p className="text-xs text-text-muted mb-3">
                Add this JSON to your editor's MCP configuration file.
              </p>
              <div className="relative">
                <pre className="bg-surface-primary border border-border-primary text-text-secondary rounded-lg p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                  {manualConfig}
                </pre>
                <button
                  onClick={copyConfig}
                  className="absolute top-2 right-2 rounded-md bg-surface-tertiary px-2.5 py-1 text-xs text-text-muted hover:bg-surface-hover hover:text-text-primary transition-colors"
                >
                  {copied ? "Copied!" : "Copy"}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
