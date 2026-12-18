"""Structured invoice extraction via Google Gemini API and deterministic OCR/text parser fallback.

When GEMINI_API_KEY is configured, extraction uses Gemini structured JSON output validated
against Pydantic's AIExtractionResult schema (extraction_mode='gemini_ai').
When GEMINI_API_KEY is not configured, extraction runs in clearly labelled
Deterministic Demo Mode (extraction_mode='demo_deterministic') using rule-based parsing on
real PDF/OCR text — never pretending heuristic parsing is AI-powered.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from app.schemas import AIExtractionResult, ExtractedLineItemSchema
from app.services.ocr_pdf import ExtractionTextResult

logger = logging.getLogger(__name__)


GEMINI_SYSTEM_PROMPT = """You are an accounts payable invoice extraction assistant for a city council.
Extract structured invoice fields from the provided document/text and return ONLY valid JSON matching the schema.

Strict rules:
1. NEVER invent, guess, or fabricate missing fields. If a field is not present or unreadable, return null.
2. Preserve numbers exactly as printed on the invoice — do NOT correct math discrepancies.
3. Provide honest field_confidence scores between 0.0 and 1.0 for each extracted field based on legibility and ambiguity (omit or set null for missing fields).
4. Add any field names that are blurry, ambiguous, partially cut off, or questionable to `uncertain_fields`.
5. Normalize dates to YYYY-MM-DD only when unambiguous; otherwise keep the exact printed date string and add the field to `uncertain_fields`.
6. Use ISO 4217 3-letter currency codes (USD, GBP, EUR, AUD, CAD) when identifiable.
"""


@dataclass
class ExtractorOutput:
    result: AIExtractionResult
    extraction_mode: str  # "gemini_ai" | "demo_deterministic" | "failed"
    error: str | None = None


def extract_structured_invoice(
    file_path: Path,
    mime_type: str,
    text_result: ExtractionTextResult,
    gemini_api_key: str,
    gemini_model: str,
    default_currency: str = "USD",
) -> ExtractorOutput:
    """Extract structured invoice JSON using Gemini AI (if configured) or deterministic parser."""
    if gemini_api_key and gemini_api_key.strip():
        try:
            ai_res = _extract_with_gemini(
                file_path=file_path,
                mime_type=mime_type,
                text_result=text_result,
                api_key=gemini_api_key.strip(),
                model_name=gemini_model,
            )
            return ExtractorOutput(result=ai_res, extraction_mode="gemini_ai")
        except Exception as exc:
            logger.warning("Gemini extraction failed, falling back to deterministic parser: %s", exc)
            if not text_result.text.strip():
                empty = AIExtractionResult(
                    extraction_notes=[
                        f"Gemini API extraction failed ({type(exc).__name__}) and no OCR/PDF text was available."
                    ]
                )
                return ExtractorOutput(
                    result=empty,
                    extraction_mode="failed",
                    error=f"Gemini API error: {exc}",
                )
            det_res = _extract_deterministic(text_result, default_currency=default_currency)
            det_res.extraction_notes.insert(
                0,
                f"Gemini API call failed ({type(exc).__name__}); used deterministic text/OCR parser fallback.",
            )
            return ExtractorOutput(
                result=det_res,
                extraction_mode="demo_deterministic",
                error=f"Gemini API fallback triggered: {exc}",
            )

    if not text_result.text.strip():
        empty = AIExtractionResult(
            extraction_notes=[
                "Demo Deterministic Mode: document produced no readable text via PDF parser or OCR.",
                *(text_result.quality_warnings or []),
            ]
        )
        return ExtractorOutput(
            result=empty,
            extraction_mode="failed",
            error=text_result.error or "No readable text could be extracted from the uploaded file.",
        )

    det_res = _extract_deterministic(text_result, default_currency=default_currency)
    return ExtractorOutput(result=det_res, extraction_mode="demo_deterministic")


def _extract_with_gemini(
    file_path: Path,
    mime_type: str,
    text_result: ExtractionTextResult,
    api_key: str,
    model_name: str,
) -> AIExtractionResult:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    contents: list[Any] = [GEMINI_SYSTEM_PROMPT]

    # Attach raw image/PDF bytes so Gemini Vision can inspect layout and noisy scans
    file_bytes = file_path.read_bytes()
    contents.append(types.Part.from_bytes(data=file_bytes, mime_type=mime_type))

    if text_result.text.strip():
        contents.append(
            f"Extracted OCR/PDF text (engine={text_result.ocr_engine}, ocr_confidence={text_result.ocr_confidence}):\n\n{text_result.text[:16000]}"
        )

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=AIExtractionResult,
            temperature=0.0,
        ),
    )

    raw_json = response.text or ""
    parsed = AIExtractionResult.model_validate_json(raw_json)
    parsed.extraction_notes.append(
        f"Extracted via Google Gemini ({model_name}) with OCR/PDF engine '{text_result.ocr_engine}'."
    )
    if text_result.quality_warnings:
        parsed.extraction_notes.extend(text_result.quality_warnings)
    return parsed


# ---------------------------------------------------------------------------
# Deterministic Parser (Demo Mode — transparent rule-based extraction)
# ---------------------------------------------------------------------------

CURRENCY_SYMBOLS = {
    "$": "USD",
    "£": "GBP",
    "€": "EUR",
    "A$": "AUD",
    "AU$": "AUD",
    "C$": "CAD",
    "NZ$": "NZD",
}


def _parse_money(raw: str | None) -> float | None:
    if not raw:
        return None
    cleaned = re.sub(r"[^\d.\-]", "", raw.replace(",", ""))
    if not cleaned or cleaned in {"-", "."}:
        return None
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def _normalize_date_str(raw: str | None) -> tuple[str | None, bool]:
    """Return (YYYY-MM-DD or raw_string, is_valid_iso)."""
    if not raw:
        return None, False
    text = raw.strip()
    formats = (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d/%m/%Y",
        "%m/%d/%Y",
        "%d-%m-%Y",
        "%d %b %Y",
        "%d %B %Y",
        "%b %d, %Y",
        "%B %d, %Y",
    )
    for fmt in formats:
        try:
            dt = datetime.strptime(text, fmt)
            return dt.strftime("%Y-%m-%d"), True
        except ValueError:
            continue
    return text, False


def _detect_currency(text: str, default_currency: str) -> tuple[str | None, float | None, list[str]]:
    found_codes = set(re.findall(r"\b(USD|GBP|EUR|AUD|CAD|NZD)\b", text.upper()))
    found_symbols = set()
    for sym, code in [
        ("AU$", "AUD"),
        ("A$", "AUD"),
        ("C$", "CAD"),
        ("NZ$", "NZD"),
        ("£", "GBP"),
        ("€", "EUR"),
        ("$", "USD"),
    ]:
        if sym in text:
            # Avoid matching $ inside A$/AU$/C$ if already matched
            if sym == "$" and any(s in found_symbols for s in ("AUD", "CAD", "NZD")):
                continue
            found_symbols.add(code)

    all_found = found_codes | found_symbols
    notes: list[str] = []
    if len(all_found) > 1:
        notes.append(f"Multiple currency indicators detected in text: {', '.join(sorted(all_found))}.")
        return sorted(all_found)[0], 0.55, notes
    if len(all_found) == 1:
        return next(iter(all_found)), 0.92, notes
    return None, None, ["No explicit currency symbol or ISO code detected."]


def _extract_labeled_value(lines: list[str], patterns: list[str]) -> tuple[str | None, float]:
    for line in lines:
        for pat in patterns:
            m = re.search(pat, line, re.IGNORECASE)
            if m:
                val = m.group(1).strip(" :#\t-")
                if val and val.lower() not in {"n/a", "na", "none", "-", "null"}:
                    return val, 0.92
    return None, 0.0


def _extract_deterministic(text_result: ExtractionTextResult, default_currency: str = "USD") -> AIExtractionResult:
    text = text_result.text or ""
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]
    ocr_factor = text_result.ocr_confidence if text_result.ocr_confidence is not None else 0.75
    uncertain_fields: list[str] = []
    field_confidence: dict[str, float | None] = {}
    notes: list[str] = [
        f"Demo Deterministic Mode: parsed using rule-based extractor on '{text_result.ocr_engine}' output (not LLM AI)."
    ]
    if text_result.quality_warnings:
        notes.extend(text_result.quality_warnings)

    def scaled_conf(base: float, field_name: str) -> float:
        score = round(max(0.15, min(0.99, base * (0.35 + 0.65 * ocr_factor))), 2)
        if score < 0.75:
            uncertain_fields.append(field_name)
        return score

    # 1. Vendor extraction
    vendor_name, v_base = _extract_labeled_value(
        lines,
        [
            r"^(?:vendor|supplier|from|billed\s+by|remit\s+to)\s*[:\-]\s*(.+)$",
        ],
    )
    if not vendor_name and lines:
        # Heuristic: first non-generic header line before "INVOICE"
        for ln in lines[:5]:
            if not re.search(r"^(tax\s+)?invoice\b|^bill\s+to\b|^date\b|^page\b", ln, re.IGNORECASE) and len(ln) >= 3:
                # Avoid lines that are purely email/phone/address numbers
                if not re.match(r"^[\d\s\-\+\(\)]+$", ln) and "@" not in ln:
                    vendor_name = re.sub(r"\s{2,}.*$", "", ln).strip()
                    has_corp = bool(re.search(r"\b(ltd|limited|llc|inc|pty|corp|co|plc|solutions|services)\b", vendor_name, re.IGNORECASE))
                    v_base = 0.89 if has_corp else 0.84
                    break
    if vendor_name:
        # Strip trailing "INVOICE" label if two-column layout merged header
        vendor_name = re.sub(r"\s+(?:TAX\s+)?INVOICE.*$", "", vendor_name, flags=re.IGNORECASE).strip()
        if not vendor_name:
            vendor_name = None
    if vendor_name:
        field_confidence["vendor_name"] = scaled_conf(v_base, "vendor_name")
    else:
        uncertain_fields.append("vendor_name")

    vendor_email = None
    email_match = re.search(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", text)
    if email_match:
        # Prefer vendor email (not council/bill-to email if clearly labeled)
        for ln in lines[:12]:
            em = re.search(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", ln)
            if em and "council" not in ln.lower() and "bill to" not in ln.lower():
                vendor_email = em.group(0)
                break
        if vendor_email:
            field_confidence["vendor_email"] = scaled_conf(0.92, "vendor_email")

    vendor_tax_id, tin_base = _extract_labeled_value(
        lines,
        [
            r"(?:tax\s*id|tin|abn|vat\s*(?:no|number|id)?|ein|gst\s*(?:no|number)?)\s*[:\-#]\s*([A-Za-z0-9\-\s]{4,30})",
        ],
    )
    if vendor_tax_id:
        vendor_tax_id = vendor_tax_id.split("  ")[0].strip()
        field_confidence["vendor_tax_id"] = scaled_conf(tin_base, "vendor_tax_id")

    vendor_address, addr_base = _extract_labeled_value(
        lines,
        [r"^(?:vendor\s+address|supplier\s+address|address)\s*[:\-]\s*(.+)$"],
    )
    if not vendor_address:
        # Collect lines right below vendor_name before email/tax id/bill to
        addr_lines: list[str] = []
        capture = False
        for ln in lines[:10]:
            if vendor_name and vendor_name in ln and not capture:
                capture = True
                continue
            if capture:
                if re.search(r"^(?:bill\s+to|invoice|tax\s*id|abn|vat|ein|tel|phone|email)\b", ln, re.IGNORECASE):
                    break
                if "@" in ln:
                    break
                addr_lines.append(ln)
                if len(addr_lines) >= 2:
                    break
        if addr_lines:
            vendor_address = ", ".join(addr_lines)
            addr_base = 0.85 if re.search(r"\d", vendor_address) else 0.76
    if vendor_address:
        field_confidence["vendor_address"] = scaled_conf(addr_base, "vendor_address")

    # 2. Invoice metadata
    invoice_number, inv_base = _extract_labeled_value(
        lines,
        [
            r"(?:invoice\s*(?:no\.?|number|#)|inv\s*(?:no\.?|#))\s*[:\-#]?\s*([A-Za-z0-9][A-Za-z0-9\-_/]{1,40})",
        ],
    )
    if invoice_number:
        field_confidence["invoice_number"] = scaled_conf(inv_base, "invoice_number")
    else:
        uncertain_fields.append("invoice_number")

    po_number, po_base = _extract_labeled_value(
        lines,
        [
            r"(?:p\.?o\.?\s*(?:no\.?|number|#)?|purchase\s+order\s*(?:no\.?|number|#)?)\s*[:\-#]\s*([A-Za-z0-9][A-Za-z0-9\-_/]{1,40})",
        ],
    )
    if po_number:
        field_confidence["po_number"] = scaled_conf(po_base, "po_number")

    inv_date_raw, inv_d_base = _extract_labeled_value(
        lines,
        [
            r"(?:invoice\s+date|issue\s+date|date\s+issued)\s*[:\-]\s*([A-Za-z0-9,\-/\s]{6,25})",
            r"^date\s*[:\-]\s*([A-Za-z0-9,\-/\s]{6,25})",
        ],
    )
    invoice_date = None
    if inv_date_raw:
        # Stop at next label if same line
        inv_date_raw = re.split(r"\s+(?:due|po|terms|currency)\b", inv_date_raw, flags=re.IGNORECASE)[0].strip()
        invoice_date, valid_dt = _normalize_date_str(inv_date_raw)
        field_confidence["invoice_date"] = scaled_conf(inv_d_base if valid_dt else 0.50, "invoice_date")
        if not valid_dt:
            uncertain_fields.append("invoice_date")
    else:
        uncertain_fields.append("invoice_date")

    due_date_raw, due_d_base = _extract_labeled_value(
        lines,
        [
            r"(?:due\s+date|payment\s+due)\s*[:\-]\s*([A-Za-z0-9,\-/\s]{6,25})",
        ],
    )
    due_date = None
    if due_date_raw:
        due_date_raw = re.split(r"\s+(?:po|terms|currency|subtotal)\b", due_date_raw, flags=re.IGNORECASE)[0].strip()
        due_date, valid_due = _normalize_date_str(due_date_raw)
        field_confidence["due_date"] = scaled_conf(due_d_base if valid_due else 0.50, "due_date")
        if not valid_due:
            uncertain_fields.append("due_date")

    currency, curr_base, curr_notes = _detect_currency(text, default_currency)
    notes.extend(curr_notes)
    if currency and curr_base:
        field_confidence["currency"] = scaled_conf(curr_base, "currency")

    # 3. Line items parsing
    line_items: list[ExtractedLineItemSchema] = []
    # Match lines like: "Road Patching Asphalt  4  $250.00  10%  $1,100.00" or "Consulting Services  10  150.00  1,500.00"
    item_with_tax_re = re.compile(
        r"^(.+?)\s+(\d+(?:\.\d+)?)\s+[\$£€]?(\d[\d,]*(?:\.\d{1,4})?)\s+(\d+(?:\.\d+)?)%\s+[\$£€]?(\d[\d,]*(?:\.\d{2})?)$"
    )
    item_no_tax_re = re.compile(
        r"^(.+?)\s+(\d+(?:\.\d+)?)\s+[\$£€]?(\d[\d,]*(?:\.\d{1,4})?)\s+[\$£€]?(\d[\d,]*(?:\.\d{2})?)$"
    )

    skip_prefixes = (
        "subtotal",
        "sub total",
        "tax",
        "vat",
        "gst",
        "discount",
        "total",
        "grand total",
        "amount due",
        "balance due",
        "invoice",
        "due date",
        "page ",
    )

    for ln in lines:
        lower = ln.lower()
        if any(lower.startswith(pref) for pref in skip_prefixes):
            continue
        m_tax = item_with_tax_re.match(ln)
        if m_tax:
            desc, qty, price, tax_r, total = m_tax.groups()
            if not re.search(r"[A-Za-z]", desc):
                continue
            line_items.append(
                ExtractedLineItemSchema(
                    description=desc.strip(),
                    quantity=float(qty),
                    unit_price=_parse_money(price),
                    tax_rate=float(tax_r),
                    line_total=_parse_money(total),
                    confidence=scaled_conf(0.88, "line_items"),
                )
            )
            continue

        m_no_tax = item_no_tax_re.match(ln)
        if m_no_tax:
            desc, qty, price, total = m_no_tax.groups()
            if not re.search(r"[A-Za-z]", desc):
                continue
            # Avoid accidentally matching dates or addresses like "12 Main St 2026 ..."
            if re.search(r"\b(street|st|ave|road|rd|blvd|suite|tel|phone)\b", desc, re.IGNORECASE):
                continue
            line_items.append(
                ExtractedLineItemSchema(
                    description=desc.strip(),
                    quantity=float(qty),
                    unit_price=_parse_money(price),
                    tax_rate=None,
                    line_total=_parse_money(total),
                    confidence=scaled_conf(0.86, "line_items"),
                )
            )

    if line_items:
        avg_li_conf = round(
            sum(li.confidence or 0.7 for li in line_items) / len(line_items),
            2,
        )
        field_confidence["line_items"] = avg_li_conf
    else:
        uncertain_fields.append("line_items")

    # 4. Financial totals
    def extract_amount(label_patterns: list[str], field_key: str) -> float | None:
        raw_val, base = _extract_labeled_value(lines, label_patterns)
        if not raw_val:
            return None
        parsed = _parse_money(raw_val)
        if parsed is not None:
            field_confidence[field_key] = scaled_conf(base, field_key)
        else:
            uncertain_fields.append(field_key)
        return parsed

    subtotal = extract_amount(
        [r"^(?:subtotal|sub\-?total)\s*[:\-]?\s*([\-]?[\$£€]?\s*\d[\d,]*(?:\.\d{2})?)"],
        "subtotal",
    )
    tax_amount = extract_amount(
        [r"^(?:tax(?:\s+amount)?|vat|gst)(?:\s*\([^)]*\))?\s*[:\-]?\s*([\-]?[\$£€]?\s*\d[\d,]*(?:\.\d{2})?)"],
        "tax_amount",
    )
    discount_amount = extract_amount(
        [r"^(?:discount|less\s+discount)\s*[:\-]?\s*([\-]?[\$£€]?\s*\d[\d,]*(?:\.\d{2})?)"],
        "discount_amount",
    )
    if discount_amount is not None and discount_amount < 0:
        discount_amount = abs(discount_amount)

    grand_total = extract_amount(
        [
            r"^(?:grand\s+total|total\s+due|amount\s+due|balance\s+due|total\s+amount|total)\s*[:\-]?\s*([\-]?[\$£€]?\s*\d[\d,]*(?:\.\d{2})?)"
        ],
        "grand_total",
    )
    if grand_total is None:
        uncertain_fields.append("grand_total")

    dedup_uncertain = list(dict.fromkeys(uncertain_fields))
    return AIExtractionResult(
        vendor_name=vendor_name,
        vendor_address=vendor_address,
        vendor_email=vendor_email,
        vendor_tax_id=vendor_tax_id,
        invoice_number=invoice_number,
        invoice_date=invoice_date,
        due_date=due_date,
        po_number=po_number,
        currency=currency,
        subtotal=subtotal,
        tax_amount=tax_amount,
        discount_amount=discount_amount,
        grand_total=grand_total,
        line_items=line_items,
        field_confidence=field_confidence,
        uncertain_fields=dedup_uncertain,
        extraction_notes=list(dict.fromkeys(notes)),
    )
