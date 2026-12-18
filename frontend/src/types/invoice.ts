export type InvoiceStatus =
  | 'Processing'
  | 'Needs Review'
  | 'Potential Duplicate'
  | 'Ready for Human Approval'
  | 'Rejected'
  | 'Approved';

export interface LineItem {
  id: number;
  line_index: number;
  description: string;
  quantity: number | null;
  unit_price: number | null;
  tax_rate: number | null;
  line_total: number | null;
  confidence: number | null;
}

export interface LineItemInput {
  description: string;
  quantity: number | null;
  unit_price: number | null;
  tax_rate: number | null;
  line_total: number | null;
}

export interface ValidationCheck {
  code: string;
  label: string;
  status: 'pass' | 'warning' | 'fail' | 'info';
  message: string;
  expected?: string | null;
  actual?: string | null;
}

export interface DuplicateInvoicePreview {
  id: number;
  file_name: string;
  vendor_name_extracted: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  grand_total: number | null;
  currency: string | null;
  status: string;
  created_at: string;
}

export interface DuplicateMatch {
  id: number;
  invoice_id: number;
  matched_invoice_id: number;
  match_type: string;
  severity: 'high' | 'medium' | 'low';
  similarity_score: number;
  reason: string;
  status: 'open' | 'confirmed_duplicate' | 'dismissed_not_duplicate';
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  matched_invoice: DuplicateInvoicePreview | null;
}

export interface ReviewNote {
  id: number;
  invoice_id: number;
  author: string;
  note: string;
  created_at: string;
}

export interface AuditLog {
  id: number;
  invoice_id: number | null;
  action: string;
  actor: string;
  details_json: Record<string, unknown> | null;
  created_at: string;
}

export interface InvoiceSummary {
  id: number;
  file_name: string;
  mime_type: string;
  status: InvoiceStatus;
  extraction_mode: string;
  ocr_engine: string;
  vendor_name_extracted: string | null;
  invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  currency: string | null;
  grand_total: number | null;
  overall_confidence: number | null;
  recommendation: string | null;
  is_exact_duplicate_quarantined: boolean;
  duplicate_count: number;
  validation_issue_count: number;
  created_at: string;
  updated_at: string;
}

export interface RiskAssessment {
  extraction_confidence: {
    overall_score: number | null;
    threshold: number;
    low_confidence_fields: string[];
    uncertain_fields: string[];
    extraction_mode: string;
    ocr_engine: string;
    summary: string;
  };
  validation_results: {
    passed_count: number;
    warning_count: number;
    failed_count: number;
    summary: string;
  };
  duplicate_risk: {
    has_open_duplicates: boolean;
    highest_severity: string;
    open_match_count: number;
    summary: string;
  };
  overall_recommendation: {
    status: InvoiceStatus;
    headline: string;
    reasons: string[];
    human_approval_required: boolean;
  };
}

export interface InvoiceDetail {
  id: number;
  vendor_id: number | null;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  file_hash: string;
  status: InvoiceStatus;
  extraction_mode: string;
  ocr_engine: string;
  raw_extracted_text: string | null;
  extraction_error: string | null;
  vendor_name_extracted: string | null;
  vendor_address: string | null;
  vendor_email: string | null;
  vendor_tax_id: string | null;
  invoice_number: string | null;
  normalized_invoice_number: string | null;
  invoice_date: string | null;
  due_date: string | null;
  po_number: string | null;
  currency: string | null;
  subtotal: number | null;
  tax_amount: number | null;
  discount_amount: number | null;
  grand_total: number | null;
  overall_confidence: number | null;
  recommendation: string | null;
  is_exact_duplicate_quarantined: boolean;
  original_extraction_json: Record<string, unknown> | null;
  confidence_scores_json: {
    ocr_confidence?: number | null;
    field_confidence?: Record<string, number | null>;
    uncertain_fields?: string[];
    extraction_notes?: string[];
  } | null;
  validation_results_json: {
    passed_count: number;
    warning_count: number;
    failed_count: number;
    rounding_tolerance: number;
    checks: ValidationCheck[];
    summary: string;
  } | null;
  risk_assessment_json: RiskAssessment | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  approved_by: string | null;
  approved_at: string | null;
  rejected_by: string | null;
  rejected_at: string | null;
  rejection_reason: string | null;
  created_at: string;
  updated_at: string;
  line_items: LineItem[];
  duplicate_matches: DuplicateMatch[];
  review_notes: ReviewNote[];
  audit_logs: AuditLog[];
}

export interface DashboardStats {
  total_invoices: number;
  awaiting_review: number;
  potential_duplicates: number;
  extraction_errors: number;
  ready_for_approval: number;
  approved_count: number;
  rejected_count: number;
  total_invoice_value: number;
  approved_value: number;
  currency_breakdown: Record<string, number>;
  status_breakdown: Record<string, number>;
  ai_mode: string;
  recent_invoices: InvoiceSummary[];
}

export interface AppSettings {
  rounding_tolerance: number;
  confidence_threshold: number;
  default_currency: string;
  ai_mode: string;
  gemini_model: string;
  gemini_configured: boolean;
  ocr_available_engines: string[];
  max_file_size_mb: number;
}

export interface ExactDuplicateDetail {
  code: 'EXACT_DUPLICATE_DOCUMENT';
  message: string;
  existing_invoice: DuplicateInvoicePreview;
}
