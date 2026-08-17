import { useEffect, useState } from 'react';
import {
  BrowserRouter,
  Routes,
  Route,
  Link,
  useLocation,
} from 'react-router-dom';
import {
  Brain,
  CalendarDays,
  Database,
  Download,
  FileText,
  Home,
  Menu,
  Moon,
  Search,
  Sun,
  AlertTriangle as AlertTriangleIcon,
  X,
} from 'lucide-react';
import { ToastProvider } from './components/Toast';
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
  // UX-01 fix: a lucide icon here — previously the Timeline PAGE component
  // was rendered as the nav icon.
  { path: '/timeline', icon: CalendarDays, label: 'Timeline' },
  { path: '/contradictions', icon: AlertTriangleIcon, label: 'Contradictions' },
  { path: '/sources', icon: Database, label: 'Sources' },
  { path: '/ingestion', icon: Download, label: 'Ingestion' },
];

// ------------------------------------------------------------- dark mode --

function useDarkMode() {
  const [dark, setDark] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    const stored = localStorage.getItem('theme');
    if (stored) return stored === 'dark';
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem('theme', dark ? 'dark' : 'light');
  }, [dark]);

  return [dark, setDark] as const;
}

// --------------------------------------------------------------- sidebar --

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const location = useLocation();
  const [dark, setDark] = useDarkMode();

  return (
    <div className="flex h-full flex-col bg-slate-900 text-white">
      <div className="p-4">
        <div className="mb-8 flex items-center gap-2 px-2 pt-2">
          <Brain className="h-8 w-8 text-blue-400" aria-hidden="true" />
          <div>
            <h1 className="text-lg font-bold">Whybase</h1>
            <p className="text-xs text-slate-400">Why your decisions were made</p>
          </div>
        </div>

        <nav aria-label="Main navigation" className="space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = location.pathname === item.path;
            return (
              <Link
                key={item.path}
                to={item.path}
                onClick={onNavigate}
                aria-current={isActive ? 'page' : undefined}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 transition-colors ${
                  isActive
                    ? 'bg-blue-600 text-white'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                }`}
              >
                <Icon className="h-5 w-5" aria-hidden="true" />
                <span className="text-sm font-medium">{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      {/* UX-06 fix: the dead /settings link is gone; dark-mode toggle (UX-14)
          takes the footer slot instead. */}
      <div className="mt-auto p-4">
        <button
          type="button"
          onClick={() => setDark(!dark)}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-slate-300 transition-colors hover:bg-slate-800 hover:text-white"
        >
          {dark ? (
            <Sun className="h-5 w-5" aria-hidden="true" />
          ) : (
            <Moon className="h-5 w-5" aria-hidden="true" />
          )}
          <span className="text-sm font-medium">
            {dark ? 'Light mode' : 'Dark mode'}
          </span>
        </button>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- 404 --

function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 p-8 text-center">
      <p className="text-6xl font-bold text-slate-300 dark:text-slate-600">404</p>
      <h2 className="text-xl font-semibold text-slate-900 dark:text-white">
        Page not found
      </h2>
      <p className="text-sm text-slate-500 dark:text-slate-400">
        The page you're looking for doesn't exist or has moved.
      </p>
      <Link
        to="/"
        className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700"
      >
        Back to Dashboard
      </Link>
    </div>
  );
}

// --------------------------------------------------------------- layout --

function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();

  // Close the mobile drawer on navigation
  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  return (
    <div className="flex min-h-screen bg-slate-50 dark:bg-slate-950">
      {/* UX-11: skip link for keyboard users */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-blue-600 focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      {/* Desktop sidebar (UX-04: hidden on small screens) */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 lg:block">
        <Sidebar />
      </aside>

      {/* Mobile drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div
            className="absolute inset-0 bg-slate-900/50"
            onClick={() => setSidebarOpen(false)}
            aria-hidden="true"
          />
          <div className="absolute inset-y-0 left-0 w-64 shadow-xl">
            <Sidebar onNavigate={() => setSidebarOpen(false)} />
            <button
              type="button"
              onClick={() => setSidebarOpen(false)}
              aria-label="Close navigation menu"
              className="absolute right-3 top-3 rounded p-1 text-slate-300 hover:text-white"
            >
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Mobile top bar */}
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3 dark:border-slate-800 dark:bg-slate-900 lg:hidden">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open navigation menu"
            className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Menu className="h-5 w-5" aria-hidden="true" />
          </button>
          <div className="flex items-center gap-2">
            <Brain className="h-5 w-5 text-blue-500" aria-hidden="true" />
            <span className="text-sm font-bold text-slate-900 dark:text-white">
              Whybase
            </span>
          </div>
        </header>

        <main id="main-content" className="flex-1 overflow-auto">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/ask" element={<AskKnowledge />} />
            <Route path="/decisions" element={<Decisions />} />
            <Route path="/decisions/:id" element={<DecisionDetail />} />
            <Route path="/timeline" element={<Timeline />} />
            <Route path="/contradictions" element={<Contradictions />} />
            <Route path="/sources" element={<Sources />} />
            <Route path="/ingestion" element={<Ingestion />} />
            {/* UX-06: catch-all instead of a dead /settings link */}
            <Route path="*" element={<NotFound />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <ToastProvider>
        <Layout />
      </ToastProvider>
    </BrowserRouter>
  );
}

export default App;
