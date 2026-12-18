import { useState, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  UploadCloud,
  FileText,
  CopyCheck,
  ListChecks,
  History,
  Settings,
  ShieldAlert,
  Menu,
  X,
  UserCheck,
} from 'lucide-react';
import { ExtractionModeBadge } from './StatusBadge';

interface LayoutProps {
  children: ReactNode;
  aiMode: string;
  actor: string;
  onActorChange: (name: string) => void;
}

const NAV_ITEMS = [
  { path: '/', label: 'Dashboard', icon: LayoutDashboard },
  { path: '/upload', label: 'Upload Invoice', icon: UploadCloud },
  { path: '/review-queue', label: 'Review Queue', icon: ListChecks },
  { path: '/invoices', label: 'All Invoices', icon: FileText },
  { path: '/duplicates', label: 'Duplicate Detection', icon: CopyCheck },
  { path: '/audit-logs', label: 'Audit History', icon: History },
  { path: '/settings', label: 'Settings', icon: Settings },
];

export function Layout({ children, aiMode, actor, onActorChange }: LayoutProps) {
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const isActive = (path: string) => {
    if (path === '/') return location.pathname === '/';
    return location.pathname.startsWith(path);
  };

  const navContent = (
    <div className="flex h-full flex-col justify-between">
      <div>
        <div className="flex items-center gap-2.5 border-b border-slate-200 px-5 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
            <ShieldAlert className="h-5 w-5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-slate-900 leading-tight">InvoiceGuard AI</div>
            <div className="text-[11px] text-slate-500">Council AP Verification</div>
          </div>
        </div>

        <nav className="space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = isActive(item.path);
            return (
              <Link
                key={item.path}
                to={item.path}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  active
                    ? 'bg-slate-900 text-white'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="border-t border-slate-200 p-4 space-y-2.5 text-xs text-slate-500">
        <div className="flex items-center justify-between">
          <span>Extraction Mode</span>
          <ExtractionModeBadge mode={aiMode} />
        </div>
        <p className="leading-relaxed text-[11px] text-slate-400">
          Human-in-the-loop control: Invoices are never auto-paid or auto-approved.
        </p>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-50 flex">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-slate-200 bg-white">
        <div className="sticky top-0 h-screen">{navContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
          <div className="relative z-10 w-64 bg-white h-full shadow-xl">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              className="absolute right-3 top-3 rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
            {navContent}
          </div>
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-md p-1.5 text-slate-600 hover:bg-slate-100"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-medium text-slate-500 hidden sm:inline">
              Municipal Accounts Payable — Pre-Payment Verification Workspace
            </span>
          </div>

          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5">
              <UserCheck className="h-3.5 w-3.5 text-slate-500" />
              <label htmlFor="clerk-actor" className="text-xs text-slate-500">
                Reviewer:
              </label>
              <input
                id="clerk-actor"
                type="text"
                value={actor}
                onChange={(e) => onActorChange(e.target.value)}
                className="w-28 bg-transparent text-xs font-medium text-slate-800 focus:outline-none"
                placeholder="AP Clerk"
              />
            </div>
            <Link
              to="/upload"
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <UploadCloud className="h-3.5 w-3.5" />
              Upload Invoice
            </Link>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
