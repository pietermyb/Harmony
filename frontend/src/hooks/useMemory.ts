import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { MemoryItem, MemoryStatsResponse } from "../api/types";

export function useMemory(userId: string) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [stats, setStats] = useState<MemoryStatsResponse | null>(null);

  const loadMemories = useCallback(async (sessionId?: string) => {
    if (!userId) return;
    setLoading(true);
    try {
      const response = await api.listMemories(userId, sessionId);
      setMemories(response.memories || []);
    } catch (error) {
      console.error("Failed to load memories", error);
      setMemories([]);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  const searchMemories = useCallback(async (query: string, limit = 5) => {
    if (!userId || !query.trim()) {
      setMemories([]);
      return;
    }
    setLoading(true);
    try {
      const response = await api.searchMemories(userId, query, limit);
      setMemories(response.memories || []);
    } catch (error) {
      console.error("Failed to search memories", error);
      setMemories([]);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  const deleteMemory = useCallback(async (memoryId: string) => {
    if (!userId) return;
    try {
      await api.deleteMemory(userId, memoryId);
      await loadMemories();
    } catch (error) {
      console.error("Failed to delete memory", error);
      throw error;
    }
  }, [userId, loadMemories]);

  const deleteAllMemories = useCallback(async () => {
    if (!userId) return;
    try {
      await api.deleteMemory(userId);
      setMemories([]);
    } catch (error) {
      console.error("Failed to delete all memories", error);
      throw error;
    }
  }, [userId]);

  const loadStats = useCallback(async () => {
    try {
      const response = await api.getMemoryStats();
      setStats(response);
    } catch (error) {
      console.error("Failed to load memory stats", error);
    }
  }, []);

  useEffect(() => {
    loadStats();
  }, [loadStats]);

  return {
    memories,
    loading,
    stats,
    loadMemories,
    searchMemories,
    deleteMemory,
    deleteAllMemories,
    refresh: loadMemories,
  };
}
