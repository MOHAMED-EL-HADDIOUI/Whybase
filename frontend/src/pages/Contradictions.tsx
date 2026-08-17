// Contradictions (UX-02: resolve actions wired to the API; UX-09: toasts;
// UX-12: SeverityBadge; UX-14: dark mode).

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CheckCircle, Clock, Shield } from 'lucide-react';
import { useContradictions } from '../hooks/useApi';
import { useToast } from '../components/Toast';
import { SeverityBadge } from '../components/badges';
import { resolveContradiction } from '../api/client';
import type { Contradiction, ResolveAction } from '../types';

const SEVERITY_STRIPE: Record<string, string> = {
  low: 'border-l-blue-500',
  medium: 'border-l-yellow-500',
  high: 'border-l-orange-500',
  critical: 'border-l-red-500',
};

export default function Contradictions() {
  const { showToast } = useToast();
  const [tab, setTab] = useState<'open' | 'resolved'>('open');
  const [checking, setChecking] = useState(false);
  const [resolvingId, setResolvingId] = useState<string | null>(null);

  const open = useContradictions(false);
  const resolved = useContradictions(true);

  const active = tab === 'open' ? open : resolved;
  const contradictions: Contradiction[] = active.data?.contradictions || [];
  const openCount = open.data?.total ?? 0;
  const resolvedCount = resolved.data?.total ?? 0;

  const handleCheck = async () => {
    setChecking(true);
    try {
      await open.check();
      await open.refetch();
      showToast('Contradiction check completed', 'success');
    } catch (err) {
      showToast(`Check failed: ${err instanceof Error ? err.message : err}`, 'error');
    } finally {
      setChecking(false);
    }
  };

  // UX-02 fix: the action buttons actually call the backend now.
  const handleResolve = async (c: Contradiction, action: ResolveAction) => {
    setResolvingId(c.id);
    try {
      await resolveContradiction(c.id, action);
      showToast(
        action === 'mark_intentional'
          ? 'Marked as intentional'
          : action === 'resolve'
            ? 'Marked as resolved'
            : 'Contradiction dismissed',
        'success'
      );
      await Promise.all([open.refetch(), resolved.refetch()]);
    } catch (err) {
      showToast(
        `Failed to update: ${err instanceof Error ? err.message : err}`,
        'error'
      );
    } finally {
      setResolvingId(null);
    }
  };

  if (open.loading && !open.data && !open.error) {
    return (
      <div className="mx-auto max-w-5xl p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/4 rounded bg-slate-200 dark:bg-slate-800" />
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-32 rounded bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <div className="mb-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              Contradictions
            </h1>
            <p className="mt-1 text-slate-600 dark:text-slate-400">
              Detect and resolve conflicting decisions
            </p>
          </div>
          <button
            type="button"
            onClick={handleCheck}
            disabled={checking}
            className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-white transition-colors hover:bg-blue-700 disabled:bg-slate-400"
          >
            {checking ? (
              <>
                <Clock className="h-4 w-4 animate-spin" aria-hidden="true" />
                Checking…
              </>
            ) : (
              <>
                <Shield className="h-4 w-4" aria-hidden="true" />
                Run Check
              </>
            )}
          </button>
        </div>
      </div>

      {/* Summary */}
      <div className="mb-8 grid grid-cols-1 gap-6 md:grid-cols-3">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3">
            <AlertTriangle className="h-8 w-8 text-red-600 dark:text-red-400" aria-hidden="true" />
            <div>
              <p className="text-2xl font-bold text-slate-900 dark:text-white">{openCount}</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">Active Conflicts</p>
            </div>
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3">
            <CheckCircle className="h-8 w-8 text-green-600 dark:text-green-400" aria-hidden="true" />
            <div>
              <p className="text-2xl font-bold text-slate-900 dark:text-white">{resolvedCount}</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">Resolved</p>
            </div>
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center gap-3">
            <Shield className="h-8 w-8 text-blue-600 dark:text-blue-400" aria-hidden="true" />
            <div>
              <p className="text-2xl font-bold text-slate-900 dark:text-white">
                {checking ? '…' : 'Ready'}
              </p>
              <p className="text-sm text-slate-600 dark:text-slate-400">Detection Status</p>
            </div>
          </div>
        </div>
      </div>

      {/* Tabs */}
      <div
        role="tablist"
        aria-label="Contradiction view"
        className="mb-6 flex gap-2 border-b border-slate-200 dark:border-slate-800"
      >
        {(['open', 'resolved'] as const).map((t) => (
          <button
            key={t}
            role="tab"
            type="button"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
            className={`border-b-2 px-4 py-2 text-sm font-medium transition-colors ${
              tab === t
                ? 'border-blue-600 text-blue-600 dark:border-blue-400 dark:text-blue-400'
                : 'border-transparent text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            {t === 'open' ? `Open (${openCount})` : `Resolved (${resolvedCount})`}
          </button>
        ))}
      </div>

      {open.error && tab === 'open' && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <p className="text-red-800 dark:text-red-200">
            Error loading contradictions: {open.error}
          </p>
        </div>
      )}

      {/* Contradictions List */}
      {contradictions.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <CheckCircle className="mx-auto mb-4 h-12 w-12 text-green-600 dark:text-green-400" aria-hidden="true" />
          <h3 className="mb-2 text-lg font-medium text-slate-900 dark:text-white">
            {tab === 'open' ? 'No contradictions detected' : 'Nothing resolved yet'}
          </h3>
          <p className="mb-4 text-slate-600 dark:text-slate-400">
            {tab === 'open'
              ? 'Your knowledge base appears consistent. Run a check to verify.'
              : 'Resolved, dismissed, and intentional contradictions will appear here.'}
          </p>
          {tab === 'open' && (
            <button
              type="button"
              onClick={handleCheck}
              disabled={checking}
              className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-white hover:bg-blue-700 disabled:bg-slate-400"
            >
              <Shield className="h-4 w-4" aria-hidden="true" />
              {checking ? 'Checking…' : 'Run Detection Now'}
            </button>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          {contradictions.map((c) => (
            <div
              key={c.id}
              className={`rounded-xl border border-slate-200 border-l-4 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 ${
                SEVERITY_STRIPE[c.severity] ?? 'border-l-slate-400'
              }`}
            >
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="flex-1">
                  <div className="mb-3 flex flex-wrap items-center gap-2">
                    <AlertTriangle className="h-5 w-5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
                    <SeverityBadge severity={c.severity} />
                    <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {c.conflict_type}
                    </span>
                  </div>

                  <p className="mb-4 text-slate-800 dark:text-slate-200">
                    {c.conflict_description}
                  </p>

                  <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                    <div className="rounded bg-red-50 p-3 dark:bg-red-950/50">
                      <p className="mb-1 text-xs font-medium text-red-600 dark:text-red-400">
                        Previous Decision
                      </p>
                      <Link
                        to={`/decisions/${c.decision_1_id}`}
                        className="text-sm text-red-900 hover:underline dark:text-red-200"
                      >
                        {c.decision_1_title || c.decision_1_id}
                      </Link>
                    </div>
                    <div className="rounded bg-orange-50 p-3 dark:bg-orange-950/50">
                      <p className="mb-1 text-xs font-medium text-orange-600 dark:text-orange-400">
                        New Decision
                      </p>
                      <Link
                        to={`/decisions/${c.decision_2_id}`}
                        className="text-sm text-orange-900 hover:underline dark:text-orange-200"
                      >
                        {c.decision_2_title || c.decision_2_id}
                      </Link>
                    </div>
                  </div>

                  {tab === 'resolved' && (c.resolution_notes || c.resolution) && (
                    <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
                      <span className="font-medium">Resolution:</span>{' '}
                      {c.resolution_notes || c.resolution}
                    </p>
                  )}
                </div>

                {tab === 'open' && (
                  <div className="flex flex-row gap-2 sm:flex-col">
                    <button
                      type="button"
                      onClick={() => handleResolve(c, 'mark_intentional')}
                      disabled={resolvingId === c.id}
                      className="rounded bg-green-600 px-3 py-1.5 text-sm text-white hover:bg-green-700 disabled:opacity-50"
                    >
                      Mark Intentional
                    </button>
                    <button
                      type="button"
                      onClick={() => handleResolve(c, 'dismiss')}
                      disabled={resolvingId === c.id}
                      className="rounded bg-slate-200 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-300 disabled:opacity-50 dark:bg-slate-700 dark:text-slate-200 dark:hover:bg-slate-600"
                    >
                      Dismiss
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
