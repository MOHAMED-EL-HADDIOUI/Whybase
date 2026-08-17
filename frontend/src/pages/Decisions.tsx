// Decisions list (UX-05: server-side search + pagination; UX-11: labeled
// inputs; UX-12: shared badges; UX-14: dark mode).

import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Calendar,
  ChevronLeft,
  ChevronRight,
  FileText,
  Filter,
  Search,
  Tag,
  User,
} from 'lucide-react';
import { useDecisions } from '../hooks/useApi';
import {
  STATUS_LABELS,
  SourceBadge,
  StatusBadge,
  TypeBadge,
  labelFor,
} from '../components/badges';
import {
  DECISION_STATUSES,
  DECISION_TYPES,
  type Decision,
} from '../types';

const PAGE_SIZE = 25;

export default function Decisions() {
  const [searchTerm, setSearchTerm] = useState('');
  const [search, setSearch] = useState(''); // debounced value sent to the API
  const [filterType, setFilterType] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [page, setPage] = useState(0);

  // Debounce keystrokes (350ms) before hitting the server (UX-05).
  useEffect(() => {
    const timer = setTimeout(() => setSearch(searchTerm.trim()), 350);
    return () => clearTimeout(timer);
  }, [searchTerm]);

  // Reset to the first page whenever a filter changes.
  useEffect(() => {
    setPage(0);
  }, [search, filterType, filterStatus]);

  const { data, loading, error } = useDecisions(
    PAGE_SIZE,
    filterType || undefined,
    filterStatus || undefined,
    { search: search || undefined, offset: page * PAGE_SIZE }
  );

  const decisions: Decision[] = data?.decisions || [];
  const total = data?.total ?? 0;

  // The semantic-search path returns at most `limit` matches in similarity
  // order and does not paginate; only the plain-list path has true paging.
  const isSearchMode = search.length > 0;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const canPaginate = !isSearchMode && totalPages > 1;

  if (loading && decisions.length === 0) {
    return (
      <div className="p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/4 rounded bg-slate-200 dark:bg-slate-800" />
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-24 rounded bg-slate-200 dark:bg-slate-800" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 sm:p-8">
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <p className="text-red-800 dark:text-red-200">
            Error loading decisions: {error}
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Decisions</h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Browse all documented organizational decisions ({total})
        </p>
      </div>

      {/* Filters */}
      <div className="mb-6 rounded-xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap gap-4">
          <div className="min-w-64 flex-1">
            <div className="relative">
              <Search
                className="absolute left-3 top-1/2 h-5 w-5 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search decisions…"
                aria-label="Search decisions"
                className="w-full rounded-lg border border-slate-300 bg-white py-2 pl-10 pr-4 text-slate-900 outline-none focus:border-transparent focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Filter className="h-5 w-5 text-slate-400" aria-hidden="true" />
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              aria-label="Filter by decision type"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            >
              <option value="">All Types</option>
              {DECISION_TYPES.map((type) => (
                <option key={type} value={type}>
                  {type.charAt(0).toUpperCase() + type.slice(1)}
                </option>
              ))}
            </select>

            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              aria-label="Filter by status"
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            >
              <option value="">All Statuses</option>
              {DECISION_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {labelFor(STATUS_LABELS, status)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Decisions List */}
      <div className="space-y-4">
        {decisions.length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <FileText className="mx-auto mb-4 h-12 w-12 text-slate-300 dark:text-slate-600" aria-hidden="true" />
            <h3 className="mb-2 text-lg font-medium text-slate-900 dark:text-white">
              No decisions found
            </h3>
            <p className="text-slate-600 dark:text-slate-400">
              {search || filterType || filterStatus
                ? 'Try adjusting your filters'
                : 'Start by syncing your data sources or adding decisions manually'}
            </p>
          </div>
        ) : (
          decisions.map((decision) => (
            <Link
              key={decision.id}
              to={`/decisions/${decision.id}`}
              className="block rounded-xl border border-slate-200 bg-white p-6 shadow-sm transition-all hover:border-blue-300 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 dark:hover:border-blue-800"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <TypeBadge type={decision.decision_type} />
                    <StatusBadge status={decision.status} />
                    {decision.confidence_score !== undefined && (
                      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-700 dark:text-slate-200">
                        {(decision.confidence_score * 100).toFixed(0)}% confidence
                      </span>
                    )}
                  </div>

                  <h3 className="mb-2 text-lg font-semibold text-slate-900 dark:text-white">
                    {decision.title}
                  </h3>

                  <p className="mb-3 text-slate-600 dark:text-slate-400 line-clamp-2">
                    {decision.description}
                  </p>

                  {decision.rationale && (
                    <p className="mb-3 text-sm text-slate-700 dark:text-slate-300">
                      <span className="font-medium">Rationale:</span>{' '}
                      {decision.rationale.slice(0, 200)}
                      {decision.rationale.length > 200 ? '…' : ''}
                    </p>
                  )}

                  <div className="flex flex-wrap items-center gap-4 text-sm text-slate-500 dark:text-slate-400">
                    {decision.decision_makers && decision.decision_makers.length > 0 && (
                      <div className="flex items-center gap-1">
                        <User className="h-4 w-4" aria-hidden="true" />
                        <span>{decision.decision_makers.join(', ')}</span>
                      </div>
                    )}
                    {decision.created_at && (
                      <div className="flex items-center gap-1">
                        <Calendar className="h-4 w-4" aria-hidden="true" />
                        <span>{new Date(decision.created_at).toLocaleDateString()}</span>
                      </div>
                    )}
                    {decision.source_type && (
                      <div className="flex items-center gap-1">
                        <FileText className="h-4 w-4" aria-hidden="true" />
                        <SourceBadge source={decision.source_type} />
                      </div>
                    )}
                  </div>

                  {decision.tags && decision.tags.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {decision.tags.slice(0, 5).map((tag, i) => (
                        <span
                          key={i}
                          className="inline-flex items-center rounded bg-slate-100 px-2 py-1 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300"
                        >
                          <Tag className="mr-1 h-3 w-3" aria-hidden="true" />
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div className="text-slate-400" aria-hidden="true">
                  <ChevronRight className="h-5 w-5" />
                </div>
              </div>
            </Link>
          ))
        )}
      </div>

      {/* Pagination (plain-list mode only) */}
      {canPaginate && (
        <nav
          aria-label="Pagination"
          className="mt-6 flex items-center justify-between rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <button
            type="button"
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            disabled={page === 0}
            className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            Previous
          </button>
          <span className="text-sm text-slate-600 dark:text-slate-400">
            Page {page + 1} of {totalPages}
          </span>
          <button
            type="button"
            onClick={() => setPage((p) => Math.min(totalPages - 1, p + 1))}
            disabled={page >= totalPages - 1}
            className="flex items-center gap-1 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            Next
            <ChevronRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </nav>
      )}
      {isSearchMode && (
        <p className="mt-4 text-sm text-slate-500 dark:text-slate-400">
          Showing up to {PAGE_SIZE} closest semantic matches for “{search}”.
        </p>
      )}
    </div>
  );
}
