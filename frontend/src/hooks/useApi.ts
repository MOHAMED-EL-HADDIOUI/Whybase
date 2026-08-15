import { useState, useEffect } from 'react';
import * as api from '../api/client';

export function useStatistics() {
  const [data, setData] = useState<{ total_decisions: number; by_type: Record<string, number>; by_status: Record<string, number>; by_source: Record<string, number> } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getStatistics()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { data, loading, error };
}

export function useDecisions(limit = 50, decisionType?: string, status?: string) {
  const [data, setData] = useState<{ decisions: any[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api.getDecisions(limit, decisionType, status)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [limit, decisionType, status]);

  return { data, loading, error };
}

export function useDecision(id: string) {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getDecision(id)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [id]);

  return { data, loading, error };
}

export function useRelatedDecisions(id: string, limit = 5) {
  const [data, setData] = useState<{ related: any[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getRelatedDecisions(id, limit)
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [id, limit]);

  return { data, loading, error };
}

export function useDecisionTimeline(id: string) {
  const [data, setData] = useState<{ timeline: any[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (id) {
      api.getDecisionTimeline(id)
        .then(setData)
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    }
  }, [id]);

  return { data, loading, error };
}

export function useQuery() {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const query = async (question: string, nResults = 10) => {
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
  };

  return { data, loading, error, query };
}

export function useContradictions() {
  const [data, setData] = useState<{ contradictions: any[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getContradictions()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const check = async () => {
    return api.checkContradictions();
  };

  return { data, loading, error, check };
}

export function useSources() {
  const [data, setData] = useState<{ sources: any[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getSources()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const sync = async (sourceName: string) => {
    return api.syncSource(sourceName);
  };

  return { data, loading, error, sync };
}

export function useIngestionStatus() {
  const [data, setData] = useState<{ running: boolean; last_run: number | null; last_success: number | null; items_processed: number; errors: string[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getIngestionStatus()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { data, loading, error };
}

export function useKnowledgeGaps() {
  const [data, setData] = useState<{ gaps: any[]; total: number } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getKnowledgeGaps()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return { data, loading, error };
}
