import { useState } from 'react';
import { Download, Play, Clock, CheckCircle, AlertCircle, Database, FileText, MessageSquare } from 'lucide-react';
import { useIngestionStatus, useSources } from '../hooks/useApi';

export default function Ingestion() {
  const { data, loading } = useIngestionStatus();
  const { sync } = useSources();
  const [syncing, setSyncing] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 bg-slate-200 rounded w-1/4"></div>
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-24 bg-slate-200 rounded"></div>
          ))}
        </div>
      </div>
    );
  }

  const isRunning = data?.running;
  const lastSuccess = data?.last_success ? new Date(data.last_success * 1000).toLocaleString() : 'Never';
  const itemsProcessed = data?.items_processed || 0;
  const errors = data?.errors || [];

  const sources = [
    { name: 'Slack', type: 'slack', icon: MessageSquare },
    { name: 'Google Docs', type: 'gdocs', icon: FileText },
    { name: 'Meeting Transcripts', type: 'transcripts', icon: Database },
  ];

  const handleSync = async (sourceType: string) => {
    setSyncing(sourceType);
    try {
      await sync(sourceType);
    } finally {
      setSyncing(null);
    }
  };

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Data Ingestion</h1>
        <p className="text-slate-600 mt-1">
          Sync and process knowledge from your connected sources
        </p>
      </div>

      {/* Status Overview */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <Clock className={`w-8 h-8 ${isRunning ? 'text-blue-600 animate-pulse' : 'text-slate-400'}`} />
            <div>
              <p className="text-sm text-slate-600">Status</p>
              <p className="font-semibold text-slate-900">{isRunning ? 'Running' : 'Idle'}</p>
            </div>
          </div>
        </div>
        
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <CheckCircle className="w-8 h-8 text-green-600" />
            <div>
              <p className="text-sm text-slate-600">Last Success</p>
              <p className="font-semibold text-slate-900 text-sm truncate">{lastSuccess}</p>
            </div>
          </div>
        </div>
        
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <Download className="w-8 h-8 text-purple-600" />
            <div>
              <p className="text-sm text-slate-600">Items Processed</p>
              <p className="font-semibold text-slate-900">{itemsProcessed}</p>
            </div>
          </div>
        </div>
        
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <AlertCircle className={`w-8 h-8 ${errors.length > 0 ? 'text-red-600' : 'text-slate-400'}`} />
            <div>
              <p className="text-sm text-slate-600">Errors</p>
              <p className="font-semibold text-slate-900">{errors.length}</p>
            </div>
          </div>
        </div>
      </div>

      {/* Sync Buttons */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 mb-8">
        <h2 className="text-lg font-semibold text-slate-900 mb-4">Sync Sources</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {sources.map((source) => (
            <button
              key={source.name}
              onClick={() => handleSync(source.type)}
              disabled={syncing !== null}
              className="flex items-center gap-3 p-4 border border-slate-200 rounded-lg hover:border-blue-300 hover:bg-blue-50 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <source.icon className={`w-6 h-6 ${syncing === source.type ? 'text-blue-600 animate-pulse' : 'text-slate-400'}`} />
              <div className="text-left">
                <p className="font-medium text-slate-900">{source.name}</p>
                <p className="text-xs text-slate-500">{syncing === source.type ? 'Syncing...' : 'Click to sync'}</p>
              </div>
              {syncing === source.type ? (
                <Clock className="w-5 h-5 text-blue-600 ml-auto animate-spin" />
              ) : (
                <Play className="w-5 h-5 text-blue-600 ml-auto" />
              )}
            </button>
          ))}
        </div>
      </div>

      {/* Errors */}
      {errors.length > 0 && (
        <div className="bg-red-50 border border-red-200 rounded-xl p-6">
          <h2 className="text-lg font-semibold text-red-900 mb-3">Recent Errors</h2>
          <ul className="space-y-2">
            {errors.map((err: string, i: number) => (
              <li key={i} className="flex items-start gap-2 text-sm text-red-800">
                <AlertCircle className="w-4 h-4 flex-shrink-0 mt-0.5" />
                {err}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Info */}
      <div className="mt-8 bg-slate-50 border border-slate-200 rounded-xl p-6">
        <h2 className="text-lg font-semibold text-slate-900 mb-3">How Ingestion Works</h2>
        <ol className="space-y-3 text-sm text-slate-700">
          <li className="flex items-start gap-2">
            <span className="flex-shrink-0 w-6 h-6 bg-slate-200 rounded-full flex items-center justify-center text-xs font-medium">1</span>
            <div>
              <p className="font-medium">Connect your data sources</p>
              <p className="text-slate-600">Configure Slack, Google Docs, or add meeting transcripts</p>
            </div>
          </li>
          <li className="flex items-start gap-2">
            <span className="flex-shrink-0 w-6 h-6 bg-slate-200 rounded-full flex items-center justify-center text-xs font-medium">2</span>
            <div>
              <p className="font-medium">Trigger ingestion</p>
              <p className="text-slate-600">Click sync on any source to fetch new content</p>
            </div>
          </li>
          <li className="flex items-start gap-2">
            <span className="flex-shrink-0 w-6 h-6 bg-slate-200 rounded-full flex items-center justify-center text-xs font-medium">3</span>
            <div>
              <p className="font-medium">Extract decisions</p>
              <p className="text-slate-600">AI automatically identifies and extracts organizational decisions</p>
            </div>
          </li>
          <li className="flex items-start gap-2">
            <span className="flex-shrink-0 w-6 h-6 bg-slate-200 rounded-full flex items-center justify-center text-xs font-medium">4</span>
            <div>
              <p className="font-medium">Query your knowledge</p>
              <p className="text-slate-600">Ask questions and get answers backed by historical decisions</p>
            </div>
          </li>
        </ol>
      </div>
    </div>
  );
}
