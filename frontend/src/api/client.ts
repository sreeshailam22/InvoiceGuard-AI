import type {
  AppSettings,
  AuditLog,
  DashboardStats,
  DuplicateMatch,
  ExactDuplicateDetail,
  InvoiceDetail,
  InvoiceSummary,
  LineItemInput,
  ReviewNote,
} from '../types/invoice';

const RAW_ENV_BASE = (import.meta.env.VITE_API_BASE_URL || '').trim().replace(/\/+$/, '');
const DEFAULT_PROD_API = 'https://invoiceguard-ai-1-btys.onrender.com';
const API_BASE =
  RAW_ENV_BASE ||
  (typeof window !== 'undefined' && ['localhost', '127.0.0.1'].includes(window.location.hostname)
    ? window.location.port === '5173'
      ? 'http://127.0.0.1:8000'
      : ''
    : typeof window !== 'undefined'
      ? DEFAULT_PROD_API
      : '');

export class ApiError extends Error {
  status: number;
  detail: unknown;

  constructor(message: string, status: number, detail?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...init?.headers,
    },
  });

  const text = await res.text();
  let parsed: any = null;
  let isValidJson = false;
  if (text) {
    try {
      parsed = JSON.parse(text);
      isValidJson = true;
    } catch {
      parsed = text;
    }
  }

  if (!res.ok) {
    if (
      res.status === 404 &&
      !API_BASE &&
      typeof window !== 'undefined' &&
      !['localhost', '127.0.0.1'].includes(window.location.hostname)
    ) {
      throw new ApiError(
        'Backend API is not connected (VITE_API_BASE_URL is not set in Vercel, so /api requests returned 404). Deploy the backend on Render, set VITE_API_BASE_URL in Vercel Environment Variables, and redeploy.',
        res.status,
        parsed,
      );
    }
    const message =
      typeof parsed?.detail === 'string'
        ? parsed.detail
        : parsed?.detail?.message || `Request failed with status ${res.status}`;
    throw new ApiError(message, res.status, parsed?.detail ?? parsed);
  }

  if (text && !isValidJson) {
    throw new ApiError(
      'Backend API is not connected (received HTML/non-JSON response). On Vercel, set VITE_API_BASE_URL to your deployed Render backend URL and redeploy.',
      res.status,
      parsed,
    );
  }

  return parsed as T;
}

export function getInvoiceFileUrl(invoiceId: number): string {
  return `${API_BASE}/api/invoices/${invoiceId}/file`;
}

export function uploadInvoiceWithProgress(
  file: File,
  options: {
    actor: string;
    allowDuplicateQuarantine?: boolean;
    onProgress?: (percent: number) => void;
  },
): Promise<InvoiceDetail> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const formData = new FormData();
    formData.append('file', file);
    formData.append('actor', options.actor || 'AP Clerk');
    formData.append('allow_duplicate_quarantine', String(Boolean(options.allowDuplicateQuarantine)));

    xhr.open('POST', `${API_BASE}/api/invoices/upload`);

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && options.onProgress) {
        const pct = Math.round((evt.loaded / evt.total) * 100);
        options.onProgress(pct);
      }
    };

    xhr.onload = () => {
      let body: any = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        body = xhr.responseText;
      }

      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(body as InvoiceDetail);
        return;
      }

      const detail = body?.detail;
      const msg =
        typeof detail === 'string'
          ? detail
          : (detail as ExactDuplicateDetail)?.message || `Upload failed (${xhr.status})`;
      reject(new ApiError(msg, xhr.status, detail));
    };

    xhr.onerror = () => {
      reject(new ApiError('Network error while uploading invoice. Is the backend running?', 0));
    };

    xhr.send(formData);
  });
}

export const api = {
  getDashboardStats: () => request<DashboardStats>('/api/dashboard/stats'),

  listInvoices: (params?: { status?: string; search?: string; extraction_mode?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.search) qs.set('search', params.search);
    if (params?.extraction_mode) qs.set('extraction_mode', params.extraction_mode);
    const query = qs.toString();
    return request<InvoiceSummary[]>(`/api/invoices${query ? `?${query}` : ''}`);
  },

  getInvoice: (id: number) => request<InvoiceDetail>(`/api/invoices/${id}`),

  updateInvoice: (
    id: number,
    payload: {
      actor: string;
      vendor_name_extracted?: string | null;
      vendor_address?: string | null;
      vendor_email?: string | null;
      vendor_tax_id?: string | null;
      invoice_number?: string | null;
      invoice_date?: string | null;
      due_date?: string | null;
      po_number?: string | null;
      currency?: string | null;
      subtotal?: number | null;
      tax_amount?: number | null;
      discount_amount?: number | null;
      grand_total?: number | null;
      line_items?: LineItemInput[];
    },
  ) =>
    request<InvoiceDetail>(`/api/invoices/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  addNote: (id: number, actor: string, note: string) =>
    request<ReviewNote>(`/api/invoices/${id}/notes`, {
      method: 'POST',
      body: JSON.stringify({ actor, note }),
    }),

  markReviewed: (id: number, actor: string, note?: string) =>
    request<InvoiceDetail>(`/api/invoices/${id}/review`, {
      method: 'POST',
      body: JSON.stringify({ actor, note }),
    }),

  approveInvoice: (
    id: number,
    payload: { actor: string; note?: string; confirm_override_warnings?: boolean },
  ) =>
    request<InvoiceDetail>(`/api/invoices/${id}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  rejectInvoice: (id: number, actor: string, reason: string) =>
    request<InvoiceDetail>(`/api/invoices/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ actor, reason }),
    }),

  listDuplicates: (status?: string) => {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    return request<DuplicateMatch[]>(`/api/duplicates${qs}`);
  },

  resolveDuplicate: (
    invoiceId: number,
    matchId: number,
    payload: { actor: string; resolution: 'confirmed_duplicate' | 'dismissed_not_duplicate'; note?: string },
  ) =>
    request<InvoiceDetail>(`/api/invoices/${invoiceId}/duplicates/${matchId}/resolve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listAuditLogs: (params?: { action?: string; invoice_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.action) qs.set('action', params.action);
    if (params?.invoice_id) qs.set('invoice_id', String(params.invoice_id));
    const query = qs.toString();
    return request<AuditLog[]>(`/api/audit-logs${query ? `?${query}` : ''}`);
  },

  getSettings: () => request<AppSettings>('/api/settings'),

  updateSettings: (payload: {
    rounding_tolerance: number;
    confidence_threshold: number;
    default_currency: string;
    actor: string;
  }) =>
    request<AppSettings>('/api/settings', {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  loadSampleInvoices: () =>
    request<{ status: string; created: number; skipped: number }>('/api/demo/load-samples', {
      method: 'POST',
    }),
};
