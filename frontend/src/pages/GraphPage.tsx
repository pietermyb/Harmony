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
  const [relationshipType, setRelationshipType] = useState("topic_map");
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
        size: node.size ?? (node.count ? Math.min(30, 10 + Math.log(node.count) * 5) : 12),
        font: { size: 12, color: "#F8F8F2" },
        shape: getNodeShape(node.type),
      }));

      const edges = data.edges.map((edge: GraphEdge) => ({
        from: edge.from,
        to: edge.to,
        title: edge.type,
        color: getEdgeColor(edge.type),
        arrows: edge.type === "co_occurs" ? undefined : "to",
        width: edge.width ? Math.min(8, 1 + edge.width) : 2,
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
      case "topic":
        return { background: "#BD93F9", border: "#CFA9FF" };
      case "technology":
        return { background: "#8BE9FD", border: "#A4F0FF" };
      case "entity":
        return { background: "#FFB86C", border: "#FFCF96" };
      case "domain":
        return { background: "#50FA7B", border: "#7AFB9A" };
      case "content_type":
        return { background: "#F1FA8C", border: "#F5FBB0" };
      case "document":
        return { background: "#6272A4", border: "#7A8ABB" };
      case "vault":
        return { background: "#FF79C6", border: "#FF9BD5" };
      case "folder":
        return { background: "#44475A", border: "#5A5E73" };
      case "file":
        return { background: "#6272A4", border: "#7A8ABB" };
      default:
        return { background: "#6272A4", border: "#7A8ABB" };
    }
  };

  const getNodeShape = (type: string) => {
    switch (type) {
      case "topic":
        return "dot";
      case "technology":
        return "diamond";
      case "entity":
        return "triangle";
      case "domain":
        return "box";
      case "content_type":
        return "ellipse";
      case "document":
        return "dot";
      case "vault":
        return "diamond";
      case "folder":
        return "box";
      default:
        return "dot";
    }
  };

  const getEdgeColor = (type: string) => {
    switch (type) {
      case "has_topic":
        return "#BD93F9";
      case "uses_technology":
        return "#8BE9FD";
      case "co_occurs":
        return "#F8F8F2";
      case "in_domain":
        return "#50FA7B";
      case "has_content_type":
        return "#F1FA8C";
      case "contains":
        return "#6272A4";
      default:
        return "#6272A4";
    }
  };

  return (
    <div className="p-6 h-screen flex flex-col">
      <div className="mb-4">
        <h1 className="text-2xl font-bold text-text-primary mb-1">Knowledge Graph</h1>
        <p className="text-sm text-text-secondary mb-4">
          Explore topics, technologies, entities, and domains across your documents
        </p>

        {/* Stats */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Topics</p>
              <p className="text-2xl font-bold text-[#BD93F9]">{stats.unique_topics}</p>
            </div>
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Technologies</p>
              <p className="text-2xl font-bold text-[#8BE9FD]">{stats.unique_technologies}</p>
            </div>
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Entities</p>
              <p className="text-2xl font-bold text-[#FFB86C]">{stats.unique_entities}</p>
            </div>
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Domains</p>
              <p className="text-2xl font-bold text-[#50FA7B]">{stats.unique_domains}</p>
            </div>
            <div className="bg-surface-secondary border border-border-primary rounded-lg p-3">
              <p className="text-xs text-text-muted uppercase tracking-wider mb-1">Documents</p>
              <p className="text-2xl font-bold text-text-primary">{stats.total_documents}</p>
            </div>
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
            <option value="topic_map">Topic Map</option>
            <option value="technology_map">Technology Map</option>
            <option value="concept_network">Concept Network</option>
            <option value="vault_view">Vault Overview</option>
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
            <div className="w-4 h-4 rounded-full bg-[#BD93F9]" />
            <span className="text-text-muted">Topic</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rotate-45 bg-[#8BE9FD]" />
            <span className="text-text-muted">Technology</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-0 h-0 border-l-[8px] border-l-transparent border-r-[8px] border-r-transparent border-b-[14px] border-b-[#FFB86C]" />
            <span className="text-text-muted">Entity</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 bg-[#50FA7B] rounded-sm" />
            <span className="text-text-muted">Domain</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-3 rounded-full bg-[#F1FA8C]" />
            <span className="text-text-muted">Content Type</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3 h-3 rounded-full bg-[#6272A4]" />
            <span className="text-text-muted">Document</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-4 h-4 rotate-45 bg-[#FF79C6]" />
            <span className="text-text-muted">Vault</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="w-3.5 h-3.5 bg-[#44475A] border border-[#5A5E73]" />
            <span className="text-text-muted">Folder</span>
          </div>
        </div>
      </div>
    </div>
  );
}
