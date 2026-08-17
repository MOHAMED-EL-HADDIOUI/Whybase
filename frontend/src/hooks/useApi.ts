// Data-fetching hooks for the Whybase API.
// Every hook is fully typed, aborts on unmount (UX-10), and exposes a
// refetch() for re-syncing after mutations (UX-08).

import { useCallback, useEffect, useState } from 'react';
import * as api from '../api/client';
import type {
  ContradictionListResponse,
  Decision,
  DecisionListResponse,
  IngestionStatus,
  KnowledgeStats,
  QueryResult,
  SourceStatus,
  SystemStatus,
} from '../types';

interface ApiState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

/** Generic fetch hook: cancels on unmount (UX-10), exposes refetch (UX-08).
 *  The controller acts as a guard — no state is set after the effect tears
 *  down, even if a slow response arrives late. */
function useFetch<T>(
  fetcher: () => Promise<T>,
  deps: unknown[]
): ApiState<T> & { refetch: () => void } {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    fetcher()
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : 'Request failed');
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);

  const refetch = useCallback(() => setTick((t) => t + 1), []);

  return { data, loading, error, refetch };
}

// ----------------------------------------------------------- Statistics --

export function useStatistics() {
  return useFetch<KnowledgeStats>(() => api.getStatistics(), []);
}

// ------------------------------------------------------------- Decisions --

export function useDecisions(
  limit = 50,
  decisionType?: string,
  status?: string,
  extra?: { search?: string; offset?: number; sourceType?: string }
) {
  return useFetch<DecisionListResponse>(
    () =>
      api.getDecisions({
        limit,
        decisionType: decisionType || undefined,
        status: status || undefined,
        search: extra?.search || undefined,
        offset: extra?.offset,
        sourceType: extra?.sourceType,
      }),
    [limit, decisionType, status, extra?.search, extra?.offset, extra?.sourceType]
  );
}

export function useDecision(id: string) {
  return useFetch<Decision>(() => api.getDecision(id), [id]);
}

export function useRelatedDecisions(id: string, limit = 5) {
  return useFetch<{ related: Decision[]; total: number }>(
    () => api.getRelatedDecisions(id, limit),
    [id, limit]
  );
}

export function useDecisionTimeline(id: string) {
  return useFetch<{ timeline: Array<{ id: string; created_at: string } & Partial<Decision>>; total: number }>(
    () => api.getDecisionTimeline(id),
    [id]
  );
}

// ---------------------------------------------------------------- Query --

export function useQuery() {
  const [data, setData] = useState<QueryResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const query = useCallback(async (question: string, nResults = 10) => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.queryKnowledge(question, nResults);
      setData(result);
      return result;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Query failed');
      throw err;
    } finally {
      setLoading(false);
    }
  }, []);

  return { data, loading, error, query };
}

// -------------------------------------------------------- Contradictions --

export function useContradictions(resolved = false) {
  const state = useFetch<ContradictionListResponse>(
    () => api.getContradictions(resolved),
    [resolved]
  );

  const check = useCallback(() => api.checkContradictions(), []);

  return { ...state, check };
}

// -------------------------------------------------------------- Sources --

export function useSources() {
  const state = useFetch<{ sources: SourceStatus[] }>(
    () => api.getSources(),
    []
  );

  const sync = useCallback(
    (sourceName: string, fullReindex = false) =>
      api.syncSource(sourceName, fullReindex),
    []
  );

  return { ...state, sync };
}

// ------------------------------------------------------------- Ingestion --

export function useIngestionStatus() {
  return useFetch<IngestionStatus>(() => api.getIngestionStatus(), []);
}

// --------------------------------------------------------------- System --

export function useSystemStatus() {
  return useFetch<SystemStatus>(() => api.getSystemStatus(), []);
}

// --------------------------------------------------------- Knowledge gaps --

export function useKnowledgeGaps() {
  return useFetch<{
    gaps: import('../types').KnowledgeGap[];
    total: number;
    decisions_scanned: number;
  }>(() => api.getKnowledgeGaps(), []);
}
