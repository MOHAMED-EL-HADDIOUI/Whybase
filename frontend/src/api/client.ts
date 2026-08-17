// API client for the Whybase backend.
// All functions are fully typed against the response shapes in api_server.py.

import type {
  Contradiction,
  ContradictionListResponse,
  Decision,
  DecisionCreate,
  DecisionListResponse,
  FeedbackItem,
  FeedbackRequest,
  IngestionStatus,
  KnowledgeGap,
  KnowledgeStats,
  QueryResult,
  ResolveAction,
  SourceStatus,
  SystemStatus,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
// Optional bearer token — required by the backend for write endpoints when
// API_KEY is set (SW-01). Vite inlines VITE_* at build time.
const API_KEY: string | undefined = import.meta.env.VITE_API_KEY;

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options?.headers as Record<string, string> | undefined),
  };
  if (API_KEY) headers.Authorization = `Bearer ${API_KEY}`;

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    const error = await response
      .json()
      .catch(() => ({ detail: `HTTP ${response.status}` }));
    const detail =
      typeof error.detail === 'string'
        ? error.detail
        : JSON.stringify(error.detail);
    throw new Error(detail || `HTTP ${response.status}`);
  }

  return response.json();
}

// --------------------------------------------------------------- Health --

export async function healthCheck(): Promise<{
  status: string;
  decisions_count: number;
}> {
  return fetchAPI('/health');
}

// --------------------------------------------------------------- System --

export async function getSystemStatus(): Promise<SystemStatus> {
  return fetchAPI('/api/system');
}

// ----------------------------------------------------------- Statistics --

export async function getStatistics(): Promise<KnowledgeStats> {
  return fetchAPI('/api/statistics');
}

// ------------------------------------------------------------- Decisions --

export interface DecisionListParams {
  limit?: number;
  offset?: number;
  decisionType?: string;
  status?: string;
  sourceType?: string;
  search?: string;
}

export async function getDecisions(
  params: DecisionListParams = {}
): Promise<DecisionListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set('limit', String(params.limit));
  if (params.offset !== undefined) qs.set('offset', String(params.offset));
  if (params.decisionType) qs.set('decision_type', params.decisionType);
  if (params.status) qs.set('status', params.status);
  if (params.sourceType) qs.set('source_type', params.sourceType);
  if (params.search) qs.set('search', params.search);
  const suffix = qs.toString() ? `?${qs}` : '';
  return fetchAPI(`/api/decisions${suffix}`);
}

export async function getDecision(id: string): Promise<Decision> {
  return fetchAPI(`/api/decisions/${encodeURIComponent(id)}`);
}

export async function getRelatedDecisions(
  id: string,
  limit = 5
): Promise<{ related: Decision[]; total: number }> {
  return fetchAPI(`/api/decisions/${encodeURIComponent(id)}/related?limit=${limit}`);
}

export async function getDecisionTimeline(
  id: string
): Promise<{ timeline: Array<{ id: string; created_at: string } & Partial<Decision>>; total: number }> {
  return fetchAPI(`/api/decisions/${encodeURIComponent(id)}/timeline`);
}

export async function addDecision(
  decision: DecisionCreate
): Promise<{ status: string; id: string }> {
  return fetchAPI('/api/decisions', {
    method: 'POST',
    body: JSON.stringify(decision),
  });
}

export async function deleteDecision(
  id: string
): Promise<{ status: string; id: string }> {
  return fetchAPI(`/api/decisions/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
}

export async function deleteDecisionsBySourceType(
  sourceType: string
): Promise<{
  status: string;
  source_type: string;
  deleted: number;
  contradictions_pruned: number;
}> {
  return fetchAPI(
    `/api/decisions/source-type/${encodeURIComponent(sourceType)}`,
    { method: 'DELETE' }
  );
}

// ---------------------------------------------------------------- Query --

export async function queryKnowledge(
  question: string,
  nResults = 10
): Promise<QueryResult> {
  return fetchAPI('/api/query', {
    method: 'POST',
    body: JSON.stringify({ question, n_results: nResults }),
  });
}

// -------------------------------------------------------- Contradictions --

export async function getContradictions(
  resolved = false
): Promise<ContradictionListResponse> {
  const suffix = resolved ? '?resolved=true' : '';
  return fetchAPI(`/api/contradictions${suffix}`);
}

export async function getContradiction(id: string): Promise<Contradiction> {
  return fetchAPI(`/api/contradictions/${encodeURIComponent(id)}`);
}

export async function checkContradictions(): Promise<{ status: string }> {
  return fetchAPI('/api/contradictions/check', { method: 'POST' });
}

export async function resolveContradiction(
  id: string,
  action: ResolveAction,
  notes = ''
): Promise<{ status: string; id: string; action: string }> {
  return fetchAPI(`/api/contradictions/${encodeURIComponent(id)}/resolve`, {
    method: 'POST',
    body: JSON.stringify({ action, notes }),
  });
}

// ------------------------------------------------------------- Feedback --

export async function submitFeedback(
  feedback: FeedbackRequest
): Promise<{ status: string; rating: number }> {
  return fetchAPI('/api/feedback', {
    method: 'POST',
    body: JSON.stringify(feedback),
  });
}

export async function listFeedback(
  limit = 200
): Promise<{ feedback: FeedbackItem[]; total: number }> {
  return fetchAPI(`/api/feedback?limit=${limit}`);
}

// -------------------------------------------------------------- Sources --

export async function getSources(): Promise<{ sources: SourceStatus[] }> {
  return fetchAPI('/api/sources');
}

export async function syncSource(
  sourceName: string,
  fullReindex = false
): Promise<{ status: string }> {
  return fetchAPI(
    `/api/sources/${encodeURIComponent(sourceName)}/sync`,
    {
      method: 'POST',
      body: JSON.stringify({ full_reindex: fullReindex }),
    }
  );
}

// ------------------------------------------------------------- Ingestion --

export async function getIngestionStatus(): Promise<IngestionStatus> {
  return fetchAPI('/api/ingestion/status');
}

// --------------------------------------------------------- Knowledge gaps --

export async function getKnowledgeGaps(): Promise<{
  gaps: KnowledgeGap[];
  total: number;
  decisions_scanned: number;
}> {
  return fetchAPI('/api/knowledge-gaps');
}
