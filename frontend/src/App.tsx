import { BrowserRouter, Routes, Route, Link, useLocation } from 'react-router-dom';
import { Brain, Search, FileText, Timeline as TimelineIcon, AlertTriangle, Database, Download, Settings, Home } from 'lucide-react';
import Dashboard from './pages/Dashboard';
import AskKnowledge from './pages/AskKnowledge';
import Decisions from './pages/Decisions';
import DecisionDetail from './pages/DecisionDetail';
import Timeline from './pages/Timeline';
import Contradictions from './pages/Contradictions';
import Sources from './pages/Sources';
import Ingestion from './pages/Ingestion';

const navItems = [
  { path: '/', icon: Home, label: 'Dashboard' },
  { path: '/ask', icon: Search, label: 'Ask Knowledge' },
  { path: '/decisions', icon: FileText, label: 'Decisions' },
  { path: '/timeline', icon: Timeline, label: 'Timeline' },
  { path: '/contradictions', icon: AlertTriangle, label: 'Contradictions' },
  { path: '/sources', icon: Database, label: 'Sources' },
  { path: '/ingestion', icon: Download, label: 'Ingestion' },
];

function Sidebar() {
  const location = useLocation();
  
  return (
    <div className="w-64 bg-slate-900 text-white min-h-screen p-4">
      <div className="mb-8 px-2">
        <div className="flex items-center gap-2">
          <Brain className="w-8 h-8 text-blue-400" />
          <div>
            <h1 className="text-lg font-bold">Institutional Memory</h1>
            <p className="text-xs text-slate-400">AI Knowledge Agent</p>
          </div>
        </div>
      </div>
      
      <nav className="space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = location.pathname === item.path;
          return (
            <Link
              key={item.path}
              to={item.path}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg transition-colors ${
                isActive 
                  ? 'bg-blue-600 text-white' 
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <Icon className="w-5 h-5" />
              <span className="text-sm font-medium">{item.label}</span>
            </Link>
          );
        })}
      </nav>
      
      <div className="absolute bottom-4 left-4 right-4">
        <Link
          to="/settings"
          className="flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
        >
          <Settings className="w-5 h-5" />
          <span className="text-sm font-medium">Settings</span>
        </Link>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <div className="flex min-h-screen bg-slate-50">
        <Sidebar />
        <main className="flex-1 overflow-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/ask" element={<AskKnowledge />} />
            <Route path="/decisions" element={<Decisions />} />
            <Route path="/decisions/:id" element={<DecisionDetail />} />
            <Route path="/timeline" element={<Timeline />} />
            <Route path="/contradictions" element={<Contradictions />} />
            <Route path="/sources" element={<Sources />} />
            <Route path="/ingestion" element={<Ingestion />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}

export default App;
