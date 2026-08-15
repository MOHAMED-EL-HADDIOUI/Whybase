import { useState } from 'react';
import { Brain, Search, Send, Clock, FileText, CheckCircle, AlertCircle } from 'lucide-react';
import { useQuery } from '../hooks/useApi';

export default function AskKnowledge() {
  const [question, setQuestion] = useState('');
  const { data: result, loading, error, query } = useQuery();
  const [history, setHistory] = useState<{ question: string; timestamp: Date }[]>([]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;

    try {
      await query(question);
      setHistory(prev => [...prev, { question, timestamp: new Date() }]);
    } catch (err) {
      console.error('Query failed:', err);
    }
  };

  const suggestedQuestions = [
    "Why did we choose AWS over GCP?",
    "Who decided to migrate to Kubernetes?",
    "What changed about our authentication architecture?",
    "Are there decisions that contradict our current stack?",
  ];

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Ask Knowledge</h1>
        <p className="text-slate-600 mt-1">
          Query your institutional knowledge base with natural language questions
        </p>
      </div>

      {/* Search Box */}
      <form onSubmit={handleSubmit} className="mb-8">
        <div className="relative">
          <div className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask anything about past decisions..."
              className="flex-1 px-4 py-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none"
              disabled={loading}
            />
            <button
              type="submit"
              disabled={loading || !question.trim()}
              className="px-6 py-3 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:bg-slate-400 disabled:cursor-not-allowed flex items-center gap-2 transition-colors"
            >
              {loading ? (
                <Clock className="w-5 h-5 animate-spin" />
              ) : (
                <>
                  <Send className="w-5 h-5" />
                  <span>Ask</span>
                </>
              )}
            </button>
          </div>
        </div>
      </form>

      {/* Suggested Questions */}
      {!result && !loading && (
        <div className="mb-8">
          <h3 className="text-sm font-semibold text-slate-700 mb-3">Suggested Questions</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {suggestedQuestions.map((q, i) => (
              <button
                key={i}
                onClick={() => setQuestion(q)}
                className="text-left p-3 bg-white border border-slate-200 rounded-lg hover:border-blue-300 hover:bg-blue-50 transition-colors text-sm text-slate-700"
              >
                <Search className="w-4 h-4 inline mr-2 text-slate-400" />
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Error State */}
      {error && (
        <div className="mb-8 p-4 bg-red-50 border border-red-200 rounded-lg flex items-start gap-3">
          <AlertCircle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
          <div>
            <p className="font-medium text-red-800">Query Failed</p>
            <p className="text-sm text-red-700">{error}</p>
          </div>
        </div>
      )}

      {/* Results */}
      {result && (
        <div className="space-y-6">
          {/* Answer */}
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex items-center gap-2 mb-4">
              <Brain className="w-5 h-5 text-blue-600" />
              <h3 className="font-semibold text-slate-900">Answer</h3>
            </div>
            <p className="text-slate-700 leading-relaxed whitespace-pre-wrap">
              {result.answer || "No answer found. Try rephrasing your question."}
            </p>
            
            {result.confidence !== undefined && (
              <div className="mt-4 flex items-center gap-2">
                <span className="text-sm text-slate-600">Confidence:</span>
                <div className="flex items-center gap-2">
                  <div className="w-32 h-2 bg-slate-200 rounded-full overflow-hidden">
                    <div 
                      className={`h-full ${
                        result.confidence > 0.8 ? 'bg-green-500' :
                        result.confidence > 0.5 ? 'bg-yellow-500' : 'bg-red-500'
                      }`}
                      style={{ width: `${result.confidence * 100}%` }}
                    />
                  </div>
                  <span className="text-sm font-medium">
                    {(result.confidence * 100).toFixed(0)}%
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Sources */}
          {result.sources && result.sources.length > 0 && (
            <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
              <div className="flex items-center gap-2 mb-4">
                <FileText className="w-5 h-5 text-green-600" />
                <h3 className="font-semibold text-slate-900">
                  Evidence ({result.sources.length})
                </h3>
              </div>
              <div className="space-y-3">
                {result.sources.map((source: any, index: number) => (
                  <div
                    key={index}
                    className="p-4 bg-slate-50 rounded-lg border border-slate-200"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="flex-1">
                        <h4 className="font-medium text-slate-900 mb-1">
                          {source.metadata?.title || 'Untitled Decision'}
                        </h4>
                        <p className="text-sm text-slate-600 mb-2">
                          {source.metadata?.description?.slice(0, 150)}
                          {source.metadata?.description && source.metadata.description.length > 150 ? '...' : ''}
                        </p>
                        {source.metadata?.rationale && (
                          <p className="text-sm text-slate-700">
                            <span className="font-medium">Rationale:</span> {source.metadata.rationale}
                          </p>
                        )}
                        <div className="flex flex-wrap gap-2 mt-2">
                          {source.metadata?.decision_makers && (
                            <span className="inline-flex items-center px-2 py-1 bg-blue-100 text-blue-700 text-xs rounded">
                              By: {source.metadata.decision_makers}
                            </span>
                          )}
                          {source.metadata?.source_type && (
                            <span className="inline-flex items-center px-2 py-1 bg-slate-200 text-slate-700 text-xs rounded">
                              {source.metadata.source_type}
                            </span>
                          )}
                          {source.metadata?.created_at && (
                            <span className="inline-flex items-center px-2 py-1 bg-slate-200 text-slate-700 text-xs rounded">
                              {new Date(source.metadata.created_at).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </div>
                      {source.similarity && (
                        <div className="text-right">
                          <span className="text-xs text-slate-500">Similarity</span>
                          <p className="text-lg font-bold text-blue-600">
                            {(source.similarity * 100).toFixed(0)}%
                          </p>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Reasoning */}
          {result.reasoning && (
            <div className="bg-amber-50 rounded-xl border border-amber-200 p-6">
              <div className="flex items-center gap-2 mb-3">
                <CheckCircle className="w-5 h-5 text-amber-600" />
                <h3 className="font-semibold text-amber-900">How this was determined</h3>
              </div>
              <p className="text-sm text-amber-800 leading-relaxed">
                {result.reasoning}
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
