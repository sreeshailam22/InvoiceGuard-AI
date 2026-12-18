"""Multi-signal duplicate invoice detection engine.

Uses document SHA-256 hash, normalized vendor identity, normalized invoice numbers,
invoice amounts, and invoice dates — never relying solely on invoice numbers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DuplicateMatch, Invoice, Vendor


CORP_SUFFIXES = {
    "ltd",
    "limited",
    "llc",
    "inc",
    "incorporated",
    "pty",
    "corp",
    "corporation",
    "co",
    "company",
    "plc",
    "gmbh",
    "llp",
}


def normalize_vendor_name(name: str | None) -> str:
    if not name:
        return ""
    tokens = re.findall(r"[a-z0-9]+", name.lower())
    filtered = [tok for tok in tokens if tok not in CORP_SUFFIXES]
    return " ".join(filtered) or " ".join(tokens)


def normalize_invoice_number(invoice_number: str | None) -> str:
    if not invoice_number:
        return ""
    return re.sub(r"[^A-Z0-9]", "", invoice_number.upper())


def strip_leading_zeros_in_segments(norm_inv: str) -> str:
    return re.sub(r"0+(\d)", r"\1", norm_inv)


def _parse_iso_date(date_str: str | None) -> datetime | None:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip()[:10], "%Y-%m-%d")
    except ValueError:
        return None


def _string_similarity(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def resolve_or_create_vendor(
    db: Session,
    vendor_name: str | None,
    tax_id: str | None,
    email: str | None,
    address: str | None,
) -> Vendor | None:
    """Find an existing vendor by Tax ID or normalized name, or create a new vendor record."""
    norm_name = normalize_vendor_name(vendor_name)
    cleaned_tax_id = re.sub(r"\s+", "", tax_id.upper()) if tax_id else None

    if cleaned_tax_id:
        existing_by_tin = db.scalar(select(Vendor).where(Vendor.tax_id == cleaned_tax_id))
        if existing_by_tin:
            return existing_by_tin

    if norm_name:
        existing_by_name = db.scalar(select(Vendor).where(Vendor.normalized_name == norm_name))
        if existing_by_name:
            if cleaned_tax_id and not existing_by_name.tax_id:
                existing_by_name.tax_id = cleaned_tax_id
            if email and not existing_by_name.email:
                existing_by_name.email = email
            if address and not existing_by_name.address:
                existing_by_name.address = address
            return existing_by_name

        vendor = Vendor(
            name=vendor_name.strip() if vendor_name else norm_name,
            normalized_name=norm_name,
            tax_id=cleaned_tax_id,
            email=email,
            address=address,
        )
        db.add(vendor)
        db.flush()
        return vendor

    return None


@dataclass
class CandidateMatch:
    matched_invoice: Invoice
    match_type: str
    severity: str  # "high" | "medium" | "low"
    similarity_score: float
    reason: str


def find_exact_hash_match(db: Session, file_hash: str, exclude_invoice_id: int | None = None) -> Invoice | None:
    """Find an existing non-rejected invoice with the exact same SHA-256 document hash."""
    stmt = select(Invoice).where(
        Invoice.file_hash == file_hash,
        Invoice.status != "Rejected",
    )
    if exclude_invoice_id is not None:
        stmt = stmt.where(Invoice.id != exclude_invoice_id)
    stmt = stmt.order_by(Invoice.created_at.asc())
    return db.scalar(stmt)


def evaluate_duplicates_for_invoice(db: Session, invoice: Invoice) -> list[CandidateMatch]:
    """Compare an invoice against existing non-rejected invoices using multi-signal matching."""
    candidates = db.scalars(
        select(Invoice).where(
            Invoice.id != invoice.id,
            Invoice.status != "Rejected",
        )
    ).all()

    inv_norm_num = normalize_invoice_number(invoice.invoice_number)
    inv_zero_stripped = strip_leading_zeros_in_segments(inv_norm_num)
    inv_vendor_norm = normalize_vendor_name(invoice.vendor_name_extracted)
    inv_tax_id = re.sub(r"\s+", "", invoice.vendor_tax_id.upper()) if invoice.vendor_tax_id else ""
    inv_dt = _parse_iso_date(invoice.invoice_date)

    matches: list[CandidateMatch] = []

    for other in candidates:
        # 1. Exact document hash
        if invoice.file_hash and other.file_hash == invoice.file_hash:
            matches.append(
                CandidateMatch(
                    matched_invoice=other,
                    match_type="exact_document_hash",
                    severity="high",
                    similarity_score=1.0,
                    reason=(
                        f"Identical SHA-256 file hash ({invoice.file_hash[:12]}...) matching "
                        f"existing invoice #{other.id} ({other.file_name}, status: {other.status})."
                    ),
                )
            )
            continue

        other_norm_num = normalize_invoice_number(other.invoice_number)
        other_zero_stripped = strip_leading_zeros_in_segments(other_norm_num)
        other_vendor_norm = normalize_vendor_name(other.vendor_name_extracted)
        other_tax_id = re.sub(r"\s+", "", other.vendor_tax_id.upper()) if other.vendor_tax_id else ""

        same_vendor = False
        vendor_sim = _string_similarity(inv_vendor_norm, other_vendor_norm)
        if invoice.vendor_id and other.vendor_id and invoice.vendor_id == other.vendor_id:
            same_vendor = True
        elif inv_tax_id and other_tax_id and inv_tax_id == other_tax_id:
            same_vendor = True
        elif inv_vendor_norm and other_vendor_norm and vendor_sim >= 0.88:
            same_vendor = True

        # 2. Same vendor + exact normalized invoice number
        if same_vendor and inv_norm_num and other_norm_num and inv_norm_num == other_norm_num:
            matches.append(
                CandidateMatch(
                    matched_invoice=other,
                    match_type="same_vendor_invoice_number",
                    severity="high",
                    similarity_score=0.98,
                    reason=(
                        f"Same vendor ('{other.vendor_name_extracted or invoice.vendor_name_extracted}') "
                        f"and identical normalized invoice number '{invoice.invoice_number}' "
                        f"as invoice #{other.id} (status: {other.status})."
                    ),
                )
            )
            continue

        # 3. Different vendor with same invoice number (informational low-risk signal)
        if (
            not same_vendor
            and inv_vendor_norm
            and other_vendor_norm
            and inv_norm_num
            and other_norm_num
            and inv_norm_num == other_norm_num
        ):
            matches.append(
                CandidateMatch(
                    matched_invoice=other,
                    match_type="cross_vendor_invoice_number",
                    severity="low",
                    similarity_score=0.45,
                    reason=(
                        f"Invoice number '{invoice.invoice_number}' matches invoice #{other.id}, "
                        f"but supplier appears different ('{invoice.vendor_name_extracted}' vs "
                        f"'{other.vendor_name_extracted}'). Recorded for awareness; not treated as duplicate payment."
                    ),
                )
            )
            continue

        # 4. Similar invoice details (fuzzy invoice number, amount, date, vendor)
        reasons: list[str] = []
        score = 0.0

        inv_num_sim = _string_similarity(inv_norm_num, other_norm_num)
        zero_match = bool(inv_zero_stripped and other_zero_stripped and inv_zero_stripped == other_zero_stripped)
        if zero_match or inv_num_sim >= 0.82:
            reasons.append(f"similar invoice number ('{invoice.invoice_number}' vs '{other.invoice_number}')")
            score += 0.38

        same_amount = False
        if invoice.grand_total is not None and other.grand_total is not None:
            diff = abs(float(invoice.grand_total) - float(other.grand_total))
            tol = max(0.05, 0.005 * max(abs(float(invoice.grand_total)), 1.0))
            if diff <= tol:
                same_amount = True
                reasons.append(f"matching total ({invoice.grand_total:.2f} vs {other.grand_total:.2f})")
                score += 0.32

        close_date = False
        other_dt = _parse_iso_date(other.invoice_date)
        if inv_dt and other_dt:
            days_apart = abs((inv_dt - other_dt).days)
            if days_apart <= 14:
                close_date = True
                reasons.append(f"dates within {days_apart} day(s) ({invoice.invoice_date} vs {other.invoice_date})")
                score += 0.15

        if same_vendor:
            reasons.append("matching vendor identity")
            score += 0.25
        elif vendor_sim >= 0.72:
            reasons.append(f"similar vendor name ({int(vendor_sim * 100)}% match)")
            score += 0.15

        # Flag medium-severity similar match only when multiple strong signals align
        if (same_vendor or vendor_sim >= 0.72) and (
            (zero_match or inv_num_sim >= 0.82) or (same_amount and close_date)
        ):
            matches.append(
                CandidateMatch(
                    matched_invoice=other,
                    match_type="similar_details",
                    severity="medium",
                    similarity_score=round(min(0.95, score), 2),
                    reason=f"Potential duplicate with invoice #{other.id}: " + "; ".join(reasons) + ".",
                )
            )
        elif same_amount and (zero_match or inv_num_sim >= 0.85) and (not inv_vendor_norm or not other_vendor_norm):
            matches.append(
                CandidateMatch(
                    matched_invoice=other,
                    match_type="similar_details",
                    severity="medium",
                    similarity_score=round(min(0.90, score), 2),
                    reason=(
                        f"Potential duplicate with invoice #{other.id} (vendor missing/uncertain): "
                        + "; ".join(reasons)
                        + "."
                    ),
                )
            )

    return matches


def sync_duplicate_matches(db: Session, invoice: Invoice) -> list[DuplicateMatch]:
    """Re-evaluate duplicate matches for an invoice while preserving already-resolved decisions."""
    existing = {
        (m.matched_invoice_id, m.match_type): m
        for m in db.scalars(select(DuplicateMatch).where(DuplicateMatch.invoice_id == invoice.id)).all()
    }
    candidates = evaluate_duplicates_for_invoice(db, invoice)

    active_keys: set[tuple[int, str]] = set()
    result_rows: list[DuplicateMatch] = []

    for cand in candidates:
        key = (cand.matched_invoice.id, cand.match_type)
        active_keys.add(key)
        if key in existing:
            row = existing[key]
            row.severity = cand.severity
            row.similarity_score = cand.similarity_score
            row.reason = cand.reason
            result_rows.append(row)
        else:
            row = DuplicateMatch(
                invoice_id=invoice.id,
                matched_invoice_id=cand.matched_invoice.id,
                match_type=cand.match_type,
                severity=cand.severity,
                similarity_score=cand.similarity_score,
                reason=cand.reason,
                status="open" if cand.severity in {"high", "medium"} else "dismissed_not_duplicate",
            )
            db.add(row)
            result_rows.append(row)

    # Remove stale open matches that no longer apply after clerk edits
    for key, row in existing.items():
        if key not in active_keys and row.status == "open":
            db.delete(row)

    db.flush()
    return result_rows
