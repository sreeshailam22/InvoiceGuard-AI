# Step-by-Step Video Demo Guide (3–5 Minutes) — InvoiceGuard AI

This guide is designed so **anyone**—whether a city council finance clerk, manager, or software engineer—can clearly understand the problem, watch the tool catch real errors and duplicates, and see why human approval is always required.

> **Included Visual Proof:** Automated screenshot walkthrough video ([`docs/demo/invoiceguard_walkthrough.mp4`](./docs/demo/invoiceguard_walkthrough.mp4)), animated GIF ([`docs/demo/invoiceguard_walkthrough.gif`](./docs/demo/invoiceguard_walkthrough.gif)), and step-by-step live screenshots ([`docs/screenshots/`](./docs/screenshots/)) captured directly from the deployed Vercel + Render app.

---

## Before You Start Recording (30-Second Setup)
1. **Start the app locally** (or open your deployed live link):
   - Backend: `http://127.0.0.1:8000`
   - Frontend: `http://127.0.0.1:5173`
2. **Prepare the test files folder:** Open Finder/Explorer to [`sample_invoices/`](./sample_invoices/) so you can drag and drop files smoothly during the video.
3. **Optional clean start:** If you want to show uploading from scratch, or if you want to show a populated dashboard first, either works—below assumes the 7 sample invoices are loaded *or* you load them live in Step 1. (To test the exact-duplicate block live, keep `sample_invoices/03_exact_duplicate_copy.pdf` ready—it matches Invoice #1 byte-for-byte!)
4. **Recording tool:** Press `Cmd + Shift + 5` on macOS (or open Loom at `loom.com`) and record your browser window + microphone.

---

## Part 1: Explain the Problem & Open the Dashboard (0:00 – 0:45)

### What to Show on Screen
- Open **Dashboard** (`/`).
- Point your cursor across the 5 KPI cards (**Total Invoices Received**, **Awaiting Human Review**, **Potential Duplicates**, **Extraction Errors**, **Total Active Invoice Value**) and the **Verification Status Breakdown** chart.
- Point out the top-right **Reviewer: AP Clerk** input and the **Demo Parser / Gemini AI** mode badge.

### What to Say (Plain English)
> "A city council accounts team receives hundreds of supplier PDFs and scanned invoices every week. Typing them manually causes mistakes, wastes hours, and last month an invoice was accidentally paid twice.  
> **InvoiceGuard AI** solves this by reading each invoice automatically, checking the math, screening for duplicates, and showing the clerk clearly what is safe to approve and what needs a human look.  
> Notice at the bottom left: the app clearly shows whether it's running with **Gemini AI** or in **Demo Deterministic Mode**—we never pretend rule-based parsing is AI. Also, this tool **never auto-pays or auto-approves**; a human clerk always makes the final call."

---

## Part 2: Upload a Clean Invoice & Inspect Confidence Scores (0:45 – 1:40)

### What to Show on Screen
1. Click **Upload Invoice** in the left sidebar (`/upload`).
2. Drag and drop `sample_invoices/01_normal_clean_invoice.pdf` (or if already seeded, open Invoice `#1` or upload `06_different_vendor_same_inv_num.pdf` to show a fresh clean upload live!).
3. Point out the **Document Preview** on the right and the upload progress bar.
4. Click **Open Invoice Verification View**.
5. Scroll slowly through:
   - Left side: **Original PDF Preview**, **Raw Extracted Text**, and **Preserved Original Extraction Snapshot**.
   - Right side: **Explainable Risk Recommendation** (3 separate boxes: *Extraction Confidence*, *Financial Validation*, *Duplicate Risk*), **Field-level confidence pills** (`87%–91%`), **Line Items**, and **Automated Checks** (all green checkmarks).
6. Click **Approve Invoice** to demonstrate explicit human approval.

### What to Say
> "When a clean supplier invoice is uploaded, InvoiceGuard extracts the vendor, invoice number, dates, PO number, line items, and totals. Every field has an honest confidence badge, and all math checks pass.  
> Even when everything is 100% clean, it stops at **`Ready for Human Approval`**. Only when I click **Approve Invoice** does it move to **`Approved`**, recording my name and timestamp in the audit trail."

---

## Part 3: Catch Duplicate Invoices Before Double Payment (1:40 – 2:45)

### What to Show on Screen
1. Go to **Upload Invoice** (`/upload`) and upload `sample_invoices/03_exact_duplicate_copy.pdf` (identical file copy of Invoice #1 under a different filename).
2. Point out the red **`Exact Duplicate Document Blocked`** alert (HTTP 409) showing existing Invoice `#1` (`INV-2026-1001`, `$1,650.00`).
3. Next, click **Duplicate Detection** (`/duplicates`) in the sidebar and open the **`Potential Duplicate`** invoice (`03_duplicate_reexport_same_vendor.pdf`, which has a different file hash).
4. Show the match reason (*Same vendor 'Civic Works & Paving Ltd' and identical normalized invoice number 'INV-2026-1001'*), note that the **Approve Invoice** button is disabled, and click **Reject Invoice** with reason `"Confirmed duplicate of INV-2026-1001"`.
5. Briefly mention Invoice `06_different_vendor_same_inv_num.pdf`: same invoice number (`INV-2026-1001`) from a *different* vendor (`Greenfield IT Solutions Pty Ltd`) is **not** blocked because invoice numbers alone don't prove a duplicate.

### What to Say
> "This is how we prevent paying the same invoice twice. First, if someone uploads the exact same file again under a different filename, SHA-256 hash detection blocks it immediately so a second payable record isn't created silently.  
> Second, if a supplier emails a re-exported or re-scanned copy with different file bytes, our multi-signal engine matches normalized vendor identity plus invoice number, flags it as **`Potential Duplicate`**, explains *why*, and blocks approval until a clerk resolves or rejects it. At the same time, two completely different vendors who both happen to use `INV-2026-1001` are *not* falsely blocked."

---

## Part 4: Catch Math Errors & Messy Scans Without Guessing (2:45 – 3:45)

### What to Show on Screen
1. Open `04_math_discrepancy_invoice.pdf` (`Metro Park Maintenance Inc`, `INV-2026-1004`) from **Review Queue**.
2. Point out:
   - Status = **`Needs Review`**.
   - **Automated Financial Checks**: Line 1 (`8 × $100 = $800`, printed `$850`), Subtotal (`$1,350` vs `$1,400`), and Grand Total (`$1,400 + $140 = $1,540`, printed `$1,600`).
   - Show that the extracted numbers were **flagged, not silently altered**.
3. Open `05_poor_quality_scan.png` (`Apex Office Supplies`, degraded scan):
   - Point out the blurred/tilted PNG preview on the left, `46%` confidence, image quality warnings, and that missing/garbled numbers were left blank (`null`) instead of guessed.

### What to Say
> "Here is an invoice where the supplier's math doesn't add up. Instead of quietly changing numbers, InvoiceGuard flags the exact line-item, subtotal, and grand-total discrepancies so the clerk knows why it's unsafe to approve.  
> And on this poor-quality scan, OCR confidence drops to 46% and unreadable fields stay empty rather than being invented—so it automatically goes to **`Needs Review`**."

---

## Part 5: Manual Correction, Audit History & Settings (3:45 – 4:30)

### What to Show on Screen
1. Open `02_missing_vendor_info.pdf` (`INV-2026-1002`, missing vendor name → **`Needs Review`**).
2. Expand **Preserved Original Extraction Snapshot** on the left to show `vendor_name: null`.
3. Type `BrightLight Municipal Electrical` into **Vendor Name**, click **Save Corrections**, and show that status immediately updates to **`Ready for Human Approval`** while the original snapshot stays intact.
4. Click **Approve Invoice**, then open **Audit History** (`/audit-logs`) to show the complete chronological log (`INVOICE_UPLOADED`, `EXACT_DUPLICATE_BLOCKED`, `FIELDS_UPDATED`, `INVOICE_APPROVED`, `INVOICE_REJECTED`).
5. Briefly open **Settings** (`/settings`) to show configurable rounding tolerance (`±0.02`), confidence threshold (`0.80`), and MVP security notes.

### What to Say
> "When a field is missing or uncertain, the clerk can correct it right next to the original document. Once saved, the verification rules re-run automatically, the original AI/OCR extraction stays preserved for auditing, and every action is recorded in **Audit History**.  
> That gives the city council speed without losing financial control. Thank you!"

---

## Hosting & Sharing Your Recorded Video
- **Loom:** Record directly → copy share link → ensure privacy is **Anyone with the link can view**.
- **YouTube:** Upload `.mp4`/`.mov` as **Unlisted** (not Private) → copy `https://youtu.be/...`.
- **Google Drive:** Upload video → **Share → General access: Anyone with the link (Viewer)** → copy link.
- Paste your live links into the **Live Demo & Video Walkthrough** section of `README.md` and your final challenge submission.
