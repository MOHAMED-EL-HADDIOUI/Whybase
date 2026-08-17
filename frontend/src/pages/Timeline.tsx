// Decision timeline (UX-07: real date sort keys instead of parsing group
// labels; entries link to the decision detail; UX-14: dark mode).

import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Calendar, FileText } from 'lucide-react';
import { useDecisions } from '../hooks/useApi';
import { StatusBadge, TypeBadge } from '../components/badges';
import type { Decision } from '../types';

type GroupMode = 'year' | 'quarter' | 'month';

interface TimelineGroup {
  key: string; // display label, e.g. "2024", "2024 Q1", "January 2024"
  sortKey: number; // ms epoch, newest/w oldest ordering handled at sort time
  decisions: Decision[];
}

export default function Timeline() {
  const { data, loading, error } = useDecisions(200);
  const [groupBy, setGroupBy] = useState<GroupMode>('year');

  if (loading) {
    return (
      <div className="p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/4 rounded bg-slate-200 dark:bg-slate-800" />
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-32 rounded bg-slate-200 dark:bg-slate-800" />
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
            Error loading timeline: {error}
          </p>
        </div>
      </div>
    );
  }

  const decisions: Decision[] = data?.decisions || [];

  // Group decisions by time period. Keys are built as {label, sortKey} so we
  // never have to parse a display string back into a date (UX-07).
  const groups = new Map<string, TimelineGroup>();

  for (const decision of decisions) {
    const date = new Date(decision.created_at);
    if (Number.isNaN(date.getTime())) continue;

    const year = date.getFullYear();
    let key: string;
    let label: string;
    let sortKey: number;

    if (groupBy === 'year') {
      key = `${year}`;
      label = key;
      sortKey = Date.UTC(year, 0, 1);
    } else if (groupBy === 'quarter') {
      const quarter = Math.floor(date.getMonth() / 3) + 1;
      key = `${year}-Q${quarter}`;
      label = `${year} Q${quarter}`;
      sortKey = Date.UTC(year, (quarter - 1) * 3, 1);
    } else {
      const month = date.getMonth();
      key = `${year}-${String(month + 1).padStart(2, '0')}`;
      label = date.toLocaleDateString('en-US', { year: 'numeric', month: 'long' });
      sortKey = Date.UTC(year, month, 1);
    }

    const existing = groups.get(key);
    if (existing) {
      existing.decisions.push(decision);
    } else {
      groups.set(key, { key: label, sortKey, decisions: [decision] });
    }
  }

  // Newest period first; within a period, newest decision first.
  const sortedGroups = [...groups.values()].sort((a, b) => b.sortKey - a.sortKey);
  for (const group of sortedGroups) {
    group.decisions.sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    );
  }

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <div className="mb-8">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              Decision Timeline
            </h1>
            <p className="mt-1 text-slate-600 dark:text-slate-400">
              Historical view of organizational decisions
            </p>
          </div>

          <div className="flex items-center gap-2">
            <label
              htmlFor="group-by"
              className="text-sm text-slate-600 dark:text-slate-400"
            >
              Group by:
            </label>
            <select
              id="group-by"
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value as GroupMode)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            >
              <option value="year">Year</option>
              <option value="quarter">Quarter</option>
              <option value="month">Month</option>
            </select>
          </div>
        </div>
      </div>

      {sortedGroups.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-12 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <Calendar className="mx-auto mb-4 h-12 w-12 text-slate-300 dark:text-slate-600" aria-hidden="true" />
          <h3 className="mb-2 text-lg font-medium text-slate-900 dark:text-white">
            No decisions yet
          </h3>
          <p className="text-slate-600 dark:text-slate-400">
            Start by syncing your data sources
          </p>
        </div>
      ) : (
        <div className="relative">
          {/* Timeline line */}
          <div className="absolute bottom-0 left-2 top-0 w-0.5 bg-slate-200 dark:bg-slate-700" />

          <div className="space-y-8">
            {sortedGroups.map((group) => (
              <div key={group.key} className="relative pl-10">
                {/* Period marker */}
                <div className="absolute left-0 top-6 flex w-5 items-center justify-center">
                  <div className="h-4 w-4 rounded-full border-4 border-white bg-blue-600 shadow dark:border-slate-950" />
                </div>

                <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                  <div className="mb-4 flex flex-wrap items-center gap-2">
                    <Calendar className="h-5 w-5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
                    <h2 className="text-lg font-bold text-slate-900 dark:text-white">
                      {group.key}
                    </h2>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                      {group.decisions.length} decisions
                    </span>
                  </div>

                  <div className="space-y-3">
                    {group.decisions.map((decision) => (
                      <Link
                        key={decision.id}
                        to={`/decisions/${decision.id}`}
                        className="flex items-start gap-3 rounded-lg bg-slate-50 p-3 transition-colors hover:bg-slate-100 dark:bg-slate-800/60 dark:hover:bg-slate-800"
                      >
                        <FileText
                          className="mt-0.5 h-5 w-5 shrink-0 text-slate-400"
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <h3 className="truncate font-medium text-slate-900 dark:text-white">
                            {decision.title}
                          </h3>
                          <p className="truncate text-sm text-slate-600 dark:text-slate-400">
                            {decision.description}
                          </p>
                          <div className="mt-1 flex flex-wrap items-center gap-2">
                            <StatusBadge status={decision.status} />
                            <TypeBadge type={decision.decision_type} />
                            <span className="text-xs text-slate-500 dark:text-slate-400">
                              {new Date(decision.created_at).toLocaleDateString()}
                            </span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
