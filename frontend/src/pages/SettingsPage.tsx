import { useEffect, useState } from 'react';
import { Shield, Save } from 'lucide-react';
import { api } from '../api/client';
import type { AppSettings } from '../types/invoice';
import { ExtractionModeBadge } from '../components/StatusBadge';

export function SettingsPage({ actor }: { actor: string }) {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [roundingTolerance, setRoundingTolerance] = useState('0.02');
  const [confidenceThreshold, setConfidenceThreshold] = useState('0.80');
  const [defaultCurrency, setDefaultCurrency] = useState('USD');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.getSettings().then((s) => {
      setSettings(s);
      setRoundingTolerance(String(s.rounding_tolerance));
      setConfidenceThreshold(String(s.confidence_threshold));
      setDefaultCurrency(s.default_currency);
    });
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      const updated = await api.updateSettings({
        rounding_tolerance: Number(roundingTolerance),
        confidence_threshold: Number(confidenceThreshold),
        default_currency: defaultCurrency.trim().toUpperCase(),
        actor,
      });
      setSettings(updated);
      setStatusMsg('Verification settings saved and pending invoices re-evaluated.');
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : 'Failed to update settings.');
    } finally {
      setSaving(false);
    }
  };

  if (!settings) {
    return <div className="py-10 text-center text-sm text-slate-500">Loading configuration...</div>;
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Verification &amp; System Settings</h1>
        <p className="text-sm text-slate-500">
          Configure validation tolerances, review confidence thresholds, and inspect active AI/OCR engines.
        </p>
      </div>

      <form onSubmit={handleSave} className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
        <h2 className="text-sm font-semibold text-slate-900">Validation &amp; Threshold Rules</h2>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Rounding Tolerance (±)
            </label>
            <input
              type="number"
              step="0.01"
              min="0"
              max="10"
              value={roundingTolerance}
              onChange={(e) => setRoundingTolerance(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
            />
            <p className="text-[11px] text-slate-400 mt-1">Allowed cent variance on totals</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Confidence Threshold (0.1–1.0)
            </label>
            <input
              type="number"
              step="0.05"
              min="0.1"
              max="1"
              value={confidenceThreshold}
              onChange={(e) => setConfidenceThreshold(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm tabular-nums"
            />
            <p className="text-[11px] text-slate-400 mt-1">Fields below this require review</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">
              Default Currency
            </label>
            <input
              type="text"
              maxLength={8}
              value={defaultCurrency}
              onChange={(e) => setDefaultCurrency(e.target.value)}
              className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm uppercase"
            />
            <p className="text-[11px] text-slate-400 mt-1">ISO 4217 fallback</p>
          </div>
        </div>

        {statusMsg && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800">
            {statusMsg}
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" /> Save Settings
        </button>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-3 text-xs">
        <h2 className="text-sm font-semibold text-slate-900">AI &amp; OCR Runtime Status</h2>
        <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
          <span className="text-slate-600">Active Extraction Mode</span>
          <ExtractionModeBadge mode={settings.ai_mode} />
        </div>
        <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
          <span className="text-slate-600">Gemini API Key Configured (Backend Env)</span>
          <span className="font-medium text-slate-900">{settings.gemini_configured ? 'Yes' : 'No (Demo Mode)'}</span>
        </div>
        <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
          <span className="text-slate-600">Configured Gemini Model</span>
          <span className="font-mono text-slate-800">{settings.gemini_model}</span>
        </div>
        <div className="flex items-center justify-between py-1.5 border-b border-slate-100">
          <span className="text-slate-600">Available OCR / Text Engines</span>
          <span className="font-mono text-slate-800">{settings.ocr_available_engines.join(', ')}</span>
        </div>
        <div className="flex items-center justify-between py-1.5">
          <span className="text-slate-600">Max Upload Size</span>
          <span className="font-medium text-slate-900">{settings.max_file_size_mb} MB</span>
        </div>
      </div>

      <div className="rounded-xl border border-amber-200 bg-amber-50 p-5 text-xs text-amber-900 space-y-2">
        <div className="flex items-center gap-2 font-semibold">
          <Shield className="h-4 w-4" /> MVP Security &amp; Production Readiness Limitations
        </div>
        <ul className="list-disc pl-4 space-y-1 leading-relaxed">
          <li>
            <strong>Authentication &amp; RBAC:</strong> This MVP uses a single-workspace clerk identity selector
            for audit attribution. Production deployment at the council must integrate SSO (e.g., Microsoft Entra ID)
            and enforce separation of duties (uploader vs. approver).
          </li>
          <li>
            <strong>API Keys:</strong> The Gemini API key is strictly read on the backend via environment variables
            and is never exposed to frontend bundles.
          </li>
          <li>
            <strong>File Security:</strong> Uploaded documents are validated by magic bytes, renamed to UUIDs, stored
            outside executable paths, and served with <code>X-Content-Type-Options: nosniff</code>.
          </li>
        </ul>
      </div>
    </div>
  );
}
