import { useEffect, useState } from "react";
import MemoryCard from "../components/MemoryCard";
import { useMemory } from "../hooks/useMemory";

// Helper to get/set user ID from localStorage (same as SearchPage)
const getUserId = () => {
  const stored = localStorage.getItem("knowledge-vault-user-id");
  if (stored) return stored;
  
  const id = `user-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`;
  localStorage.setItem("knowledge-vault-user-id", id);
  return id;
};

export default function MemoryPage() {
  const [userId, setUserId] = useState(getUserId());
  const [searchQuery, setSearchQuery] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [viewMode, setViewMode] = useState<"list" | "search">("list");
  
  const { 
    memories, 
    loading, 
    stats, 
    loadMemories, 
    searchMemories, 
    deleteMemory, 
    deleteAllMemories 
  } = useMemory(userId);

  useEffect(() => {
    if (viewMode === "list") {
      loadMemories(sessionId || undefined);
    }
  }, [viewMode, sessionId, loadMemories]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (searchQuery.trim()) {
      setViewMode("search");
      searchMemories(searchQuery);
    } else {
      setViewMode("list");
      loadMemories();
    }
  };

  const handleClearAll = async () => {
    if (!confirm("Delete ALL memories for this user? This action cannot be undone.")) {
      return;
    }
    try {
      await deleteAllMemories();
      alert("All memories deleted successfully");
    } catch {
      alert("Failed to delete all memories");
    }
  };

  const handleUserIdChange = (newUserId: string) => {
    setUserId(newUserId);
    localStorage.setItem("knowledge-vault-user-id", newUserId);
  };

  if (!stats?.mem0_enabled) {
    return (
      <div className="p-6">
        <h1 className="text-2xl font-bold text-text-primary mb-1">Memory</h1>
        <p className="text-sm text-text-secondary mb-8">
          Persistent AI memory layer
        </p>

        <div className="flex flex-col items-center justify-center py-20 text-text-muted">
          <svg className="w-16 h-16 mb-4 opacity-40" fill="none" viewBox="0 0 24 24" strokeWidth={1} stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.455 2.456L21.75 6l-1.036.259a3.375 3.375 0 00-2.455 2.456zM16.894 20.567L16.5 21.75l-.394-1.183a2.25 2.25 0 00-1.423-1.423L13.5 18.75l1.183-.394a2.25 2.25 0 001.423-1.423l.394-1.183.394 1.183a2.25 2.25 0 001.423 1.423l1.183.394-1.183.394a2.25 2.25 0 00-1.423 1.423z" />
          </svg>
          <p className="text-lg font-medium">Memory layer is disabled</p>
          <p className="text-sm mt-2 max-w-md text-center">
            {stats?.note || "The mem0-powered memory layer is currently disabled. Enable MEM0_ENABLED in your environment to activate this feature."}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="p-6">
      <div className="max-w-5xl mx-auto">
        {/* Header */}
        <div className="mb-8">
          <h1 className="text-2xl font-bold text-text-primary mb-1">AI Memory</h1>
          <p className="text-sm text-text-secondary">
            Persistent context and memories for AI agents across sessions
          </p>
        </div>

        {/* User ID selector */}
        <div className="bg-surface-secondary border border-border-primary rounded-lg p-4 mb-6">
          <label className="block text-sm font-medium text-text-primary mb-2">
            User ID
          </label>
          <input
            type="text"
            value={userId}
            onChange={(e) => handleUserIdChange(e.target.value)}
            placeholder="Enter user ID"
            className="w-full px-3 py-2 border border-border-primary bg-surface-tertiary text-text-primary rounded-lg focus:ring-2 focus:ring-accent focus:border-accent"
          />
          <p className="text-xs text-text-muted mt-2">
            Each user has isolated memories. Change this to view memories for a different user or agent.
          </p>
        </div>

        {/* Search and filters */}
        <div className="bg-surface-secondary border border-border-primary rounded-lg p-4 mb-6">
          <form onSubmit={handleSearch} className="flex gap-3 mb-3">
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search memories semantically..."
              className="flex-1 px-3 py-2 border border-border-primary bg-surface-tertiary text-text-primary rounded-lg focus:ring-2 focus:ring-accent focus:border-accent"
            />
            <button
              type="submit"
              className="px-4 py-2 bg-accent text-white font-medium rounded-lg hover:bg-accent-hover transition-colors"
            >
              Search
            </button>
            {viewMode === "search" && (
              <button
                type="button"
                onClick={() => {
                  setViewMode("list");
                  setSearchQuery("");
                  loadMemories();
                }}
                className="px-4 py-2 bg-surface-tertiary text-text-primary border border-border-primary font-medium rounded-lg hover:bg-surface-secondary transition-colors"
              >
                Clear
              </button>
            )}
          </form>

          <div className="flex items-center gap-3">
            <label className="flex items-center gap-2 text-sm text-text-secondary">
              <span>Session ID (optional):</span>
              <input
                type="text"
                value={sessionId}
                onChange={(e) => setSessionId(e.target.value)}
                placeholder="Filter by session"
                className="px-2 py-1 border border-border-primary bg-surface-tertiary text-text-primary rounded text-xs focus:ring-1 focus:ring-accent"
              />
            </label>
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center justify-between mb-6">
          <div className="text-sm text-text-secondary">
            {viewMode === "list" ? (
              <>Showing {memories.length} memories</>
            ) : (
              <>Found {memories.length} matching memories</>
            )}
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => loadMemories()}
              disabled={loading}
              className="px-3 py-1.5 text-sm bg-surface-tertiary text-text-primary border border-border-primary font-medium rounded-lg hover:bg-surface-secondary transition-colors disabled:opacity-50"
            >
              {loading ? "Loading..." : "Refresh"}
            </button>
            <button
              onClick={handleClearAll}
              className="px-3 py-1.5 text-sm bg-error-muted text-error font-medium rounded-lg hover:bg-error/20 transition-colors"
            >
              Clear All
            </button>
          </div>
        </div>

        {/* Memory list */}
        {loading ? (
          <div className="flex justify-center py-12">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-accent" />
          </div>
        ) : memories.length === 0 ? (
          <div className="text-center py-12 text-text-muted">
            <svg className="w-12 h-12 mx-auto mb-3 opacity-40" fill="none" viewBox="0 0 24 24" strokeWidth={1} stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" d="M20.25 7.5l-.625 10.632a2.25 2.25 0 01-2.247 2.118H6.622a2.25 2.25 0 01-2.247-2.118L3.75 7.5M10 11.25h4M3.375 7.5h17.25c.621 0 1.125-.504 1.125-1.125v-1.5c0-.621-.504-1.125-1.125-1.125H3.375c-.621 0-1.125.504-1.125 1.125v1.5c0 .621.504 1.125 1.125 1.125z" />
            </svg>
            <p className="text-lg font-medium">No memories found</p>
            <p className="text-sm mt-1">
              {viewMode === "search" 
                ? "Try a different search query" 
                : "Memories will appear here as you interact with the knowledge vault"}
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {memories.map((memory) => (
              <MemoryCard
                key={memory.id}
                memory={memory}
                onDelete={deleteMemory}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

