# Demo Script (3–5 Minutes) — InvoiceGuard AI

**Scenario:** Demonstrating how a city council accounts payable clerk uses InvoiceGuard AI to verify supplier invoices, catch mathematical errors, and prevent duplicate payments using synthetic test files in `sample_invoices/`.

---

## Preparation (Before Recording)
1. Start the backend (`uvicorn app.main:app --reload --port 8000`) and frontend (`npm run dev` on port `5173`).
2. Confirm `sample_invoices/` contains the generated synthetic test files.
3. Start with a clean database (or show the empty dashboard) and verify the active mode indicator (`Demo Deterministic Mode` or `Gemini AI`).

---

## Step-by-Step Walkthrough

### 1. Open the Dashboard (0:00 – 0:30)
- Navigate to `http://localhost:5173/`.
- Point out the KPI cards (Total Invoices, Awaiting Review, Potential Duplicates, Extraction Errors, Total Value), status breakdown chart, and the top-right **Reviewer** attribution field (`AP Clerk`).
- Highlight the explicit banner indicating whether **Gemini AI** or **Demo Deterministic Mode** is active.

### 2. Upload a Normal Clean Invoice (0:30 – 1:15)
- Click **Upload Invoice** and drag `sample_invoices/01_normal_clean_invoice.pdf` into the dropzone.
- Show the live client-side PDF preview, file validation, and upload progress bar.
- Click **Upload & Verify Invoice** and open the **Invoice Verification View**.
- Walk through:
  - Extracted Vendor (`Civic Works & Paving Ltd`), Invoice Number (`INV-2026-1001`), Dates, PO Number, Line Items, and Totals.
  - Per-field confidence badges (`87%–91%`).
  - Explainable Risk Assessment showing Extraction Confidence, Financial Validation (all passed), Duplicate Risk (none), and recommendation **`Ready for Human Approval`** (emphasize it is **not** auto-approved or paid).
- Click **Approve Invoice** to demonstrate explicit human approval and show the new `INVOICE_APPROVED` audit log entry.

### 3. Upload a Duplicate Invoice (1:15 – 2:20)
- Go to **Upload Invoice** and upload `sample_invoices/03_exact_duplicate_copy.pdf` (exact copy of Invoice 1).
- Show the **Exact Duplicate Document Blocked (HTTP 409)** warning displaying existing Invoice #1 details and preventing a second payable invoice from being silently created.
- Next, upload `sample_invoices/03_duplicate_reexport_same_vendor.pdf` (different file hash, same vendor + `INV-2026-1001`).
- Show how the system flags it as **`Potential Duplicate`** (`same_vendor_invoice_number`, 98% similarity), explains why, links to Invoice #1, and disables **Approve Invoice** until resolved.
- Reject it as a confirmed duplicate (`Duplicate of INV-2026-1001`).

### 4. Upload an Invoice with Incorrect Totals (2:20 – 3:15)
- Upload `sample_invoices/04_math_discrepancy_invoice.pdf` (`Metro Park Maintenance Inc`).
- Open its verification view and show:
  - Status **`Needs Review`**.
  - Financial Validation failures: **Line Item Calculation** (`8 * $100.00 = $800.00`, printed `$850.00`), **Subtotal Reconciliation**, and **Grand Total Reconciliation** (`$1,400 + $140 = $1,540`, printed `$1,600.00`).
  - Note that the system **flagged** the discrepancies rather than silently changing the extracted numbers.

### 5. Manual Correction, Review Notes & Audit Trail (3:15 – 4:15)
- Upload `sample_invoices/02_missing_vendor_info.pdf` (missing vendor name -> `Needs Review`).
- Show the **Original Extraction Snapshot** (`vendor_name: null`) vs. editable fields.
- Type the verified vendor name (`BrightLight Municipal Electrical`) into **Vendor Name** and click **Save Corrections**.
- Show that status automatically re-evaluates to **`Ready for Human Approval`**, while the original extraction snapshot remains preserved.
- Add a review note, approve the invoice, and open **Audit History** (`/audit-logs`) to show the complete chronological trail (`INVOICE_UPLOADED`, `EXACT_DUPLICATE_BLOCKED`, `DUPLICATE_FLAGGED`, `FIELDS_UPDATED`, `INVOICE_APPROVED`, `INVOICE_REJECTED`).

### 6. Wrap-Up (4:15 – 4:30)
- Briefly show **Settings** (`/settings`) to demonstrate configurable rounding tolerance (`±0.02`), confidence threshold (`0.80`), and transparent security/production notes.
