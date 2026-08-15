import { useParams, Link } from 'react-router-dom';
import { ArrowLeft, FileText, Calendar, User, Tag, CheckCircle, Clock, AlertTriangle } from 'lucide-react';
import { useDecision, useRelatedDecisions } from '../hooks/useApi';

export default function DecisionDetail() {
  const { id } = useParams<{ id: string }>();
  const { data: decision, loading, error } = useDecision(id || '');
  const { data: relatedData } = useRelatedDecisions(id || '', 5);

  if (loading) {
    return (
      <div className="p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 bg-slate-200 rounded w-1/3"></div>
          <div className="h-32 bg-slate-200 rounded"></div>
        </div>
      </div>
    );
  }

  if (error || !decision) {
    return (
      <div className="p-8">
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <p className="text-red-800">Error loading decision: {error || 'Not found'}</p>
          <Link to="/decisions" className="text-blue-600 hover:underline mt-2 inline-block">
            ← Back to decisions
          </Link>
        </div>
      </div>
    );
  }

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'bg-green-100 text-green-800 border-green-200';
      case 'under_review': return 'bg-yellow-100 text-yellow-800 border-yellow-200';
      case 'superseded': return 'bg-slate-100 text-slate-800 border-slate-200';
      case 'archived': return 'bg-slate-100 text-slate-600 border-slate-200';
      default: return 'bg-slate-100 text-slate-800 border-slate-200';
    }
  };

  const getTypeColor = (type: string) => {
    switch (type) {
      case 'TECHNICAL': return 'bg-blue-100 text-blue-800';
      case 'STRATEGIC': return 'bg-purple-100 text-purple-800';
      case 'PROCESS': return 'bg-orange-100 text-orange-800';
      case 'HIRING': return 'bg-pink-100 text-pink-800';
      case 'PRODUCT': return 'bg-indigo-100 text-indigo-800';
      default: return 'bg-slate-100 text-slate-800';
    }
  };

  const related = relatedData?.related || [];

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <Link to="/decisions" className="inline-flex items-center gap-2 text-slate-600 hover:text-slate-900 mb-6">
        <ArrowLeft className="w-4 h-4" />
        Back to decisions
      </Link>

      {/* Header */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6 mb-6">
        <div className="flex items-start justify-between gap-4 mb-4">
          <div>
            <div className="flex items-center gap-2 mb-3">
              <span className={`inline-flex px-3 py-1 rounded-full text-sm font-medium ${getTypeColor(decision.decision_type)}`}>
                {decision.decision_type}
              </span>
              <span className={`inline-flex px-3 py-1 rounded-full text-sm font-medium border ${getStatusColor(decision.status)}`}>
                {decision.status === 'active' && <CheckCircle className="w-3 h-3 mr-1" />}
                {decision.status === 'under_review' && <Clock className="w-3 h-3 mr-1" />}
                {decision.status.replace('_', ' ')}
              </span>
            </div>
            <h1 className="text-2xl font-bold text-slate-900">{decision.title}</h1>
          </div>
          {decision.confidence_score !== undefined && (
            <div className="text-right">
              <span className="text-xs text-slate-500">Confidence</span>
              <p className={`text-xl font-bold ${
                decision.confidence_score > 0.8 ? 'text-green-600' :
                decision.confidence_score > 0.5 ? 'text-yellow-600' : 'text-red-600'
              }`}>
                {(decision.confidence_score * 100).toFixed(0)}%
              </p>
            </div>
          )}
        </div>

        <p className="text-lg text-slate-700 mb-4">{decision.description}</p>

        <div className="flex flex-wrap gap-4 text-sm text-slate-600 pt-4 border-t">
          {decision.decision_makers && decision.decision_makers.length > 0 && (
            <div className="flex items-center gap-2">
              <User className="w-4 h-4" />
              <span>{decision.decision_makers.join(', ')}</span>
            </div>
          )}
          {decision.created_at && (
            <div className="flex items-center gap-2">
              <Calendar className="w-4 h-4" />
              <span>{new Date(decision.created_at).toLocaleDateString()}</span>
            </div>
          )}
          {decision.source_type && (
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4" />
              <span>{decision.source_type}</span>
            </div>
          )}
        </div>
      </div>

      {/* Main Content */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column - Details */}
        <div className="lg:col-span-2 space-y-6">
          {/* Rationale */}
          {decision.rationale && (
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
              <h2 className="text-lg font-semibold text-slate-900 mb-3">Rationale</h2>
              <p className="text-slate-700 leading-relaxed">{decision.rationale}</p>
            </div>
          )}

          {/* Context */}
          {decision.context && (
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
              <h2 className="text-lg font-semibold text-slate-900 mb-3">Context</h2>
              <p className="text-slate-700 leading-relaxed">{decision.context}</p>
            </div>
          )}

          {/* Tags */}
          {decision.tags && decision.tags.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
              <h2 className="text-lg font-semibold text-slate-900 mb-3">Tags</h2>
              <div className="flex flex-wrap gap-2">
                {decision.tags.map((tag: string, i: number) => (
                  <span
                    key={i}
                    className="inline-flex items-center px-3 py-1 bg-slate-100 text-slate-700 text-sm rounded-full"
                  >
                    <Tag className="w-3 h-3 mr-1" />
                    {tag}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Source Document */}
          {decision.document && (
            <div className="bg-slate-50 rounded-xl border border-slate-200 p-6">
              <h2 className="text-lg font-semibold text-slate-900 mb-3">Source Evidence</h2>
              <pre className="text-sm text-slate-700 whitespace-pre-wrap bg-white p-4 rounded border overflow-auto max-h-64">
                {decision.document}
              </pre>
            </div>
          )}
        </div>

        {/* Right Column - Related */}
        <div className="space-y-6">
          {related.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
              <h2 className="text-lg font-semibold text-slate-900 mb-4">Related Decisions</h2>
              <div className="space-y-3">
                {related.map((rel: any) => (
                  <Link
                    key={rel.id}
                    to={`/decisions/${rel.id}`}
                    className="block p-3 bg-slate-50 rounded-lg hover:bg-slate-100 transition-colors"
                  >
                    <p className="text-sm font-medium text-slate-900 line-clamp-2">
                      {rel.metadata?.title || 'Untitled'}
                    </p>
                    {rel.similarity && (
                      <p className="text-xs text-slate-500 mt-1">
                        {(rel.similarity * 100).toFixed(0)}% similar
                      </p>
                    )}
                  </Link>
                ))}
              </div>
            </div>
          )}

          {/* Metadata Summary */}
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <h2 className="text-lg font-semibold text-slate-900 mb-4">Summary</h2>
            <dl className="space-y-3 text-sm">
              <div>
                <dt className="text-slate-500">ID</dt>
                <dd className="font-mono text-slate-900">{decision.id}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Type</dt>
                <dd className="text-slate-900">{decision.decision_type}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Status</dt>
                <dd className="text-slate-900 capitalize">{decision.status.replace('_', ' ')}</dd>
              </div>
              {decision.source_type && (
                <div>
                  <dt className="text-slate-500">Source</dt>
                  <dd className="text-slate-900">{decision.source_type}</dd>
                </div>
              )}
            </dl>
          </div>
        </div>
      </div>
    </div>
  );
}
