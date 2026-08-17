// Ask Knowledge (AI-13: answer feedback loop; AI-15: degraded-mode banner;
// UX-13: suggestions derived from real data; UX-14: dark mode).

import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertCircle,
  AlertTriangle,
  Brain,
  Clock,
  FileText,
  Info,
  Search,
  Send,
  Star,
} from 'lucide-react';
import { useDecisions, useQuery, useSystemStatus } from '../hooks/useApi';
import { useToast } from '../components/Toast';
import { SourceBadge, StatusBadge } from '../components/badges';
import { submitFeedback } from '../api/client';
import type { Decision } from '../types';

const FALLBACK_SUGGESTIONS = [
  'What are our most important technical decisions?',
  'Why did we make our latest architectural choice?',
  'Which decisions are currently active?',
  'What changed recently in our strategy?',
];

export default function AskKnowledge() {
  const [question, setQuestion] = useState('');
  const { data: result, loading, error, query } = useQuery();
  const { showToast } = useToast();

  // AI-15: surface backend degradation (no LLM key, local embeddings, …).
  const { data: system } = useSystemStatus();

  // UX-13: suggestions built from the newest decisions instead of hard-coded
  // questions that promise data the store may not have.
  const { data: recent } = useDecisions(4);
  const suggestedQuestions = useMemo(() => {
    const fromData = (recent?.decisions || [])
      .map((d) => `Why did we decide: "${d.title}"?`)
      .slice(0, 4);
    return fromData.length > 0 ? fromData : FALLBACK_SUGGESTIONS;
  }, [recent]);

  // AI-13: feedback state for the latest answer.
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState('');
  const [feedbackState, setFeedbackState] = useState<'idle' | 'submitting' | 'done'>('idle');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    // Reset feedback for the new question; errors are rendered via `error`.
    setRating(0);
    setComment('');
    setFeedbackState('idle');
    try {
      await query(question);
    } catch {
      // useQuery already records the error message for display.
    }
  };

  const handleSubmitFeedback = async () => {
    if (!result || rating === 0) return;
    setFeedbackState('submitting');
    try {
      await submitFeedback({
        question: result.question || question,
        answer: result.answer,
        rating,
        comment: comment.trim() || undefined,
      });
      setFeedbackState('done');
      showToast('Thanks — feedback recorded', 'success');
    } catch (err) {
      showToast(
        `Failed to send feedback: ${err instanceof Error ? err.message : err}`,
        'error'
      );
      setFeedbackState('idle');
    }
  };

  return (
    <div className="mx-auto max-w-5xl p-4 sm:p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Ask Knowledge</h1>
        <p className="mt-1 text-slate-600 dark:text-slate-400">
          Query your institutional knowledge base with natural language questions
        </p>
      </div>

      {/* AI-15: backend is in degraded mode (no LLM key, etc.) */}
      {system && !system.llm_available && (
        <div className="mb-6 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/50">
          <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />
          <div className="text-sm text-amber-800 dark:text-amber-200">
            <p className="font-medium">Running in degraded mode</p>
            <p>
              {system.degraded_reason || 'The LLM backend is unavailable.'} Answers fall
              back to formatted search results instead of synthesized reasoning.
            </p>
          </div>
        </div>
      )}

      {/* Search Box */}
      <form onSubmit={handleSubmit} className="mb-8">
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask anything about past decisions…"
            aria-label="Ask a question"
            className="flex-1 rounded-lg border border-slate-300 bg-white px-4 py-3 text-slate-900 outline-none focus:border-transparent focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="flex items-center justify-center gap-2 rounded-lg bg-blue-600 px-6 py-3 text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-400"
          >
            {loading ? (
              <Clock className="h-5 w-5 animate-spin" aria-hidden="true" />
            ) : (
              <>
                <Send className="h-5 w-5" aria-hidden="true" />
                <span>Ask</span>
              </>
            )}
          </button>
        </div>
      </form>

      {/* Suggested Questions */}
      {!result && !loading && (
        <div className="mb-8">
          <h3 className="mb-3 text-sm font-semibold text-slate-700 dark:text-slate-300">
            Suggested Questions
          </h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {suggestedQuestions.map((q, i) => (
              <button
                key={i}
                type="button"
                onClick={() => setQuestion(q)}
                className="rounded-lg border border-slate-200 bg-white p-3 text-left text-sm text-slate-700 transition-colors hover:border-blue-300 hover:bg-blue-50 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-blue-800 dark:hover:bg-blue-950/40"
              >
                <Search className="mr-2 inline h-4 w-4 text-slate-400" aria-hidden="true" />
                {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Error State */}
      {error && (
        <div className="mb-8 flex items-start gap-3 rounded-lg border border-red-200 bg-red-50 p-4 dark:border-red-800 dark:bg-red-950">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-red-600 dark:text-red-400" aria-hidden="true" />
          <div>
            <p className="font-medium text-red-800 dark:text-red-200">Query Failed</p>
            <p className="text-sm text-red-700 dark:text-red-300">{error}</p>
          </div>
        </div>
      )}

      {/* Results */}
      {result && (
        <div className="space-y-6">
          {/* Per-answer degradation note (AI-15) */}
          {result.degraded && (
            <div className="flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 dark:border-amber-800 dark:bg-amber-950/50">
              <Info className="mt-0.5 h-5 w-5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />
              <p className="text-sm text-amber-800 dark:text-amber-200">
                {result.degraded_reason ||
                  'This answer was produced without the LLM (search-result fallback).'}
              </p>
            </div>
          )}

          {/* Answer */}
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            <div className="mb-4 flex items-center gap-2">
              <Brain className="h-5 w-5 text-blue-600 dark:text-blue-400" aria-hidden="true" />
              <h3 className="font-semibold text-slate-900 dark:text-white">Answer</h3>
              {result.llm_synthesized && (
                <span className="rounded-full bg-blue-100 px-2 py-0.5 text-xs text-blue-700 dark:bg-blue-900/40 dark:text-blue-300">
                  LLM-synthesized
                </span>
              )}
            </div>
            <p className="whitespace-pre-wrap leading-relaxed text-slate-700 dark:text-slate-300">
              {result.answer || 'No answer found. Try rephrasing your question.'}
            </p>

            {result.confidence !== undefined && (
              <div className="mt-4 flex flex-wrap items-center gap-2">
                <span className="text-sm text-slate-600 dark:text-slate-400">Confidence:</span>
                <div className="h-2 w-32 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                  <div
                    className={`h-full ${
                      result.confidence > 0.8
                        ? 'bg-green-500'
                        : result.confidence > 0.5
                          ? 'bg-yellow-500'
                          : 'bg-red-500'
                    }`}
                    style={{ width: `${Math.min(100, result.confidence * 100)}%` }}
                  />
                </div>
                <span className="text-sm font-medium text-slate-900 dark:text-white">
                  {(result.confidence * 100).toFixed(0)}%
                </span>
              </div>
            )}
          </div>

          {/* Sources */}
          {result.sources && result.sources.length > 0 && (
            <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
              <div className="mb-4 flex items-center gap-2">
                <FileText className="h-5 w-5 text-green-600 dark:text-green-400" aria-hidden="true" />
                <h3 className="font-semibold text-slate-900 dark:text-white">
                  Evidence ({result.sources.length})
                </h3>
              </div>
              <div className="space-y-3">
                {result.sources.map((source: Decision) => (
                  <div
                    key={source.id}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800/60"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div className="min-w-0 flex-1">
                        <h4 className="mb-1 font-medium text-slate-900 dark:text-white">
                          <Link
                            to={`/decisions/${source.id}`}
                            className="hover:text-blue-600 hover:underline dark:hover:text-blue-400"
                          >
                            {source.title || 'Untitled Decision'}
                          </Link>
                        </h4>
                        {source.description && (
                          <p className="mb-2 text-sm text-slate-600 dark:text-slate-400">
                            {source.description.slice(0, 150)}
                            {source.description.length > 150 ? '…' : ''}
                          </p>
                        )}
                        {source.rationale && (
                          <p className="text-sm text-slate-700 dark:text-slate-300">
                            <span className="font-medium">Rationale:</span> {source.rationale}
                          </p>
                        )}
                        <div className="mt-2 flex flex-wrap items-center gap-2">
                          <StatusBadge status={source.status} />
                          {source.source_type && <SourceBadge source={source.source_type} />}
                          {source.decision_makers && source.decision_makers.length > 0 && (
                            <span className="inline-flex items-center rounded bg-blue-100 px-2 py-1 text-xs text-blue-700 dark:bg-blue-900/40 dark:text-blue-300">
                              By: {source.decision_makers.join(', ')}
                            </span>
                          )}
                          {source.created_at && (
                            <span className="inline-flex items-center rounded bg-slate-200 px-2 py-1 text-xs text-slate-700 dark:bg-slate-700 dark:text-slate-300">
                              {new Date(source.created_at).toLocaleDateString()}
                            </span>
                          )}
                        </div>
                      </div>
                      {source.similarity !== undefined && (
                        <div className="text-right">
                          <span className="text-xs text-slate-500 dark:text-slate-400">
                            Similarity
                          </span>
                          <p className="text-lg font-bold text-blue-600 dark:text-blue-400">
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
            <div className="rounded-xl border border-amber-200 bg-amber-50 p-6 dark:border-amber-800 dark:bg-amber-950/40">
              <h3 className="mb-3 font-semibold text-amber-900 dark:text-amber-200">
                How this was determined
              </h3>
              <p className="text-sm leading-relaxed text-amber-800 dark:text-amber-300">
                {result.reasoning}
              </p>
            </div>
          )}

          {/* Feedback (AI-13) */}
          <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
            {feedbackState === 'done' ? (
              <p className="text-sm text-slate-600 dark:text-slate-400">
                Thank you — your feedback helps improve answer quality.
              </p>
            ) : (
              <>
                <h3 className="mb-3 font-semibold text-slate-900 dark:text-white">
                  Was this answer helpful?
                </h3>
                <div className="mb-3 flex items-center gap-1" role="radiogroup" aria-label="Rate this answer from 1 to 5 stars">
                  {[1, 2, 3, 4, 5].map((value) => (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={rating === value}
                      aria-label={`${value} star${value > 1 ? 's' : ''}`}
                      onClick={() => setRating(value)}
                      className="rounded p-1 focus:outline-none focus:ring-2 focus:ring-blue-500"
                    >
                      <Star
                        className={`h-6 w-6 ${
                          value <= rating
                            ? 'fill-yellow-400 text-yellow-400'
                            : 'text-slate-300 dark:text-slate-600'
                        }`}
                        aria-hidden="true"
                      />
                    </button>
                  ))}
                </div>
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={comment}
                    onChange={(e) => setComment(e.target.value)}
                    placeholder="Optional comment — what was missing or wrong?"
                    aria-label="Feedback comment"
                    className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:ring-2 focus:ring-blue-500 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
                  />
                  <button
                    type="button"
                    onClick={handleSubmitFeedback}
                    disabled={rating === 0 || feedbackState === 'submitting'}
                    className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white transition-colors hover:bg-blue-700 disabled:bg-slate-400"
                  >
                    {feedbackState === 'submitting' ? 'Sending…' : 'Submit feedback'}
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
