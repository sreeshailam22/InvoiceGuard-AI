# AI Usage Documentation

This project was developed for the Associate Developer — Early Careers challenge using AI coding assistance alongside manual engineering design, verification, and testing. In accordance with the evaluation criteria, this document explains transparently how AI tools were used, what I verified manually, and where human engineering judgment shaped the final system.

---

## 1. How AI Helped with Architecture
- **Initial System Decomposition:** AI assisted in structuring the modular separation between ingestion/storage (`storage.py`), document text/OCR (`ocr_pdf.py`), structured extraction (`ai_extractor.py`), multi-signal duplicate detection (`duplicate_detector.py`), and financial validation (`validator.py`).
- **Database Schema Drafting:** AI helped draft the SQLAlchemy 2.0 ORM models (`vendors`, `invoices`, `invoice_line_items`, `duplicate_matches`, `audit_logs`, `review_notes`, `app_settings`) with indexes and PostgreSQL portability in mind.

## 2. How AI Helped with Implementation
- **FastAPI Boilerplate & Pydantic Schemas:** AI accelerated writing REST endpoints, request/response schemas, and `google-genai` structured output wiring (`AIExtractionResult`).
- **React + Tailwind UI Components:** AI generated the multi-page React/TypeScript frontend (`Dashboard`, `Upload`, `All Invoices`, `Review Queue`, `Invoice Details`, `Duplicate Detection`, `Audit History`, `Settings`) and XHR upload progress client.

## 3. How AI Helped with Debugging
- **Deterministic Confidence Calibration:** During initial test runs (`pytest`), clean digital PDFs were flagged as `Needs Review` because unlabeled header vendor names and addresses received low heuristic confidence (`0.71–0.77`) below the `0.80` threshold. Inspecting the actual JSON output revealed the mismatch, leading to calibrated confidence scoring based on document legibility and corporate suffix signals.
- **macOS Sandbox OCR Issues:** When running Apple Vision OCR (`swift`) locally, initial runs hit Clang module cache and Neural Engine (`ane_mil_model`) permission errors. Switching to an isolated temporary module cache path and `usesCPUOnly = true` resolved the local OCR execution issue.

## 4. How AI Helped Generate Test Scenarios
- AI helped write `backend/tests/generate_synthetic_invoices.py` using `reportlab` and `Pillow` to create realistic synthetic council invoices covering clean digital PDFs, missing vendor metadata, re-exported duplicates, arithmetic mismatches, noisy skewed scans, cross-vendor invoice number collisions, and reversed dates.

## 5. What Was Reviewed and Verified Manually
- **Business Logic & Risk Separation:** Manually verified that extraction confidence, financial validation, duplicate risk, and overall recommendation remain clearly separated in both the API payload and UI.
- **Never Auto-Pay / Auto-Approve Guard:** Verified that `POST /api/invoices/upload` stops at `Ready for Human Approval` at highest, and `POST /api/invoices/{id}/approve` blocks approval when unresolved duplicate matches or un-overridden validation failures exist.
- **Exact Duplicate Protection:** Verified that uploading identical bytes returns `HTTP 409 Conflict` (`EXACT_DUPLICATE_DOCUMENT`) and logs `EXACT_DUPLICATE_BLOCKED` in `audit_logs`, rather than silently creating a second payable invoice.
- **All Tests Executed:** Ran `pytest` (backend) and `vitest` + `tsc`/`vite build` (frontend) directly against the final code and recorded only observed outputs in `VERIFICATION_LOG.md`.

## 6. Limitations of AI-Generated Code Observed
- Initial deterministic regexes can miss unusual multi-column PDF layouts if `pdfplumber` merges adjacent columns onto one line; human verification of `raw_extracted_text` and editable fields in the Review UI remains essential.
- AI-generated UI scaffolding initially assumes a live backend; explicit loading, error, and 409 conflict states had to be tested and verified manually.

## 7. Independent Technical Decisions I Made
1. **Honest Demo Mode vs. Fake AI:** Explicitly refused any hardcoded/mocked "AI" responses. When `GEMINI_API_KEY` is absent, the app clearly displays **Demo Deterministic Mode** and executes real `pdfplumber`/`pypdf` + OCR + deterministic parsing.
2. **Quarantine Option for Exact Duplicates:** Chose `HTTP 409` default blocking with an explicit clerk-triggered `allow_duplicate_quarantine=true` path so exact re-uploads never create silent payable records while still enabling side-by-side audit investigation.
3. **Cross-Vendor Invoice Number Handling:** Designed `cross_vendor_invoice_number` as a low-severity informational match rather than a duplicate block, preventing false positives when two unrelated suppliers both issue `INV-001`.
4. **Preserving Original Extraction:** Kept `original_extraction_json` immutable in the database so manual clerk edits never erase the AI/OCR audit baseline.
