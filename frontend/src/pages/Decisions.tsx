import { useState } from 'react';
import { Link } from 'react-router-dom';
import { FileText, Search, Filter, Tag, Calendar, User } from 'lucide-react';
import { useDecisions } from '../hooks/useApi';

export default function Decisions() {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterType, setFilterType] = useState<string>('');
  const [filterStatus, setFilterStatus] = useState<string>('');
  const { data, loading, error } = useDecisions(100, filterType || undefined, filterStatus || undefined);

  const decisions = data?.decisions || [];
  
  const filteredDecisions = decisions.filter(decision => {
    if (!searchTerm) return true;
    const searchLower = searchTerm.toLowerCase();
    return (
      decision.title?.toLowerCase().includes(searchLower) ||
      decision.description?.toLowerCase().includes(searchLower) ||
      decision.rationale?.toLowerCase().includes(searchLower) ||
      decision.tags?.some((tag: string) => tag.toLowerCase().includes(searchLower))
    );
  });

  const decisionTypes = ['TECHNICAL', 'STRATEGIC', 'PROCESS', 'HIRING', 'PRODUCT', 'OTHER'];
  const statuses = ['active', 'under_review', 'superseded', 'archived'];

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'active': return 'bg-green-100 text-green-800';
      case 'under_review': return 'bg-yellow-100 text-yellow-800';
      case 'superseded': return 'bg-slate-100 text-slate-800';
      case 'archived': return 'bg-slate-100 text-slate-600';
      default: return 'bg-slate-100 text-slate-800';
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

  if (loading) {
    return (
      <div className="p-8">
        <div className="animate-pulse space-y-4">
          <div className="h-8 bg-slate-200 rounded w-1/4"></div>
          {[...Array(5)].map((_, i) => (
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
          <p className="text-red-800">Error loading decisions: {error}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="p-8">
      <div className="mb-8">
        <h1 className="text-2xl font-bold text-slate-900">Decisions</h1>
        <p className="text-slate-600 mt-1">
          Browse all documented organizational decisions ({filteredDecisions.length})
        </p>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-4 mb-6">
        <div className="flex flex-wrap gap-4">
          <div className="flex-1 min-w-64">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-5 h-5 text-slate-400" />
              <input
                type="text"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search decisions..."
                className="w-full pl-10 pr-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent outline-none"
              />
            </div>
          </div>
          
          <div className="flex items-center gap-2">
            <Filter className="w-5 h-5 text-slate-400" />
            <select
              value={filterType}
              onChange={(e) => setFilterType(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
            >
              <option value="">All Types</option>
              {decisionTypes.map(type => (
                <option key={type} value={type}>{type}</option>
              ))}
            </select>
            
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
              className="px-3 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 outline-none"
            >
              <option value="">All Statuses</option>
              {statuses.map(status => (
                <option key={status} value={status}>{status.replace('_', ' ')}</option>
              ))}
            </select>
          </div>
        </div>
      </div>

      {/* Decisions List */}
      <div className="space-y-4">
        {filteredDecisions.length === 0 ? (
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-12 text-center">
            <FileText className="w-12 h-12 text-slate-300 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-slate-900 mb-2">No decisions found</h3>
            <p className="text-slate-600">
              {searchTerm || filterType || filterStatus 
                ? 'Try adjusting your filters'
                : 'Start by syncing your data sources or adding decisions manually'}
            </p>
          </div>
        ) : (
          filteredDecisions.map((decision: any) => (
            <Link
              key={decision.id}
              to={`/decisions/${decision.id}`}
              className="block bg-white rounded-xl shadow-sm border border-slate-200 p-6 hover:border-blue-300 hover:shadow-md transition-all"
            >
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1">
                  <div className="flex items-center gap-2 mb-2">
                    <span className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${getTypeColor(decision.decision_type)}`}>
                      {decision.decision_type}
                    </span>
                    <span className={`inline-flex px-2.5 py-0.5 rounded-full text-xs font-medium ${getStatusColor(decision.status)}`}>
                      {decision.status.replace('_', ' ')}
                    </span>
                    {decision.confidence_score !== undefined && (
                      <span className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium bg-slate-100 text-slate-700">
                        {(decision.confidence_score * 100).toFixed(0)}% confidence
                      </span>
                    )}
                  </div>
                  
                  <h3 className="text-lg font-semibold text-slate-900 mb-2">
                    {decision.title}
                  </h3>
                  
                  <p className="text-slate-600 mb-3 line-clamp-2">
                    {decision.description}
                  </p>
                  
                  {decision.rationale && (
                    <p className="text-sm text-slate-700 mb-3">
                      <span className="font-medium">Rationale:</span> {decision.rationale.slice(0, 200)}
                      {decision.rationale.length > 200 ? '...' : ''}
                    </p>
                  )}
                  
                  <div className="flex flex-wrap items-center gap-4 text-sm text-slate-500">
                    {decision.decision_makers && decision.decision_makers.length > 0 && (
                      <div className="flex items-center gap-1">
                        <User className="w-4 h-4" />
                        <span>{decision.decision_makers.join(', ')}</span>
                      </div>
                    )}
                    {decision.created_at && (
                      <div className="flex items-center gap-1">
                        <Calendar className="w-4 h-4" />
                        <span>{new Date(decision.created_at).toLocaleDateString()}</span>
                      </div>
                    )}
                    {decision.source_type && (
                      <div className="flex items-center gap-1">
                        <FileText className="w-4 h-4" />
                        <span>{decision.source_type}</span>
                      </div>
                    )}
                  </div>
                  
                  {decision.tags && decision.tags.length > 0 && (
                    <div className="flex flex-wrap gap-2 mt-3">
                      {decision.tags.slice(0, 5).map((tag: string, i: number) => (
                        <span
                          key={i}
                          className="inline-flex items-center px-2 py-1 bg-slate-100 text-slate-600 text-xs rounded"
                        >
                          <Tag className="w-3 h-3 mr-1" />
                          {tag}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                
                <div className="text-slate-400">
                  <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                  </svg>
                </div>
              </div>
            </Link>
          ))
        )}
      </div>
    </div>
  );
}
