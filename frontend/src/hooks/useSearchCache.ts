import { useCallback, useRef } from "react";

interface CacheEntry<T> {
  value: T;
  timestamp: number;
}

/**
 * Simple LRU-ish cache for search results.
 * Keeps at most `maxSize` entries and evicts anything older than `ttlMs`.
 */
export function useSearchCache<T>(maxSize = 50, ttlMs = 120_000) {
  const cache = useRef<Map<string, CacheEntry<T>>>(new Map());

  const get = useCallback(
    (key: string): T | undefined => {
      const entry = cache.current.get(key);
      if (!entry) return undefined;
      if (Date.now() - entry.timestamp > ttlMs) {
        cache.current.delete(key);
        return undefined;
      }
      return entry.value;
    },
    [ttlMs],
  );

  const set = useCallback(
    (key: string, value: T) => {
      if (cache.current.size >= maxSize) {
        const oldestKey = cache.current.keys().next().value;
        if (oldestKey !== undefined) cache.current.delete(oldestKey);
      }
      cache.current.set(key, { value, timestamp: Date.now() });
    },
    [maxSize],
  );

  const clear = useCallback(() => {
    cache.current.clear();
  }, []);

  return { get, set, clear };
}
