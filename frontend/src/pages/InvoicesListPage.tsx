import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search, AlertTriangle, Copy } from 'lucide-react';
import { api } from '../api/client';
import type { InvoiceSummary } from '../types/invoice';
import { ConfidencePill, ExtractionModeBadge, StatusBadge, formatMoney } from '../components/StatusBadge';

const STATUS_OPTIONS = [
  { value: 'ALL', label: 'All Statuses' },
  { value: 'AWAITING_REVIEW', label: 'Awaiting Review' },
  { value: 'Needs Review', label: 'Needs Review' },
  { value: 'Potential Duplicate', label: 'Potential Duplicate' },
  { value: 'Ready for Human Approval', label: 'Ready for Human Approval' },
  { value: 'Approved', label: 'Approved' },
  { value: 'Rejected', label: 'Rejected' },
];

export function InvoicesListPage({ initialStatus = 'ALL', title = 'All Invoices', subtitle = 'Search and inspect every uploaded supplier invoice.' }: {
  initialStatus?: string;
  title?: string;
  subtitle?: string;
}) {
  const [invoices, setInvoices] = useState<InvoiceSummary[]>([]);
  const [statusFilter, setStatusFilter] = useState(initialStatus);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setStatusFilter(initialStatus);
  }, [initialStatus]);

  const load = () => {
    setLoading(true);
    api
      .listInvoices({ status: statusFilter, search })
      .then(setInvoices)
      .catch((err) => setError(err.message || 'Failed to fetch invoices.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">{title}</h1>
          <p className="text-sm text-slate-500">{subtitle}</p>
        </div>
        <Link
          to="/upload"
          className="inline-flex items-center justify-center rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800"
        >
          Upload Invoice
        </Link>
      </div>

      {/* Filters */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between">
        <div className="flex flex-wrap gap-1.5">
          {STATUS_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              onClick={() => setStatusFilter(opt.value)}
              className={`rounded-lg px-2.5 py-1.5 text-xs font-medium transition-colors ${
                statusFilter === opt.value
                  ? 'bg-slate-900 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            load();
          }}
          className="flex items-center gap-2"
        >
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search vendor, invoice #, PO..."
              className="w-full sm:w-64 rounded-lg border border-slate-200 pl-9 pr-3 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
            />
          </div>
          <button
            type="submit"
            className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
          >
            Search
          </button>
        </form>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">{error}</div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading invoices...</div>
        ) : invoices.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-500">
            No invoices match the current filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs font-medium text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">ID &amp; Invoice #</th>
                  <th className="px-4 py-3">Vendor</th>
                  <th className="px-4 py-3">Dates</th>
                  <th className="px-4 py-3 text-right">Total</th>
                  <th className="px-4 py-3">Mode</th>
                  <th className="px-4 py-3">Confidence</th>
                  <th className="px-4 py-3">Flags</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Open</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">
                        #{inv.id} · {inv.invoice_number || 'No Inv #'}
                      </div>
                      <div className="text-xs text-slate-500 truncate max-w-[190px]">{inv.file_name}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-700">{inv.vendor_name_extracted || 'Missing vendor'}</td>
                    <td className="px-4 py-3 text-xs text-slate-600 tabular-nums">
                      <div>Inv: {inv.invoice_date || '—'}</div>
                      <div>Due: {inv.due_date || '—'}</div>
                    </td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900 tabular-nums">
                      {formatMoney(inv.grand_total, inv.currency)}
                    </td>
                    <td className="px-4 py-3">
                      <ExtractionModeBadge mode={inv.extraction_mode} />
                    </td>
                    <td className="px-4 py-3">
                      <ConfidencePill score={inv.overall_confidence} />
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5 text-xs">
                        {inv.validation_issue_count > 0 && (
                          <span className="inline-flex items-center gap-1 rounded bg-amber-50 px-1.5 py-0.5 text-amber-800 border border-amber-200">
                            <AlertTriangle className="h-3 w-3" />
                            {inv.validation_issue_count}
                          </span>
                        )}
                        {inv.duplicate_count > 0 && (
                          <span className="inline-flex items-center gap-1 rounded bg-rose-50 px-1.5 py-0.5 text-rose-800 border border-rose-200">
                            <Copy className="h-3 w-3" />
                            {inv.duplicate_count}
                          </span>
                        )}
                        {inv.validation_issue_count === 0 && inv.duplicate_count === 0 && (
                          <span className="text-slate-400">Clean</span>
                        )}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={inv.status} />
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        to={`/invoices/${inv.id}`}
                        className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                      >
                        Review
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
