import { Database, CheckCircle, XCircle, RefreshCw } from 'lucide-react';
import { useSources } from '../hooks/useApi';

export default function Sources() {
  const { data, loading, error, sync } = useSources();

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

  if (error) {
    return (
      <div className="p-8">
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <p className="text-red-800">Error loading sources: {error}</p>
        </div>
      </div>
    );
  }

  const sources = data?.sources || [];

  const handleSync = async (name: string) => {
    try {
      await sync(name);
      alert(`Sync started for ${name}`);
    } catch (err) {
      alert(`Failed to sync ${name}`);
    }
  };

  return (
    <div className="p-8 max-w-4xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Data Sources</h1>
        <p className="text-slate-600 mt-1">
          Connected knowledge sources and their status
        </p>
      </div>

      <div className="space-y-4">
        {sources.map((source: any) => (
          <div
            key={source.name}
            className="bg-white rounded-xl shadow-sm border border-slate-200 p-6"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-4">
                <div className={`w-12 h-12 rounded-lg flex items-center justify-center ${
                  source.connected 
                    ? 'bg-green-100' 
                    : 'bg-slate-100'
                }`}>
                  <Database className={`w-6 h-6 ${
                    source.connected ? 'text-green-600' : 'text-slate-400'
                  }`} />
                </div>
                <div>
                  <h3 className="font-semibold text-slate-900">{source.name}</h3>
                  <div className="flex items-center gap-2 mt-1">
                    {source.connected ? (
                      <span className="inline-flex items-center text-sm text-green-600">
                        <CheckCircle className="w-4 h-4 mr-1" />
                        Connected
                      </span>
                    ) : (
                      <span className="inline-flex items-center text-sm text-slate-500">
                        <XCircle className="w-4 h-4 mr-1" />
                        Not configured
                      </span>
                    )}
                    <span className="text-sm text-slate-500">•</span>
                    <span className="text-sm text-slate-500 capitalize">{source.status.replace('_', ' ')}</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-6">
                <div className="text-right">
                  <p className="text-2xl font-bold text-slate-900">{source.items_indexed || 0}</p>
                  <p className="text-xs text-slate-500">Items Indexed</p>
                </div>
                
                <button
                  onClick={() => handleSync(source.name)}
                  disabled={!source.connected}
                  className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-slate-300 disabled:cursor-not-allowed flex items-center gap-2 transition-colors"
                >
                  <RefreshCw className="w-4 h-4" />
                  Sync
                </button>
              </div>
            </div>

            {source.errors && source.errors.length > 0 && (
              <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded">
                <p className="text-sm text-red-800 font-medium mb-1">Errors:</p>
                <ul className="text-sm text-red-700 list-disc list-inside">
                  {source.errors.map((err: string, i: number) => (
                    <li key={i}>{err}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Help Section */}
      <div className="mt-8 bg-blue-50 border border-blue-200 rounded-xl p-6">
        <h3 className="font-semibold text-blue-900 mb-2">Need help connecting sources?</h3>
        <p className="text-sm text-blue-800 mb-4">
          Configure your data sources by setting up the appropriate environment variables.
        </p>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="bg-white p-4 rounded border border-blue-100">
            <p className="font-medium text-slate-900 mb-1">Slack</p>
            <p className="text-xs text-slate-600">Set SLACK_BOT_TOKEN and SLACK_CHANNELS</p>
          </div>
          <div className="bg-white p-4 rounded border border-blue-100">
            <p className="font-medium text-slate-900 mb-1">Google Docs</p>
            <p className="text-xs text-slate-600">Set GOOGLE_CREDENTIALS_PATH</p>
          </div>
          <div className="bg-white p-4 rounded border border-blue-100">
            <p className="font-medium text-slate-900 mb-1">Meeting Transcripts</p>
            <p className="text-xs text-slate-600">Add transcript files to transcripts/</p>
          </div>
        </div>
      </div>
    </div>
  );
}
