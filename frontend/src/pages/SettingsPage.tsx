import { useMemo, useState } from "react";

const DEFAULT_MCP_URL = "http://localhost:8000/mcp";
const MCP_SERVER_NAME = "knowledge-vault";

function CursorIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 100 100" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M50 0L93.3 25V75L50 100L6.7 75V25L50 0Z" fill="currentColor" />
      <path d="M35 35L65 50L35 65V35Z" fill="white" />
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
  const [mcpUrl, setMcpUrl] = useState(DEFAULT_MCP_URL);
  const [copied, setCopied] = useState(false);

  const cursorLink = useMemo(() => {
    const config = JSON.stringify({ url: mcpUrl });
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
    () =>
      JSON.stringify(
        { mcpServers: { [MCP_SERVER_NAME]: { url: mcpUrl } } },
        null,
        2,
      ),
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
        <h1 className="text-2xl font-bold text-gray-900">Settings</h1>
        <p className="text-sm text-gray-500 mt-1">
          Configure integrations and preferences
        </p>
      </div>

      {/* MCP Connection Card */}
      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <div className="border-b border-gray-100 bg-gradient-to-r from-indigo-50 to-purple-50 px-6 py-5">
          <h2 className="text-lg font-semibold text-gray-900">
            Connect with the Knowledge Vault MCP
          </h2>
          <p className="text-sm text-gray-600 mt-1">
            Connect your AI tools to search documentation directly from your
            editor.
          </p>
        </div>

        <div className="grid md:grid-cols-5 divide-y md:divide-y-0 md:divide-x divide-gray-100">
          {/* Left: capabilities */}
          <div className="md:col-span-2 p-6">
            <h3 className="text-sm font-semibold text-gray-900 mb-4">
              Once connected, your AI assistant can:
            </h3>
            <ul className="space-y-3">
              {[
                {
                  title: "Search documentation",
                  desc: "Find API references, product docs, and SDK details across all vaults",
                },
                {
                  title: "Explain complex concepts",
                  desc: "Get summaries and step-by-step explanations of architectures and flows",
                },
                {
                  title: "Accelerate development",
                  desc: "Resolve integration blockers by querying the latest technical docs",
                },
                {
                  title: "Generate code snippets",
                  desc: "Get context-aware code examples, pre-formatted and ready to use",
                },
              ].map((item) => (
                <li key={item.title} className="flex gap-3">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-indigo-100 text-indigo-600 text-xs font-bold">
                    ✓
                  </span>
                  <div>
                    <p className="text-sm font-medium text-gray-900">
                      {item.title}
                    </p>
                    <p className="text-xs text-gray-500 mt-0.5">{item.desc}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          {/* Right: install buttons + manual */}
          <div className="md:col-span-3 p-6 space-y-6">
            {/* Instantly connect */}
            <div>
              <h3 className="text-sm font-semibold text-gray-900 mb-1">
                Instantly connect
              </h3>
              <p className="text-xs text-gray-500 mb-4">
                Click a button to install the MCP server directly in your
                editor.
              </p>
              <div className="flex flex-wrap gap-3">
                <a
                  href={cursorLink}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-gray-200 bg-white px-5 py-2.5 text-sm font-medium text-gray-800 shadow-sm hover:bg-gray-50 hover:border-gray-300 transition-all"
                >
                  <CursorIcon />
                  Add to Cursor
                </a>
                <a
                  href={vscodeLink}
                  className="inline-flex items-center gap-2.5 rounded-lg border border-gray-200 bg-white px-5 py-2.5 text-sm font-medium text-gray-800 shadow-sm hover:bg-gray-50 hover:border-gray-300 transition-all"
                >
                  <VSCodeIcon />
                  Add to VS Code
                </a>
              </div>
            </div>

            {/* MCP URL */}
            <div>
              <label
                htmlFor="mcp-url"
                className="block text-sm font-semibold text-gray-900 mb-1"
              >
                MCP Server URL
              </label>
              <p className="text-xs text-gray-500 mb-2">
                Change this if your backend runs on a different host or port.
              </p>
              <input
                id="mcp-url"
                type="url"
                value={mcpUrl}
                onChange={(e) => setMcpUrl(e.target.value)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm font-mono focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none"
              />
            </div>

            {/* Manual setup */}
            <div>
              <h3 className="text-sm font-semibold text-gray-900 mb-1">
                Manual setup
              </h3>
              <p className="text-xs text-gray-500 mb-3">
                Add this JSON to your editor's MCP configuration file.
              </p>
              <div className="relative">
                <pre className="bg-gray-900 text-gray-100 rounded-lg p-4 text-xs font-mono overflow-x-auto leading-relaxed">
                  {manualConfig}
                </pre>
                <button
                  onClick={copyConfig}
                  className="absolute top-2 right-2 rounded-md bg-gray-700 px-2.5 py-1 text-xs text-gray-300 hover:bg-gray-600 hover:text-white transition-colors"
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
