// TypeScript types for Institutional Knowledge Agent

export interface Decision {
  id: string;
  title: string;
  description: string;
  rationale: string;
  context?: string;
  decision_type: DecisionType;
  status: DecisionStatus;
  decision_makers: string[];
  created_at: string;
  tags: string[];
  source_type: SourceType;
  confidence_score: number;
  similarity?: number;
  document?: string;
}

export type DecisionType = 'TECHNICAL' | 'STRATEGIC' | 'PROCESS' | 'HIRING' | 'PRODUCT' | 'OTHER';
export type DecisionStatus = 'active' | 'under_review' | 'superseded' | 'archived';
export type SourceType = 'SLACK' | 'GOOGLE_DOCS' | 'MEETING_TRANSCRIPT' | 'MANUAL';

export interface QueryResult {
  answer: string;
  reasoning?: string;
  sources: Decision[];
  confidence: number;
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
  decision_1?: Decision;
  decision_2?: Decision;
  conflict_description: string;
  conflict_type: ConflictType;
  severity: SeverityLevel;
  confidence_score: number;
  resolved: boolean;
  created_at?: string;
}

export type ConflictType = 'direct' | 'partial' | 'temporal' | 'rationale';
export type SeverityLevel = 'critical' | 'high' | 'medium' | 'low';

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
  last_run: number | null;
  last_success: number | null;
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
  severity: SeverityLevel;
  description: string;
}

export type GapType = 'missing_rationale' | 'missing_decision_makers' | 'low_confidence' | 'outdated' | 'conflicting';

export interface QueryRequest {
  question: string;
  n_results?: number;
}
