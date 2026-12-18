import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  FileWarning,
  Info,
  MessageSquarePlus,
  Plus,
  Save,
  ShieldCheck,
  Trash2,
  XCircle,
} from 'lucide-react';
import { api, getInvoiceFileUrl } from '../api/client';
import type { InvoiceDetail, LineItemInput } from '../types/invoice';
import { ConfidencePill, ExtractionModeBadge, StatusBadge, formatMoney } from '../components/StatusBadge';

function numOrNull(val: string): number | null {
  if (val.trim() === '') return null;
  const n = Number(val);
  return Number.isFinite(n) ? n : null;
}

export function InvoiceDetailPage({ actor }: { actor: string }) {
  const { id } = useParams();
  const invoiceId = Number(id);

  const [invoice, setInvoice] = useState<InvoiceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [bannerMsg, setBannerMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  // Editable form state
  const [vendorName, setVendorName] = useState('');
  const [vendorAddress, setVendorAddress] = useState('');
  const [vendorEmail, setVendorEmail] = useState('');
  const [vendorTaxId, setVendorTaxId] = useState('');
  const [invoiceNumber, setInvoiceNumber] = useState('');
  const [invoiceDate, setInvoiceDate] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [poNumber, setPoNumber] = useState('');
  const [currency, setCurrency] = useState('');
  const [subtotal, setSubtotal] = useState('');
  const [taxAmount, setTaxAmount] = useState('');
  const [discountAmount, setDiscountAmount] = useState('');
  const [grandTotal, setGrandTotal] = useState('');
  const [lineItems, setLineItems] = useState<LineItemInput[]>([]);

  // Notes & decision inputs
  const [newNote, setNewNote] = useState('');
  const [rejectReason, setRejectReason] = useState('');
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [overrideWarnings, setOverrideWarnings] = useState(false);
  const [approveNote, setApproveNote] = useState('');

  // Collapsible inspection drawers
  const [showRawText, setShowRawText] = useState(false);
  const [showOriginalJson, setShowOriginalJson] = useState(false);

  const hydrateForm = (data: InvoiceDetail) => {
    setInvoice(data);
    setVendorName(data.vendor_name_extracted || '');
    setVendorAddress(data.vendor_address || '');
    setVendorEmail(data.vendor_email || '');
    setVendorTaxId(data.vendor_tax_id || '');
    setInvoiceNumber(data.invoice_number || '');
    setInvoiceDate(data.invoice_date || '');
    setDueDate(data.due_date || '');
    setPoNumber(data.po_number || '');
    setCurrency(data.currency || '');
    setSubtotal(data.subtotal !== null ? String(data.subtotal) : '');
    setTaxAmount(data.tax_amount !== null ? String(data.tax_amount) : '');
    setDiscountAmount(data.discount_amount !== null ? String(data.discount_amount) : '');
    setGrandTotal(data.grand_total !== null ? String(data.grand_total) : '');
    setLineItems(
      data.line_items.map((li) => ({
        description: li.description,
        quantity: li.quantity,
        unit_price: li.unit_price,
        tax_rate: li.tax_rate,
        line_total: li.line_total,
      })),
    );
  };

  useEffect(() => {
    if (!Number.isFinite(invoiceId)) {
      setError('Invalid invoice ID.');
      setLoading(false);
      return;
    }
    setLoading(true);
    api
      .getInvoice(invoiceId)
      .then(hydrateForm)
      .catch((err) => setError(err.message || 'Failed to load invoice details.'))
      .finally(() => setLoading(false));
  }, [invoiceId]);

  if (loading) {
    return <div className="py-12 text-center text-sm text-slate-500">Loading invoice workspace...</div>;
  }
  if (error || !invoice) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-sm text-rose-800">
        {error || 'Invoice not found.'}
      </div>
    );
  }

  const isTerminal = invoice.status === 'Approved' || invoice.status === 'Rejected';
  const fieldConf = invoice.confidence_scores_json?.field_confidence || {};
  const uncertain = new Set(invoice.confidence_scores_json?.uncertain_fields || []);
  const risk = invoice.risk_assessment_json;
  const valChecks = invoice.validation_results_json?.checks || [];
  const hasValFailures = valChecks.some((c) => c.status === 'fail');
  const hasOpenDuplicates =
    invoice.is_exact_duplicate_quarantined ||
    invoice.duplicate_matches.some(
      (m) => (m.status === 'open' && (m.severity === 'high' || m.severity === 'medium')) || m.status === 'confirmed_duplicate',
    );

  const runAction = async (fn: () => Promise<InvoiceDetail>, successText: string) => {
    setBusy(true);
    setBannerMsg(null);
    try {
      const updated = await fn();
      hydrateForm(updated);
      setBannerMsg({ type: 'success', text: successText });
    } catch (err) {
      setBannerMsg({ type: 'error', text: err instanceof Error ? err.message : 'Action failed.' });
    } finally {
      setBusy(false);
    }
  };

  const handleSaveCorrections = () =>
    runAction(
      () =>
        api.updateInvoice(invoice.id, {
          actor,
          vendor_name_extracted: vendorName || null,
          vendor_address: vendorAddress || null,
          vendor_email: vendorEmail || null,
          vendor_tax_id: vendorTaxId || null,
          invoice_number: invoiceNumber || null,
          invoice_date: invoiceDate || null,
          due_date: dueDate || null,
          po_number: poNumber || null,
          currency: currency || null,
          subtotal: numOrNull(subtotal),
          tax_amount: numOrNull(taxAmount),
          discount_amount: numOrNull(discountAmount),
          grand_total: numOrNull(grandTotal),
          line_items: lineItems.filter((li) => li.description.trim() !== ''),
        }),
      'Corrections saved and verification checks re-evaluated.',
    );

  const handleAddNote = async () => {
    if (!newNote.trim()) return;
    setBusy(true);
    setBannerMsg(null);
    try {
      await api.addNote(invoice.id, actor, newNote.trim());
      const refreshed = await api.getInvoice(invoice.id);
      hydrateForm(refreshed);
      setNewNote('');
      setBannerMsg({ type: 'success', text: 'Review note added to audit record.' });
    } catch (err) {
      setBannerMsg({ type: 'error', text: err instanceof Error ? err.message : 'Could not add note.' });
    } finally {
      setBusy(false);
    }
  };

  const fieldLabel = (label: string, key: string) => {
    const score = fieldConf[key];
    const isUncertain = uncertain.has(key);
    return (
      <div className="flex items-center justify-between mb-1">
        <span className="text-xs font-medium text-slate-600">
          {label}
          {isUncertain && <span className="ml-1.5 text-[10px] font-semibold text-amber-700">(Uncertain)</span>}
        </span>
        <ConfidencePill score={score} />
      </div>
    );
  };

  return (
    <div className="space-y-5">
      {/* Top Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            to="/invoices"
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Link>
          <div>
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl font-semibold text-slate-900">
                Invoice #{invoice.id} {invoice.invoice_number ? `· ${invoice.invoice_number}` : ''}
              </h1>
              <StatusBadge status={invoice.status} />
              <ExtractionModeBadge mode={invoice.extraction_mode} />
            </div>
            <p className="text-xs text-slate-500 mt-0.5">
              File: {invoice.file_name} · OCR/Parser: {invoice.ocr_engine} · SHA-256: {invoice.file_hash.slice(0, 14)}...
            </p>
          </div>
        </div>
      </div>

      {bannerMsg && (
        <div
          className={`rounded-xl border px-4 py-3 text-xs font-medium ${
            bannerMsg.type === 'success'
              ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
              : 'border-rose-200 bg-rose-50 text-rose-900'
          }`}
        >
          {bannerMsg.text}
        </div>
      )}

      {/* Split Workspace */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Left: Document Preview & Raw Text */}
        <div className="xl:col-span-5 space-y-4">
          <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-sm">
            <div className="border-b border-slate-200 px-4 py-3 flex items-center justify-between bg-slate-50">
              <span className="text-xs font-semibold text-slate-700">Original Document Preview</span>
              <a
                href={getInvoiceFileUrl(invoice.id)}
                target="_blank"
                rel="noreferrer"
                className="text-xs font-medium text-slate-700 hover:underline"
              >
                Open in new tab
              </a>
            </div>
            <div className="bg-slate-100 p-3 flex items-center justify-center min-h-[520px]">
              {invoice.mime_type === 'application/pdf' ? (
                <iframe
                  title={`Invoice ${invoice.id} PDF`}
                  src={getInvoiceFileUrl(invoice.id)}
                  className="w-full h-[560px] rounded border bg-white"
                />
              ) : (
                <img
                  src={getInvoiceFileUrl(invoice.id)}
                  alt={invoice.file_name}
                  className="max-h-[560px] w-auto object-contain rounded border bg-white"
                />
              )}
            </div>
          </div>

          {/* Collapsible Raw OCR / PDF Text */}
          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <button
              type="button"
              onClick={() => setShowRawText((v) => !v)}
              className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <span>Raw Extracted Text ({invoice.ocr_engine})</span>
              {showRawText ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {showRawText && (
              <pre className="border-t border-slate-200 bg-slate-50 p-4 text-[11px] font-mono text-slate-700 whitespace-pre-wrap max-h-64 overflow-y-auto">
                {invoice.raw_extracted_text || 'No text extracted from document.'}
              </pre>
            )}
          </div>

          {/* Collapsible Preserved Original Extraction */}
          <div className="rounded-xl border border-slate-200 bg-white shadow-sm overflow-hidden">
            <button
              type="button"
              onClick={() => setShowOriginalJson((v) => !v)}
              className="w-full px-4 py-3 flex items-center justify-between text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <span>Preserved Original Extraction Snapshot (Unmodified)</span>
              {showOriginalJson ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
            </button>
            {showOriginalJson && (
              <pre className="border-t border-slate-200 bg-slate-50 p-4 text-[11px] font-mono text-slate-700 whitespace-pre-wrap max-h-64 overflow-y-auto">
                {JSON.stringify(invoice.original_extraction_json, null, 2)}
              </pre>
            )}
          </div>
        </div>

        {/* Right: Risk Assessment, Duplicate Panel, Editable Form, Validation & Actions */}
        <div className="xl:col-span-7 space-y-5">
          {/* Explainable Risk Assessment */}
          {risk && (
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Explainable Risk Recommendation
                  </div>
                  <div className="text-base font-semibold text-slate-900 mt-0.5">
                    {risk.overall_recommendation.headline}
                  </div>
                </div>
                <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-medium text-slate-700">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Explicit Human Approval Required
                </span>
              </div>

              {risk.overall_recommendation.reasons.length > 0 && (
                <ul className="space-y-1 text-xs text-slate-700 list-disc pl-4">
                  {risk.overall_recommendation.reasons.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 pt-1">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                    <span>1. Extraction Confidence</span>
                    <ConfidencePill score={risk.extraction_confidence.overall_score} />
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-600 leading-relaxed">
                    {risk.extraction_confidence.summary}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                    <span>2. Financial Validation</span>
                    <span className="text-[11px] font-medium text-slate-600">
                      {risk.validation_results.failed_count} fail · {risk.validation_results.warning_count} warn
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-600 leading-relaxed">
                    {risk.validation_results.summary}
                  </p>
                </div>

                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                    <span>3. Duplicate Risk</span>
                    <span className="text-[11px] font-medium uppercase text-slate-600">
                      {risk.duplicate_risk.highest_severity}
                    </span>
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-600 leading-relaxed">
                    {risk.duplicate_risk.summary}
                  </p>
                </div>
              </div>

              {(invoice.confidence_scores_json?.extraction_notes || []).length > 0 && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-600 space-y-0.5">
                  {invoice.confidence_scores_json?.extraction_notes?.map((note, idx) => (
                    <div key={idx}>• {note}</div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Duplicate Matches Panel */}
          {invoice.duplicate_matches.length > 0 && (
            <div className="rounded-xl border border-rose-200 bg-white p-5 shadow-sm space-y-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-rose-900">
                <Copy className="h-4 w-4" />
                Duplicate Detection Findings ({invoice.duplicate_matches.length})
              </div>
              <div className="space-y-3">
                {invoice.duplicate_matches.map((m) => (
                  <div key={m.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span className="rounded bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-800 uppercase">
                          {m.match_type.replace(/_/g, ' ')}
                        </span>
                        <span className="text-xs font-medium text-slate-600">
                          Similarity: {Math.round(m.similarity_score * 100)}% · Severity: {m.severity}
                        </span>
                      </div>
                      <span className="text-xs font-medium text-slate-700">
                        Status: <strong>{m.status.replace(/_/g, ' ')}</strong>
                      </span>
                    </div>
                    <p className="text-xs text-slate-700">{m.reason}</p>

                    {m.matched_invoice && (
                      <div className="rounded border border-slate-200 bg-white p-2.5 text-xs flex flex-wrap items-center justify-between gap-2">
                        <div>
                          Matched Invoice <strong>#{m.matched_invoice.id}</strong> ({m.matched_invoice.invoice_number || m.matched_invoice.file_name}) ·{' '}
                          {m.matched_invoice.vendor_name_extracted || 'Unknown vendor'} ·{' '}
                          {formatMoney(m.matched_invoice.grand_total, m.matched_invoice.currency)} ·{' '}
                          <span className="font-medium">{m.matched_invoice.status}</span>
                        </div>
                        <Link
                          to={`/invoices/${m.matched_invoice.id}`}
                          className="font-medium text-slate-900 underline"
                        >
                          View Matched Invoice
                        </Link>
                      </div>
                    )}

                    {!isTerminal && m.status === 'open' && (
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            runAction(
                              () =>
                                api.resolveDuplicate(invoice.id, m.id, {
                                  actor,
                                  resolution: 'confirmed_duplicate',
                                  note: 'Confirmed duplicate during clerk review.',
                                }),
                              'Marked as confirmed duplicate.',
                            )
                          }
                          className="rounded-md bg-rose-700 px-3 py-1 text-xs font-medium text-white hover:bg-rose-800"
                        >
                          Confirm Duplicate
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() =>
                            runAction(
                              () =>
                                api.resolveDuplicate(invoice.id, m.id, {
                                  actor,
                                  resolution: 'dismissed_not_duplicate',
                                  note: 'Verified distinct invoice; dismissed duplicate warning.',
                                }),
                              'Duplicate warning dismissed and checks re-evaluated.',
                            )
                          }
                          className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Dismiss (Not Duplicate)
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Extracted & Editable Fields */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-5">
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">Extracted Invoice Fields</h2>
                <p className="text-xs text-slate-500">
                  Review and correct any uncertain values. Original AI/OCR values remain preserved in audit history.
                </p>
              </div>
              {!isTerminal && (
                <button
                  type="button"
                  disabled={busy}
                  onClick={handleSaveCorrections}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" /> Save Corrections
                </button>
              )}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                {fieldLabel('Vendor Name', 'vendor_name')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={vendorName}
                  onChange={(e) => setVendorName(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Vendor Tax ID / ABN / VAT', 'vendor_tax_id')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={vendorTaxId}
                  onChange={(e) => setVendorTaxId(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Vendor Email', 'vendor_email')}
                <input
                  type="email"
                  disabled={isTerminal}
                  value={vendorEmail}
                  onChange={(e) => setVendorEmail(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Vendor Address', 'vendor_address')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={vendorAddress}
                  onChange={(e) => setVendorAddress(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>

              <div>
                {fieldLabel('Invoice Number', 'invoice_number')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={invoiceNumber}
                  onChange={(e) => setInvoiceNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm font-medium disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('PO Number', 'po_number')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={poNumber}
                  onChange={(e) => setPoNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Invoice Date (YYYY-MM-DD)', 'invoice_date')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={invoiceDate}
                  onChange={(e) => setInvoiceDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Due Date (YYYY-MM-DD)', 'due_date')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Currency (ISO)', 'currency')}
                <input
                  type="text"
                  disabled={isTerminal}
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm uppercase disabled:bg-slate-50"
                />
              </div>
            </div>

            {/* Line Items */}
            <div className="space-y-2 pt-2">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Line Items</h3>
                  <ConfidencePill score={fieldConf.line_items} />
                </div>
                {!isTerminal && (
                  <button
                    type="button"
                    onClick={() =>
                      setLineItems((prev) => [
                        ...prev,
                        { description: '', quantity: 1, unit_price: 0, tax_rate: null, line_total: 0 },
                      ])
                    }
                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                  >
                    <Plus className="h-3.5 w-3.5" /> Add Line
                  </button>
                )}
              </div>

              {lineItems.length === 0 ? (
                <p className="text-xs text-slate-400 italic">No line items extracted.</p>
              ) : (
                <div className="overflow-x-auto border border-slate-200 rounded-lg">
                  <table className="w-full text-xs">
                    <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
                      <tr>
                        <th className="px-2.5 py-2 text-left">Description</th>
                        <th className="px-2 py-2 text-right w-16">Qty</th>
                        <th className="px-2 py-2 text-right w-24">Unit Price</th>
                        <th className="px-2 py-2 text-right w-16">Tax %</th>
                        <th className="px-2 py-2 text-right w-24">Line Total</th>
                        {!isTerminal && <th className="px-2 py-2 w-8" />}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {lineItems.map((li, idx) => (
                        <tr key={idx}>
                          <td className="p-1.5">
                            <input
                              type="text"
                              disabled={isTerminal}
                              value={li.description}
                              onChange={(e) => {
                                const next = [...lineItems];
                                next[idx] = { ...next[idx], description: e.target.value };
                                setLineItems(next);
                              }}
                              className="w-full rounded border border-slate-200 px-2 py-1 disabled:bg-slate-50"
                            />
                          </td>
                          <td className="p-1.5">
                            <input
                              type="number"
                              step="any"
                              disabled={isTerminal}
                              value={li.quantity ?? ''}
                              onChange={(e) => {
                                const next = [...lineItems];
                                next[idx] = { ...next[idx], quantity: numOrNull(e.target.value) };
                                setLineItems(next);
                              }}
                              className="w-full rounded border border-slate-200 px-2 py-1 text-right tabular-nums disabled:bg-slate-50"
                            />
                          </td>
                          <td className="p-1.5">
                            <input
                              type="number"
                              step="0.01"
                              disabled={isTerminal}
                              value={li.unit_price ?? ''}
                              onChange={(e) => {
                                const next = [...lineItems];
                                next[idx] = { ...next[idx], unit_price: numOrNull(e.target.value) };
                                setLineItems(next);
                              }}
                              className="w-full rounded border border-slate-200 px-2 py-1 text-right tabular-nums disabled:bg-slate-50"
                            />
                          </td>
                          <td className="p-1.5">
                            <input
                              type="number"
                              step="0.01"
                              disabled={isTerminal}
                              value={li.tax_rate ?? ''}
                              onChange={(e) => {
                                const next = [...lineItems];
                                next[idx] = { ...next[idx], tax_rate: numOrNull(e.target.value) };
                                setLineItems(next);
                              }}
                              className="w-full rounded border border-slate-200 px-2 py-1 text-right tabular-nums disabled:bg-slate-50"
                            />
                          </td>
                          <td className="p-1.5">
                            <input
                              type="number"
                              step="0.01"
                              disabled={isTerminal}
                              value={li.line_total ?? ''}
                              onChange={(e) => {
                                const next = [...lineItems];
                                next[idx] = { ...next[idx], line_total: numOrNull(e.target.value) };
                                setLineItems(next);
                              }}
                              className="w-full rounded border border-slate-200 px-2 py-1 text-right font-medium tabular-nums disabled:bg-slate-50"
                            />
                          </td>
                          {!isTerminal && (
                            <td className="p-1.5 text-center">
                              <button
                                type="button"
                                onClick={() => setLineItems((prev) => prev.filter((_, i) => i !== idx))}
                                className="text-slate-400 hover:text-rose-600"
                                aria-label="Remove line item"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Financial Totals */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2 border-t border-slate-100">
              <div>
                {fieldLabel('Subtotal', 'subtotal')}
                <input
                  type="number"
                  step="0.01"
                  disabled={isTerminal}
                  value={subtotal}
                  onChange={(e) => setSubtotal(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-right tabular-nums disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Tax Amount', 'tax_amount')}
                <input
                  type="number"
                  step="0.01"
                  disabled={isTerminal}
                  value={taxAmount}
                  onChange={(e) => setTaxAmount(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-right tabular-nums disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Discount', 'discount_amount')}
                <input
                  type="number"
                  step="0.01"
                  disabled={isTerminal}
                  value={discountAmount}
                  onChange={(e) => setDiscountAmount(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm text-right tabular-nums disabled:bg-slate-50"
                />
              </div>
              <div>
                {fieldLabel('Grand Total', 'grand_total')}
                <input
                  type="number"
                  step="0.01"
                  disabled={isTerminal}
                  value={grandTotal}
                  onChange={(e) => setGrandTotal(e.target.value)}
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm font-semibold text-right tabular-nums disabled:bg-slate-50"
                />
              </div>
            </div>
          </div>

          {/* Financial Validation Checklist */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <h2 className="text-sm font-semibold text-slate-900">
              Automated Financial &amp; Completeness Checks
            </h2>
            <div className="divide-y divide-slate-100">
              {valChecks.map((chk, i) => {
                const Icon =
                  chk.status === 'pass'
                    ? CheckCircle2
                    : chk.status === 'fail'
                      ? XCircle
                      : chk.status === 'warning'
                        ? AlertTriangle
                        : Info;
                const tone =
                  chk.status === 'pass'
                    ? 'text-emerald-600'
                    : chk.status === 'fail'
                      ? 'text-rose-600'
                      : chk.status === 'warning'
                        ? 'text-amber-600'
                        : 'text-slate-500';
                return (
                  <div key={`${chk.code}-${i}`} className="py-2.5 flex items-start gap-2.5 text-xs">
                    <Icon className={`h-4 w-4 shrink-0 mt-0.5 ${tone}`} />
                    <div className="flex-1">
                      <div className="font-medium text-slate-900">{chk.label}</div>
                      <div className="text-slate-600 mt-0.5">{chk.message}</div>
                      {(chk.expected || chk.actual) && chk.status === 'fail' && (
                        <div className="mt-1 text-[11px] text-slate-500">
                          Expected: <code>{chk.expected}</code> · Actual: <code>{chk.actual}</code>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Human Decision & Approval Bar */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Human Verification Decision</h2>
              <span className="text-xs text-slate-500">Acting as: <strong>{actor}</strong></span>
            </div>

            {isTerminal ? (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 text-xs text-slate-700">
                {invoice.status === 'Approved' ? (
                  <span>
                    Approved by <strong>{invoice.approved_by}</strong> on{' '}
                    {invoice.approved_at ? new Date(invoice.approved_at).toLocaleString() : '—'}. Ready for ERP
                    payment batch export (no automated payment was made).
                  </span>
                ) : (
                  <span>
                    Rejected by <strong>{invoice.rejected_by}</strong>:{' '}
                    <em>{invoice.rejection_reason}</em>
                  </span>
                )}
              </div>
            ) : (
              <div className="space-y-3">
                {hasOpenDuplicates && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-800 flex items-center gap-2">
                    <FileWarning className="h-4 w-4 shrink-0" />
                    Approval is blocked while unresolved or confirmed duplicate flags exist. Resolve or reject above.
                  </div>
                )}

                {hasValFailures && !hasOpenDuplicates && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900 space-y-2">
                    <label className="flex items-center gap-2 font-medium cursor-pointer">
                      <input
                        type="checkbox"
                        checked={overrideWarnings}
                        onChange={(e) => setOverrideWarnings(e.target.checked)}
                      />
                      Override validation failures (requires written justification note below)
                    </label>
                  </div>
                )}

                <input
                  type="text"
                  value={approveNote}
                  onChange={(e) => setApproveNote(e.target.value)}
                  placeholder="Optional review / approval note..."
                  className="w-full rounded-lg border border-slate-200 px-3 py-2 text-xs"
                />

                <div className="flex flex-wrap items-center gap-2.5">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      runAction(
                        () => api.markReviewed(invoice.id, actor, approveNote || undefined),
                        'Invoice marked as reviewed.',
                      )
                    }
                    className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-xs font-medium text-slate-800 hover:bg-slate-50"
                  >
                    Mark Reviewed
                  </button>

                  <button
                    type="button"
                    disabled={busy || hasOpenDuplicates}
                    onClick={() =>
                      runAction(
                        () =>
                          api.approveInvoice(invoice.id, {
                            actor,
                            note: approveNote || undefined,
                            confirm_override_warnings: overrideWarnings,
                          }),
                        'Invoice approved by human clerk.',
                      )
                    }
                    className="rounded-lg bg-emerald-700 px-4 py-2 text-xs font-medium text-white hover:bg-emerald-800 disabled:opacity-40"
                  >
                    Approve Invoice
                  </button>

                  <button
                    type="button"
                    disabled={busy}
                    onClick={() => setShowRejectBox((v) => !v)}
                    className="rounded-lg border border-rose-300 bg-rose-50 px-3.5 py-2 text-xs font-medium text-rose-800 hover:bg-rose-100"
                  >
                    Reject Invoice
                  </button>
                </div>

                {showRejectBox && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 space-y-2">
                    <textarea
                      rows={2}
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder="Enter reason for rejection (e.g., Duplicate of INV-2026-1001, incorrect billing)..."
                      className="w-full rounded border border-rose-200 bg-white p-2 text-xs"
                    />
                    <button
                      type="button"
                      disabled={busy || rejectReason.trim().length < 3}
                      onClick={() =>
                        runAction(
                          () => api.rejectInvoice(invoice.id, actor, rejectReason.trim()),
                          'Invoice rejected.',
                        )
                      }
                      className="rounded bg-rose-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-rose-800 disabled:opacity-40"
                    >
                      Confirm Rejection
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Review Notes & Audit Trail */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Review Notes</h3>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={newNote}
                  onChange={(e) => setNewNote(e.target.value)}
                  placeholder="Add an audit note..."
                  className="flex-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
                />
                <button
                  type="button"
                  disabled={busy || !newNote.trim()}
                  onClick={handleAddNote}
                  className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs font-medium text-white disabled:opacity-40"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {invoice.review_notes.length === 0 ? (
                  <p className="text-xs text-slate-400">No review notes yet.</p>
                ) : (
                  invoice.review_notes.map((n) => (
                    <div key={n.id} className="rounded-lg bg-slate-50 p-2.5 text-xs">
                      <div className="flex justify-between text-[11px] text-slate-500">
                        <span className="font-medium text-slate-700">{n.author}</span>
                        <span>{new Date(n.created_at).toLocaleString()}</span>
                      </div>
                      <p className="mt-1 text-slate-700">{n.note}</p>
                    </div>
                  ))
                )}
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-500">Invoice Audit Trail</h3>
              <div className="space-y-2 max-h-64 overflow-y-auto">
                {invoice.audit_logs.map((log) => (
                  <div key={log.id} className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs">
                    <div className="flex justify-between items-center">
                      <span className="font-semibold text-slate-800">{log.action}</span>
                      <span className="text-[11px] text-slate-400">
                        {new Date(log.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500 mt-0.5">Actor: {log.actor}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
