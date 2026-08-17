// Sources (UX-08: refetch after mutations; UX-09: toasts instead of alert();
// sync uses canonical backend keys — display names would 404; UX-14: dark).

import { useState } from 'react';
import {
  AlertCircle,
  CheckCircle,
  Clock,
  Database,
  FileText,
  RefreshCw,
  Trash2,
} from 'lucide-react';
import { useSources } from '../hooks/useApi';
import { useToast } from '../components/Toast';
import { deleteDecisionsBySourceType } from '../api/client';
import type { SourceStatus } from '../types';

// The backend sync route only accepts canonical keys; display names
// ("Google Docs", "Meeting Transcripts") are NOT valid and return 404.
const SYNC_KEY: Record<string, string> = {
  Slack: 'slack',
  'Google Docs': 'google_docs',
  'Meeting Transcripts': 'transcripts',
};

// The source-type DELETE route needs the SourceType enum values, which
// differ from the sync keys for transcripts ('meeting_transcript').
const SOURCE_TYPE_KEY: Record<string, string> = {
  Slack: 'slack',
  'Google Docs': 'google_docs',
  'Meeting Transcripts': 'meeting_transcript',
};

const SOURCE_ICONS: Record<string, typeof Database> = {
  Slack: Database,
  'Google Docs': FileText,
  'Meeting Transcripts': FileText,
};

export default function Sources() {
  const { data, loading, error, sync, refetch } = useSources();
  const { showToast } = useToast();
  const [syncing, setSyncing] = useState<string | null>(null);
  const [purging, setPurging] = useState<string | null>(null);

  const sources: SourceStatus[] = data?.sources || [];

  const handleSync = async (source: SourceStatus) => {
    const key = SYNC_KEY[source.name] || source.name;
    setSyncing(source.name);
    try {
      await sync(key);
      showToast(`${source.name} sync started`, 'success');
      await refetch();
    } catch (err) {
      showToast(
        `Sync failed for ${source.name}: ${err instanceof Error ? err.message : err}`,
        'error'
      );
    } finally {
      setSyncing(null);
    }
  };

  // AI-14 (right to erasure): delete every decision that came from one
  // source type. The backend cascade-prunes contradictions that reference
  // the removed decisions and reports both counts.
  const handlePurge = async (source: SourceStatus) => {
    const sourceType = SOURCE_TYPE_KEY[source.name];
    if (!sourceType) return;
    const confirmed = window.confirm(
      `Delete all ${source.items_indexed} decision${
        source.items_indexed === 1 ? '' : 's'
      } indexed from ${source.name}? This cannot be undone.`
    );
    if (!confirmed) return;
    setPurging(source.name);
    try {
      const result = await deleteDecisionsBySourceType(sourceType);
      const pruned = result.contradictions_pruned;
      showToast(
        `Purged ${result.deleted} decision${result.deleted === 1 ? '' : 's'} from ${source.name}` +
          (pruned
            ? ` and removed ${pruned} linked contradiction${pruned === 1 ? '' : 's'}`
            : ''),
        'success'
      );
      await refetch();
    } catch (err) {
      showToast(
        `Purge failed for ${source.name}: ${err instanceof Error ? err.message : err}`,
        'error'
      );
    } finally {
      setPurging(null);
    }
  };

  if (loading && !error) {
    return (
      <div className="p-4 sm:p-8">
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
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Data Sources</h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Manage connections to your organization's knowledge repositories
        </p>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <p className="text-red-800 dark:text-red-200">Error loading sources: {error}</p>
        </div>
      )}

      <div className="space-y-4">
        {sources.map((source) => {
          const Icon = SOURCE_ICONS[source.name] || Database;
          const isSyncing = syncing === source.name;
          const isPurging = purging === source.name;
          return (
            <div
              key={source.name}
              className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
            >
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="flex items-start gap-4">
                  <div
                    className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-lg ${
                      source.connected
                        ? 'bg-green-100 dark:bg-green-900/40'
                        : 'bg-slate-100 dark:bg-slate-800'
                    }`}
                  >
                    <Icon
                      className={`h-6 w-6 ${
                        source.connected
                          ? 'text-green-600 dark:text-green-400'
                          : 'text-slate-400 dark:text-slate-500'
                      }`}
                      aria-hidden="true"
                    />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h3 className="font-semibold text-slate-900 dark:text-white">
                        {source.name}
                      </h3>
                      {source.connected ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-green-100 px-2 py-0.5 text-xs text-green-700 dark:bg-green-900/40 dark:text-green-300">
                          <CheckCircle className="h-3 w-3" aria-hidden="true" />
                          Connected
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-400">
                          <AlertCircle className="h-3 w-3" aria-hidden="true" />
                          Not configured
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                      {source.items_indexed} items indexed
                      {source.last_sync && (
                        <>
                          {' · '}last sync{' '}
                          {new Date(source.last_sync).toLocaleString()}
                        </>
                      )}
                    </p>
                    {source.errors.length > 0 && (
                      <ul className="mt-2 space-y-1 text-xs text-red-600 dark:text-red-400">
                        {source.errors.slice(0, 3).map((e, i) => (
                          <li key={i}>{e}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleSync(source)}
                    disabled={!source.connected || isSyncing || isPurging}
                    className="flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-400"
                  >
                    <RefreshCw className={`h-4 w-4 ${isSyncing ? 'animate-spin' : ''}`} aria-hidden="true" />
                    {isSyncing ? 'Syncing…' : 'Sync now'}
                  </button>
                  {SOURCE_TYPE_KEY[source.name] && (
                    <button
                      type="button"
                      onClick={() => handlePurge(source)}
                      disabled={source.items_indexed === 0 || isSyncing || isPurging}
                      className="flex items-center gap-2 rounded-lg border border-red-200 px-4 py-2 text-sm text-red-600 transition-colors hover:bg-red-50 disabled:cursor-not-allowed disabled:border-slate-200 disabled:text-slate-400 dark:border-red-800 dark:text-red-400 dark:hover:bg-red-950/40 dark:disabled:border-slate-700 dark:disabled:text-slate-500"
                      title="Delete every decision indexed from this source"
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                      {isPurging ? 'Purging…' : 'Purge'}
                    </button>
                  )}
                </div>
              </div>

              {source.status && source.status !== 'idle' && (
                <div className="mt-4 flex items-center gap-2 rounded-lg bg-slate-50 p-3 text-sm text-slate-600 dark:bg-slate-800/60 dark:text-slate-400">
                  <Clock className="h-4 w-4" aria-hidden="true" />
                  {source.status.replace('_', ' ')}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Info card */}
      <div className="mt-8 rounded-xl border border-blue-200 bg-blue-50 p-6 dark:border-blue-800 dark:bg-blue-950/40">
        <h3 className="mb-2 font-semibold text-blue-900 dark:text-blue-200">
          About data sources
        </h3>
        <p className="text-sm leading-relaxed text-blue-800 dark:text-blue-300">
          Sources are synced in the background by the agent. Manual sync triggers an
          immediate re-ingestion of the selected source. Configuration is done via
          environment variables (Slack tokens, Google credentials, transcript
          directory). See <code className="rounded bg-blue-100 px-1 dark:bg-blue-900/60">.env.example</code> for
          details.
        </p>
      </div>
    </div>
  );
}
