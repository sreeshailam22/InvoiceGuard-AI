import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertOctagon,
  Clock,
  Copy,
  DollarSign,
  FileCheck2,
  FileText,
  UploadCloud,
  ArrowRight,
} from 'lucide-react';
import { api } from '../api/client';
import type { DashboardStats } from '../types/invoice';
import { ConfidencePill, ExtractionModeBadge, StatusBadge, formatMoney } from '../components/StatusBadge';

export function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [seeding, setSeeding] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadDashboard = () => {
    setLoading(true);
    api
      .getDashboardStats()
      .then((data) => setStats(data))
      .catch((err) => setError(err.message || 'Failed to load dashboard metrics.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const handleLoadSamples = async () => {
    setSeeding(true);
    setError(null);
    try {
      await api.loadSampleInvoices();
      loadDashboard();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load sample invoices.');
    } finally {
      setSeeding(false);
    }
  };

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading dashboard metrics...</div>;
  }

  if (error || !stats) {
    return (
      <div className="rounded-lg border border-rose-200 bg-rose-50 p-4 text-sm text-rose-800">
        {error || 'Unable to load dashboard.'}
      </div>
    );
  }

  const cards = [
    {
      label: 'Total Invoices Received',
      value: stats.total_invoices,
      sub: `${stats.approved_count} approved · ${stats.rejected_count} rejected`,
      icon: FileText,
      tone: 'text-slate-700 bg-slate-100',
    },
    {
      label: 'Awaiting Human Review',
      value: stats.awaiting_review,
      sub: `${stats.ready_for_approval} ready for approval`,
      icon: Clock,
      tone: 'text-amber-700 bg-amber-50',
    },
    {
      label: 'Potential Duplicates',
      value: stats.potential_duplicates,
      sub: 'Flagged for clerk investigation',
      icon: Copy,
      tone: 'text-rose-700 bg-rose-50',
    },
    {
      label: 'Extraction Errors',
      value: stats.extraction_errors,
      sub: 'OCR or parsing warnings',
      icon: AlertOctagon,
      tone: 'text-orange-700 bg-orange-50',
    },
    {
      label: 'Total Active Invoice Value',
      value: formatMoney(stats.total_invoice_value, Object.keys(stats.currency_breakdown)[0] || 'USD'),
      sub: `${formatMoney(stats.approved_value, Object.keys(stats.currency_breakdown)[0] || 'USD')} approved`,
      icon: DollarSign,
      tone: 'text-emerald-700 bg-emerald-50',
    },
  ];

  const totalForChart = Math.max(stats.total_invoices, 1);
  const statusOrder = [
    { key: 'Ready for Human Approval', bar: 'bg-blue-600' },
    { key: 'Needs Review', bar: 'bg-amber-500' },
    { key: 'Potential Duplicate', bar: 'bg-rose-600' },
    { key: 'Approved', bar: 'bg-emerald-600' },
    { key: 'Rejected', bar: 'bg-slate-400' },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">Accounts Payable Dashboard</h1>
          <p className="text-sm text-slate-500">
            Real-time extraction, validation, and duplicate risk overview across uploaded supplier invoices.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <ExtractionModeBadge mode={stats.ai_mode} />
          <Link
            to="/review-queue"
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <FileCheck2 className="h-3.5 w-3.5" />
            Open Review Queue
          </Link>
        </div>
      </div>

      {stats.ai_mode === 'demo_deterministic' && (
        <div className="rounded-lg border border-slate-200 bg-white px-4 py-3 text-xs text-slate-600 flex items-center justify-between gap-3">
          <span>
            <strong>Demo Deterministic Mode active:</strong> No <code>GEMINI_API_KEY</code> is configured on the
            backend, so uploaded PDFs and scanned images are parsed via real PDF/OCR text extraction plus a
            deterministic rule-based parser. Configure <code>GEMINI_API_KEY</code> to enable Gemini AI extraction.
          </span>
          <Link to="/settings" className="shrink-0 font-medium text-slate-900 underline">
            View Settings
          </Link>
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
        {cards.map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.label} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium text-slate-500">{card.label}</span>
                <div className={`rounded-lg p-2 ${card.tone}`}>
                  <Icon className="h-4 w-4" />
                </div>
              </div>
              <div className="mt-3 text-2xl font-semibold text-slate-900 tabular-nums">{card.value}</div>
              <div className="mt-1 text-xs text-slate-500">{card.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Status Breakdown + Currency Totals */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-900">Verification Status Breakdown</h2>
          <p className="text-xs text-slate-500 mb-4">Distribution of invoices across human-review stages</p>
          <div className="space-y-3">
            {statusOrder.map(({ key, bar }) => {
              const count = stats.status_breakdown[key] || 0;
              const pct = Math.round((count / totalForChart) * 100);
              return (
                <div key={key}>
                  <div className="flex items-center justify-between text-xs mb-1">
                    <span className="font-medium text-slate-700">{key}</span>
                    <span className="text-slate-500 tabular-nums">
                      {count} ({stats.total_invoices ? pct : 0}%)
                    </span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className={`h-full rounded-full ${bar}`}
                      style={{ width: `${stats.total_invoices ? pct : 0}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Value by Currency</h2>
            <p className="text-xs text-slate-500 mb-4">Excludes rejected invoices</p>
            {Object.keys(stats.currency_breakdown).length === 0 ? (
              <p className="text-xs text-slate-400">No invoice totals recorded yet.</p>
            ) : (
              <div className="space-y-2.5">
                {Object.entries(stats.currency_breakdown).map(([curr, val]) => (
                  <div
                    key={curr}
                    className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50 px-3 py-2 text-sm"
                  >
                    <span className="font-medium text-slate-700">{curr}</span>
                    <span className="font-semibold text-slate-900 tabular-nums">
                      {curr === 'UNSPECIFIED' ? val.toFixed(2) : formatMoney(val, curr)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <Link
            to="/upload"
            className="mt-4 inline-flex items-center justify-center gap-2 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800"
          >
            <UploadCloud className="h-4 w-4" />
            Upload New Invoice
          </Link>
        </div>
      </div>

      {/* Recent Invoices Table */}
      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Recently Uploaded Invoices</h2>
            <p className="text-xs text-slate-500">Click any invoice to inspect preview, checks, and approve</p>
          </div>
          <Link to="/invoices" className="inline-flex items-center gap-1 text-xs font-medium text-slate-700 hover:text-slate-900">
            View all <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {stats.recent_invoices.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500 space-y-3">
            <p>
              No invoices uploaded yet.{' '}
              <Link to="/upload" className="font-medium text-slate-900 underline">
                Upload your first invoice
              </Link>{' '}
              or load the 7 synthetic council sample invoices through the extraction &amp; verification pipeline.
            </p>
            <button
              type="button"
              disabled={seeding}
              onClick={handleLoadSamples}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {seeding ? 'Processing Sample Invoices...' : 'Load 7 Sample Invoices'}
            </button>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-medium text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Vendor</th>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {stats.recent_invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{inv.invoice_number || '—'}</div>
                      <div className="text-xs text-slate-500 truncate max-w-[180px]">{inv.file_name}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{inv.vendor_name_extracted || 'Missing vendor'}</td>
                    <td className="px-4 py-3 text-xs text-slate-600 tabular-nums">{inv.invoice_date || '—'}</td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900 tabular-nums">
                      {formatMoney(inv.grand_total, inv.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <ConfidencePill score={inv.overall_confidence} />
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/invoices/${inv.id}`}
                        className="text-xs font-medium text-slate-900 hover:underline"
                      >
                        Inspect
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
