// Decision detail (UX-08/UX-12: delete action with refetch-free navigate +
// shared badges; UX-14: dark mode; adds timeline and typed related list).

import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import {
  ArrowLeft,
  Calendar,
  History,
  Tag,
  Trash2,
  User,
} from 'lucide-react';
import { useDecision, useDecisionTimeline, useRelatedDecisions } from '../hooks/useApi';
import { useToast } from '../components/Toast';
import {
  STATUS_LABELS,
  SourceBadge,
  StatusBadge,
  TypeBadge,
  labelFor,
} from '../components/badges';
import { deleteDecision } from '../api/client';
import type { Decision } from '../types';

export default function DecisionDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { showToast } = useToast();
  const { data: decision, loading, error } = useDecision(id || '');
  const { data: relatedData } = useRelatedDecisions(id || '', 5);
  const { data: timelineData } = useDecisionTimeline(id || '');
  const [deleting, setDeleting] = useState(false);

  if (loading) {
    return (
      <div className="p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/3 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-32 rounded bg-slate-200 dark:bg-slate-800" />
        </div>
      </div>
    );
  }

  if (error || !decision) {
    return (
      <div className="p-4 sm:p-8">
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <p className="text-red-800 dark:text-red-200">
            Error loading decision: {error || 'Not found'}
          </p>
          <Link
            to="/decisions"
            className="mt-2 inline-block text-blue-600 hover:underline dark:text-blue-400"
          >
            ← Back to decisions
          </Link>
        </div>
      </div>
    );
  }

  const related: Decision[] = relatedData?.related || [];
  const timeline = timelineData?.timeline || [];

  const handleDelete = async () => {
    if (!decision) return;
    const confirmed = window.confirm(
      `Delete "${decision.title}"? This removes it from the knowledge base and cannot be undone.`
    );
    if (!confirmed) return;
    setDeleting(true);
    try {
      await deleteDecision(decision.id);
      showToast('Decision deleted', 'success');
      navigate('/decisions');
    } catch (err) {
      showToast(
        `Failed to delete: ${err instanceof Error ? err.message : err}`,
        'error'
      );
      setDeleting(false);
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <Link
        to="/decisions"
        className="mb-6 inline-flex items-center gap-2 text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white"
      >
        <ArrowLeft className="h-4 w-4" aria-hidden="true" />
        Back to decisions
      </Link>

      {/* Header */}
      <div className="mb-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <TypeBadge type={decision.decision_type} />
              <StatusBadge status={decision.status} />
            </div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              {decision.title}
            </h1>
          </div>
          {decision.confidence_score !== undefined && (
            <div className="text-right">
              <span className="text-xs text-slate-500 dark:text-slate-400">Confidence</span>
              <p
                className={`text-xl font-bold ${
                  decision.confidence_score > 0.8
                    ? 'text-green-600 dark:text-green-400'
                    : decision.confidence_score > 0.5
                      ? 'text-yellow-600 dark:text-yellow-400'
                      : 'text-red-600 dark:text-red-400'
                }`}
              >
                {(decision.confidence_score * 100).toFixed(0)}%
              </p>
            </div>
          )}
        </div>

        <p className="mb-4 text-lg text-slate-700 dark:text-slate-300">{decision.description}</p>

        <div className="flex flex-wrap gap-4 border-t border-slate-200 pt-4 text-sm text-slate-600 dark:border-slate-700 dark:text-slate-400">
          {decision.decision_makers && decision.decision_makers.length > 0 && (
            <div className="flex items-center gap-2">
              <User className="h-4 w-4" aria-hidden="true" />
              <span>{decision.decision_makers.join(', ')}</span>
            </div>
          )}
          {decision.created_at && (
            <div className="flex items-center gap-2">
              <Calendar className="h-4 w-4" aria-hidden="true" />
              <span>{new Date(decision.created_at).toLocaleDateString()}</span>
            </div>
          )}
          {decision.source_type && <SourceBadge source={decision.source_type} />}
        </div>
      </div>

      {/* Main Content */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Left Column - Details */}
        <div className="space-y-6 lg:col-span-2">
          {/* Rationale */}
          {decision.rationale && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-3 text-lg font-semibold text-slate-900 dark:text-white">
                Rationale
              </h2>
              <p className="leading-relaxed text-slate-700 dark:text-slate-300">
                {decision.rationale}
              </p>
            </div>
          )}

          {/* Context */}
          {decision.context && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-3 text-lg font-semibold text-slate-900 dark:text-white">
                Context
              </h2>
              <p className="leading-relaxed text-slate-700 dark:text-slate-300">
                {decision.context}
              </p>
            </div>
          )}

          {/* Tags */}
          {decision.tags && decision.tags.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-3 text-lg font-semibold text-slate-900 dark:text-white">Tags</h2>
              <div className="flex flex-wrap gap-2">
                {decision.tags.map((tag, i) => (
                  <span
                    key={i}
                    className="inline-flex items-center rounded-full bg-slate-100 px-3 py-1 text-sm text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                  >
                    <Tag className="mr-1 h-3 w-3" aria-hidden="true" />
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Source Document */}
          {decision.document && (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-6 dark:border-slate-800 dark:bg-slate-900/60">
              <h2 className="mb-3 text-lg font-semibold text-slate-900 dark:text-white">
                Source Evidence
              </h2>
              <pre className="max-h-64 overflow-auto rounded border border-slate-200 bg-white p-4 text-sm whitespace-pre-wrap text-slate-700 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-300">
                {decision.document}
              </pre>
            </div>
          )}
        </div>

        {/* Right Column - Related / Timeline / Summary */}
        <div className="space-y-6">
          {related.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <h2 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
                Related Decisions
              </h2>
              <div className="space-y-3">
                {related.map((rel) => (
                  <Link
                    key={rel.id}
                    to={`/decisions/${rel.id}`}
                    className="block rounded-lg bg-slate-50 p-3 transition-colors hover:bg-slate-100 dark:bg-slate-800/60 dark:hover:bg-slate-800"
                  >
                    <p className="text-sm font-medium text-slate-900 line-clamp-2 dark:text-white">
                      {rel.title || 'Untitled'}
                    </p>
                    {rel.similarity !== undefined && (
                      <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                        {(rel.similarity * 100).toFixed(0)}% similar
                      </p>
                    )}
                  </Link>
                ))}
              </div>
            </div>
          )}

          {/* Timeline */}
          {timeline.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-4 flex items-center gap-2">
                <History className="h-5 w-5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
                <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Timeline</h2>
              </div>
              <div className="space-y-3 border-l-2 border-slate-200 pl-4 dark:border-slate-700">
                {timeline.map((entry) => (
                  <div key={entry.id} className="relative">
                    <div className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-blue-500" />
                    <p className="text-xs text-slate-500 dark:text-slate-400">
                      {entry.created_at
                        ? new Date(entry.created_at).toLocaleDateString()
                        : 'Unknown date'}
                    </p>
                    {entry.id === decision.id ? (
                      <p className="text-sm font-medium text-slate-900 dark:text-white">
                        {entry.title || 'This decision'}
                      </p>
                    ) : (
                      <Link
                        to={`/decisions/${entry.id}`}
                        className="text-sm text-slate-700 hover:text-blue-600 hover:underline dark:text-slate-300 dark:hover:text-blue-400"
                      >
                        {entry.title || 'Related entry'}
                      </Link>
                    )}
                    {entry.status && <StatusBadge status={entry.status} />}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Metadata Summary */}
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <h2 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">Summary</h2>
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-slate-500 dark:text-slate-400">ID</dt>
                <dd className="break-all font-mono text-slate-900 dark:text-white">{decision.id}</dd>
              </div>
              <div>
                <dt className="text-slate-500 dark:text-slate-400">Type</dt>
                <dd className="text-slate-900 dark:text-white">{decision.decision_type}</dd>
              </div>
              <div>
                <dt className="text-slate-500 dark:text-slate-400">Status</dt>
                <dd className="text-slate-900 dark:text-white">
                  {labelFor(STATUS_LABELS, decision.status)}
                </dd>
              </div>
              {decision.source_type && (
                <div>
                  <dt className="text-slate-500 dark:text-slate-400">Source</dt>
                  <dd className="text-slate-900 dark:text-white">{decision.source_type}</dd>
                </div>
              )}
            </dl>

            {/* Delete action */}
            <button
              type="button"
              onClick={handleDelete}
              disabled={deleting}
              className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-2 text-sm font-medium text-red-700 transition-colors hover:bg-red-100 disabled:opacity-50 dark:border-red-800 dark:bg-red-950/50 dark:text-red-300 dark:hover:bg-red-950"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              {deleting ? 'Deleting…' : 'Delete decision'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
