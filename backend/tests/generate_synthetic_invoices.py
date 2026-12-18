"""Generate realistic synthetic test invoices (PDFs and messy scanned PNGs) for verification and demo."""

from __future__ import annotations

import random
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen import canvas


def _build_pdf_invoice(
    dest: Path,
    header_lines: list[str],
    meta_lines: list[str],
    items: list[tuple[str, str, str, str, str]],
    totals_lines: list[str],
    footer_note: str = "",
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(dest), pagesize=LETTER)
    width, height = LETTER
    y = height - 54

    c.setFont("Helvetica-Bold", 15)
    c.drawString(50, y, header_lines[0] if header_lines else "INVOICE")
    c.setFont("Helvetica", 10)
    y -= 18
    for line in header_lines[1:]:
        c.drawString(50, y, line)
        y -= 14

    y -= 12
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "TAX INVOICE")
    y -= 18
    c.setFont("Helvetica", 10)
    for line in meta_lines:
        c.drawString(50, y, line)
        y -= 14

    y -= 14
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Description")
    c.drawString(290, y, "Qty")
    c.drawString(340, y, "Unit Price")
    c.drawString(420, y, "Tax")
    c.drawString(485, y, "Line Total")
    y -= 6
    c.line(50, y, 550, y)
    y -= 16

    c.setFont("Helvetica", 10)
    for desc, qty, price, tax, total in items:
        c.drawString(50, y, desc)
        c.drawString(290, y, qty)
        c.drawString(340, y, price)
        c.drawString(420, y, tax)
        c.drawString(485, y, total)
        y -= 16

    y -= 10
    c.line(330, y, 550, y)
    y -= 18
    c.setFont("Helvetica", 10)
    for line in totals_lines:
        if line.lower().startswith("grand total"):
            c.setFont("Helvetica-Bold", 11)
        c.drawString(340, y, line)
        c.setFont("Helvetica", 10)
        y -= 16

    if footer_note:
        y -= 20
        c.setFont("Helvetica-Oblique", 9)
        c.drawString(50, y, footer_note)

    c.showPage()
    c.save()
    return dest


def _build_noisy_scan_png(dest: Path) -> Path:
    """Create a tilted, low-contrast, noisy scan PNG that challenges OCR."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (680, 900), color=(234, 232, 226))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=20)

    lines = [
        "Apex Office Supplies Pty Ltd",
        "44 Market Street, Northgate",
        "Tax ID: TIN-778899",
        "",
        "INVOICE",
        "Invoice Number: INV-2026-1005",
        "Invoice Date: 2026-11-12",
        "Due Date: 2026-12-12",
        "Currency: USD",
        "",
        "Copy Paper Boxes   5   40.00   200.00",
        "Toner Cartridges   2   125.00  250.00",
        "",
        "Subtotal: 450.00",
        "Tax: 45.00",
        "Grand Total: 495.00",
    ]
    y = 40
    for idx, ln in enumerate(lines):
        # Faded grey ink to simulate poor scan quality
        shade = 95 if idx % 3 == 0 else 120
        draw.text((42, y), ln, fill=(shade, shade, shade), font=font)
        y += 44

    # Add random scanner speckles and slight blur/tilt
    rng = random.Random(42)
    for _ in range(1800):
        x = rng.randint(0, 679)
        yp = rng.randint(0, 899)
        c = rng.randint(155, 220)
        img.putpixel((x, yp), (c, c, c))

    img = img.rotate(1.8, fillcolor=(234, 232, 226))
    img = img.filter(ImageFilter.GaussianBlur(radius=0.85))
    img.save(dest, format="PNG")
    return dest


def generate_all_fixtures(output_dir: Path) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}

    # 1. Normal clean invoice
    files["normal"] = _build_pdf_invoice(
        output_dir / "01_normal_clean_invoice.pdf",
        header_lines=[
            "Civic Works & Paving Ltd",
            "120 Municipal Way, Springfield",
            "billing@civicworks.example.com",
            "Tax ID: TIN-44556677",
        ],
        meta_lines=[
            "Bill To: Springfield City Council - Accounts Payable",
            "Invoice Number: INV-2026-1001",
            "Invoice Date: 2026-11-01",
            "Due Date: 2026-12-01",
            "PO Number: PO-CC-8821",
            "Currency: USD",
        ],
        items=[
            ("Road Patching Asphalt Mix", "10", "$120.00", "10%", "$1200.00"),
            ("Traffic Cone Rental (Weekly)", "20", "$15.00", "10%", "$300.00"),
        ],
        totals_lines=[
            "Subtotal: $1500.00",
            "Tax: $150.00",
            "Discount: $0.00",
            "Grand Total: $1650.00",
        ],
        footer_note="Net 30 days. Please quote Invoice Number on remittance.",
    )

    # 2. Missing vendor info
    files["missing_vendor"] = _build_pdf_invoice(
        output_dir / "02_missing_vendor_info.pdf",
        header_lines=[
            "INVOICE",
        ],
        meta_lines=[
            "Bill To: Springfield City Council",
            "Invoice Number: INV-2026-1002",
            "Invoice Date: 2026-11-05",
            "Due Date: 2026-12-05",
            "Currency: USD",
        ],
        items=[
            ("Streetlight Bulb Replacement", "15", "$30.00", "0%", "$450.00"),
        ],
        totals_lines=[
            "Subtotal: $450.00",
            "Tax: $0.00",
            "Grand Total: $450.00",
        ],
        footer_note="Remit to supplier bank account on file.",
    )

    # 3. Re-exported duplicate (different PDF bytes/hash, same vendor & invoice #)
    files["reexport_duplicate"] = _build_pdf_invoice(
        output_dir / "03_duplicate_reexport_same_vendor.pdf",
        header_lines=[
            "Civic Works & Paving Ltd",
            "120 Municipal Way, Springfield",
            "billing@civicworks.example.com",
            "Tax ID: TIN-44556677",
        ],
        meta_lines=[
            "Bill To: Springfield City Council - Accounts Payable (COPY)",
            "Invoice Number: INV-2026-1001",
            "Invoice Date: 2026-11-01",
            "Due Date: 2026-12-01",
            "PO Number: PO-CC-8821",
            "Currency: USD",
        ],
        items=[
            ("Road Patching Asphalt Mix", "10", "$120.00", "10%", "$1200.00"),
            ("Traffic Cone Rental (Weekly)", "20", "$15.00", "10%", "$300.00"),
        ],
        totals_lines=[
            "Subtotal: $1500.00",
            "Tax: $150.00",
            "Discount: $0.00",
            "Grand Total: $1650.00",
        ],
        footer_note="Duplicate copy sent by email follow-up.",
    )

    # 4. Incorrect mathematical totals
    files["math_error"] = _build_pdf_invoice(
        output_dir / "04_math_discrepancy_invoice.pdf",
        header_lines=[
            "Metro Park Maintenance Inc",
            "88 Oak Boulevard, Springfield",
            "accounts@metropark.example.com",
            "Tax ID: TIN-99112233",
        ],
        meta_lines=[
            "Bill To: Springfield City Council",
            "Invoice Number: INV-2026-1004",
            "Invoice Date: 2026-11-08",
            "Due Date: 2026-12-08",
            "PO Number: PO-CC-8904",
            "Currency: USD",
        ],
        items=[
            ("Lawn Mowing & Turf Care", "8", "$100.00", "10%", "$850.00"),  # 8*100 = 800, not 850
            ("Tree Pruning Service", "2", "$250.00", "10%", "$500.00"),
        ],
        totals_lines=[
            "Subtotal: $1400.00",  # line items sum to 1350, pre-tax 1300
            "Tax: $140.00",
            "Grand Total: $1600.00",  # 1400+140 = 1540, not 1600
        ],
    )

    # 5. Poor-quality scanned PNG
    files["poor_scan"] = _build_noisy_scan_png(output_dir / "05_poor_quality_scan.png")

    # 6. Different vendor with the SAME invoice number INV-2026-1001
    files["cross_vendor_same_num"] = _build_pdf_invoice(
        output_dir / "06_different_vendor_same_inv_num.pdf",
        header_lines=[
            "Greenfield IT Solutions Pty Ltd",
            "15 Tech Crescent, Springfield",
            "finance@greenfieldit.example.com",
            "Tax ID: TIN-55443322",
        ],
        meta_lines=[
            "Bill To: Springfield City Council",
            "Invoice Number: INV-2026-1001",
            "Invoice Date: 2026-11-10",
            "Due Date: 2026-12-10",
            "PO Number: PO-CC-8990",
            "Currency: USD",
        ],
        items=[
            ("Network Switch Configuration", "4", "$200.00", "10%", "$800.00"),
        ],
        totals_lines=[
            "Subtotal: $800.00",
            "Tax: $80.00",
            "Grand Total: $880.00",
        ],
    )

    # 7. Similar invoice number & invalid due date before invoice date
    files["similar_and_bad_dates"] = _build_pdf_invoice(
        output_dir / "07_similar_inv_and_bad_dates.pdf",
        header_lines=[
            "Civic Works & Paving Ltd",
            "120 Municipal Way, Springfield",
            "billing@civicworks.example.com",
            "Tax ID: TIN-44556677",
        ],
        meta_lines=[
            "Bill To: Springfield City Council",
            "Invoice Number: INV2026101",
            "Invoice Date: 2026-11-15",
            "Due Date: 2026-11-01",
            "PO Number: PO-CC-8821",
            "Currency: USD",
        ],
        items=[
            ("Road Patching Asphalt Mix", "10", "$120.00", "10%", "$1200.00"),
            ("Traffic Cone Rental (Weekly)", "20", "$15.00", "10%", "$300.00"),
        ],
        totals_lines=[
            "Subtotal: $1500.00",
            "Tax: $150.00",
            "Grand Total: $1650.00",
        ],
    )

    return files


if __name__ == "__main__":
    fixtures_path = Path(__file__).resolve().parent / "fixtures"
    generated = generate_all_fixtures(fixtures_path)
    for key, path in generated.items():
        print(f"{key}: {path}")
