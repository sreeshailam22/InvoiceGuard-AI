import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CopyCheck } from 'lucide-react';
import { api } from '../api/client';
import type { DuplicateMatch } from '../types/invoice';
import { formatMoney } from '../components/StatusBadge';

export function DuplicatesPage({ actor }: { actor: string }) {
  const [matches, setMatches] = useState<DuplicateMatch[]>([]);
  const [filter, setFilter] = useState<'ALL' | 'open' | 'confirmed_duplicate' | 'dismissed_not_duplicate'>('ALL');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api
      .listDuplicates(filter === 'ALL' ? undefined : filter)
      .then(setMatches)
      .catch((err) => setError(err.message || 'Failed to load duplicate matches.'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [filter]);

  const handleResolve = async (
    invoiceId: number,
    matchId: number,
    resolution: 'confirmed_duplicate' | 'dismissed_not_duplicate',
  ) => {
    try {
      await api.resolveDuplicate(invoiceId, matchId, {
        actor,
        resolution,
        note: `Resolved via Duplicate Detection queue (${resolution}).`,
      });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to resolve duplicate match.');
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Duplicate Detection Center</h1>
        <p className="text-sm text-slate-500">
          Multi-signal duplicate screening using document hash, normalized vendor identity, invoice number, amount, and dates.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { key: 'ALL', label: 'All Matches' },
          { key: 'open', label: 'Open Investigation' },
          { key: 'confirmed_duplicate', label: 'Confirmed Duplicates' },
          { key: 'dismissed_not_duplicate', label: 'Dismissed / Cross-Vendor' },
        ].map((tab) => (
          <button
            key={tab.key}
            type="button"
            onClick={() => setFilter(tab.key as any)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
              filter === tab.key ? 'bg-slate-900 text-white' : 'bg-white border border-slate-200 text-slate-600'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {error && <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">{error}</div>}

      {loading ? (
        <div className="py-10 text-center text-sm text-slate-500">Loading duplicate detection matches...</div>
      ) : matches.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-10 text-center text-sm text-slate-500">
          <CopyCheck className="h-8 w-8 mx-auto text-slate-300 mb-2" />
          No duplicate matches found under the selected filter.
        </div>
      ) : (
        <div className="space-y-3">
          {matches.map((m) => (
            <div key={m.id} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="rounded-md bg-rose-50 border border-rose-200 px-2 py-0.5 text-xs font-semibold text-rose-800 uppercase">
                    {m.match_type.replace(/_/g, ' ')}
                  </span>
                  <span className="text-xs text-slate-500">
                    Similarity: <strong>{Math.round(m.similarity_score * 100)}%</strong> · Severity:{' '}
                    <strong className="uppercase">{m.severity}</strong>
                  </span>
                </div>
                <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                  {m.status.replace(/_/g, ' ')}
                </span>
              </div>

              <p className="text-sm text-slate-800">{m.reason}</p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex items-center justify-between">
                  <div>
                    <div className="text-slate-400">Flagged Invoice</div>
                    <div className="font-semibold text-slate-900">Invoice #{m.invoice_id}</div>
                  </div>
                  <Link to={`/invoices/${m.invoice_id}`} className="font-medium text-slate-900 underline">
                    Inspect #{m.invoice_id}
                  </Link>
                </div>

                {m.matched_invoice && (
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex items-center justify-between">
                    <div>
                      <div className="text-slate-400">Matched Existing Invoice</div>
                      <div className="font-semibold text-slate-900">
                        #{m.matched_invoice.id} · {m.matched_invoice.invoice_number || m.matched_invoice.file_name} (
                        {formatMoney(m.matched_invoice.grand_total, m.matched_invoice.currency)})
                      </div>
                    </div>
                    <Link to={`/invoices/${m.matched_invoice.id}`} className="font-medium text-slate-900 underline">
                      Inspect #{m.matched_invoice.id}
                    </Link>
                  </div>
                )}
              </div>

              {m.status === 'open' && (
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleResolve(m.invoice_id, m.id, 'confirmed_duplicate')}
                    className="rounded-lg bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800"
                  >
                    Confirm Duplicate
                  </button>
                  <button
                    type="button"
                    onClick={() => handleResolve(m.invoice_id, m.id, 'dismissed_not_duplicate')}
                    className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Dismiss (Not Duplicate)
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
