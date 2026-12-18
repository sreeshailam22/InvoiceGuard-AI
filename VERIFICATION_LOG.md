# Verification Log — InvoiceGuard AI

All tests below were executed directly against the final codebase using synthetic supplier invoices located in `sample_invoices/` and `backend/tests/fixtures/`, running in **Demo Deterministic Mode** (`GEMINI_API_KEY` unset, using `pdfplumber`/`pypdf` for digital PDFs and Apple Vision OCR for scanned PNGs).

---

## Automated Test Suite Summary

| Suite | Command | Result |
|---|---|---|
| Backend (`pytest`) | `backend/.venv/bin/pytest backend/tests -v` | **13 passed in 11.78s** (0 failed, 0 skipped) |
| Frontend (`vitest`) | `cd frontend && npm test` | **4 passed in 1.72s** (0 failed, 0 skipped) |
| Frontend Typecheck & Build | `cd frontend && npm run build` (`tsc -b && vite build`) | **Succeeded in 1.44s** (0 TypeScript errors) |

---

## Executed Test Invoice Scenarios (8 Scenarios + Security Checks)

### Test 1: Normal Clean Digital Invoice (`01_normal_clean_invoice.pdf`)
- **Input Scenario:** Clean 2-line digital PDF from `Civic Works & Paving Ltd`, `INV-2026-1001`, PO `PO-CC-8821`, `2026-11-01` to `2026-12-01`, Subtotal `$1,500.00`, Tax `$150.00`, Grand Total `$1,650.00`.
- **Expected Result:** All fields extracted, all math checks pass, status = `Ready for Human Approval` (never auto-approved or auto-paid).
- **Actual Result:** `HTTP 201` · `status=Ready for Human Approval` · `ocr=pdf_text` · `overall_confidence=0.9` · `fails=[]` · `dups=[]`. Explicit `POST /api/invoices/1/approve` transitioned status to `Approved` with `INVOICE_APPROVED` audit entry.
- **What the System Got Wrong:** Nothing.
- **How Verified:** Automated `test_full_scenario_suite_and_human_review_workflow` + end-to-end upload verification script.
- **Human Intervention Required:** Yes — explicit clerk approval action required (by design).

---

### Test 2: Missing Vendor Information (`02_missing_vendor_info.pdf`)
- **Input Scenario:** Digital PDF (`INV-2026-1002`, `$450.00`) omitting vendor name, address, email, and Tax ID.
- **Expected Result:** Vendor fields remain `null` (not invented), `MISSING_VENDOR_NAME` validation failure raised, status = `Needs Review`.
- **Actual Result:** `HTTP 201` · `status=Needs Review` · `vendor_name_extracted=None` · `overall_confidence=0.905` · `fails=['MISSING_VENDOR_NAME']`. After `PATCH /api/invoices/{id}` added `vendor_name_extracted`, `original_extraction_json.vendor_name` stayed `null` and status promoted to `Ready for Human Approval`.
- **What the System Got Wrong:** Note that `overall_confidence` (`0.905`) reflects the high legibility of the fields that *were* extracted, while `uncertain_fields` and `MISSING_VENDOR_NAME` accurately forced `Needs Review`.
- **How Verified:** `test_full_scenario_suite_and_human_review_workflow` + upload script.
- **Human Intervention Required:** Yes — clerk must supply/verify the missing supplier before approval.

---

### Test 3A: Exact Duplicate File Upload (`03_exact_duplicate_copy.pdf`)
- **Input Scenario:** Byte-for-byte identical copy of `01_normal_clean_invoice.pdf` uploaded under a different filename.
- **Expected Result:** SHA-256 hash matches Invoice #1; silent creation of a second payable invoice is blocked (`HTTP 409`), `EXACT_DUPLICATE_BLOCKED` logged; optional `allow_duplicate_quarantine=true` records it as `Potential Duplicate` with approval blocked.
- **Actual Result:** `HTTP 409 Conflict` · `detail.code = "EXACT_DUPLICATE_DOCUMENT"` pointing to existing Invoice #1 (`INV-2026-1001`, `$1,650.00`). Quarantine flow (`test_exact_duplicate_blocked_and_quarantine_option`) created quarantined record in `Potential Duplicate` and rejected `/approve` with `HTTP 409`.
- **What the System Got Wrong:** Nothing.
- **How Verified:** `test_exact_duplicate_blocked_and_quarantine_option` + upload script.
- **Human Intervention Required:** Yes — clerk inspects existing invoice or investigates quarantined copy.

---

### Test 3B: Re-exported Duplicate Same Vendor & Invoice Number (`03_duplicate_reexport_same_vendor.pdf`)
- **Input Scenario:** Separate PDF file (different SHA-256 hash, `"COPY"` label) from `Civic Works & Paving Ltd` with `INV-2026-1001`.
- **Expected Result:** Caught by `same_vendor_invoice_number` check, status = `Potential Duplicate`, approval blocked.
- **Actual Result:** `HTTP 201` · `status=Potential Duplicate` · `dups=[('same_vendor_invoice_number', 'high', 1)]`.
- **What the System Got Wrong:** Nothing.
- **How Verified:** `test_reexport_same_vendor_invoice_number_flagged` + upload script.
- **Human Intervention Required:** Yes — clerk confirms duplicate and rejects.

---

### Test 4: Incorrect Mathematical Totals (`04_math_discrepancy_invoice.pdf`)
- **Input Scenario:** `Metro Park Maintenance Inc` (`INV-2026-1004`) where Line 1 is `8 * $100.00 = $850.00` (should be `$800.00`), Subtotal is `$1,400.00` (lines sum to `$1,350.00`), and Grand Total is `$1,600.00` (`$1,400 + $140 = $1,540.00`).
- **Expected Result:** Original numbers preserved unmodified; all three math failures flagged; status = `Needs Review`; `/approve` blocked without explicit override + written note.
- **Actual Result:** `HTTP 201` · `status=Needs Review` · `grand_total=1600.0` · `fails=['LINE_ITEM_MATH_MISMATCH', 'SUBTOTAL_MISMATCH', 'GRAND_TOTAL_MISMATCH']`. `POST /approve` without override returned `HTTP 400`.
- **What the System Got Wrong:** Nothing.
- **How Verified:** `test_full_scenario_suite_and_human_review_workflow`, `test_validation.py`, and upload script.
- **Human Intervention Required:** Yes — clerk must contact supplier or correct/override with justification.

---

### Test 5: Poor-Quality Noisy Scanned PNG (`05_poor_quality_scan.png`)
- **Input Scenario:** Tilted (`1.8°`), blurred, speckled, low-contrast `680x900px` PNG scan of an invoice from `Apex Office Supplies Pty Ltd` (`INV-2026-1005`, `$495.00`).
- **Expected Result:** OCR runs, image quality warnings surface, low confidence / missing fields trigger `Needs Review`, no values invented.
- **Actual Result:** `HTTP 201` · `status=Needs Review` · `ocr=apple_vision_ocr` · `overall_confidence=0.455` · `vendor='Apex offlc8 Supplles Pty Ltd'` · `inv=None` · `total=None` · `fails=['MISSING_INVOICE_NUMBER', 'MISSING_GRAND_TOTAL']`. Image quality warnings recorded: low resolution, low contrast, blur.
- **What the System Got Wrong (Observed OCR Errors):** Due to simulated scan degradation and `.fast` Vision fallback inside the sandbox, OCR misread `"Office Supplies"` as `"offlc8 Supplles"`, `"Invoice Number:"` as `"Invclc8 Numb8r."`, and `"495.00"` as `"495.(X)"`. Because the deterministic parser could not reliably parse the garbled invoice number or grand total, it honestly left them `null` and routed the invoice to `Needs Review` with `0.455` confidence instead of guessing.
- **How Verified:** Direct OCR script inspection + `test_full_scenario_suite_and_human_review_workflow` + upload script.
- **Human Intervention Required:** Yes — clerk must inspect original scan preview and either enter verified fields or reject for a clearer scan.

---

### Test 6: Different Vendor with Same Invoice Number (`06_different_vendor_same_inv_num.pdf`)
- **Input Scenario:** `Greenfield IT Solutions Pty Ltd` submits `INV-2026-1001` (`$880.00`), matching Invoice #1's invoice number but from an unrelated vendor.
- **Expected Result:** Should **not** block or falsely mark as `Potential Duplicate` since vendor identity differs; informational `cross_vendor_invoice_number` logged at low severity.
- **Actual Result:** `HTTP 201` · `status=Ready for Human Approval` · `dups=[('cross_vendor_invoice_number', 'low', 1), ('cross_vendor_invoice_number', 'low', 3)]` (auto-marked `dismissed_not_duplicate`).
- **What the System Got Wrong:** Nothing.
- **How Verified:** `test_different_vendor_same_invoice_number_not_blocked_as_duplicate` + upload script.
- **Human Intervention Required:** Yes — standard clerk approval still required.

---

### Test 7: Similar Invoice Number + Reversed Dates (`07_similar_inv_and_bad_dates.pdf`)
- **Input Scenario:** `Civic Works & Paving Ltd` submits `INV2026101` for `$1,650.00` with `invoice_date=2026-11-15` and `due_date=2026-11-01` (due date earlier than invoice date).
- **Expected Result:** Flagged as `Potential Duplicate` (`similar_details`) AND flags `DUE_DATE_BEFORE_INVOICE_DATE`. Dismissing the duplicate flag re-evaluates status to `Needs Review` because of the invalid date sequence.
- **Actual Result:** `HTTP 201` · `status=Potential Duplicate` · `fails=['DUE_DATE_BEFORE_INVOICE_DATE']` · `dups=[('similar_details', 'medium', 1), ('similar_details', 'medium', 3)]`. After dismissing match via `/duplicates/{id}/resolve`, status transitioned to `Needs Review`.
- **What the System Got Wrong:** Nothing.
- **How Verified:** `test_similar_invoice_number_and_amount_flagged_and_dismissible` + upload script.
- **Human Intervention Required:** Yes — clerk must verify whether it is a duplicate and fix/confirm the due date.

---

### Test 8: Invalid & Spoofed File Uploads (`test_rejects_invalid_and_spoofed_files_and_empty_uploads`)
- **Input Scenario:** `.txt` file, spoofed `.pdf` containing `<script>alert(1)</script>`, and 0-byte `.pdf`.
- **Expected Result:** Rejected with `HTTP 400`, nothing saved to storage or executed.
- **Actual Result:** All three returned `HTTP 400` with clear validation errors; `GET /api/invoices/{id}/file` on valid uploads verified `X-Content-Type-Options: nosniff`.
- **How Verified:** `test_api_workflow.py` (`PASSED`).
