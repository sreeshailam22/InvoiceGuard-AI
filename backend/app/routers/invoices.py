"""REST API endpoints for invoice upload, retrieval, editing, review, approval, and duplicate resolution."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import Settings, get_settings
from app.database import get_db
from app.models import DuplicateMatch, Invoice, InvoiceLineItem, ReviewNote
from app.schemas import (
    ApproveRequest,
    DuplicateMatchOut,
    DuplicateResolveRequest,
    InvoiceDetailOut,
    InvoiceSummaryOut,
    InvoiceUpdateRequest,
    RejectRequest,
    ReviewActionRequest,
    ReviewNoteOut,
    ReviewNoteRequest,
)
from app.services.duplicate_detector import normalize_invoice_number, resolve_or_create_vendor
from app.services.pipeline import log_audit, process_uploaded_invoice, recalculate_invoice_assessment
from app.services.storage import resolve_safe_upload_path

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _to_summary(inv: Invoice) -> InvoiceSummaryOut:
    dup_count = sum(1 for m in inv.duplicate_matches if m.status == "open" and m.severity in {"high", "medium"})
    checks = (inv.validation_results_json or {}).get("checks") or []
    issue_count = sum(1 for c in checks if c.get("status") == "fail")
    return InvoiceSummaryOut(
        id=inv.id,
        file_name=inv.file_name,
        mime_type=inv.mime_type,
        status=inv.status,
        extraction_mode=inv.extraction_mode,
        ocr_engine=inv.ocr_engine,
        vendor_name_extracted=inv.vendor_name_extracted,
        invoice_number=inv.invoice_number,
        invoice_date=inv.invoice_date,
        due_date=inv.due_date,
        currency=inv.currency,
        grand_total=inv.grand_total,
        overall_confidence=inv.overall_confidence,
        recommendation=inv.recommendation,
        is_exact_duplicate_quarantined=inv.is_exact_duplicate_quarantined,
        duplicate_count=dup_count,
        validation_issue_count=issue_count,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


def _get_invoice_or_404(db: Session, invoice_id: int) -> Invoice:
    stmt = (
        select(Invoice)
        .where(Invoice.id == invoice_id)
        .options(
            selectinload(Invoice.line_items),
            selectinload(Invoice.duplicate_matches).selectinload(DuplicateMatch.matched_invoice),
            selectinload(Invoice.review_notes),
            selectinload(Invoice.audit_logs),
        )
    )
    invoice = db.scalar(stmt)
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Invoice #{invoice_id} not found.")
    return invoice


@router.post("/upload", response_model=InvoiceDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_invoice(
    file: UploadFile = File(...),
    actor: str = Form(default="AP Clerk"),
    allow_duplicate_quarantine: bool = Form(default=False),
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    content = await file.read()
    invoice = process_uploaded_invoice(
        db=db,
        config=config,
        filename=file.filename or "invoice",
        content_type=file.content_type,
        content=content,
        actor=actor.strip() or "AP Clerk",
        allow_duplicate_quarantine=allow_duplicate_quarantine,
    )
    return _get_invoice_or_404(db, invoice.id)


@router.get("", response_model=list[InvoiceSummaryOut])
def list_invoices(
    status_filter: str | None = Query(default=None, alias="status"),
    search: str | None = Query(default=None),
    extraction_mode: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Invoice)
        .options(selectinload(Invoice.duplicate_matches))
        .order_by(Invoice.created_at.desc())
    )
    if status_filter and status_filter != "ALL":
        if status_filter == "AWAITING_REVIEW":
            stmt = stmt.where(Invoice.status.in_(["Needs Review", "Potential Duplicate", "Ready for Human Approval"]))
        else:
            stmt = stmt.where(Invoice.status == status_filter)
    if extraction_mode:
        stmt = stmt.where(Invoice.extraction_mode == extraction_mode)
    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Invoice.file_name.ilike(q),
                Invoice.vendor_name_extracted.ilike(q),
                Invoice.invoice_number.ilike(q),
                Invoice.po_number.ilike(q),
            )
        )
    rows = db.scalars(stmt.offset(offset).limit(limit)).all()
    return [_to_summary(inv) for inv in rows]


@router.get("/{invoice_id}", response_model=InvoiceDetailOut)
def get_invoice(invoice_id: int, db: Session = Depends(get_db)):
    return _get_invoice_or_404(db, invoice_id)


@router.get("/{invoice_id}/file")
def get_invoice_file(
    invoice_id: int,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Invoice #{invoice_id} not found.")
    file_path = resolve_safe_upload_path(config.upload_dir, invoice.stored_file_name)
    return FileResponse(
        path=file_path,
        media_type=invoice.mime_type,
        headers={
            "Content-Disposition": f'inline; filename="{invoice.file_name}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/{invoice_id}", response_model=InvoiceDetailOut)
def update_invoice(
    invoice_id: int,
    payload: InvoiceUpdateRequest,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoice = _get_invoice_or_404(db, invoice_id)
    if invoice.status in {"Approved", "Rejected"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot modify an invoice that is already '{invoice.status}'.",
        )

    changes: dict[str, dict[str, Any]] = {}
    editable_fields = [
        "vendor_name_extracted",
        "vendor_address",
        "vendor_email",
        "vendor_tax_id",
        "invoice_number",
        "invoice_date",
        "due_date",
        "po_number",
        "currency",
        "subtotal",
        "tax_amount",
        "discount_amount",
        "grand_total",
    ]
    data = payload.model_dump(exclude_unset=True)
    for field in editable_fields:
        if field in data:
            new_val = data[field]
            if isinstance(new_val, str):
                new_val = new_val.strip() or None
            if field == "currency" and new_val:
                new_val = new_val.upper()
            old_val = getattr(invoice, field)
            if old_val != new_val:
                changes[field] = {"from": old_val, "to": new_val}
                setattr(invoice, field, new_val)

    invoice.normalized_invoice_number = normalize_invoice_number(invoice.invoice_number) or None

    if "line_items" in data and payload.line_items is not None:
        old_count = len(invoice.line_items)
        invoice.line_items.clear()
        db.flush()
        for idx, item in enumerate(payload.line_items):
            invoice.line_items.append(
                InvoiceLineItem(
                    invoice_id=invoice.id,
                    line_index=idx,
                    description=item.description.strip(),
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    tax_rate=item.tax_rate,
                    line_total=item.line_total,
                    confidence=1.0,
                )
            )
        changes["line_items"] = {"from_count": old_count, "to_count": len(payload.line_items)}

    vendor = resolve_or_create_vendor(
        db=db,
        vendor_name=invoice.vendor_name_extracted,
        tax_id=invoice.vendor_tax_id,
        email=invoice.vendor_email,
        address=invoice.vendor_address,
    )
    invoice.vendor_id = vendor.id if vendor else None

    # Clear uncertain flags for fields manually corrected by the clerk
    if invoice.confidence_scores_json and changes:
        conf_copy = dict(invoice.confidence_scores_json)
        uncertain = set(conf_copy.get("uncertain_fields") or [])
        field_conf = dict(conf_copy.get("field_confidence") or {})
        for changed_field in changes:
            uncertain.discard(changed_field)
            if changed_field in {
                "vendor_name_extracted",
                "vendor_address",
                "vendor_email",
                "vendor_tax_id",
            }:
                key = "vendor_name" if changed_field == "vendor_name_extracted" else changed_field
                uncertain.discard(key)
                field_conf[key] = 1.0
            elif changed_field in field_conf or changed_field in {
                "invoice_number",
                "invoice_date",
                "due_date",
                "po_number",
                "currency",
                "subtotal",
                "tax_amount",
                "discount_amount",
                "grand_total",
                "line_items",
            }:
                field_conf[changed_field] = 1.0
        conf_copy["uncertain_fields"] = sorted(uncertain)
        conf_copy["field_confidence"] = field_conf
        invoice.confidence_scores_json = conf_copy

    db.flush()
    db.refresh(invoice)
    recalculate_invoice_assessment(db, invoice, config, preserve_terminal_status=False)

    if changes:
        log_audit(
            db,
            action="FIELDS_UPDATED",
            actor=payload.actor,
            invoice_id=invoice.id,
            details={"changes": changes, "new_status": invoice.status},
        )
    db.commit()
    return _get_invoice_or_404(db, invoice.id)


@router.post("/{invoice_id}/notes", response_model=ReviewNoteOut, status_code=status.HTTP_201_CREATED)
def add_review_note(
    invoice_id: int,
    payload: ReviewNoteRequest,
    db: Session = Depends(get_db),
):
    invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id))
    if invoice is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Invoice #{invoice_id} not found.")

    note = ReviewNote(invoice_id=invoice_id, author=payload.actor, note=payload.note.strip())
    db.add(note)
    log_audit(
        db,
        action="REVIEW_NOTE_ADDED",
        actor=payload.actor,
        invoice_id=invoice_id,
        details={"note_preview": payload.note.strip()[:200]},
    )
    db.commit()
    db.refresh(note)
    return note


@router.post("/{invoice_id}/review", response_model=InvoiceDetailOut)
def mark_reviewed(
    invoice_id: int,
    payload: ReviewActionRequest,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoice = _get_invoice_or_404(db, invoice_id)
    if invoice.status in {"Approved", "Rejected"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invoice is already '{invoice.status}'.",
        )

    recalculate_invoice_assessment(db, invoice, config, preserve_terminal_status=False)
    invoice.reviewed_by = payload.actor
    invoice.reviewed_at = datetime.now(timezone.utc)

    if payload.note and payload.note.strip():
        db.add(ReviewNote(invoice_id=invoice.id, author=payload.actor, note=payload.note.strip()))

    # If no active duplicates and no hard validation failures, human review promotes to Ready for Human Approval
    open_dups = [m for m in invoice.duplicate_matches if m.status == "open" and m.severity in {"high", "medium"}]
    val_failures = [
        c for c in ((invoice.validation_results_json or {}).get("checks") or []) if c.get("status") == "fail"
    ]
    if not open_dups and not invoice.is_exact_duplicate_quarantined and not val_failures:
        invoice.status = "Ready for Human Approval"

    log_audit(
        db,
        action="MARKED_REVIEWED",
        actor=payload.actor,
        invoice_id=invoice.id,
        details={"resulting_status": invoice.status, "note": payload.note},
    )
    db.commit()
    return _get_invoice_or_404(db, invoice.id)


@router.post("/{invoice_id}/approve", response_model=InvoiceDetailOut)
def approve_invoice(
    invoice_id: int,
    payload: ApproveRequest,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoice = _get_invoice_or_404(db, invoice_id)
    if invoice.status == "Approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invoice is already approved.")
    if invoice.status == "Rejected":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rejected invoices cannot be approved.")

    recalculate_invoice_assessment(db, invoice, config, preserve_terminal_status=False)

    open_dups = [m for m in invoice.duplicate_matches if m.status == "open" and m.severity in {"high", "medium"}]
    confirmed_dups = [m for m in invoice.duplicate_matches if m.status == "confirmed_duplicate"]
    if open_dups or confirmed_dups or invoice.is_exact_duplicate_quarantined:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Cannot approve an invoice with unresolved or confirmed duplicate flags. "
                "Resolve duplicate matches or reject the duplicate invoice first."
            ),
        )

    val_failures = [
        c for c in ((invoice.validation_results_json or {}).get("checks") or []) if c.get("status") == "fail"
    ]
    if val_failures and not payload.confirm_override_warnings:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invoice has {len(val_failures)} validation failure(s). "
                "Correct the discrepancies first or pass confirm_override_warnings=true with a review note."
            ),
        )

    if val_failures and not (payload.note and payload.note.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A written justification note is required when approving an invoice with validation warnings.",
        )

    now = datetime.now(timezone.utc)
    if not invoice.reviewed_by:
        invoice.reviewed_by = payload.actor
        invoice.reviewed_at = now
    invoice.status = "Approved"
    invoice.approved_by = payload.actor
    invoice.approved_at = now
    invoice.recommendation = "Approved by Human Clerk (Ready for ERP Export — No Automated Payment Executed)"

    if payload.note and payload.note.strip():
        db.add(ReviewNote(invoice_id=invoice.id, author=payload.actor, note=payload.note.strip()))

    log_audit(
        db,
        action="INVOICE_APPROVED",
        actor=payload.actor,
        invoice_id=invoice.id,
        details={
            "override_warnings": payload.confirm_override_warnings,
            "grand_total": invoice.grand_total,
            "currency": invoice.currency,
            "note": payload.note,
        },
    )
    db.commit()
    return _get_invoice_or_404(db, invoice.id)


@router.post("/{invoice_id}/reject", response_model=InvoiceDetailOut)
def reject_invoice(
    invoice_id: int,
    payload: RejectRequest,
    db: Session = Depends(get_db),
):
    invoice = _get_invoice_or_404(db, invoice_id)
    if invoice.status == "Approved":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Approved invoices cannot be rejected.")

    now = datetime.now(timezone.utc)
    invoice.status = "Rejected"
    invoice.rejected_by = payload.actor
    invoice.rejected_at = now
    invoice.rejection_reason = payload.reason.strip()
    invoice.recommendation = f"Rejected by {payload.actor}: {payload.reason.strip()}"

    db.add(ReviewNote(invoice_id=invoice.id, author=payload.actor, note=f"Rejected: {payload.reason.strip()}"))
    log_audit(
        db,
        action="INVOICE_REJECTED",
        actor=payload.actor,
        invoice_id=invoice.id,
        details={"reason": payload.reason.strip()},
    )
    db.commit()
    return _get_invoice_or_404(db, invoice.id)


@router.get("/{invoice_id}/duplicates", response_model=list[DuplicateMatchOut])
def get_invoice_duplicates(invoice_id: int, db: Session = Depends(get_db)):
    invoice = _get_invoice_or_404(db, invoice_id)
    return invoice.duplicate_matches


@router.post("/{invoice_id}/duplicates/{match_id}/resolve", response_model=InvoiceDetailOut)
def resolve_duplicate_match(
    invoice_id: int,
    match_id: int,
    payload: DuplicateResolveRequest,
    db: Session = Depends(get_db),
    config: Settings = Depends(get_settings),
):
    invoice = _get_invoice_or_404(db, invoice_id)
    match = db.scalar(
        select(DuplicateMatch).where(DuplicateMatch.id == match_id, DuplicateMatch.invoice_id == invoice_id)
    )
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Duplicate match record not found.")

    match.status = payload.resolution
    match.resolved_by = payload.actor
    match.resolved_at = datetime.now(timezone.utc)

    if payload.resolution == "dismissed_not_duplicate" and match.match_type == "exact_document_hash":
        invoice.is_exact_duplicate_quarantined = False

    if payload.note and payload.note.strip():
        db.add(
            ReviewNote(
                invoice_id=invoice.id,
                author=payload.actor,
                note=f"Duplicate match #{match.id} ({payload.resolution}): {payload.note.strip()}",
            )
        )

    db.flush()
    db.refresh(invoice)
    recalculate_invoice_assessment(db, invoice, config, preserve_terminal_status=True)

    log_audit(
        db,
        action="DUPLICATE_RESOLVED",
        actor=payload.actor,
        invoice_id=invoice.id,
        details={
            "match_id": match.id,
            "matched_invoice_id": match.matched_invoice_id,
            "resolution": payload.resolution,
            "new_status": invoice.status,
        },
    )
    db.commit()
    return _get_invoice_or_404(db, invoice.id)
