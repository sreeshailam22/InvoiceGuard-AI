import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api/client';
import type { AuditLog } from '../types/invoice';

const ACTION_FILTERS = [
  'ALL',
  'INVOICE_UPLOADED',
  'EXACT_DUPLICATE_BLOCKED',
  'DUPLICATE_FLAGGED',
  'FIELDS_UPDATED',
  'MARKED_REVIEWED',
  'INVOICE_APPROVED',
  'INVOICE_REJECTED',
  'DUPLICATE_RESOLVED',
  'SETTINGS_UPDATED',
];

export function AuditHistoryPage() {
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [action, setAction] = useState('ALL');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    api
      .listAuditLogs({ action })
      .then(setLogs)
      .finally(() => setLoading(false));
  }, [action]);

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Audit History</h1>
        <p className="text-sm text-slate-500">
          Immutable chronological log of uploads, duplicate blocks, manual edits, reviews, approvals, and rejections.
        </p>
      </div>

      <div className="flex flex-wrap gap-1.5">
        {ACTION_FILTERS.map((act) => (
          <button
            key={act}
            type="button"
            onClick={() => setAction(act)}
            className={`rounded-lg px-2.5 py-1.5 text-xs font-medium ${
              action === act ? 'bg-slate-900 text-white' : 'bg-white border border-slate-200 text-slate-600'
            }`}
          >
            {act}
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
        {loading ? (
          <div className="p-8 text-center text-sm text-slate-500">Loading audit logs...</div>
        ) : logs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-500">No audit events recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Invoice</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((log) => (
                  <tr key={log.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500 tabular-nums">
                      {new Date(log.created_at).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-800">{log.action}</td>
                    <td className="px-4 py-3 text-slate-700">{log.actor}</td>
                    <td className="px-4 py-3">
                      {log.invoice_id ? (
                        <Link to={`/invoices/${log.invoice_id}`} className="font-medium text-slate-900 underline">
                          Invoice #{log.invoice_id}
                        </Link>
                      ) : (
                        'System'
                      )}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-600 max-w-md truncate">
                      {JSON.stringify(log.details_json)}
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
