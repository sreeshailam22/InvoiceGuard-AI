# InvoiceGuard AI — Intelligent Invoice Extraction and Verification System

**InvoiceGuard AI** is a pre-payment invoice verification web application built for a city council's accounts payable (AP) team. It ingests supplier invoices (PDFs and scanned JPG/PNG images), extracts structured fields using PDF text parsing + OCR + Google Gemini AI (or a clearly labelled Deterministic Demo Mode when no API key is configured), screens for exact and fuzzy duplicate invoices, runs transparent financial math checks, and provides a human-in-the-loop review workspace with a full audit trail.

> **Core Safety Rule:** InvoiceGuard AI **never** executes payments and **never** auto-approves invoices. Every approval requires an explicit human clerk action.

---

## Live Demo & Step-by-Step Video Walkthrough

- **Live Web App:** [https://frontend-ruby-five-86.vercel.app/](https://frontend-ruby-five-86.vercel.app/)
- **Live Backend API & Docs:** [https://invoiceguard-ai-1-btys.onrender.com/docs](https://invoiceguard-ai-1-btys.onrender.com/docs)
- **GitHub Repository:** [https://github.com/sreeshailam22/InvoiceGuard-AI](https://github.com/sreeshailam22/InvoiceGuard-AI)
- **Recorded Walkthrough Video (MP4):** [`docs/demo/invoiceguard_walkthrough.mp4`](./docs/demo/invoiceguard_walkthrough.mp4)
- **Full Narration Script:** See [`DEMO_SCRIPT.md`](./DEMO_SCRIPT.md)
- **Ready-to-Upload Test Invoices:** See [`sample_invoices/`](./sample_invoices/)

![InvoiceGuard AI Live Walkthrough](./docs/demo/invoiceguard_walkthrough.gif)

### Step-by-Step Live Deployment Screenshots
1. **Dashboard Overview (`/`)** — Real-time KPIs, status distribution, currency totals, and recent invoices:  
   ![Dashboard](./docs/screenshots/01_dashboard.png)
2. **Upload & Live Document Preview (`/upload`)** — Drag-and-drop PDF/JPG/PNG with client-side preview & magic-byte validation:  
   ![Upload Preview](./docs/screenshots/02_upload_preview.png)
3. **Exact Duplicate Blocked (`HTTP 409`)** — Uploading an identical file copy (`03_exact_duplicate_copy.pdf`) blocks silent duplicate creation and links to existing Invoice #1:  
   ![Exact Duplicate Blocked](./docs/screenshots/03_exact_duplicate_blocked.png)
4. **Review Queue (`/review-queue`)** — Prioritizes `Needs Review`, `Potential Duplicate`, and `Ready for Human Approval`:  
   ![Review Queue](./docs/screenshots/04_review_queue.png)
5. **Financial Validation (`/invoices/4`)** — Flags line-item, subtotal, and grand-total discrepancies without altering extracted numbers:  
   ![Financial Validation](./docs/screenshots/05_invoice_detail_math_validation.png)
6. **Scanned PNG OCR (`/invoices/5`)** — Runs `pytesseract` OCR on degraded scans, surfaces image quality warnings, and marks uncertain fields (`60%` confidence):  
   ![Scanned OCR](./docs/screenshots/06_invoice_detail_ocr_scan.png)
7. **Duplicate Detection Center (`/duplicates`)** — Shows multi-signal match reasons and cross-vendor awareness without false blocks:  
   ![Duplicate Detection](./docs/screenshots/07_duplicate_detection.png)
8. **Audit History (`/audit-logs`) & Settings (`/settings`)** — Chronological audit trail and configurable tolerances/security notes:  
   ![Audit History](./docs/screenshots/08_audit_history.png)
   ![Settings](./docs/screenshots/09_settings.png)

---

## 1. Business Problem
A city council's AP team receives hundreds of supplier invoices weekly as digital PDFs and scanned documents. Manual retyping into the payment system introduces errors, wastes staff hours, and recently caused an invoice to be paid twice.

InvoiceGuard AI addresses this by:
1. Extracting structured vendor, invoice, line-item, and total fields from PDFs and scans while preserving original extracted values.
2. Catching exact duplicates (identical files or re-exported copies) and fuzzy duplicates (similar invoice numbers, amounts, dates, and vendor identities) before payment.
3. Flagging arithmetic discrepancies, missing required fields, and invalid/reversed dates without silently mutating extracted values.
4. Providing an explainable, auditable review interface so clerks immediately know what is safe to approve and what needs human verification.

---

## 2. Key Features
- **Dashboard (`/`)**: Live database-backed KPIs (Total Invoices, Awaiting Review, Potential Duplicates, Extraction Errors, Total Value), status distribution bars, currency breakdown, and recent invoices.
- **Invoice Upload (`/upload`)**: Drag-and-drop PDF/JPG/PNG upload, client & server validation (extension + magic-byte signature + 10 MB limit), live document preview, upload progress bar, and instant **HTTP 409 Exact Duplicate Blocked** warnings with optional quarantine for investigation.
- **AI + OCR Extraction Pipeline**:
  - Digital PDFs: `pdfplumber` / `pypdf` native text extraction.
  - Scanned PDFs & Images: `pypdfium2` page rendering + `pytesseract` (or macOS Apple Vision OCR fallback locally) + image legibility assessment (resolution, contrast, blur).
  - Structured Extraction: Google Gemini (`google-genai`) structured JSON output validated by Pydantic (`AIExtractionResult`) when `GEMINI_API_KEY` is configured; clearly labelled **Demo Deterministic Mode** rule-based parser when no key is set.
- **Multi-Signal Duplicate Detection (`/duplicates`)**:
  - SHA-256 document hash (`exact_document_hash`)
  - Same normalized vendor + normalized invoice number (`same_vendor_invoice_number`)
  - Cross-vendor same invoice number awareness (`cross_vendor_invoice_number`, low severity, not blocked)
  - Fuzzy similarity across invoice number, total amount, date proximity, and vendor name (`similar_details`)
- **Explainable Financial Validation & Risk Engine**:
  - Distinguishes **Extraction Confidence**, **Financial Validation**, **Duplicate Risk**, and **Overall Recommendation**.
  - Configurable rounding tolerance (`±$0.02` default) and confidence threshold (`0.80` default).
  - Does not assume one universal tax rate across suppliers or line items.
- **Human Review Workspace (`/invoices/:id`)**:
  - Split-pane view: original PDF/image preview + raw OCR text + preserved unmodified extraction snapshot on the left; editable fields, field-level confidence pills, validation checklist, duplicate resolution, review notes, and audit trail on the right.
- **Audit History (`/audit-logs`) & Settings (`/settings`)**: Full chronological audit log and runtime configuration.

---

## 3. Architecture & Technology Stack

```
┌────────────────────────────────────────────────────────────────────┐
│                     React + TypeScript + Vite                      │
│           Tailwind CSS · Lucide Icons · React Router v6            │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ REST JSON + Multipart Upload (/api/*)
┌─────────────────────────────────▼──────────────────────────────────┐
│                       FastAPI + Pydantic v2                        │
│  ┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌───────────┐  │
│  │ storage.py   │ │  ocr_pdf.py  │ │ai_extractor.py│ │validator.py│ │
│  │ Magic bytes, │ │ pdfplumber,  │ │ Gemini API   │ │ Math, dates│ │
│  │ SHA-256,safe │ │ pypdfium2,   │ │ or Demo Mode │ │ & risk     │ │
│  │ UUID storage │ │ Tesseract/OS │ │ Pydantic JSON│ │ breakdown  │ │
│  └──────────────┘ └──────────────┘ └──────────────┘ └───────────┘  │
│  ┌──────────────────────────────────────────────────────────────┐  │
│  │ duplicate_detector.py — Hash, Vendor+Inv#, Cross-Vendor,Fuzzy│  │
│  └──────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────┬──────────────────────────────────┘
                                  │ SQLAlchemy 2.0 ORM (Transactions)
┌─────────────────────────────────▼──────────────────────────────────┐
│             SQLite (WAL + FK) -> PostgreSQL-ready                  │
│   vendors · invoices · invoice_line_items · duplicate_matches      │
│             review_notes · audit_logs · app_settings               │
└────────────────────────────────────────────────────────────────────┘
```

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide React
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.0
- **Database:** SQLite (MVP with WAL mode & `BEGIN IMMEDIATE` serialization) — structured for PostgreSQL via `DATABASE_URL`
- **Document & AI Processing:** `pdfplumber`, `pypdf`, `pypdfium2`, `Pillow`, `pytesseract` (+ macOS Apple Vision OCR fallback), `google-genai`
- **Testing:** `pytest` + `httpx` (backend), `vitest` + `@testing-library/react` (frontend)

---

## 4. Database Schema
- `vendors`: normalized supplier registry (`id`, `name`, `normalized_name`, `tax_id`, `email`, `address`)
- `invoices`: document metadata, SHA-256 `file_hash`, workflow `status`, `extraction_mode`, `ocr_engine`, `original_extraction_json`, `confidence_scores_json`, `validation_results_json`, `risk_assessment_json`, editable vendor/invoice/financial columns, human review/approval/rejection timestamps and actors
- `invoice_line_items`: extracted & editable line items (`description`, `quantity`, `unit_price`, `tax_rate`, `line_total`, `confidence`)
- `duplicate_matches`: links `invoice_id` to `matched_invoice_id` with `match_type`, `severity`, `similarity_score`, `reason`, `status` (`open`, `confirmed_duplicate`, `dismissed_not_duplicate`)
- `review_notes`: clerk notes linked to `invoices`
- `audit_logs`: chronological record of uploads, blocks, edits (with field diffs), reviews, approvals, rejections, duplicate resolutions, and settings changes
- `app_settings`: runtime `rounding_tolerance`, `confidence_threshold`, and `default_currency`

---

## 5. Project Folder Structure

```text
invoiceguard-ai/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, CORS, lifespan, error handlers
│   │   ├── config.py                # pydantic-settings env configuration
│   │   ├── database.py              # SQLAlchemy engine & SQLite/PostgreSQL setup
│   │   ├── models.py                # Relational ORM models
│   │   ├── schemas.py               # Pydantic extraction & API schemas
│   │   ├── routers/
│   │   │   ├── invoices.py          # Upload, list, detail, preview, edit, approve/reject
│   │   │   └── system.py            # Dashboard stats, duplicates, audit logs, settings
│   │   └── services/
│   │       ├── storage.py           # Magic-byte validation, SHA-256, safe file I/O
│   │       ├── ocr_pdf.py           # Digital PDF text & scanned OCR + quality checks
│   │       ├── ai_extractor.py      # Gemini API structured JSON & Demo parser
│   │       ├── duplicate_detector.py# Multi-signal duplicate engine
│   │       ├── validator.py         # Financial math & explainable risk engine
│   │       └── pipeline.py          # Transactional ingestion pipeline
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── generate_synthetic_invoices.py
│   │   ├── fixtures/                # Generated synthetic test PDFs/PNGs
│   │   ├── test_validation.py
│   │   ├── test_duplicate_detection.py
│   │   └── test_api_workflow.py
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/client.ts            # Typed API client & XHR upload progress
│   │   ├── components/              # Layout, StatusBadge, ConfidencePill
│   │   ├── pages/                   # Dashboard, Upload, All Invoices, Review Queue,
│   │   │                            # Invoice Details, Duplicates, Audit, Settings
│   │   ├── types/invoice.ts
│   │   └── test/App.test.tsx
│   ├── package.json
│   ├── vercel.json
│   └── vite.config.ts
├── sample_invoices/                 # Ready-to-upload synthetic demo invoices
├── QUESTIONS_AND_ASSUMPTIONS.md
├── AI_USAGE.md
├── VERIFICATION_LOG.md
├── DEMO_SCRIPT.md
├── render.yaml
└── .env.example
```

---

## 6. Local Installation & Running Instructions

### Prerequisites
- Python 3.11+ (tested on Python 3.14)
- Node.js 18+ and npm
- Optional for Linux/macOS Tesseract OCR: `tesseract-ocr` (`brew install tesseract` on macOS, already included in `backend/Dockerfile` for Linux/Render). On macOS without Tesseract, the backend automatically uses Apple Vision OCR (`swift`) for images/scanned PDFs.
- Optional: Google Gemini API key (`GEMINI_API_KEY`) for real LLM extraction.

### Backend Setup
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: configure Gemini API key (leave unset to run Demo Deterministic Mode)
cp .env.example .env

# Database setup: SQLite tables are auto-created on startup in backend/data/invoiceguard.db.
# To switch to PostgreSQL, set DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db in backend/.env.
# Optional: pre-load the 7 synthetic sample invoices through the real verification pipeline:
python -m app.seed

uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API docs are available at `http://127.0.0.1:8000/docs`.

### Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

---

## 7. How AI Extraction & Duplicate Detection Work

### AI Extraction (`ai_extractor.py`)
1. `ocr_pdf.py` extracts embedded text from digital PDFs via `pdfplumber`/`pypdf`. If fewer than 40 characters are found (scanned PDF) or an image is uploaded, pages are rendered with `pypdfium2` and passed to OCR (`pytesseract` or macOS Vision), alongside image quality checks (resolution, contrast, blur).
2. If `GEMINI_API_KEY` is configured, the raw document bytes + extracted text are sent to Gemini (`gemini-2.5-flash` by default) with `response_schema=AIExtractionResult`. Output is validated strictly via Pydantic.
3. If `GEMINI_API_KEY` is unset, the system activates **Demo Deterministic Mode**, parsing the extracted PDF/OCR text deterministically and visibly tagging every invoice and UI banner as `Demo Parser` (never claiming it is AI).

### Duplicate Detection (`duplicate_detector.py`)
1. **Exact Document Hash (`exact_document_hash`)**: Computes SHA-256 on upload inside a serialized transaction (`BEGIN IMMEDIATE` on SQLite). Identical re-uploads return `HTTP 409 Conflict` and log `EXACT_DUPLICATE_BLOCKED` so no silent duplicate payable record is created. Clerks can optionally record a quarantined copy for investigation.
2. **Same Vendor + Invoice Number (`same_vendor_invoice_number`)**: Normalizes legal suffixes (`Ltd`, `Inc`, `Pty Ltd`, `LLC`) and invoice numbers (`INV-2026-0042` -> `INV20260042`). Flags re-exported or re-scanned duplicates as `Potential Duplicate`.
3. **Cross-Vendor Collision (`cross_vendor_invoice_number`)**: If two *different* suppliers share an invoice number (e.g. `INV-2026-1001`), it is recorded as low-severity informational awareness rather than blocking a legitimate invoice.
4. **Fuzzy Similarity (`similar_details`)**: Matches similar invoice numbers (leading-zero differences or `>= 82%` string similarity), matching totals, and nearby dates (`<= 14 days`).

---

## 8. Design Decisions, Assumptions & Known Limitations
See [`QUESTIONS_AND_ASSUMPTIONS.md`](./QUESTIONS_AND_ASSUMPTIONS.md) for full stakeholder questions and assumptions.

**Key Known Limitations (MVP):**
1. **Authentication & RBAC:** Single-workspace reviewer input (`AP Clerk`) for demo/audit attribution; production requires municipal SSO (Entra ID/Okta) and role-based separation of duties.
2. **Deterministic Demo Mode Layout Sensitivity:** Without `GEMINI_API_KEY`, complex multi-column or handwritten invoices may miss fields or produce lower extraction accuracy; Gemini multimodal vision handles varied layouts significantly better.
3. **Ephemeral Free-Tier Disk:** On Render's free plan, local SQLite and `uploads/` reset on container restarts; production deployment should switch `DATABASE_URL` to managed PostgreSQL and `uploads/` to S3/GCS object storage.
4. **Single-Invoice Per File:** Assumes one invoice per uploaded file; multi-invoice batch PDFs are not auto-split in MVP.

---

## 9. Running Tests
```bash
# Backend (Pytest)
cd backend
.venv/bin/pytest -v

# Frontend (Vitest + TypeScript build)
cd frontend
npm test
npm run build
```

---

## 10. Free-Tier Deployment Guide
- **Backend (Render Free Tier):**
  1. Push repo to GitHub and create a **Web Service** on Render using `render.yaml` (Docker runtime via `backend/Dockerfile`, which installs `tesseract-ocr`).
  2. Set environment variables: `GEMINI_API_KEY` (optional), `CORS_ORIGINS=https://your-app.vercel.app`, and `DATABASE_URL` (PostgreSQL URL if using Neon/Supabase/Render Postgres).
- **Frontend (Vercel Free Tier):**
  1. Import `frontend/` in Vercel (`vite` preset, SPA rewrite provided in `frontend/vercel.json`).
  2. Set `VITE_API_BASE_URL=https://your-render-backend.onrender.com`.
