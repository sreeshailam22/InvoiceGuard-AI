import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { StatusBadge, ConfidencePill, formatMoney } from '../components/StatusBadge';
import { DashboardPage } from '../pages/DashboardPage';
import { UploadPage } from '../pages/UploadPage';

describe('StatusBadge and helpers', () => {
  it('renders invoice status and confidence pills accurately', () => {
    render(
      <div>
        <StatusBadge status="Potential Duplicate" />
        <ConfidencePill score={0.92} />
        <ConfidencePill score={null} />
      </div>,
    );
    expect(screen.getByText('Potential Duplicate')).toBeInTheDocument();
    expect(screen.getByText('92%')).toBeInTheDocument();
    expect(screen.getByText('N/A')).toBeInTheDocument();
  });

  it('formats currency safely', () => {
    expect(formatMoney(1650, 'USD')).toBe('$1,650.00');
    expect(formatMoney(null, 'USD')).toBe('—');
  });
});

describe('DashboardPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders real KPI statistics from API response', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          total_invoices: 5,
          awaiting_review: 3,
          potential_duplicates: 1,
          extraction_errors: 1,
          ready_for_approval: 1,
          approved_count: 1,
          rejected_count: 1,
          total_invoice_value: 4245.0,
          approved_value: 1650.0,
          currency_breakdown: { USD: 4245.0 },
          status_breakdown: {
            'Needs Review': 1,
            'Potential Duplicate': 1,
            'Ready for Human Approval': 1,
            Approved: 1,
            Rejected: 1,
          },
          ai_mode: 'demo_deterministic',
          recent_invoices: [],
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    );

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText('Accounts Payable Dashboard')).toBeInTheDocument();
    });
    expect(screen.getAllByText('$4,245.00').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Demo Deterministic Mode active/i)).toBeInTheDocument();
  });

  it('shows clear configuration error instead of crashing when API returns HTML fallback', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      new Response('<!doctype html><html><body>SPA</body></html>', {
        status: 200,
        headers: { 'Content-Type': 'text/html' },
      }),
    );

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Backend API is not connected/i)).toBeInTheDocument();
    });
  });
});

describe('UploadPage', () => {
  it('displays upload dropzone and supported format constraints', () => {
    render(
      <MemoryRouter>
        <UploadPage actor="Tester" />
      </MemoryRouter>,
    );
    expect(screen.getByText(/Drag and drop an invoice here/i)).toBeInTheDocument();
    expect(screen.getByText(/Supported formats: PDF, JPG, PNG/i)).toBeInTheDocument();
  });
});
