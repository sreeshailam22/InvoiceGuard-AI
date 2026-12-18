"""Pydantic schemas for AI extraction validation and REST API contracts."""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


InvoiceStatus = Literal[
    "Processing",
    "Needs Review",
    "Potential Duplicate",
    "Ready for Human Approval",
    "Rejected",
    "Approved",
]


class ExtractedLineItemSchema(BaseModel):
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    tax_rate: float | None = None
    line_total: float | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class AIExtractionResult(BaseModel):
    """Strict schema used to validate structured extraction output from Gemini or Demo parser."""

    vendor_name: str | None = None
    vendor_address: str | None = None
    vendor_email: str | None = None
    vendor_tax_id: str | None = None

    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    currency: str | None = None

    subtotal: float | None = None
    tax_amount: float | None = None
    discount_amount: float | None = None
    grand_total: float | None = None

    line_items: list[ExtractedLineItemSchema] = Field(default_factory=list)
    field_confidence: dict[str, float | None] = Field(default_factory=dict)
    uncertain_fields: list[str] = Field(default_factory=list)
    extraction_notes: list[str] = Field(default_factory=list)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> str | None:
        if value is None:
            return None
        text = str(value).strip().upper()
        return text or None


class LineItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    line_index: int
    description: str
    quantity: float | None = None
    unit_price: float | None = None
    tax_rate: float | None = None
    line_total: float | None = None
    confidence: float | None = None


class LineItemUpdate(BaseModel):
    description: str = Field(min_length=1, max_length=1000)
    quantity: float | None = None
    unit_price: float | None = None
    tax_rate: float | None = None
    line_total: float | None = None


class ValidationCheckOut(BaseModel):
    code: str
    label: str
    status: Literal["pass", "warning", "fail", "info"]
    message: str
    expected: str | None = None
    actual: str | None = None


class DuplicateInvoicePreview(BaseModel):
    id: int
    file_name: str
    vendor_name_extracted: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    grand_total: float | None = None
    currency: str | None = None
    status: str
    created_at: datetime


class DuplicateMatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    matched_invoice_id: int
    match_type: str
    severity: str
    similarity_score: float
    reason: str
    status: str
    resolved_by: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    matched_invoice: DuplicateInvoicePreview | None = None


class ReviewNoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int
    author: str
    note: str
    created_at: datetime


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    invoice_id: int | None = None
    action: str
    actor: str
    details_json: dict[str, Any] | None = None
    created_at: datetime


class InvoiceSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    file_name: str
    mime_type: str
    status: str
    extraction_mode: str
    ocr_engine: str
    vendor_name_extracted: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    currency: str | None = None
    grand_total: float | None = None
    overall_confidence: float | None = None
    recommendation: str | None = None
    is_exact_duplicate_quarantined: bool
    duplicate_count: int = 0
    validation_issue_count: int = 0
    created_at: datetime
    updated_at: datetime


class InvoiceDetailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vendor_id: int | None = None
    file_name: str
    mime_type: str
    file_size_bytes: int
    file_hash: str
    status: str
    extraction_mode: str
    ocr_engine: str
    raw_extracted_text: str | None = None
    extraction_error: str | None = None

    vendor_name_extracted: str | None = None
    vendor_address: str | None = None
    vendor_email: str | None = None
    vendor_tax_id: str | None = None

    invoice_number: str | None = None
    normalized_invoice_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    po_number: str | None = None
    currency: str | None = None

    subtotal: float | None = None
    tax_amount: float | None = None
    discount_amount: float | None = None
    grand_total: float | None = None

    overall_confidence: float | None = None
    recommendation: str | None = None
    is_exact_duplicate_quarantined: bool

    original_extraction_json: dict[str, Any] | None = None
    confidence_scores_json: dict[str, Any] | None = None
    validation_results_json: dict[str, Any] | None = None
    risk_assessment_json: dict[str, Any] | None = None

    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    approved_by: str | None = None
    approved_at: datetime | None = None
    rejected_by: str | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None

    created_at: datetime
    updated_at: datetime

    line_items: list[LineItemOut] = Field(default_factory=list)
    duplicate_matches: list[DuplicateMatchOut] = Field(default_factory=list)
    review_notes: list[ReviewNoteOut] = Field(default_factory=list)
    audit_logs: list[AuditLogOut] = Field(default_factory=list)


class InvoiceUpdateRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    vendor_name_extracted: str | None = Field(default=None, max_length=255)
    vendor_address: str | None = Field(default=None, max_length=1000)
    vendor_email: str | None = Field(default=None, max_length=255)
    vendor_tax_id: str | None = Field(default=None, max_length=100)
    invoice_number: str | None = Field(default=None, max_length=120)
    invoice_date: str | None = Field(default=None, max_length=64)
    due_date: str | None = Field(default=None, max_length=64)
    po_number: str | None = Field(default=None, max_length=120)
    currency: str | None = Field(default=None, max_length=16)
    subtotal: float | None = None
    tax_amount: float | None = None
    discount_amount: float | None = None
    grand_total: float | None = None
    line_items: list[LineItemUpdate] | None = None


class ReviewNoteRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    note: str = Field(min_length=1, max_length=2000)


class ReviewActionRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class ApproveRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    note: str | None = Field(default=None, max_length=2000)
    confirm_override_warnings: bool = False


class RejectRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    reason: str = Field(min_length=3, max_length=2000)


class DuplicateResolveRequest(BaseModel):
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
    resolution: Literal["confirmed_duplicate", "dismissed_not_duplicate"]
    note: str | None = Field(default=None, max_length=1000)


class DashboardStatsOut(BaseModel):
    total_invoices: int
    awaiting_review: int
    potential_duplicates: int
    extraction_errors: int
    ready_for_approval: int
    approved_count: int
    rejected_count: int
    total_invoice_value: float
    approved_value: float
    currency_breakdown: dict[str, float]
    status_breakdown: dict[str, int]
    ai_mode: str
    recent_invoices: list[InvoiceSummaryOut]


class AppSettingsOut(BaseModel):
    rounding_tolerance: float
    confidence_threshold: float
    default_currency: str
    ai_mode: str
    gemini_model: str
    gemini_configured: bool
    ocr_available_engines: list[str]
    max_file_size_mb: int


class AppSettingsUpdate(BaseModel):
    rounding_tolerance: float = Field(ge=0.0, le=10.0)
    confidence_threshold: float = Field(ge=0.1, le=1.0)
    default_currency: str = Field(min_length=3, max_length=8)
    actor: str = Field(default="AP Clerk", min_length=1, max_length=120)
