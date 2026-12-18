"""End-to-end invoice ingestion, extraction, duplicate detection, and validation pipeline."""

from __future__ import annotations

from pathlib import Path
from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AppSettings, AuditLog, Invoice, InvoiceLineItem
from app.services.ai_extractor import extract_structured_invoice
from app.services.duplicate_detector import (
    find_exact_hash_match,
    normalize_invoice_number,
    resolve_or_create_vendor,
    sync_duplicate_matches,
)
from app.services.ocr_pdf import extract_text_from_document
from app.services.storage import save_upload_safely, validate_and_hash_upload
from app.services.validator import evaluate_invoice_risk


def get_or_create_app_settings(db: Session, config: Settings) -> AppSettings:
    row = db.scalar(select(AppSettings).where(AppSettings.id == 1))
    if row is None:
        row = AppSettings(
            id=1,
            rounding_tolerance=config.default_rounding_tolerance,
            confidence_threshold=config.default_confidence_threshold,
            default_currency=config.default_currency,
        )
        db.add(row)
        db.flush()
    return row


def log_audit(
    db: Session,
    action: str,
    actor: str,
    invoice_id: int | None = None,
    details: dict | None = None,
) -> AuditLog:
    entry = AuditLog(
        invoice_id=invoice_id,
        action=action,
        actor=actor,
        details_json=details or {},
    )
    db.add(entry)
    return entry


def recalculate_invoice_assessment(
    db: Session,
    invoice: Invoice,
    config: Settings,
    preserve_terminal_status: bool = True,
) -> None:
    """Re-run vendor resolution, duplicate detection, and financial validation inside current transaction."""
    runtime_settings = get_or_create_app_settings(db, config)
    matches = sync_duplicate_matches(db, invoice)
    assessment = evaluate_invoice_risk(
        invoice=invoice,
        duplicate_matches=matches,
        rounding_tolerance=runtime_settings.rounding_tolerance,
        confidence_threshold=runtime_settings.confidence_threshold,
    )
    invoice.overall_confidence = assessment["overall_confidence"]
    invoice.recommendation = assessment["recommendation"]
    invoice.validation_results_json = assessment["validation_results"]
    invoice.risk_assessment_json = assessment["risk_assessment"]

    if not (preserve_terminal_status and invoice.status in {"Approved", "Rejected"}):
        invoice.status = assessment["recommended_status"]


def process_uploaded_invoice(
    db: Session,
    config: Settings,
    filename: str,
    content_type: str | None,
    content: bytes,
    actor: str = "AP Clerk",
    allow_duplicate_quarantine: bool = False,
) -> Invoice:
    """Validate, store, extract, check duplicates, and persist an uploaded invoice atomically."""
    safe_name, ext, canonical_mime, file_hash = validate_and_hash_upload(
        filename=filename,
        content_type=content_type,
        content=content,
        max_size_bytes=config.max_file_size_bytes,
    )

    # Use SQLite BEGIN IMMEDIATE when possible to serialize duplicate checks & prevent race conditions
    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "sqlite" and not db.in_transaction():
        db.execute(text("BEGIN IMMEDIATE"))

    existing_exact = find_exact_hash_match(db, file_hash)
    if existing_exact is not None and not allow_duplicate_quarantine:
        log_audit(
            db,
            action="EXACT_DUPLICATE_BLOCKED",
            actor=actor,
            invoice_id=existing_exact.id,
            details={
                "attempted_file_name": safe_name,
                "file_hash": file_hash,
                "existing_invoice_id": existing_exact.id,
                "existing_invoice_number": existing_exact.invoice_number,
                "existing_status": existing_exact.status,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EXACT_DUPLICATE_DOCUMENT",
                "message": (
                    f"Exact duplicate file detected. This document matches existing invoice "
                    f"#{existing_exact.id} ({existing_exact.file_name}, status: {existing_exact.status}). "
                    "Silent creation of a second payable invoice was blocked."
                ),
                "existing_invoice": {
                    "id": existing_exact.id,
                    "file_name": existing_exact.file_name,
                    "vendor_name_extracted": existing_exact.vendor_name_extracted,
                    "invoice_number": existing_exact.invoice_number,
                    "invoice_date": existing_exact.invoice_date,
                    "grand_total": existing_exact.grand_total,
                    "currency": existing_exact.currency,
                    "status": existing_exact.status,
                },
            },
        )

    stored_name, saved_path = save_upload_safely(config.upload_dir, ext, content)

    try:
        runtime_settings = get_or_create_app_settings(db, config)
        text_result = extract_text_from_document(saved_path, canonical_mime)
        extractor_out = extract_structured_invoice(
            file_path=saved_path,
            mime_type=canonical_mime,
            text_result=text_result,
            gemini_api_key=config.gemini_api_key,
            gemini_model=config.gemini_model,
            default_currency=runtime_settings.default_currency,
        )
        extracted = extractor_out.result

        vendor = resolve_or_create_vendor(
            db=db,
            vendor_name=extracted.vendor_name,
            tax_id=extracted.vendor_tax_id,
            email=extracted.vendor_email,
            address=extracted.vendor_address,
        )

        invoice = Invoice(
            vendor_id=vendor.id if vendor else None,
            file_name=safe_name,
            stored_file_name=stored_name,
            file_path=stored_name,  # relative reference inside upload_dir
            file_hash=file_hash,
            mime_type=canonical_mime,
            file_size_bytes=len(content),
            status="Processing",
            extraction_mode=extractor_out.extraction_mode,
            ocr_engine=text_result.ocr_engine,
            raw_extracted_text=text_result.text,
            extraction_error=extractor_out.error or text_result.error,
            original_extraction_json=extracted.model_dump(),
            confidence_scores_json={
                "ocr_confidence": text_result.ocr_confidence,
                "field_confidence": extracted.field_confidence,
                "uncertain_fields": extracted.uncertain_fields,
                "extraction_notes": extracted.extraction_notes,
            },
            vendor_name_extracted=extracted.vendor_name,
            vendor_address=extracted.vendor_address,
            vendor_email=extracted.vendor_email,
            vendor_tax_id=extracted.vendor_tax_id,
            invoice_number=extracted.invoice_number,
            normalized_invoice_number=normalize_invoice_number(extracted.invoice_number) or None,
            invoice_date=extracted.invoice_date,
            due_date=extracted.due_date,
            po_number=extracted.po_number,
            currency=extracted.currency,
            subtotal=extracted.subtotal,
            tax_amount=extracted.tax_amount,
            discount_amount=extracted.discount_amount,
            grand_total=extracted.grand_total,
            is_exact_duplicate_quarantined=bool(existing_exact is not None and allow_duplicate_quarantine),
        )
        db.add(invoice)
        db.flush()

        for idx, item in enumerate(extracted.line_items):
            db.add(
                InvoiceLineItem(
                    invoice_id=invoice.id,
                    line_index=idx,
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    tax_rate=item.tax_rate,
                    line_total=item.line_total,
                    confidence=item.confidence,
                )
            )
        db.flush()
        db.refresh(invoice)

        recalculate_invoice_assessment(db, invoice, config, preserve_terminal_status=False)

        log_audit(
            db,
            action="INVOICE_UPLOADED",
            actor=actor,
            invoice_id=invoice.id,
            details={
                "file_name": safe_name,
                "extraction_mode": invoice.extraction_mode,
                "ocr_engine": invoice.ocr_engine,
                "resulting_status": invoice.status,
                "quarantined_duplicate": invoice.is_exact_duplicate_quarantined,
            },
        )
        if invoice.status == "Potential Duplicate":
            log_audit(
                db,
                action="DUPLICATE_FLAGGED",
                actor="System",
                invoice_id=invoice.id,
                details={
                    "match_count": len([m for m in invoice.duplicate_matches if m.status == "open"]),
                    "recommendation": invoice.recommendation,
                },
            )

        db.commit()
        db.refresh(invoice)
        return invoice
    except HTTPException:
        db.rollback()
        if saved_path.exists():
            saved_path.unlink(missing_ok=True)
        raise
    except Exception:
        db.rollback()
        if saved_path.exists():
            saved_path.unlink(missing_ok=True)
        raise
