import { useState } from 'react';
import { Calendar, Clock, FileText, AlertTriangle, TrendingUp } from 'lucide-react';
import { useDecisions } from '../hooks/useApi';

export default function Timeline() {
  const { data, loading, error } = useDecisions(100);
  const [groupBy, setGroupBy] = useState<'year' | 'quarter' | 'month'>('year');

  if (loading) {
    return (
      <div className="p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 bg-slate-200 rounded w-1/4"></div>
          {[...Array(5)].map((_, i) => (
            <div key={i} className="h-32 bg-slate-200 rounded"></div>
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-8">
        <div className="bg-red-50 border border-red-200 rounded-lg p-4">
          <p className="text-red-800">Error loading timeline: {error}</p>
        </div>
      </div>
    );
  }

  const decisions = data?.decisions || [];

  // Group decisions by time period
  const groupedDecisions = decisions.reduce((acc: any, decision: any) => {
    const date = new Date(decision.created_at);
    let key: string;
    
    if (groupBy === 'year') {
      key = date.getFullYear().toString();
    } else if (groupBy === 'quarter') {
      const quarter = Math.floor(date.getMonth() / 3) + 1;
      key = `${date.getFullYear()} Q${quarter}`;
    } else {
      key = date.toLocaleDateString('en-US', { year: 'numeric', month: 'long' });
    }
    
    if (!acc[key]) {
      acc[key] = [];
    }
    acc[key].push(decision);
    return acc;
  }, {});

  const sortedKeys = Object.keys(groupedDecisions).sort((a, b) => {
    const aDate = new Date(a.replace('Q', '-').replace(' ', '-'));
    const bDate = new Date(b.replace('Q', '-').replace(' ', '-'));
    return bDate.getTime() - aDate.getTime();
  });

  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="mb-8">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Decision Timeline</h1>
            <p className="text-slate-600 mt-1">Historical view of organizational decisions</p>
          </div>
          
          <div className="flex items-center gap-2">
            <span className="text-sm text-slate-600">Group by:</span>
            <select
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value as any)}
              className="px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none text-sm"
            >
              <option value="year">Year</option>
              <option value="quarter">Quarter</option>
              <option value="month">Month</option>
            </select>
          </div>
        </div>
      </div>

      {sortedKeys.length === 0 ? (
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-12 text-center">
          <Calendar className="w-12 h-12 text-slate-300 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-slate-900 mb-2">No decisions yet</h3>
          <p className="text-slate-600">Start by syncing your data sources</p>
        </div>
      ) : (
        <div className="relative">
          {/* Timeline Line */}
          <div className="absolute left-8 top-0 bottom-0 w-0.5 bg-slate-200"></div>

          <div className="space-y-8">
            {sortedKeys.map((period) => (
              <div key={period} className="relative pl-20">
                {/* Period Header */}
                <div className="absolute left-0 top-0 w-16 flex items-center">
                  <div className="w-4 h-4 bg-blue-600 rounded-full border-4 border-white shadow"></div>
                </div>
                
                <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
                  <div className="flex items-center gap-2 mb-4">
                    <Calendar className="w-5 h-5 text-blue-600" />
                    <h2 className="text-lg font-bold text-slate-900">{period}</h2>
                    <span className="px-2 py-0.5 bg-slate-100 text-slate-600 text-xs rounded-full">
                      {groupedDecisions[period].length} decisions
                    </span>
                  </div>

                  <div className="space-y-3">
                    {groupedDecisions[period].map((decision: any) => (
                      <div
                        key={decision.id}
                        className="flex items-start gap-3 p-3 bg-slate-50 rounded-lg hover:bg-slate-100 transition-colors"
                      >
                        <FileText className="w-5 h-5 text-slate-400 flex-shrink-0 mt-0.5" />
                        <div className="flex-1 min-w-0">
                          <h3 className="font-medium text-slate-900 truncate">{decision.title}</h3>
                          <p className="text-sm text-slate-600 truncate">{decision.description}</p>
                          <div className="flex items-center gap-2 mt-1">
                            <span className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${
                              decision.status === 'active' 
                                ? 'bg-green-100 text-green-700' 
                                : 'bg-slate-100 text-slate-600'
                            }`}>
                              {decision.status}
                            </span>
                            <span className="text-xs text-slate-500">{decision.decision_type}</span>
                          </div>
                        </div>
                      </div>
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
