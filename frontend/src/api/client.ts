// API client for Institutional Knowledge Agent backend

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

async function fetchAPI<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });
  
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Request failed' }));
    throw new Error(error.detail || `HTTP ${response.status}`);
  }
  
  return response.json();
}

// Statistics API
export async function getStatistics() {
  return fetchAPI<{ total_decisions: number; by_type: Record<string, number>; by_status: Record<string, number>; by_source: Record<string, number> }>('/api/statistics');
}

// Decisions API
export async function getDecisions(limit = 50, decisionType?: string, status?: string) {
  const params = new URLSearchParams({ limit: limit.toString() });
  if (decisionType) params.append('decision_type', decisionType);
  if (status) params.append('status', status);
  return fetchAPI<{ decisions: any[]; total: number }>(`/api/decisions?${params}`);
}

export async function getDecision(id: string) {
  return fetchAPI<any>(`/api/decisions/${id}`);
}

export async function getRelatedDecisions(id: string, limit = 5) {
  return fetchAPI<{ related: any[]; total: number }>(`/api/decisions/${id}/related?limit=${limit}`);
}

export async function getDecisionTimeline(id: string) {
  return fetchAPI<{ timeline: any[]; total: number }>(`/api/decisions/${id}/timeline`);
}

export async function addDecision(decision: any) {
  return fetchAPI<{ status: string; id: string }>('/api/decisions', {
    method: 'POST',
    body: JSON.stringify(decision),
  });
}

export async function deleteDecision(id: string) {
  return fetchAPI<{ status: string; id: string }>(`/api/decisions/${id}`, {
    method: 'DELETE',
  });
}

// Query API
export async function queryKnowledge(question: string, nResults = 10) {
  return fetchAPI<any>('/api/query', {
    method: 'POST',
    body: JSON.stringify({ question, n_results: nResults }),
  });
}

// Contradictions API
export async function getContradictions() {
  return fetchAPI<{ contradictions: any[]; total: number }>('/api/contradictions');
}

export async function checkContradictions() {
  return fetchAPI<{ status: string }>('/api/contradictions/check', {
    method: 'POST',
  });
}

export async function resolveContradiction(id: string, action: string) {
  return fetchAPI<{ status: string }>(`/api/contradictions/${id}/resolve`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  });
}

// Sources API
export async function getSources() {
  return fetchAPI<{ sources: any[] }>('/api/sources');
}

export async function syncSource(sourceName: string) {
  return fetchAPI<{ status: string }>(`/api/sources/${sourceName}/sync`, {
    method: 'POST',
  });
}

// Ingestion API
export async function getIngestionStatus() {
  return fetchAPI<{ running: boolean; last_run: number | null; last_success: number | null; items_processed: number; errors: string[] }>('/api/ingestion/status');
}

// Knowledge Gaps API
export async function getKnowledgeGaps() {
  return fetchAPI<{ gaps: any[]; total: number }>('/api/knowledge-gaps');
}

// Health check
export async function healthCheck() {
  return fetchAPI<{ status: string; decisions_count: number }>('/health');
}
