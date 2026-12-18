"""Unit tests for financial validation and explainable risk assessment."""

from app.models import Invoice, InvoiceLineItem
from app.services.validator import evaluate_invoice_risk


def _make_invoice(**kwargs) -> Invoice:
    defaults = {
        "id": 1,
        "file_name": "sample.pdf",
        "stored_file_name": "sample.pdf",
        "file_path": "sample.pdf",
        "file_hash": "abc123",
        "mime_type": "application/pdf",
        "file_size_bytes": 1000,
        "status": "Processing",
        "extraction_mode": "demo_deterministic",
        "ocr_engine": "pdf_text",
        "raw_extracted_text": "Currency: USD",
        "vendor_name_extracted": "Civic Works Ltd",
        "vendor_address": "120 Municipal Way",
        "vendor_tax_id": "TIN-123",
        "invoice_number": "INV-100",
        "invoice_date": "2026-11-01",
        "due_date": "2026-12-01",
        "po_number": "PO-10",
        "currency": "USD",
        "subtotal": 100.00,
        "tax_amount": 10.00,
        "discount_amount": 0.00,
        "grand_total": 110.00,
        "is_exact_duplicate_quarantined": False,
        "confidence_scores_json": {
            "field_confidence": {
                "vendor_name": 0.95,
                "invoice_number": 0.95,
                "grand_total": 0.95,
            },
            "uncertain_fields": [],
        },
        "line_items": [
            InvoiceLineItem(
                line_index=0,
                description="Service",
                quantity=2.0,
                unit_price=50.0,
                tax_rate=10.0,
                line_total=100.0,
                confidence=0.95,
            )
        ],
    }
    defaults.update(kwargs)
    return Invoice(**defaults)


def test_clean_invoice_is_ready_for_human_approval():
    inv = _make_invoice()
    res = evaluate_invoice_risk(inv, duplicate_matches=[], rounding_tolerance=0.02, confidence_threshold=0.80)
    assert res["recommended_status"] == "Ready for Human Approval"
    assert res["validation_results"]["failed_count"] == 0
    assert res["risk_assessment"]["overall_recommendation"]["human_approval_required"] is True


def test_rounding_tolerance_allows_small_cent_difference():
    inv = _make_invoice(grand_total=110.01)
    res_within = evaluate_invoice_risk(inv, duplicate_matches=[], rounding_tolerance=0.02)
    assert res_within["validation_results"]["failed_count"] == 0

    res_strict = evaluate_invoice_risk(inv, duplicate_matches=[], rounding_tolerance=0.00)
    assert res_strict["validation_results"]["failed_count"] == 1
    codes = [c["code"] for c in res_strict["validation_results"]["checks"] if c["status"] == "fail"]
    assert "GRAND_TOTAL_MISMATCH" in codes


def test_flags_math_errors_without_mutating_values():
    inv = _make_invoice(subtotal=120.00, grand_total=150.00)
    res = evaluate_invoice_risk(inv, duplicate_matches=[], rounding_tolerance=0.02)
    assert res["recommended_status"] == "Needs Review"
    codes = {c["code"] for c in res["validation_results"]["checks"] if c["status"] == "fail"}
    assert "SUBTOTAL_MISMATCH" in codes
    assert "GRAND_TOTAL_MISMATCH" in codes
    # Original values must remain untouched
    assert inv.subtotal == 120.00
    assert inv.grand_total == 150.00


def test_flags_due_date_earlier_than_invoice_date():
    inv = _make_invoice(invoice_date="2026-11-15", due_date="2026-11-01")
    res = evaluate_invoice_risk(inv, duplicate_matches=[])
    assert res["recommended_status"] == "Needs Review"
    codes = {c["code"] for c in res["validation_results"]["checks"] if c["status"] == "fail"}
    assert "DUE_DATE_BEFORE_INVOICE_DATE" in codes


def test_flags_negative_amounts_and_currency_conflict():
    inv = _make_invoice(
        raw_extracted_text="Total in USD $100 and EUR 90",
        tax_amount=-5.0,
    )
    res = evaluate_invoice_risk(inv, duplicate_matches=[])
    codes = {c["code"] for c in res["validation_results"]["checks"] if c["status"] == "fail"}
    assert "NEGATIVE_OR_INVALID_AMOUNTS" in codes
    assert "CURRENCY_INCONSISTENCY" in codes


def test_low_confidence_triggers_needs_review():
    inv = _make_invoice(
        confidence_scores_json={
            "field_confidence": {"vendor_name": 0.55, "invoice_number": 0.92},
            "uncertain_fields": ["vendor_name"],
        }
    )
    res = evaluate_invoice_risk(inv, duplicate_matches=[], confidence_threshold=0.80)
    assert res["recommended_status"] == "Needs Review"
    assert "vendor_name" in res["risk_assessment"]["extraction_confidence"]["low_confidence_fields"]
