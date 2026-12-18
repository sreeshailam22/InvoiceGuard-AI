"""Relational database schema for InvoiceGuard AI."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    invoices: Mapped[list["Invoice"]] = relationship("Invoice", back_populates="vendor")


class Invoice(Base):
    __tablename__ = "invoices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    vendor_id: Mapped[int | None] = mapped_column(ForeignKey("vendors.id", ondelete="SET NULL"), nullable=True, index=True)

    # Safe file storage references (never store executable or arbitrary paths)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_file_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Workflow & processing metadata
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="Processing", index=True)
    extraction_mode: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    ocr_engine: Mapped[str] = mapped_column(String(40), nullable=False, default="none")
    raw_extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    extraction_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Preserved original extraction & transparent explainability payloads
    original_extraction_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    confidence_scores_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    validation_results_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    risk_assessment_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    # Vendor fields (editable by human reviewer without losing original_extraction_json)
    vendor_name_extracted: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    vendor_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor_tax_id: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Invoice fields
    invoice_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    normalized_invoice_number: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    invoice_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    due_date: Mapped[str | None] = mapped_column(String(64), nullable=True)
    po_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)

    # Financial totals
    subtotal: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=True)
    tax_amount: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=True)
    discount_amount: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=True)
    grand_total: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=True)

    # Verification summary
    overall_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    recommendation: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_exact_duplicate_quarantined: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Human decision tracking (explicit human action required for approval/rejection)
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    vendor: Mapped[Vendor | None] = relationship("Vendor", back_populates="invoices")
    line_items: Mapped[list["InvoiceLineItem"]] = relationship(
        "InvoiceLineItem",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="InvoiceLineItem.line_index",
    )
    duplicate_matches: Mapped[list["DuplicateMatch"]] = relationship(
        "DuplicateMatch",
        foreign_keys="DuplicateMatch.invoice_id",
        back_populates="invoice",
        cascade="all, delete-orphan",
    )
    matched_by_duplicates: Mapped[list["DuplicateMatch"]] = relationship(
        "DuplicateMatch",
        foreign_keys="DuplicateMatch.matched_invoice_id",
        back_populates="matched_invoice",
        cascade="all, delete-orphan",
    )
    review_notes: Mapped[list["ReviewNote"]] = relationship(
        "ReviewNote",
        back_populates="invoice",
        cascade="all, delete-orphan",
        order_by="ReviewNote.created_at.desc()",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="invoice",
        order_by="AuditLog.created_at.desc()",
    )

    __table_args__ = (
        Index("ix_invoices_vendor_inv_num", "vendor_id", "normalized_invoice_number"),
    )


class InvoiceLineItem(Base):
    __tablename__ = "invoice_line_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    line_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    quantity: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Numeric(14, 4, asdecimal=False), nullable=True)
    tax_rate: Mapped[float | None] = mapped_column(Numeric(6, 4, asdecimal=False), nullable=True)
    line_total: Mapped[float | None] = mapped_column(Numeric(14, 2, asdecimal=False), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)

    invoice: Mapped[Invoice] = relationship("Invoice", back_populates="line_items")


class DuplicateMatch(Base):
    __tablename__ = "duplicate_matches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    matched_invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    match_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False, default="medium")
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="open", index=True)
    resolved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    invoice: Mapped[Invoice] = relationship("Invoice", foreign_keys=[invoice_id], back_populates="duplicate_matches")
    matched_invoice: Mapped[Invoice] = relationship("Invoice", foreign_keys=[matched_invoice_id], back_populates="matched_by_duplicates")

    __table_args__ = (
        UniqueConstraint("invoice_id", "matched_invoice_id", "match_type", name="uq_duplicate_pair_type"),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    actor: Mapped[str] = mapped_column(String(120), nullable=False, default="System")
    details_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)

    invoice: Mapped[Invoice | None] = relationship("Invoice", back_populates="audit_logs")


class ReviewNote(Base):
    __tablename__ = "review_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id", ondelete="CASCADE"), nullable=False, index=True)
    author: Mapped[str] = mapped_column(String(120), nullable=False, default="AP Clerk")
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    invoice: Mapped[Invoice] = relationship("Invoice", back_populates="review_notes")


class AppSettings(Base):
    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    rounding_tolerance: Mapped[float] = mapped_column(Float, nullable=False, default=0.02)
    confidence_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.80)
    default_currency: Mapped[str] = mapped_column(String(16), nullable=False, default="USD")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
