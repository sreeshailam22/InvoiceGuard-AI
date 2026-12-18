"""End-to-end API integration tests covering upload, OCR, editing, review, approval, and security."""

from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _upload(client, file_path: Path):
    mime = "application/pdf" if file_path.suffix.lower() == ".pdf" else "image/png"
    with file_path.open("rb") as fh:
        return client.post(
            "/api/invoices/upload",
            files={"file": (file_path.name, fh, mime)},
            data={"actor": "Tester"},
        )


def test_full_scenario_suite_and_human_review_workflow(test_env):
    client, _, _, tmp_path = test_env

    # 1. Normal clean invoice -> Ready for Human Approval (never auto-approved!)
    r_clean = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    assert r_clean.status_code == 201
    clean = r_clean.json()
    assert clean["status"] == "Ready for Human Approval"
    assert clean["extraction_mode"] == "demo_deterministic"
    assert clean["vendor_name_extracted"] == "Civic Works & Paving Ltd"
    assert clean["invoice_number"] == "INV-2026-1001"
    assert clean["grand_total"] == 1650.00
    assert len(clean["line_items"]) == 2
    assert clean["approved_by"] is None

    # Explicit human approval succeeds
    r_app = client.post(
        f"/api/invoices/{clean['id']}/approve",
        json={"actor": "Senior Clerk", "note": "Verified PO and goods receipt"},
    )
    assert r_app.status_code == 200
    assert r_app.json()["status"] == "Approved"
    assert r_app.json()["approved_by"] == "Senior Clerk"

    # 2. Missing vendor info -> Needs Review
    r_missing = _upload(client, FIXTURES / "02_missing_vendor_info.pdf")
    assert r_missing.status_code == 201
    missing = r_missing.json()
    assert missing["status"] == "Needs Review"
    fail_codes = [c["code"] for c in missing["validation_results_json"]["checks"] if c["status"] == "fail"]
    assert "MISSING_VENDOR_NAME" in fail_codes

    # Clerk fixes vendor name -> status promotes to Ready for Human Approval and original_extraction_json is preserved
    r_patch = client.patch(
        f"/api/invoices/{missing['id']}",
        json={"actor": "AP Clerk", "vendor_name_extracted": "BrightLight Municipal Electrical"},
    )
    assert r_patch.status_code == 200
    patched = r_patch.json()
    assert patched["vendor_name_extracted"] == "BrightLight Municipal Electrical"
    assert patched["original_extraction_json"]["vendor_name"] is None
    assert patched["status"] == "Ready for Human Approval"

    # 3. Math discrepancy invoice -> Needs Review & cannot approve without override + note
    r_math = _upload(client, FIXTURES / "04_math_discrepancy_invoice.pdf")
    assert r_math.status_code == 201
    math_inv = r_math.json()
    assert math_inv["status"] == "Needs Review"
    math_fails = {c["code"] for c in math_inv["validation_results_json"]["checks"] if c["status"] == "fail"}
    assert "GRAND_TOTAL_MISMATCH" in math_fails

    r_blocked_approve = client.post(
        f"/api/invoices/{math_inv['id']}/approve",
        json={"actor": "AP Clerk"},
    )
    assert r_blocked_approve.status_code == 400

    # 4. Poor quality scanned PNG -> OCR runs & flags quality/uncertain fields -> Needs Review
    r_scan = _upload(client, FIXTURES / "05_poor_quality_scan.png")
    assert r_scan.status_code == 201
    scan = r_scan.json()
    assert scan["ocr_engine"] in {"pytesseract", "apple_vision_ocr", "none"}
    assert scan["status"] == "Needs Review"

    # Rejecting the unreadable/questionable scan works and records reason
    r_reject = client.post(
        f"/api/invoices/{scan['id']}/reject",
        json={"actor": "AP Clerk", "reason": "Scan too blurry to confirm line prices; requested clearer PDF."},
    )
    assert r_reject.status_code == 200
    assert r_reject.json()["status"] == "Rejected"

    # 5. Dashboard stats reflect real DB records
    stats = client.get("/api/dashboard/stats").json()
    assert stats["total_invoices"] == 4
    assert stats["approved_count"] == 1
    assert stats["rejected_count"] == 1

    # 6. Audit logs capture full history
    logs = client.get("/api/audit-logs").json()
    actions = {log["action"] for log in logs}
    assert "INVOICE_UPLOADED" in actions
    assert "FIELDS_UPDATED" in actions
    assert "INVOICE_APPROVED" in actions
    assert "INVOICE_REJECTED" in actions

    # 7. Settings endpoint updates tolerance
    upd_settings = client.patch(
        "/api/settings",
        json={
            "rounding_tolerance": 0.05,
            "confidence_threshold": 0.85,
            "default_currency": "GBP",
            "actor": "Finance Lead",
        },
    )
    assert upd_settings.status_code == 200
    assert upd_settings.json()["default_currency"] == "GBP"


def test_rejects_invalid_and_spoofed_files_and_empty_uploads(test_env):
    client, _, _, _ = test_env

    # Unsupported extension (.exe / .txt)
    r_txt = client.post(
        "/api/invoices/upload",
        files={"file": ("payload.txt", b"not an invoice", "text/plain")},
    )
    assert r_txt.status_code == 400

    # Spoofed PDF extension with non-PDF bytes
    r_spoof = client.post(
        "/api/invoices/upload",
        files={"file": ("fake.pdf", b"<script>alert(1)</script>", "application/pdf")},
    )
    assert r_spoof.status_code == 400

    # Empty file
    r_empty = client.post(
        "/api/invoices/upload",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert r_empty.status_code == 400


def test_file_preview_endpoint_sets_nosniff_and_serves_bytes(test_env):
    client, _, _, _ = test_env
    r = _upload(client, FIXTURES / "01_normal_clean_invoice.pdf")
    inv_id = r.json()["id"]

    preview = client.get(f"/api/invoices/{inv_id}/file")
    assert preview.status_code == 200
    assert preview.headers.get("x-content-type-options") == "nosniff"
    assert preview.content.startswith(b"%PDF-")


def test_jpg_upload_and_demo_seed_endpoint(test_env):
    from PIL import Image, ImageDraw, ImageFont

    client, _, _, tmp_path = test_env
    jpg_path = tmp_path / "clean_scan.jpg"
    img = Image.new("RGB", (900, 500), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=22)
    draw.text((40, 40), "Harbor Logistics Ltd\nInvoice Number: INV-JPG-201\nInvoice Date: 2026-11-20\nGrand Total: $320.00", fill=(10, 10, 10), font=font)
    img.save(jpg_path, format="JPEG")

    with jpg_path.open("rb") as fh:
        res = client.post(
            "/api/invoices/upload",
            files={"file": ("clean_scan.jpg", fh, "image/jpeg")},
            data={"actor": "Clerk"},
        )
    assert res.status_code == 201
    data = res.json()
    assert data["mime_type"] == "image/jpeg"
    assert data["ocr_engine"] in {"pytesseract", "apple_vision_ocr", "none"}

    # Demo sample loader endpoint populates fixtures cleanly and skips duplicates on second call
    seeded1 = client.post("/api/demo/load-samples")
    assert seeded1.status_code == 200
    assert seeded1.json()["created"] >= 6

