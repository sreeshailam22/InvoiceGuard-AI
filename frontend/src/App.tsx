import { Component, useEffect, useState, type ReactNode } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { api } from './api/client';
import { Layout } from './components/Layout';
import { DashboardPage } from './pages/DashboardPage';
import { UploadPage } from './pages/UploadPage';
import { InvoicesListPage } from './pages/InvoicesListPage';
import { InvoiceDetailPage } from './pages/InvoiceDetailPage';
import { DuplicatesPage } from './pages/DuplicatesPage';
import { AuditHistoryPage } from './pages/AuditHistoryPage';
import { SettingsPage } from './pages/SettingsPage';

class ErrorBoundary extends Component<{ children: ReactNode }, { error: Error | null }> {
  state = { error: null as Error | null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  render() {
    if (this.state.error) {
      return (
        <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
          <div className="max-w-lg w-full rounded-xl border border-rose-200 bg-white p-6 shadow-sm space-y-2">
            <h1 className="text-base font-semibold text-rose-900">Application Error</h1>
            <p className="text-xs text-slate-600">{this.state.error.message}</p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

export function AppRoutes() {
  const [aiMode, setAiMode] = useState('demo_deterministic');
  const [actor, setActor] = useState(() => localStorage.getItem('invoiceguard_actor') || 'AP Clerk');

  useEffect(() => {
    api
      .getSettings()
      .then((s) => setAiMode(s.ai_mode))
      .catch(() => {
        // Keep fallback indicator if backend unreachable during initial render
      });
  }, []);

  const handleActorChange = (name: string) => {
    setActor(name);
    localStorage.setItem('invoiceguard_actor', name);
  };

  return (
    <Layout aiMode={aiMode} actor={actor} onActorChange={handleActorChange}>
      <Routes>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/upload" element={<UploadPage actor={actor} />} />
        <Route path="/invoices" element={<InvoicesListPage key="all-invoices" />} />
        <Route
          path="/review-queue"
          element={
            <InvoicesListPage
              key="review-queue"
              initialStatus="AWAITING_REVIEW"
              title="Review Queue"
              subtitle="Invoices awaiting human inspection, duplicate resolution, or final approval."
            />
          }
        />
        <Route path="/invoices/:id" element={<InvoiceDetailPage actor={actor} />} />
        <Route path="/duplicates" element={<DuplicatesPage actor={actor} />} />
        <Route path="/audit-logs" element={<AuditHistoryPage />} />
        <Route path="/settings" element={<SettingsPage actor={actor} />} />
      </Routes>
    </Layout>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </ErrorBoundary>
  );
}
