import { useEffect, useRef, useState } from "react";
import { Network } from "vis-network/standalone";
import type { Data, Options } from "vis-network/standalone";
import { api } from "../api/client";
import type { GraphEdge, GraphNode, GraphStats, Vault } from "../api/types";
import { useToast } from "../components/Toast";

export default function GraphPage() {
  const { toast } = useToast();
  const networkContainer = useRef<HTMLDivElement>(null);
  const networkInstance = useRef<Network | null>(null);

  const [vaults, setVaults] = useState<Vault[]>([]);
  const [selectedVault, setSelectedVault] = useState("");
  const [relationshipType, setRelationshipType] = useState("all");
  const [stats, setStats] = useState<GraphStats | null>(null);
  const [loading, setLoading] = useState(false);
  const [nodeCount, setNodeCount] = useState(0);
  const [edgeCount, setEdgeCount] = useState(0);

  useEffect(() => {
    api.listVaults().then(setVaults).catch(() => {});
  }, []);

  useEffect(() => {
    loadGraph();
  }, [selectedVault, relationshipType]);

  useEffect(() => {
    api
      .getGraphStats(selectedVault || undefined)
      .then(setStats)
      .catch(() => {});
  }, [selectedVault]);

  const loadGraph = async () => {
    if (!networkContainer.current) return;

    setLoading(true);
    try {
      const data = await api.getGraphRelationships(
        selectedVault || undefined,
        relationshipType,
        500,
      );

      setNodeCount(data.nodes.length);
      setEdgeCount(data.edges.length);

      const nodes = data.nodes.map((node: GraphNode) => ({
        id: node.id,
        label: node.label + (node.count ? ` (${node.count})` : ""),
        title: `${node.type}: ${node.label}${node.count ? ` — ${node.count} docs` : ""}`,
        color: getNodeColor(node.type),
        size: node.count ? Math.min(30, 10 + Math.log(node.count) * 5) : 15,
        font: { size: 12, color: "#E0E7FF" },
        shape: getNodeShape(node.type),
      }));

      const edges = data.edges.map((edge: GraphEdge) => ({
        from: edge.from,
        to: edge.to,
        title: edge.type,
        color: getEdgeColor(edge.type),
        arrows: "to",
        dashes: edge.type === "has_content_type",
      }));

      const networkData: Data = { nodes, edges };

      const options: Options = {
        physics: {
          enabled: true,
          stabilization: { enabled: true, iterations: 200 },
          barnesHut: {
            gravitationalConstant: -8000,
            centralGravity: 0.3,
            springLength: 150,
            springConstant: 0.04,
          },
        },
        nodes: { borderWidth: 2, borderWidthSelected: 3 },
        edges: { width: 2, selectionWidth: 3 },
        interaction: {
          hover: true,
          tooltipDelay: 100,
          zoomView: true,
          dragView: true,
        },
        layout: { improvedLayout: true },
      };

      if (networkInstance.current) {
        networkInstance.current.destroy();
      }

      networkInstance.current = new Network(networkContainer.current, networkData, options);

      networkInstance.current.on("click", (params: { nodes: string[] }) => {
        if (params.nodes.length > 0) {
          console.log("Clicked node:", params.nodes[0]);
        }
      });
    } catch (error) {
      toast(error instanceof Error ? error.message : "Failed to load graph", "error");
    } finally {
      setLoading(false);
    }
  };

  const getNodeColor = (type: string) => {
    switch (type) {
      case "product":
        return { background: "#4F46E5", border: "#6366F1" };
      case "capability":
        return { background: "#7C3AED", border: "#8B5CF6" };
      case "platform":
        return { background: "#0891B2", border: "#06B6D4" };
      case "vault":
        return { background: "#B45309", border: "#D97706" };
      case "content_type":
        return { background: "#0D9488", border: "#14B8A6" };
      case "document":
        return { background: "#059669", border: "#10B981" };
      case "folder":
        return { background: "#374151", border: "#4B5563" };
      case "file":
        return { background: "#059669", border: "#10B981" };
      default:
        return { background: "#64748B", border: "#94A3B8" };
    }
  };

  const getNodeShape = (type: string) => {
    switch (type) {
      case "folder":
        return "box";
      case "vault":
        return "diamond";
      case "content_type":
        return "ellipse";
      default:
        return "dot";
    }
  };

  const getEdgeColor = (type: string) => {
    switch (type) {
      case "has_capability":
        return "#8B5CF6";
      case "supports_platform":
        return "#06B6D4";
      case "has_content_type":
        return "#D97706";
      case "contains":
        return "#94A3B8";
      default:
        return "#64748B";
    }
  };

  const hasProducts = (stats?.unique_products ?? 0) > 0;
  const vaultCount = stats?.vault_names?.length ?? 0;

  return (
    <div className="p-6 h-screen flex flex-col">
      <div className="mb-4">
        <h1 className="text-2xl font-bold text-text-primary mb-1">Knowledge Graph</h1>
        <p className="text-sm text-text-secondary mb-4">
          Visualize relationships between documents, products, capabilities, and platforms
        </p>

        {/* Stats */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
            {hasProducts ? (
              <>
                <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
                  <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Products</p>
                  <p className="text-2xl font-bold text-text-primary">{stats.unique_products}</p>
                </div>
                <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
                  <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Capabilities</p>
                  <p className="text-2xl font-bold text-text-primary">{stats.unique_capabilities}</p>
                </div>
                <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
                  <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Platforms</p>
                  <p className="text-2xl font-bold text-text-primary">{stats.unique_platforms}</p>
                </div>
              </>
            ) : (
              <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
                <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Vaults</p>
                <p className="text-2xl font-bold text-text-primary">{vaultCount}</p>
              </div>
            )}
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Documents</p>
              <p className="text-2xl font-bold text-text-primary">{stats.total_documents}</p>
            </div>
            {stats.unique_content_types > 0 && (
              <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
                <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Content Types</p>
                <p className="text-2xl font-bold text-text-primary">{stats.unique_content_types}</p>
              </div>
            )}
          </div>
        )}

        {/* Controls */}
        <div className="flex gap-4 items-center">
          <select
            value={selectedVault}
            onChange={(e) => setSelectedVault(e.target.value)}
            aria-label="Filter by vault"
            className="border border-border-primary bg-surface-secondary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent"
          >
            <option value="">All Vaults</option>
            {vaults.map((v) => (
              <option key={v.id} value={v.id}>{v.name}</option>
            ))}
          </select>

          <select
            value={relationshipType}
            onChange={(e) => setRelationshipType(e.target.value)}
            aria-label="Relationship type"
            className="border border-border-primary bg-surface-secondary text-text-primary rounded-lg px-3 py-2 text-sm focus:ring-1 focus:ring-accent"
          >
            <option value="all">Product → Capability → Platform</option>
            <option value="vault_view">Vault → Content Type → Document</option>
            <option value="product">Products Only</option>
            <option value="capability">Capabilities Only</option>
            <option value="platform">Platforms Only</option>
            <option value="files">File Hierarchy</option>
          </select>

          <div className="flex-grow" />

          <div className="text-sm text-text-muted">
            {nodeCount} nodes • {edgeCount} edges
          </div>

          <button
            onClick={loadGraph}
            disabled={loading}
            className="bg-accent text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-accent-hover disabled:opacity-50 transition-colors"
          >
            {loading ? "Loading…" : "Refresh"}
          </button>
        </div>
      </div>

      {/* Graph container */}
      <div className="flex-1 bg-surface-secondary border border-border-primary rounded-xl overflow-hidden">
        <div ref={networkContainer} className="w-full h-full" />
      </div>

      {/* Legend */}
      <div className="mt-4 p-4 bg-surface-secondary border border-border-primary rounded-lg">
        <p className="text-sm font-medium text-text-primary mb-2">Legend</p>
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-8 gap-3 text-xs">
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full bg-[#4F46E5]" />
            <span className="text-text-muted">Product</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full bg-[#7C3AED]" />
            <span className="text-text-muted">Capability</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full bg-[#0891B2]" />
            <span className="text-text-muted">Platform</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rotate-45 bg-[#B45309]" />
            <span className="text-text-muted">Vault</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-3 rounded-full bg-[#0D9488]" />
            <span className="text-text-muted">Content Type</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rounded-full bg-[#059669]" />
            <span className="text-text-muted">Document / File</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3.5 h-3.5 bg-[#374151] border border-[#4B5563]" />
            <span className="text-text-muted">Folder</span>
          </div>
        </div>
      </div>
    </div>
  );
}
