// Dashboard (UX-03: live contradiction count; UX-14: dark mode).

import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  Brain,
  Clock,
  Database,
  FileText,
  Gauge,
  TrendingUp,
} from 'lucide-react';
import {
  useContradictions,
  useKnowledgeGaps,
  useStatistics,
  useSystemStatus,
} from '../hooks/useApi';
import {
  SOURCE_LABELS,
  STATUS_LABELS,
  TYPE_LABELS,
  SeverityBadge,
  labelFor,
} from '../components/badges';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const COLORS = ['#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899'];

// Display labels for knowledge-gap types returned by /api/knowledge-gaps.
const GAP_TYPE_LABELS: Record<string, string> = {
  missing_rationale: 'Missing rationale',
  missing_decision_makers: 'Missing decision makers',
  low_confidence: 'Low confidence',
  outdated: 'Outdated',
  conflicting: 'Conflicting',
};

// Axis/grid colors that stay legible in both light and dark themes.
const AXIS_TICK = { fill: '#94a3b8', fontSize: 12 };
const GRID_STROKE = 'rgba(148, 163, 184, 0.3)';

export default function Dashboard() {
  const { data: stats, loading, error } = useStatistics();
  // UX-03 fix: real open-contradiction count instead of a hard-coded 0.
  const { data: contradictions } = useContradictions(false);
  const openContradictions = contradictions?.total ?? 0;
  // AI-15: live system health (degraded mode, token usage, prompt versions).
  const { data: system } = useSystemStatus();
  // Knowledge quality: decisions missing rationale/makers or low-confidence.
  const { data: gapData } = useKnowledgeGaps();
  const gaps = gapData?.gaps ?? [];
  const gapCounts = gaps.reduce<Record<string, number>>((acc, gap) => {
    acc[gap.type] = (acc[gap.type] ?? 0) + 1;
    return acc;
  }, {});
  const tokenUsage = system?.token_usage;

  if (loading) {
    return (
      <div className="p-4 sm:p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 w-1/4 rounded bg-slate-200 dark:bg-slate-800" />
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-4">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-32 rounded bg-slate-200 dark:bg-slate-800" />
            ))}
          </div>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 sm:p-8">
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <p className="text-red-800 dark:text-red-200">
            Error loading dashboard: {error}
          </p>
        </div>
      </div>
    );
  }

  const typeData = stats?.by_type
    ? Object.entries(stats.by_type).map(([name, value]) => ({
        name: labelFor(TYPE_LABELS, name),
        value,
      }))
    : [];

  const statusData = stats?.by_status
    ? Object.entries(stats.by_status).map(([name, value]) => ({
        name: labelFor(STATUS_LABELS, name),
        value,
      }))
    : [];

  const sourceData = stats?.by_source
    ? Object.entries(stats.by_source).map(([name, value]) => ({
        name: labelFor(SOURCE_LABELS, name),
        value,
      }))
    : [];

  return (
    <div className="p-4 sm:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
          Whybase Dashboard
        </h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Overview of institutional knowledge health
        </p>
      </div>

      {/* Key Metrics */}
      <div className="mb-8 grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                Total Decisions
              </p>
              <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
                {stats?.total_decisions || 0}
              </p>
            </div>
            <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-blue-100 dark:bg-blue-900/40">
              <Brain className="h-6 w-6 text-blue-600 dark:text-blue-400" aria-hidden="true" />
            </div>
          </div>
          <div className="mt-4 flex items-center text-sm">
            <TrendingUp className="mr-1 h-4 w-4 text-green-600 dark:text-green-400" aria-hidden="true" />
            <span className="font-medium text-green-600 dark:text-green-400">
              Knowledge Base
            </span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                Active Decisions
              </p>
              <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
                {stats?.by_status?.active || 0}
              </p>
            </div>
            <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-green-100 dark:bg-green-900/40">
              <FileText className="h-6 w-6 text-green-600 dark:text-green-400" aria-hidden="true" />
            </div>
          </div>
          <div className="mt-4 flex items-center text-sm">
            <span className="text-slate-600 dark:text-slate-400">Currently in effect</span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                Proposed
              </p>
              <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
                {stats?.by_status?.proposed || 0}
              </p>
            </div>
            <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-amber-100 dark:bg-amber-900/40">
              <Clock className="h-6 w-6 text-amber-600 dark:text-amber-400" aria-hidden="true" />
            </div>
          </div>
          <div className="mt-4 flex items-center text-sm">
            <span className="text-slate-600 dark:text-slate-400">Awaiting approval</span>
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                Contradictions
              </p>
              <p className="mt-2 text-3xl font-bold text-slate-900 dark:text-white">
                {openContradictions}
              </p>
            </div>
            <div className="flex h-12 w-12 items-center justify-center rounded-lg bg-red-100 dark:bg-red-900/40">
              <AlertTriangle className="h-6 w-6 text-red-600 dark:text-red-400" aria-hidden="true" />
            </div>
          </div>
          <div className="mt-4 flex items-center text-sm">
            <Link
              to="/contradictions"
              className="text-blue-600 hover:underline dark:text-blue-400"
            >
              View alerts →
            </Link>
          </div>
        </div>
      </div>

      {/* Charts */}
      <div className="mb-8 grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Decisions by Type */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
            Decisions by Type
          </h3>
          {typeData.length > 0 ? (
            <ResponsiveContainer width="100%" height={250}>
              <PieChart>
                <Pie
                  data={typeData}
                  cx="50%"
                  cy="50%"
                  labelLine={false}
                  label={({ name, percent = 0 }) =>
                    `${name} ${((percent ?? 0) * 100).toFixed(0)}%`
                  }
                  outerRadius={80}
                  fill="#8884d8"
                  dataKey="value"
                >
                  {typeData.map((_entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-48 items-center justify-center text-slate-500 dark:text-slate-400">
              No decisions yet
            </div>
          )}
        </div>

        {/* Decisions by Status */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
            Decisions by Status
          </h3>
          {statusData.length > 0 ? (
            <ResponsiveContainer width="100%" height={250}>
              <BarChart data={statusData}>
                <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
                <XAxis dataKey="name" tick={AXIS_TICK} />
                <YAxis tick={AXIS_TICK} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#3B82F6" />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-48 items-center justify-center text-slate-500 dark:text-slate-400">
              No decisions yet
            </div>
          )}
        </div>

        {/* Decisions by Source */}
        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h3 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
            Sources
          </h3>
          {sourceData.length > 0 ? (
            <div className="space-y-4">
              {sourceData.map((source, index) => (
                <div key={source.name} className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div
                      className="h-3 w-3 rounded-full"
                      style={{ backgroundColor: COLORS[index % COLORS.length] }}
                    />
                    <span className="text-sm font-medium text-slate-700 dark:text-slate-300">
                      {source.name}
                    </span>
                  </div>
                  <span className="text-sm text-slate-600 dark:text-slate-400">
                    {source.value}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <div className="flex h-48 items-center justify-center text-slate-500 dark:text-slate-400">
              No sources configured
            </div>
          )}
        </div>
      </div>

      {/* System health */}
      {system && (
        <div className="mb-8 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex items-center gap-2">
            <Gauge className="h-5 w-5 text-slate-500 dark:text-slate-400" aria-hidden="true" />
            <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
              System Health
            </h3>
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                LLM status
              </p>
              <p
                className={`mt-1 text-sm font-medium ${
                  system.llm_available
                    ? 'text-green-600 dark:text-green-400'
                    : 'text-amber-600 dark:text-amber-400'
                }`}
              >
                {system.llm_available
                  ? 'Online'
                  : `Degraded${system.degraded_reason ? ` — ${system.degraded_reason}` : ''}`}
              </p>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">
                Embeddings:{' '}
                <span className="font-medium text-slate-900 dark:text-white">
                  {system.embeddings === 'openai'
                    ? 'OpenAI'
                    : 'Local (sentence-transformers)'}
                </span>
              </p>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                Prompts:{' '}
                {Object.entries(system.prompt_versions).map(([name, version]) => (
                  <span
                    key={name}
                    className="mr-2 font-mono text-xs text-slate-700 dark:text-slate-300"
                  >
                    {name}@{version}
                  </span>
                ))}
              </p>
            </div>
            <div className="rounded-lg border border-slate-200 p-4 dark:border-slate-700">
              <p className="text-sm font-medium text-slate-600 dark:text-slate-400">
                LLM token usage
              </p>
              <p className="mt-1 text-2xl font-bold text-slate-900 dark:text-white">
                {(tokenUsage?.total_tokens ?? 0).toLocaleString()}
              </p>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                tokens across {tokenUsage?.total_calls ?? 0} calls
              </p>
              {tokenUsage && Object.keys(tokenUsage.by_component).length > 0 && (
                <div className="mt-2 space-y-1">
                  {Object.entries(tokenUsage.by_component).map(([name, usage]) => (
                    <div
                      key={name}
                      className="flex justify-between text-xs text-slate-600 dark:text-slate-400"
                    >
                      <span className="font-mono">{name}</span>
                      <span>
                        {usage.total_tokens.toLocaleString()} tokens · {usage.calls} calls
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Knowledge gaps */}
      <div className="mb-8 rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-5 w-5 text-amber-500 dark:text-amber-400" aria-hidden="true" />
            <h3 className="text-lg font-semibold text-slate-900 dark:text-white">
              Knowledge Gaps
            </h3>
          </div>
          {gapData && (
            <span className="text-sm text-slate-600 dark:text-slate-400">
              {gapData.total} gap{gapData.total === 1 ? '' : 's'} in{' '}
              {gapData.decisions_scanned} decisions
            </span>
          )}
        </div>
        {gaps.length === 0 ? (
          <p className="text-sm text-slate-600 dark:text-slate-400">
            No gaps detected — decisions are well documented.
          </p>
        ) : (
          <>
            <div className="mb-4 flex flex-wrap gap-2">
              {Object.entries(gapCounts).map(([type, count]) => (
                <span
                  key={type}
                  className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700 dark:bg-slate-700 dark:text-slate-200"
                >
                  {labelFor(GAP_TYPE_LABELS, type)} · {count}
                </span>
              ))}
            </div>
            <ul className="divide-y divide-slate-200 dark:divide-slate-800">
              {gaps.slice(0, 5).map((gap) => (
                <li
                  key={`${gap.type}-${gap.decision_id}`}
                  className="flex items-center justify-between gap-4 py-2"
                >
                  <div className="min-w-0">
                    <Link
                      to={`/decisions/${encodeURIComponent(gap.decision_id)}`}
                      className="block truncate text-sm font-medium text-slate-900 hover:underline dark:text-white"
                    >
                      {gap.decision_title}
                    </Link>
                    <p className="text-xs text-slate-600 dark:text-slate-400">
                      {gap.description}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      {labelFor(GAP_TYPE_LABELS, gap.type)}
                    </span>
                    <SeverityBadge severity={gap.severity} />
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </div>

      {/* Quick Actions */}
      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <h3 className="mb-4 text-lg font-semibold text-slate-900 dark:text-white">
          Quick Actions
        </h3>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Link
            to="/ask"
            className="flex items-center gap-3 rounded-lg border border-slate-200 p-4 transition-colors hover:border-blue-300 hover:bg-blue-50 dark:border-slate-700 dark:hover:border-blue-800 dark:hover:bg-blue-950/40"
          >
            <Brain className="h-5 w-5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
            <div>
              <p className="font-medium text-slate-900 dark:text-white">Ask Knowledge</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Query your knowledge base
              </p>
            </div>
          </Link>
          <Link
            to="/decisions"
            className="flex items-center gap-3 rounded-lg border border-slate-200 p-4 transition-colors hover:border-green-300 hover:bg-green-50 dark:border-slate-700 dark:hover:border-green-800 dark:hover:bg-green-950/40"
          >
            <FileText className="h-5 w-5 text-green-600 dark:text-green-400" aria-hidden="true" />
            <div>
              <p className="font-medium text-slate-900 dark:text-white">Browse Decisions</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Explore all documented decisions
              </p>
            </div>
          </Link>
          <Link
            to="/ingestion"
            className="flex items-center gap-3 rounded-lg border border-slate-200 p-4 transition-colors hover:border-purple-300 hover:bg-purple-50 dark:border-slate-700 dark:hover:border-purple-800 dark:hover:bg-purple-950/40"
          >
            <Database className="h-5 w-5 text-purple-600 dark:text-purple-400" aria-hidden="true" />
            <div>
              <p className="font-medium text-slate-900 dark:text-white">Sync Sources</p>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Import new knowledge
              </p>
            </div>
          </Link>
        </div>
      </div>
    </div>
  );
}
