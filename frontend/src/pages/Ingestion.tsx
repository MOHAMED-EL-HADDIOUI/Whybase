// Ingestion status (SW: last_run/last_success are ISO-8601 strings, not
// epochs; UX-08/UX-09: toasts + refetch after mutations; polls while a run
// is in progress; UX-14: dark mode).

import { useEffect, useState } from 'react';
import {
  AlertCircle,
  CheckCircle,
  Clock,
  Play,
  RefreshCw,
} from 'lucide-react';
import { useIngestionStatus, useSources } from '../hooks/useApi';
import { useToast } from '../components/Toast';

const SYNCABLE_SOURCES = [
  { key: 'slack', label: 'Slack' },
  { key: 'google_docs', label: 'Google Docs' },
  { key: 'transcripts', label: 'Meeting Transcripts' },
];

export default function Ingestion() {
  const { data, loading, refetch } = useIngestionStatus();
  const { sync } = useSources();
  const { showToast } = useToast();
  const [syncing, setSyncing] = useState<string | null>(null);

  // Poll while a background run is in progress so the UI catches the finish.
  useEffect(() => {
    if (!data?.running) return;
    const timer = setInterval(() => refetch(), 3000);
    return () => clearInterval(timer);
  }, [data?.running, refetch]);

  const handleSync = async (key: string, label: string) => {
    setSyncing(key);
    try {
      await sync(key);
      showToast(`${label} sync started`, 'success');
      await refetch();
    } catch (err) {
      showToast(
        `Sync failed: ${err instanceof Error ? err.message : err}`,
        'error'
      );
    } finally {
      setSyncing(null);
    }
  };

  if (loading && !data) {
    return (
      <div className="p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/4 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="h-32 rounded bg-slate-200 dark:bg-slate-800" />
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Ingestion</h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Background ingestion of decisions from connected sources
        </p>
      </div>

      {/* Status card */}
      <div className="mb-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Agent Status</h2>
          {data?.running ? (
            <span className="inline-flex items-center gap-2 rounded-full bg-blue-100 px-3 py-1 text-sm font-medium text-blue-700 dark:bg-blue-900/40 dark:text-blue-300">
              <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
              Running
            </span>
          ) : (
            <span className="inline-flex items-center gap-2 rounded-full bg-slate-100 px-3 py-1 text-sm font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-400">
              <Clock className="h-4 w-4" aria-hidden="true" />
              Idle
            </span>
          )}
        </div>

        <dl className="grid grid-cols-1 gap-4 text-sm sm:grid-cols-3">
          <div className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800/60">
            <dt className="text-slate-500 dark:text-slate-400">Last run</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-white">
              {data?.last_run ? new Date(data.last_run).toLocaleString() : 'Never'}
            </dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800/60">
            <dt className="text-slate-500 dark:text-slate-400">Last success</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-white">
              {data?.last_success ? new Date(data.last_success).toLocaleString() : 'Never'}
            </dd>
          </div>
          <div className="rounded-lg bg-slate-50 p-4 dark:bg-slate-800/60">
            <dt className="text-slate-500 dark:text-slate-400">Items processed</dt>
            <dd className="mt-1 font-medium text-slate-900 dark:text-white">
              {data?.items_processed ?? 0}
            </dd>
          </div>
        </dl>

        {data?.errors && data.errors.length > 0 && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
            <div className="mb-2 flex items-center gap-2 text-sm font-medium text-red-800 dark:text-red-200">
              <AlertCircle className="h-4 w-4" aria-hidden="true" />
              Recent errors
            </div>
            <ul className="space-y-1 text-sm text-red-700 dark:text-red-300">
              {data.errors.slice(0, 5).map((e, i) => (
                <li key={i}>{e}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {/* Manual sync */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
          Trigger Manual Sync
        </h2>
        <p className="mb-4 text-sm text-slate-600 dark:text-slate-400">
          Start an ingestion run for a single source. Progress is reported on the
          agent status card above.
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {SYNCABLE_SOURCES.map((s) => (
            <button
              key={s.key}
              type="button"
              onClick={() => handleSync(s.key, s.label)}
              disabled={syncing !== null || data?.running}
              className="flex items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-4 py-3 text-sm font-medium text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:border-blue-800 dark:hover:bg-blue-950/40"
            >
              <Play className="h-4 w-4" aria-hidden="true" />
              {syncing === s.key ? 'Starting…' : s.label}
            </button>
          ))}
        </div>
        {data?.running && (
          <p className="mt-3 flex items-center gap-2 text-sm text-blue-600 dark:text-blue-400">
            <RefreshCw className="h-4 w-4 animate-spin" aria-hidden="true" />
            An ingestion run is in progress — manual sync is paused until it finishes.
          </p>
        )}
      </div>

      {/* Last run summary */}
      {data && !data.running && data.last_success && (
        <div className="mt-6 flex items-center gap-2 rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-800 dark:border-green-800 dark:bg-green-950/50 dark:text-green-200">
          <CheckCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          Last successful run: {new Date(data.last_success).toLocaleString()}
        </div>
      )}
    </div>
  );
}
