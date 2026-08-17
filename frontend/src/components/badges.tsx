// Shared badge components — the single source of truth for status/type/
// severity styling (UX-12: previously duplicated per page) with
// dark-mode-safe class pairs (UX-14).

import type { ReactNode } from 'react';
import type {
  ContradictionSeverity,
  DecisionStatus,
  DecisionType,
  SourceType,
} from '../types';

export const STATUS_LABELS: Record<DecisionStatus, string> = {
  proposed: 'Proposed',
  active: 'Active',
  superseded: 'Superseded',
  reversed: 'Reversed',
};

export const TYPE_LABELS: Record<DecisionType, string> = {
  technical: 'Technical',
  product: 'Product',
  business: 'Business',
  process: 'Process',
  hiring: 'Hiring',
  strategic: 'Strategic',
  other: 'Other',
};

export const SOURCE_LABELS: Record<SourceType, string> = {
  slack: 'Slack',
  google_docs: 'Google Docs',
  meeting_transcript: 'Meeting Transcript',
  email: 'Email',
  document: 'Document',
};

export const SEVERITY_LABELS: Record<ContradictionSeverity, string> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  critical: 'Critical',
};

/** Human-readable label with a safe fallback for unknown values. */
export function labelFor<T extends string>(
  map: Partial<Record<T, string>>,
  value: string
): string {
  return (
    (map as Record<string, string | undefined>)[value] ??
    (value ? value.charAt(0).toUpperCase() + value.slice(1) : 'Unknown')
  );
}

function Badge({ children, className }: { children: ReactNode; className: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${className}`}
    >
      {children}
    </span>
  );
}

const STATUS_CLASSES: Record<DecisionStatus, string> = {
  proposed: 'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200',
  active: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-300',
  superseded: 'bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-300',
  reversed: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-300',
};

const TYPE_CLASSES: Record<DecisionType, string> = {
  technical: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-300',
  product: 'bg-violet-100 text-violet-800 dark:bg-violet-900/60 dark:text-violet-300',
  business: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300',
  process: 'bg-cyan-100 text-cyan-800 dark:bg-cyan-900/60 dark:text-cyan-300',
  hiring: 'bg-pink-100 text-pink-800 dark:bg-pink-900/60 dark:text-pink-300',
  strategic: 'bg-indigo-100 text-indigo-800 dark:bg-indigo-900/60 dark:text-indigo-300',
  other: 'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200',
};

const SEVERITY_CLASSES: Record<ContradictionSeverity, string> = {
  low: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-300',
  medium: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-300',
  high: 'bg-orange-100 text-orange-800 dark:bg-orange-900/60 dark:text-orange-300',
  critical: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-300',
};

const FALLBACK_CLASS =
  'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200';

export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge className={STATUS_CLASSES[status as DecisionStatus] ?? FALLBACK_CLASS}>
      {labelFor(STATUS_LABELS, status)}
    </Badge>
  );
}

export function TypeBadge({ type }: { type: string }) {
  return (
    <Badge className={TYPE_CLASSES[type as DecisionType] ?? FALLBACK_CLASS}>
      {labelFor(TYPE_LABELS, type)}
    </Badge>
  );
}

export function SeverityBadge({ severity }: { severity: string }) {
  return (
    <Badge className={SEVERITY_CLASSES[severity as ContradictionSeverity] ?? FALLBACK_CLASS}>
      {labelFor(SEVERITY_LABELS, severity)}
    </Badge>
  );
}

export function SourceBadge({ source }: { source: string }) {
  return <Badge className={FALLBACK_CLASS}>{labelFor(SOURCE_LABELS, source)}</Badge>;
}
