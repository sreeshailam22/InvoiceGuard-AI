"""Seed the database with synthetic test invoices processed through the real pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import BASE_DIR, Settings, get_settings
from app.database import SessionLocal, init_db
from app.models import Invoice, ReviewNote
from app.services.pipeline import log_audit, process_uploaded_invoice

SAMPLE_FIXTURES = [
    ("01_normal_clean_invoice.pdf", "application/pdf"),
    ("02_missing_vendor_info.pdf", "application/pdf"),
    ("03_duplicate_reexport_same_vendor.pdf", "application/pdf"),
    ("04_math_discrepancy_invoice.pdf", "application/pdf"),
    ("05_poor_quality_scan.png", "image/png"),
    ("06_different_vendor_same_inv_num.pdf", "application/pdf"),
    ("07_similar_inv_and_bad_dates.pdf", "application/pdf"),
]


def load_sample_invoices(db: Session, config: Settings, actor: str = "Demo Seeder") -> dict[str, int]:
    """Process all synthetic sample invoices if not already loaded."""
    fixtures_dir = BASE_DIR / "tests" / "fixtures"
    if not fixtures_dir.is_dir():
        fixtures_dir = BASE_DIR.parent / "sample_invoices"

    created = 0
    skipped = 0
    first_clean_id: int | None = None

    for fname, mime in SAMPLE_FIXTURES:
        fpath = fixtures_dir / fname
        if not fpath.is_file():
            continue

        content = fpath.read_bytes()
        try:
            inv = process_uploaded_invoice(
                db=db,
                config=config,
                filename=fname,
                content_type=mime,
                content=content,
                actor=actor,
                allow_duplicate_quarantine=False,
            )
            created += 1
            if fname == "01_normal_clean_invoice.pdf":
                first_clean_id = inv.id
        except Exception:
            # Skip if exact hash already exists in DB (HTTP 409)
            db.rollback()
            skipped += 1

    # Explicitly approve the first clean invoice as a realistic baseline example
    if first_clean_id is not None:
        clean_inv = db.scalar(select(Invoice).where(Invoice.id == first_clean_id))
        if clean_inv and clean_inv.status == "Ready for Human Approval":
            now = datetime.now(timezone.utc)
            clean_inv.status = "Approved"
            clean_inv.reviewed_by = "Senior AP Clerk"
            clean_inv.reviewed_at = now
            clean_inv.approved_by = "Senior AP Clerk"
            clean_inv.approved_at = now
            clean_inv.recommendation = "Approved by Human Clerk (Ready for ERP Export — No Automated Payment Executed)"
            db.add(
                ReviewNote(
                    invoice_id=clean_inv.id,
                    author="Senior AP Clerk",
                    note="Verified against PO-CC-8821 and goods receipt. Approved for payment batch.",
                )
            )
            log_audit(
                db,
                action="INVOICE_APPROVED",
                actor="Senior AP Clerk",
                invoice_id=clean_inv.id,
                details={"grand_total": clean_inv.grand_total, "currency": clean_inv.currency, "seeded": True},
            )
            db.commit()

    return {"created": created, "skipped": skipped}


if __name__ == "__main__":
    init_db()
    settings = get_settings()
    with SessionLocal() as session:
        result = load_sample_invoices(session, settings)
        print(f"Sample seed complete: {result}")
