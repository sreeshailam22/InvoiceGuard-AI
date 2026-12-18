import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Copy,
  ShieldCheck,
  Sparkles,
  XCircle,
  Cpu,
} from 'lucide-react';
import type { InvoiceStatus } from '../types/invoice';

const STATUS_STYLES: Record<string, { classes: string; icon: typeof Clock }> = {
  Processing: {
    classes: 'bg-slate-100 text-slate-700 border-slate-200',
    icon: Clock,
  },
  'Needs Review': {
    classes: 'bg-amber-50 text-amber-800 border-amber-200',
    icon: AlertTriangle,
  },
  'Potential Duplicate': {
    classes: 'bg-rose-50 text-rose-800 border-rose-200',
    icon: Copy,
  },
  'Ready for Human Approval': {
    classes: 'bg-blue-50 text-blue-800 border-blue-200',
    icon: ShieldCheck,
  },
  Approved: {
    classes: 'bg-emerald-50 text-emerald-800 border-emerald-200',
    icon: CheckCircle2,
  },
  Rejected: {
    classes: 'bg-slate-100 text-slate-600 border-slate-300',
    icon: XCircle,
  },
};

export function StatusBadge({ status }: { status: InvoiceStatus | string }) {
  const cfg = STATUS_STYLES[status] || STATUS_STYLES.Processing;
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.classes}`}
    >
      <Icon className="h-3.5 w-3.5 shrink-0" />
      {status}
    </span>
  );
}

export function ExtractionModeBadge({ mode }: { mode: string }) {
  if (mode === 'gemini_ai') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-700">
        <Sparkles className="h-3 w-3" />
        Gemini AI
      </span>
    );
  }
  if (mode === 'demo_deterministic') {
    return (
      <span
        title="Demo Deterministic Mode: Rule-based parser on OCR/PDF text (no Gemini API key set)"
        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700"
      >
        <Cpu className="h-3 w-3" />
        Demo Parser
      </span>
    );
  }
  if (mode === 'failed') {
    return (
      <span className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700">
        <XCircle className="h-3 w-3" />
        Extraction Failed
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600">
      {mode}
    </span>
  );
}

export function ConfidencePill({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined) {
    return (
      <span className="inline-flex items-center rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500">
        N/A
      </span>
    );
  }
  const pct = Math.round(score * 100);
  const color =
    pct >= 85
      ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
      : pct >= 70
        ? 'bg-amber-50 text-amber-800 border-amber-200'
        : 'bg-rose-50 text-rose-700 border-rose-200';
  return (
    <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[11px] font-medium tabular-nums ${color}`}>
      {pct}%
    </span>
  );
}

export function formatMoney(amount: number | null | undefined, currency?: string | null): string {
  if (amount === null || amount === undefined) return '—';
  const code = currency || 'USD';
  try {
    return new Intl.NumberFormat('en-US', {
      style: 'currency',
      currency: code,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(amount);
  } catch {
    return `${code} ${amount.toFixed(2)}`;
  }
}
