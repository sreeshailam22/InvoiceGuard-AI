# Questions & Assumptions — City Council Invoice Processing

**Project:** InvoiceGuard AI — Intelligent Invoice Extraction and Verification System  
**Context:** A city council accounts payable team receives hundreds of supplier invoices per week as PDFs and scanned images. Manual retyping into the payment system causes errors, delays, and recently led to a duplicate payment.

---

## 1. Questions I Would Ask the City Council (Customer Discovery)

### A. Document Formats & Input Channels
1. **What invoice formats do suppliers normally submit?**  
   Are they primarily digitally generated PDFs, multi-page PDFs with attachments, mobile phone photos, or flatbed scanner TIFF/PNG/JPG images? Are multiple invoices ever combined into a single PDF?
2. **How do invoices arrive today?**  
   Shared AP email inbox, supplier portal, physical mail scanned in batches, or a mix? Should future versions ingest directly from an inbox?
3. **What is the expected invoice processing volume and peak load?**  
   "Hundreds per week" could mean 200/week steady or 600 arriving on Friday afternoons. Do clerks upload one at a time or in batches?

### B. Financial, Tax, and Currency Rules
4. **Which currencies and tax rules must be supported?**  
   Are all suppliers domestic (e.g., GBP/USD/AUD/EUR), or are there foreign currency invoices? Should GST/VAT be calculated uniformly (e.g., 10% or 20%), or do invoices mix zero-rated, exempt, and standard-rated line items?
5. **What rounding tolerance is acceptable for invoice totals?**  
   Suppliers frequently round per line item vs. on the subtotal, causing 1–2 cent differences. What discrepancy threshold is acceptable before flagging a clerk?
6. **How should credit notes, partial invoices, and shipping/handling charges be handled?**  
   Should negative line items (discounts or returned goods) be permitted without being rejected as errors?

### C. Vendor Identity & Duplicate Rules
7. **Does the council already maintain a master vendor database?**  
   Can we match extracted vendor names/tax IDs against approved suppliers, or must the tool discover vendors dynamically?
8. **What information uniquely identifies a supplier?**  
   Company registration / ABN / VAT / EIN number, bank account details (BSB/IBAN), or normalized legal name? Note: different suppliers can legitimately share simple invoice numbers like `INV-001`.
9. **How should duplicate invoices be handled operationally?**  
   Should an exact duplicate document upload be blocked immediately, or logged in a quarantine queue for audit visibility? What happens when a supplier re-sends the same invoice with a slightly different scan or filename?

### D. Risk, Confidence, and Approval Authority
10. **What confidence threshold should trigger mandatory human review?**  
    Is 0.85 per field appropriate, or should high-value invoices (e.g., > $5,000) always require a second pair of eyes regardless of extraction confidence?
11. **Who has authority to approve invoices, and are there approval tiers?**  
    Can any AP clerk approve, or do amounts above a threshold require a department head or PO matching?
12. **Does the council have an existing ERP / payment system that needs integration?**  
    E.g., SAP, Oracle, Xero, TechnologyOne, or CSV/JSON export? Should "Approved" in this tool export a payment batch file rather than initiating payments directly?

### E. Security, Compliance & Data Retention
13. **What are the data retention, privacy, and audit requirements?**  
    Municipal finance records often require 6–7 years of retention and immutable audit logs. Are invoices allowed to be sent to external cloud LLM APIs (e.g., Google Gemini), or is data residency / PII redaction required?
14. **How will staff authenticate?**  
    Does the council use SSO (Microsoft Entra ID / Okta) and role-based access control (Uploader vs. Approver vs. Auditor)?

---

## 2. Assumptions Made for This MVP

Because direct stakeholder answers are unavailable during this challenge, the following explicit assumptions guide the implementation:

| Area | Assumption Made | Rationale & Impact on Design |
|---|---|---|
| **File Formats** | Single-invoice PDFs, JPGs, and PNGs up to 10 MB cover the majority of council submissions. | Supports native text extraction for digital PDFs and OCR fallback for scanned PDFs/images. Multi-invoice split PDFs are out of scope for MVP. |
| **Tax & Rounding** | Tax rules vary across suppliers and line items; default rounding tolerance is `$0.02` (configurable in Settings). | Never hardcodes a single tax rate (like 10% or 20%). Checks `sum(line_items) == subtotal` and `subtotal + tax - discount == grand_total` within tolerance, flagging discrepancies rather than altering numbers. |
| **Currencies** | Multi-currency extraction is supported (default fallback `USD`, configurable in Settings); currency consistency is checked within each invoice. | Flags if line items or totals mix currency symbols or omit currency. |
| **Vendor Master Data** | No pre-existing council ERP vendor table is provided, so vendors are normalized and created dynamically in a `vendors` table. | Normalizes legal suffixes (`Ltd`, `LLC`, `Pty Ltd`, `Inc`), punctuation, and whitespace, and uses Tax ID / Email when available to link vendors. |
| **Duplicate Policy** | Exact file hash (`SHA-256`) duplicates are **blocked from silently creating payable records** (HTTP 409 with option to log to quarantine for investigation). Potential duplicates (same vendor + invoice #, or similar amount/date/number) are created in **`Potential Duplicate`** status for clerk review—never auto-rejected. | Prevents silent double-entry of identical files while ensuring legitimate re-issues or fuzzy matches are investigated by a human. Different vendors sharing the same invoice number are flagged softly as cross-vendor number collisions rather than hard duplicates. |
| **Human-in-the-Loop** | **No invoice is ever auto-approved or paid.** Even a 100% confident, clean invoice stops at `Ready for Human Approval` until a clerk clicks **Approve**. | Directly addresses council risk controls and prevents unverified automated disbursements. |
| **AI & Data Privacy** | When `GEMINI_API_KEY` is configured, invoices are sent to Gemini for structured extraction. When no key is present, the app runs in a clearly labelled **Deterministic Demo Mode** using rule-based/parser extraction on text & OCR—never pretending heuristic parsing is AI. | Ensures reviewers can evaluate the full pipeline with or without cloud credentials, with full honesty about what is AI vs. deterministic parsing. |
| **Authentication (MVP)** | MVP models a single-clerk workspace with a configurable reviewer name (`AP Clerk`) recorded in `audit_logs` and `review_notes`, without full OAuth/RBAC. | Clearly documented as a production gap; production deployment requires SSO + RBAC + separation of duties. |
| **Database** | SQLite with SQLAlchemy ORM and transactional locking (`BEGIN IMMEDIATE` / `SELECT` within transaction) for MVP, structured cleanly for PostgreSQL migration. | Zero-setup local evaluation while keeping schema, foreign keys, and indexes portable to PostgreSQL. |
