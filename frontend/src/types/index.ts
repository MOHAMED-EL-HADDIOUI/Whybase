// TypeScript types for Whybase — the institutional knowledge agent.
// Enum values mirror models/decision.py on the backend exactly.

export type DecisionType =
  | 'technical'
  | 'product'
  | 'business'
  | 'process'
  | 'hiring'
  | 'strategic'
  | 'other';

export type DecisionStatus = 'proposed' | 'active' | 'superseded' | 'reversed';

export type SourceType =
  | 'slack'
  | 'google_docs'
  | 'meeting_transcript'
  | 'email'
  | 'document';

export type ContradictionSeverity = 'low' | 'medium' | 'high' | 'critical';

export type ResolveAction = 'resolve' | 'dismiss' | 'mark_intentional';

export const DECISION_TYPES: DecisionType[] = [
  'technical',
  'product',
  'business',
  'process',
  'hiring',
  'strategic',
  'other',
];

export const DECISION_STATUSES: DecisionStatus[] = [
  'proposed',
  'active',
  'superseded',
  'reversed',
];

export const SOURCE_TYPES: SourceType[] = [
  'slack',
  'google_docs',
  'meeting_transcript',
  'email',
  'document',
];

export interface Decision {
  id: string;
  title: string;
  description: string;
  rationale: string;
  context?: string;
  decision_type: DecisionType;
  status: DecisionStatus;
  decision_makers: string[];
  stakeholders?: string[];
  created_at: string;
  tags: string[];
  source_type: SourceType;
  source_id?: string;
  confidence_score: number;
  similarity?: number;
  document?: string;
}

export interface DecisionListResponse {
  decisions: Decision[];
  total: number;
  limit?: number;
  offset?: number;
}

export interface QueryResult {
  question?: string;
  answer: string;
  reasoning?: string;
  sources: Decision[];
  confidence: number;
  llm_synthesized?: boolean;
  degraded?: boolean;
  degraded_reason?: string;
  timeline?: TimelineEvent[];
  related_decisions?: Decision[];
}

export interface TimelineEvent {
  date: string;
  decision_id: string;
  title: string;
  description: string;
  event_type: 'decision' | 'change' | 'contradiction';
}

export interface Contradiction {
  id: string;
  decision_1_id: string;
  decision_2_id: string;
  decision_1_title?: string;
  decision_2_title?: string;
  decision_1?: Decision;
  decision_2?: Decision;
  conflict_description: string;
  conflict_type: string;
  severity: ContradictionSeverity;
  confidence_score: number;
  resolved: boolean;
  resolution?: string | null;
  resolution_notes?: string | null;
  created_at?: string;
}

export interface ContradictionListResponse {
  contradictions: Contradiction[];
  total: number;
}

export interface SourceStatus {
  name: string;
  connected: boolean;
  items_indexed: number;
  last_sync: string | null;
  status: string;
  errors: string[];
}

export interface IngestionStatus {
  running: boolean;
  /** ISO-8601 timestamp */
  last_run: string | null;
  /** ISO-8601 timestamp */
  last_success: string | null;
  items_processed: number;
  errors: string[];
}

export interface KnowledgeStats {
  total_decisions: number;
  by_type: Record<string, number>;
  by_status: Record<string, number>;
  by_source: Record<string, number>;
}

export interface KnowledgeGap {
  type: GapType;
  decision_id: string;
  decision_title: string;
  severity: 'low' | 'medium' | 'high';
  description: string;
}

export type GapType =
  | 'missing_rationale'
  | 'missing_decision_makers'
  | 'low_confidence'
  | 'outdated'
  | 'conflicting';

export interface QueryRequest {
  question: string;
  n_results?: number;
}

export interface ComponentTokenUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  calls: number;
}

export interface TokenUsage {
  total_tokens: number;
  total_calls: number;
  by_component: Record<string, ComponentTokenUsage>;
}

export interface SystemStatus {
  llm_available: boolean;
  degraded_reason: string | null;
  embeddings: 'openai' | 'local';
  prompt_versions: Record<string, string>;
  token_usage: TokenUsage;
  thresholds: {
    decision_confidence: number;
    contradiction_confidence: number;
    contradiction_similarity_prefilter: number;
  };
  sources: {
    slack: boolean;
    google_docs: boolean;
    transcript_directory: string;
  };
}

export interface FeedbackItem {
  question: string;
  answer: string;
  rating: number;
  comment: string;
  created_at?: string;
}

export interface FeedbackRequest {
  question?: string;
  answer?: string;
  rating: number; // 1-5
  comment?: string;
}

export interface DecisionCreate {
  id?: string;
  title: string;
  description?: string;
  rationale?: string;
  context?: string;
  decision_type?: string;
  status?: string;
  decision_makers?: string[];
  tags?: string[];
  source_type?: string;
  confidence_score?: number;
}
