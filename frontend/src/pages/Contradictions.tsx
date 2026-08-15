import { useState } from 'react';
import { AlertTriangle, CheckCircle, XCircle, Shield, Clock } from 'lucide-react';
import { useContradictions } from '../hooks/useApi';

export default function Contradictions() {
  const { data, loading, error, check } = useContradictions();
  const [checking, setChecking] = useState(false);

  const handleCheck = async () => {
    setChecking(true);
    try {
      await check();
    } finally {
      setChecking(false);
    }
  };

  // Mock contradictions for demo (backend integration pending)
  const mockContradictions = [];

  const contradictions = data?.contradictions || mockContradictions;

  const getSeverityColor = (severity: string) => {
    switch (severity) {
      case 'critical': return 'bg-red-100 text-red-800 border-red-200';
      case 'high': return 'bg-orange-100 text-orange-800 border-orange-200';
      case 'medium': return 'bg-yellow-100 text-yellow-800 border-yellow-200';
      case 'low': return 'bg-blue-100 text-blue-800 border-blue-200';
      default: return 'bg-slate-100 text-slate-800 border-slate-200';
    }
  };

  if (loading) {
    return (
      <div className="p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 bg-slate-200 rounded w-1/4"></div>
          {[...Array(3)].map((_, i) => (
            <div key={i} className="h-32 bg-slate-200 rounded"></div>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Contradictions</h1>
            <p className="text-slate-600 mt-1">
              Detect and resolve conflicting decisions
            </p>
          </div>
          <button
            onClick={handleCheck}
            disabled={checking}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-slate-400 flex items-center gap-2 transition-colors"
          >
            {checking ? (
              <>
                <Clock className="w-4 h-4 animate-spin" />
                Checking...
              </>
            ) : (
              <>
                <Shield className="w-4 h-4" />
                Run Check
              </>
            )}
          </button>
        </div>
      </div>

      {/* Summary */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <AlertTriangle className="w-8 h-8 text-red-600" />
            <div>
              <p className="text-2xl font-bold text-slate-900">{contradictions.length}</p>
              <p className="text-sm text-slate-600">Active Conflicts</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <CheckCircle className="w-8 h-8 text-green-600" />
            <div>
              <p className="text-2xl font-bold text-slate-900">0</p>
              <p className="text-sm text-slate-600">Resolved</p>
            </div>
          </div>
        </div>
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <div className="flex items-center gap-3">
            <Shield className="w-8 h-8 text-blue-600" />
            <div>
              <p className="text-2xl font-bold text-slate-900">{checking ? '...' : 'Ready'}</p>
              <p className="text-sm text-slate-600">Detection Status</p>
            </div>
          </div>
        </div>
      </div>

      {/* Contradictions List */}
      {contradictions.length === 0 ? (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-12 text-center">
          <CheckCircle className="w-12 h-12 text-green-600 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-slate-900 mb-2">No contradictions detected</h3>
          <p className="text-slate-600 mb-4">
            Your knowledge base appears consistent. Run a check to verify.
          </p>
          <button
            onClick={handleCheck}
            disabled={checking}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-slate-400 inline-flex items-center gap-2"
          >
            <Shield className="w-4 h-4" />
            {checking ? 'Checking...' : 'Run Detection Now'}
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {contradictions.map((c: any) => (
            <div
              key={c.id}
              className={`bg-white rounded-xl shadow-sm border-l-4 p-6 ${getSeverityColor(c.severity)}`}
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-3">
                    <AlertTriangle className="w-5 h-5" />
                    <span className="font-semibold capitalize">{c.severity} Severity Conflict</span>
                    <span className="px-2 py-0.5 bg-white/50 rounded text-xs">
                      {c.conflict_type}
                    </span>
                  </div>
                  
                  <p className="text-slate-800 mb-4">{c.conflict_description}</p>
                  
                  <div className="grid grid-cols-2 gap-4">
                    <div className="bg-red-50 p-3 rounded">
                      <p className="text-xs text-red-600 font-medium mb-1">Previous Decision</p>
                      <p className="text-sm text-red-900">{c.decision_1_title || c.decision_1_id}</p>
                    </div>
                    <div className="bg-orange-50 p-3 rounded">
                      <p className="text-xs text-orange-600 font-medium mb-1">New Decision</p>
                      <p className="text-sm text-orange-900">{c.decision_2_title || c.decision_2_id}</p>
                    </div>
                  </div>
                </div>
                
                <div className="flex flex-col gap-2">
                  <button className="px-3 py-1.5 bg-green-600 text-white text-sm rounded hover:bg-green-700">
                    Mark Intentional
                  </button>
                  <button className="px-3 py-1.5 bg-slate-200 text-slate-700 text-sm rounded hover:bg-slate-300">
                    Dismiss
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
