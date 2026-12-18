"""Financial validation and explainable risk assessment engine.

Flags discrepancies transparently without mutating extracted values, and separates
extraction confidence, financial validation, duplicate risk, and overall recommendation.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.models import DuplicateMatch, Invoice


def _parse_date(value: str | None) -> tuple[datetime | None, bool]:
    if not value or not value.strip():
        return None, True  # missing handled separately from invalid format
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt), True
        except ValueError:
            continue
    return None, False


def evaluate_invoice_risk(
    invoice: Invoice,
    duplicate_matches: list[DuplicateMatch],
    rounding_tolerance: float = 0.02,
    confidence_threshold: float = 0.80,
) -> dict[str, Any]:
    """Run deterministic financial checks and compute an explainable risk assessment."""
    checks: list[dict[str, Any]] = []

    # 1. Required fields
    if invoice.invoice_number and invoice.invoice_number.strip():
        checks.append({
            "code": "REQUIRED_INVOICE_NUMBER",
            "label": "Invoice Number Present",
            "status": "pass",
            "message": f"Invoice number '{invoice.invoice_number}' extracted.",
            "expected": "Non-empty invoice number",
            "actual": invoice.invoice_number,
        })
    else:
        checks.append({
            "code": "MISSING_INVOICE_NUMBER",
            "label": "Invoice Number Missing",
            "status": "fail",
            "message": "Invoice number could not be extracted. Required to prevent duplicate payments.",
            "expected": "Non-empty invoice number",
            "actual": "Missing",
        })

    if invoice.vendor_name_extracted and invoice.vendor_name_extracted.strip():
        checks.append({
            "code": "REQUIRED_VENDOR_NAME",
            "label": "Vendor Name Present",
            "status": "pass",
            "message": f"Supplier '{invoice.vendor_name_extracted}' identified.",
            "expected": "Supplier name",
            "actual": invoice.vendor_name_extracted,
        })
    else:
        checks.append({
            "code": "MISSING_VENDOR_NAME",
            "label": "Vendor Name Missing",
            "status": "fail",
            "message": "Supplier / vendor name is missing. Cannot verify payee identity.",
            "expected": "Supplier name",
            "actual": "Missing",
        })

    if invoice.grand_total is not None:
        checks.append({
            "code": "REQUIRED_GRAND_TOTAL",
            "label": "Grand Total Present",
            "status": "pass",
            "message": f"Grand total {invoice.grand_total:.2f} extracted.",
            "expected": "Numeric total",
            "actual": f"{invoice.grand_total:.2f}",
        })
    else:
        checks.append({
            "code": "MISSING_GRAND_TOTAL",
            "label": "Grand Total Missing",
            "status": "fail",
            "message": "Grand total amount could not be extracted.",
            "expected": "Numeric grand total",
            "actual": "Missing",
        })

    # 2. Supporting vendor / PO info
    missing_support: list[str] = []
    if not invoice.vendor_address:
        missing_support.append("vendor address")
    if not invoice.vendor_tax_id:
        missing_support.append("vendor tax ID")
    if not invoice.po_number:
        missing_support.append("PO number")

    if missing_support:
        checks.append({
            "code": "MISSING_SUPPORTING_INFO",
            "label": "Supporting Details Check",
            "status": "warning",
            "message": f"Optional/supporting fields missing: {', '.join(missing_support)}.",
            "expected": "Address, Tax ID, PO number where applicable",
            "actual": ", ".join(missing_support) + " absent",
        })
    else:
        checks.append({
            "code": "SUPPORTING_INFO_COMPLETE",
            "label": "Supporting Details Check",
            "status": "pass",
            "message": "Vendor address, tax ID, and PO number are all present.",
            "expected": "Supporting metadata",
            "actual": "Complete",
        })

    # 3. Date validity & ordering
    inv_dt, inv_valid_fmt = _parse_date(invoice.invoice_date)
    due_dt, due_valid_fmt = _parse_date(invoice.due_date)

    if not invoice.invoice_date:
        checks.append({
            "code": "MISSING_INVOICE_DATE",
            "label": "Invoice Date Check",
            "status": "warning",
            "message": "Invoice date is missing; manual verification recommended.",
            "expected": "Valid date (YYYY-MM-DD)",
            "actual": "Missing",
        })
    elif not inv_valid_fmt:
        checks.append({
            "code": "INVALID_INVOICE_DATE",
            "label": "Invoice Date Format",
            "status": "fail",
            "message": f"Invoice date '{invoice.invoice_date}' is not a valid date.",
            "expected": "Valid calendar date",
            "actual": invoice.invoice_date,
        })
    else:
        checks.append({
            "code": "VALID_INVOICE_DATE",
            "label": "Invoice Date Check",
            "status": "pass",
            "message": f"Invoice date '{invoice.invoice_date}' is valid.",
            "expected": "Valid date",
            "actual": invoice.invoice_date,
        })

    if invoice.due_date and not due_valid_fmt:
        checks.append({
            "code": "INVALID_DUE_DATE",
            "label": "Due Date Format",
            "status": "fail",
            "message": f"Due date '{invoice.due_date}' is not a valid date.",
            "expected": "Valid calendar date",
            "actual": invoice.due_date,
        })
    elif inv_dt and due_dt and due_dt < inv_dt:
        checks.append({
            "code": "DUE_DATE_BEFORE_INVOICE_DATE",
            "label": "Date Sequence Check",
            "status": "fail",
            "message": f"Due date ({invoice.due_date}) is earlier than invoice date ({invoice.invoice_date}).",
            "expected": f"Due date >= {invoice.invoice_date}",
            "actual": invoice.due_date,
        })
    elif due_dt:
        checks.append({
            "code": "VALID_DUE_DATE",
            "label": "Date Sequence Check",
            "status": "pass",
            "message": f"Due date ({invoice.due_date}) is on or after invoice date.",
            "expected": "Due date >= invoice date",
            "actual": invoice.due_date,
        })

    # 4. Currency consistency
    raw_text = invoice.raw_extracted_text or ""
    detected_currencies = set(re.findall(r"\b(USD|GBP|EUR|AUD|CAD|NZD)\b", raw_text.upper()))
    if len(detected_currencies) > 1:
        checks.append({
            "code": "CURRENCY_INCONSISTENCY",
            "label": "Currency Consistency",
            "status": "fail",
            "message": f"Conflicting currency codes found in document: {', '.join(sorted(detected_currencies))}.",
            "expected": "Single consistent currency",
            "actual": ", ".join(sorted(detected_currencies)),
        })
    elif not invoice.currency:
        checks.append({
            "code": "MISSING_CURRENCY",
            "label": "Currency Check",
            "status": "warning",
            "message": "Currency code was not explicitly identified on the invoice.",
            "expected": "ISO currency code (e.g., USD, GBP, EUR)",
            "actual": "Missing",
        })
    else:
        checks.append({
            "code": "CURRENCY_OK",
            "label": "Currency Check",
            "status": "pass",
            "message": f"Currency '{invoice.currency}' is consistent.",
            "expected": "Single currency",
            "actual": invoice.currency,
        })

    # 5. Negative or invalid amounts
    neg_issues: list[str] = []
    for label, val in [
        ("subtotal", invoice.subtotal),
        ("tax_amount", invoice.tax_amount),
        ("discount_amount", invoice.discount_amount),
        ("grand_total", invoice.grand_total),
    ]:
        if val is not None and val < 0:
            neg_issues.append(f"{label}={val:.2f}")
    if invoice.grand_total is not None and invoice.grand_total <= 0:
        neg_issues.append(f"grand_total must be > 0 (got {invoice.grand_total:.2f})")

    for idx, li in enumerate(invoice.line_items, start=1):
        if li.quantity is not None and li.quantity < 0:
            neg_issues.append(f"line {idx} quantity={li.quantity}")
        if li.unit_price is not None and li.unit_price < 0:
            neg_issues.append(f"line {idx} unit_price={li.unit_price}")
        if li.line_total is not None and li.line_total < 0:
            neg_issues.append(f"line {idx} line_total={li.line_total}")

    if neg_issues:
        checks.append({
            "code": "NEGATIVE_OR_INVALID_AMOUNTS",
            "label": "Amount Validity Check",
            "status": "fail",
            "message": "Invalid or negative monetary/quantity values detected: " + "; ".join(neg_issues) + ".",
            "expected": "Positive amounts (or handle explicitly as credit note)",
            "actual": "; ".join(neg_issues),
        })
    else:
        checks.append({
            "code": "AMOUNTS_NON_NEGATIVE",
            "label": "Amount Validity Check",
            "status": "pass",
            "message": "All extracted quantities and monetary amounts are valid non-negative numbers.",
            "expected": "Non-negative values",
            "actual": "Valid",
        })

    # 6. Line-item math check (flexible regarding line-level tax inclusivity)
    line_math_errors: list[str] = []
    pre_tax_line_sum = 0.0
    reported_line_sum = 0.0
    has_line_totals = False

    for idx, li in enumerate(invoice.line_items, start=1):
        if li.line_total is not None:
            reported_line_sum += float(li.line_total)
            has_line_totals = True
        if li.quantity is not None and li.unit_price is not None:
            base = round(float(li.quantity) * float(li.unit_price), 2)
            pre_tax_line_sum += base
            if li.line_total is not None:
                with_tax = base
                if li.tax_rate is not None:
                    with_tax = round(base * (1.0 + float(li.tax_rate) / 100.0), 2)
                diff_base = abs(base - float(li.line_total))
                diff_tax = abs(with_tax - float(li.line_total))
                if min(diff_base, diff_tax) > rounding_tolerance:
                    expected_str = f"{base:.2f}" if li.tax_rate is None else f"{base:.2f} (or {with_tax:.2f} incl. tax)"
                    line_math_errors.append(
                        f"Line {idx} ('{li.description[:30]}'): expected {expected_str}, found {li.line_total:.2f}"
                    )

    if invoice.line_items:
        if line_math_errors:
            checks.append({
                "code": "LINE_ITEM_MATH_MISMATCH",
                "label": "Line Item Calculation",
                "status": "fail",
                "message": " | ".join(line_math_errors),
                "expected": f"qty * unit_price within ±{rounding_tolerance:.2f}",
                "actual": f"{len(line_math_errors)} line mismatch(es)",
            })
        else:
            checks.append({
                "code": "LINE_ITEM_MATH_OK",
                "label": "Line Item Calculation",
                "status": "pass",
                "message": f"All {len(invoice.line_items)} line item calculations reconcile within ±{rounding_tolerance:.2f}.",
                "expected": "Matching line totals",
                "actual": "Reconciled",
            })

    # 7. Subtotal reconciliation
    if has_line_totals and invoice.subtotal is not None:
        diff_reported = abs(reported_line_sum - float(invoice.subtotal))
        diff_pretax = abs(pre_tax_line_sum - float(invoice.subtotal))
        if min(diff_reported, diff_pretax) > rounding_tolerance:
            checks.append({
                "code": "SUBTOTAL_MISMATCH",
                "label": "Subtotal Reconciliation",
                "status": "fail",
                "message": (
                    f"Line items sum to {reported_line_sum:.2f} (pre-tax {pre_tax_line_sum:.2f}), "
                    f"which differs from stated subtotal {invoice.subtotal:.2f} by more than ±{rounding_tolerance:.2f}."
                ),
                "expected": f"{reported_line_sum:.2f}",
                "actual": f"{invoice.subtotal:.2f}",
            })
        else:
            checks.append({
                "code": "SUBTOTAL_OK",
                "label": "Subtotal Reconciliation",
                "status": "pass",
                "message": f"Line items reconcile with stated subtotal ({invoice.subtotal:.2f}).",
                "expected": f"{invoice.subtotal:.2f}",
                "actual": f"{reported_line_sum:.2f}",
            })

    # 8. Tax & Grand total reconciliation (never assumes fixed universal tax rate)
    discount = float(invoice.discount_amount or 0.0)
    tax = float(invoice.tax_amount or 0.0)
    if invoice.subtotal is not None and invoice.grand_total is not None:
        expected_grand = round(float(invoice.subtotal) + tax - discount, 2)
        diff = abs(expected_grand - float(invoice.grand_total))
        if diff > rounding_tolerance:
            checks.append({
                "code": "GRAND_TOTAL_MISMATCH",
                "label": "Grand Total Reconciliation",
                "status": "fail",
                "message": (
                    f"Subtotal ({invoice.subtotal:.2f}) + Tax ({tax:.2f}) - Discount ({discount:.2f}) "
                    f"= {expected_grand:.2f}, but printed grand total is {invoice.grand_total:.2f} "
                    f"(difference {diff:.2f} > tolerance ±{rounding_tolerance:.2f})."
                ),
                "expected": f"{expected_grand:.2f}",
                "actual": f"{invoice.grand_total:.2f}",
            })
        else:
            checks.append({
                "code": "GRAND_TOTAL_OK",
                "label": "Grand Total Reconciliation",
                "status": "pass",
                "message": f"Subtotal + Tax - Discount reconciles to grand total {invoice.grand_total:.2f}.",
                "expected": f"{expected_grand:.2f}",
                "actual": f"{invoice.grand_total:.2f}",
            })
    elif has_line_totals and invoice.grand_total is not None:
        expected_grand = round(reported_line_sum + tax - discount, 2)
        diff = abs(expected_grand - float(invoice.grand_total))
        if diff > rounding_tolerance:
            checks.append({
                "code": "GRAND_TOTAL_MISMATCH",
                "label": "Grand Total Reconciliation",
                "status": "fail",
                "message": (
                    f"Sum of line items ({reported_line_sum:.2f}) + Tax ({tax:.2f}) - Discount ({discount:.2f}) "
                    f"= {expected_grand:.2f}, which differs from printed grand total {invoice.grand_total:.2f}."
                ),
                "expected": f"{expected_grand:.2f}",
                "actual": f"{invoice.grand_total:.2f}",
            })
        else:
            checks.append({
                "code": "GRAND_TOTAL_OK",
                "label": "Grand Total Reconciliation",
                "status": "pass",
                "message": f"Line items + Tax - Discount reconcile to grand total {invoice.grand_total:.2f}.",
                "expected": f"{expected_grand:.2f}",
                "actual": f"{invoice.grand_total:.2f}",
            })

    # Optional line-level tax sanity check when explicit tax_rate exists on all lines
    if invoice.line_items and invoice.tax_amount is not None:
        rates_present = [li for li in invoice.line_items if li.tax_rate is not None and li.quantity is not None and li.unit_price is not None]
        if len(rates_present) == len(invoice.line_items) and len(rates_present) > 0:
            expected_tax = round(
                sum(float(li.quantity) * float(li.unit_price) * (float(li.tax_rate) / 100.0) for li in rates_present),
                2,
            )
            if abs(expected_tax - float(invoice.tax_amount)) > max(rounding_tolerance, 0.05):
                checks.append({
                    "code": "TAX_CALCULATION_MISMATCH",
                    "label": "Line Tax Calculation",
                    "status": "warning",
                    "message": (
                        f"Computed tax from line tax rates is {expected_tax:.2f}, "
                        f"whereas stated tax amount is {invoice.tax_amount:.2f}. Check tax-exempt or shipping rules."
                    ),
                    "expected": f"{expected_tax:.2f}",
                    "actual": f"{invoice.tax_amount:.2f}",
                })

    # -----------------------------------------------------------------------
    # 1. Extraction confidence section (kept distinct from validation & dupes)
    # -----------------------------------------------------------------------
    conf_payload = invoice.confidence_scores_json or {}
    field_scores: dict[str, float | None] = conf_payload.get("field_confidence") or {}
    uncertain_fields: list[str] = list(conf_payload.get("uncertain_fields") or [])
    numeric_scores = [float(v) for v in field_scores.values() if isinstance(v, (int, float))]
    overall_conf = round(sum(numeric_scores) / len(numeric_scores), 3) if numeric_scores else None
    low_conf_fields = [
        k for k, v in field_scores.items() if isinstance(v, (int, float)) and float(v) < confidence_threshold
    ]

    if invoice.extraction_mode == "failed":
        conf_summary = "Document text/field extraction failed; manual data entry is required."
    elif overall_conf is None:
        conf_summary = "Field-level confidence unavailable; manual verification required."
    elif low_conf_fields or uncertain_fields:
        conf_summary = (
            f"Mean field confidence {overall_conf:.0%} (threshold {confidence_threshold:.0%}). "
            f"Low-confidence/uncertain fields: {', '.join(sorted(set(low_conf_fields + uncertain_fields)))}."
        )
    else:
        conf_summary = (
            f"Mean field confidence {overall_conf:.0%} meets the {confidence_threshold:.0%} threshold "
            f"under '{invoice.extraction_mode}'."
        )

    # -----------------------------------------------------------------------
    # 2. Validation summary section
    # -----------------------------------------------------------------------
    passed_count = sum(1 for c in checks if c["status"] == "pass")
    warning_count = sum(1 for c in checks if c["status"] == "warning")
    failed_count = sum(1 for c in checks if c["status"] == "fail")

    if failed_count > 0:
        val_summary = f"{failed_count} validation failure(s) and {warning_count} warning(s) require clerk inspection."
    elif warning_count > 0:
        val_summary = f"All core math/required checks passed; {warning_count} non-blocking warning(s) noted."
    else:
        val_summary = f"All {passed_count} deterministic financial and completeness checks passed."

    # -----------------------------------------------------------------------
    # 3. Duplicate risk section
    # -----------------------------------------------------------------------
    open_risk_dups = [m for m in duplicate_matches if m.status == "open" and m.severity in {"high", "medium"}]
    confirmed_dups = [m for m in duplicate_matches if m.status == "confirmed_duplicate"]

    highest_sev = "none"
    if any(m.severity == "high" for m in open_risk_dups + confirmed_dups) or invoice.is_exact_duplicate_quarantined:
        highest_sev = "high"
    elif any(m.severity == "medium" for m in open_risk_dups + confirmed_dups):
        highest_sev = "medium"
    elif duplicate_matches:
        highest_sev = "low"

    if confirmed_dups:
        dup_summary = f"{len(confirmed_dups)} confirmed duplicate match(es) linked to this invoice."
    elif open_risk_dups or invoice.is_exact_duplicate_quarantined:
        dup_summary = (
            f"{len(open_risk_dups)} unresolved duplicate match(es) flagged (highest severity: {highest_sev}). "
            "Clerk must investigate before approving."
        )
    elif duplicate_matches:
        dup_summary = "Only low-severity or dismissed cross-vendor matches found; no active duplicate payment risk."
    else:
        dup_summary = "No matching duplicate invoices found in the system."

    # -----------------------------------------------------------------------
    # 4. Overall recommendation & derived workflow status
    # -----------------------------------------------------------------------
    reasons: list[str] = []
    if invoice.extraction_mode == "failed":
        recommended_status = "Needs Review"
        recommendation = "Extraction Error — Manual Entry Required"
        reasons.append(invoice.extraction_error or "Document could not be extracted automatically.")
    elif open_risk_dups or confirmed_dups or invoice.is_exact_duplicate_quarantined:
        recommended_status = "Potential Duplicate"
        recommendation = "Potential Duplicate — Investigate Before Payment"
        reasons.append(dup_summary)
    elif failed_count > 0 or low_conf_fields or uncertain_fields or overall_conf is None:
        recommended_status = "Needs Review"
        recommendation = "Needs Review — Verify Discrepancies or Uncertain Fields"
        if failed_count > 0:
            reasons.extend(c["message"] for c in checks if c["status"] == "fail")
        if low_conf_fields or uncertain_fields:
            reasons.append(
                "Low-confidence or uncertain fields: "
                + ", ".join(sorted(set(low_conf_fields + uncertain_fields)))
            )
    else:
        recommended_status = "Ready for Human Approval"
        recommendation = "Ready for Human Approval (Explicit Clerk Action Required)"
        reasons.append("Extraction confidence, financial math, and duplicate checks are clean.")

    return {
        "overall_confidence": overall_conf,
        "recommended_status": recommended_status,
        "recommendation": recommendation,
        "validation_results": {
            "passed_count": passed_count,
            "warning_count": warning_count,
            "failed_count": failed_count,
            "rounding_tolerance": rounding_tolerance,
            "checks": checks,
            "summary": val_summary,
        },
        "risk_assessment": {
            "extraction_confidence": {
                "overall_score": overall_conf,
                "threshold": confidence_threshold,
                "low_confidence_fields": low_conf_fields,
                "uncertain_fields": uncertain_fields,
                "extraction_mode": invoice.extraction_mode,
                "ocr_engine": invoice.ocr_engine,
                "summary": conf_summary,
            },
            "validation_results": {
                "passed_count": passed_count,
                "warning_count": warning_count,
                "failed_count": failed_count,
                "summary": val_summary,
            },
            "duplicate_risk": {
                "has_open_duplicates": bool(open_risk_dups or invoice.is_exact_duplicate_quarantined),
                "highest_severity": highest_sev,
                "open_match_count": len(open_risk_dups),
                "summary": dup_summary,
            },
            "overall_recommendation": {
                "status": recommended_status,
                "headline": recommendation,
                "reasons": reasons,
                "human_approval_required": True,
            },
        },
    }
