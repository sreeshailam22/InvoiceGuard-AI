import { useEffect, useRef, useState, type DragEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  FileText,
  ShieldAlert,
  UploadCloud,
  X,
} from 'lucide-react';
import { ApiError, uploadInvoiceWithProgress } from '../api/client';
import type { ExactDuplicateDetail, InvoiceDetail } from '../types/invoice';
import { ExtractionModeBadge, StatusBadge, formatMoney } from '../components/StatusBadge';

const ALLOWED_EXTS = ['.pdf', '.jpg', '.jpeg', '.png'];
const MAX_BYTES = 10 * 1024 * 1024;

export function UploadPage({ actor }: { actor: string }) {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [exactDup, setExactDup] = useState<ExactDuplicateDetail | null>(null);
  const [uploadedResult, setUploadedResult] = useState<InvoiceDetail | null>(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const validateAndSelect = (file: File) => {
    setErrorMsg(null);
    setExactDup(null);
    setUploadedResult(null);

    const lower = file.name.toLowerCase();
    const validExt = ALLOWED_EXTS.some((ext) => lower.endsWith(ext));
    if (!validExt) {
      setErrorMsg('Invalid file type. Only PDF, JPG, JPEG, and PNG files are accepted.');
      return;
    }
    if (file.size === 0) {
      setErrorMsg('The selected file is empty.');
      return;
    }
    if (file.size > MAX_BYTES) {
      setErrorMsg('File exceeds the 10 MB upload size limit.');
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) validateAndSelect(file);
  };

  const clearSelection = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setSelectedFile(null);
    setPreviewUrl(null);
    setErrorMsg(null);
    setExactDup(null);
    setProgress(0);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleUpload = async (allowQuarantine = false) => {
    if (!selectedFile) return;
    setUploading(true);
    setProgress(0);
    setErrorMsg(null);
    if (!allowQuarantine) setExactDup(null);

    try {
      const result = await uploadInvoiceWithProgress(selectedFile, {
        actor,
        allowDuplicateQuarantine: allowQuarantine,
        onProgress: setProgress,
      });
      setUploadedResult(result);
      setExactDup(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        const detail = err.detail as ExactDuplicateDetail;
        if (detail?.code === 'EXACT_DUPLICATE_DOCUMENT') {
          setExactDup(detail);
          return;
        }
      }
      setErrorMsg(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Upload Supplier Invoice</h1>
        <p className="text-sm text-slate-500">
          Upload a PDF or scanned image (JPG/PNG). InvoiceGuard extracts fields, checks math, and screens for duplicates.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Left: Dropzone & Upload Controls */}
        <div className="space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition-colors ${
              dragActive
                ? 'border-slate-900 bg-slate-100'
                : 'border-slate-300 bg-white hover:border-slate-400'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".pdf,.jpg,.jpeg,.png"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) validateAndSelect(file);
              }}
            />
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-slate-100 text-slate-700">
              <UploadCloud className="h-6 w-6" />
            </div>
            <p className="mt-3 text-sm font-medium text-slate-900">
              Drag and drop an invoice here, or click to browse
            </p>
            <p className="mt-1 text-xs text-slate-500">
              Supported formats: PDF, JPG, PNG · Maximum size: 10 MB · Files are never executed
            </p>
          </div>

          {selectedFile && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0">
                  <FileText className="h-5 w-5 text-slate-500 shrink-0" />
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-slate-900 truncate">{selectedFile.name}</div>
                    <div className="text-xs text-slate-500">
                      {(selectedFile.size / 1024).toFixed(1)} KB · {selectedFile.type || 'document'}
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={clearSelection}
                  className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
                  aria-label="Remove file"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              {uploading && (
                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-slate-600">
                    <span>Uploading &amp; running extraction + checks...</span>
                    <span className="tabular-nums">{progress}%</span>
                  </div>
                  <div className="h-2 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full bg-slate-900 transition-all" style={{ width: `${progress}%` }} />
                  </div>
                </div>
              )}

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => handleUpload(false)}
                  className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                >
                  {uploading ? 'Processing Invoice...' : 'Upload & Verify Invoice'}
                </button>
              </div>
            </div>
          )}

          {errorMsg && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 flex items-start gap-3 text-sm text-rose-800">
              <AlertTriangle className="h-5 w-5 shrink-0 mt-0.5" />
              <div>{errorMsg}</div>
            </div>
          )}

          {/* Exact Duplicate Blocked Warning */}
          {exactDup && (
            <div className="rounded-xl border border-rose-300 bg-rose-50 p-5 space-y-3">
              <div className="flex items-start gap-3">
                <ShieldAlert className="h-5 w-5 text-rose-700 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <h3 className="text-sm font-semibold text-rose-900">
                    Exact Duplicate Document Blocked
                  </h3>
                  <p className="text-xs text-rose-800 leading-relaxed">{exactDup.message}</p>
                </div>
              </div>

              <div className="rounded-lg border border-rose-200 bg-white p-3 text-xs space-y-1">
                <div className="font-medium text-slate-900">
                  Existing Invoice #{exactDup.existing_invoice.id}:{' '}
                  {exactDup.existing_invoice.invoice_number || exactDup.existing_invoice.file_name}
                </div>
                <div className="text-slate-600">
                  Vendor: {exactDup.existing_invoice.vendor_name_extracted || 'Unknown'} · Total:{' '}
                  {formatMoney(exactDup.existing_invoice.grand_total, exactDup.existing_invoice.currency)} ·
                  Status: <strong>{exactDup.existing_invoice.status}</strong>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2 pt-1">
                <Link
                  to={`/invoices/${exactDup.existing_invoice.id}`}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
                >
                  Inspect Existing Invoice #{exactDup.existing_invoice.id}
                </Link>
                <button
                  type="button"
                  disabled={uploading}
                  onClick={() => handleUpload(true)}
                  className="rounded-lg border border-rose-300 bg-white px-3 py-1.5 text-xs font-medium text-rose-800 hover:bg-rose-100"
                >
                  Log as Quarantined Duplicate for Investigation
                </button>
              </div>
            </div>
          )}

          {/* Successful Upload Summary */}
          {uploadedResult && (
            <div className="rounded-xl border border-emerald-200 bg-white p-5 space-y-3 shadow-sm">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-emerald-800 font-semibold text-sm">
                  <CheckCircle2 className="h-5 w-5" />
                  Invoice #{uploadedResult.id} Processed
                </div>
                <div className="flex items-center gap-2">
                  <ExtractionModeBadge mode={uploadedResult.extraction_mode} />
                  <StatusBadge status={uploadedResult.status} />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-2 text-xs text-slate-600 bg-slate-50 rounded-lg p-3">
                <div>
                  <span className="text-slate-400">Vendor:</span>{' '}
                  <strong className="text-slate-900">{uploadedResult.vendor_name_extracted || 'Missing'}</strong>
                </div>
                <div>
                  <span className="text-slate-400">Invoice #:</span>{' '}
                  <strong className="text-slate-900">{uploadedResult.invoice_number || 'Missing'}</strong>
                </div>
                <div>
                  <span className="text-slate-400">Grand Total:</span>{' '}
                  <strong className="text-slate-900">
                    {formatMoney(uploadedResult.grand_total, uploadedResult.currency)}
                  </strong>
                </div>
                <div>
                  <span className="text-slate-400">Recommendation:</span>{' '}
                  <strong className="text-slate-900">{uploadedResult.recommendation}</strong>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => navigate(`/invoices/${uploadedResult.id}`)}
                  className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800"
                >
                  Open Invoice Verification View
                </button>
                <button
                  type="button"
                  onClick={clearSelection}
                  className="rounded-lg border border-slate-200 px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  Upload Another
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Right: Document Preview */}
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden flex flex-col min-h-[480px]">
          <div className="border-b border-slate-200 px-4 py-3 text-xs font-semibold text-slate-700 bg-slate-50">
            Document Preview
          </div>
          <div className="flex-1 flex items-center justify-center bg-slate-100 p-3">
            {!previewUrl || !selectedFile ? (
              <p className="text-xs text-slate-400">Select a PDF or image file to preview it here before uploading.</p>
            ) : selectedFile.name.toLowerCase().endsWith('.pdf') ? (
              <iframe title="Invoice PDF Preview" src={previewUrl} className="w-full h-[520px] rounded border bg-white" />
            ) : (
              <img
                src={previewUrl}
                alt="Selected invoice preview"
                className="max-h-[520px] w-auto object-contain rounded border bg-white shadow-sm"
              />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
