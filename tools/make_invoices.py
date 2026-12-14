"""Makes the demo supplier invoices (PDFs + one phone photo) and the answer key. All companies are made up.

    python tools/make_invoices.py
"""
from __future__ import annotations

import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "invoices"
BILL_TO = ["Brew & Bean Coffee Co.", "1200 SE Water Ave", "Portland, OR 97214", "accounts@brewandbean.example"]

SUPPLIERS = {
    "S01": ("Andes Green Coffee Importers", ["455 Harbor Way", "Oakland, CA 94607"], "billing@andesgreen.example"),
    "S02": ("PacBag Packaging Co.", ["88 Industrial Pkwy", "Tacoma, WA 98421"], "ar@pacbag.example"),
    "S03": ("Cascade Freight & Logistics", ["9 Rail Yard Rd", "Portland, OR 97210"], "invoices@cascadefreight.example"),
    "S04": ("Roastworks Equipment Service", ["310 Mill St", "Salem, OR 97301"], "service@roastworks.example"),
    "S05": ("Hamilton Labels Inc.", ["57 King St E", "Hamilton, ON L8N 1A1", "Canada"], "accounts@hamiltonlabels.example"),
    "X": ("QuickPrint Promo LLC", ["1 Fast Lane", "Reno, NV 89501"], "pay@quickprint.example"),
}

# id, file, supplier, invoice no, date, due, po, currency, lines [(desc, qty, unit, price)], tax, shipping, printed_total override, flags
INVOICES = [
    (1, "andes-A-2291.pdf", "S01", "A-2291", "2026-12-01", "2026-12-31", "PO-1041", "USD",
     [("Colombia Huila green coffee", 660, "lb", 6.85), ("Brazil Cerrado green coffee", 1320, "lb", 5.40)], 0, 185.00, None, []),
    (2, "andes-A-2304.pdf", "S01", "A-2304", "2026-12-04", "2027-01-03", "PO-1043", "USD",
     [("Ethiopia Yirgacheffe green coffee", 1400, "lb", 8.10)], 0, 120.00, None, ["qty_over_po"]),
    (3, "pacbag-PB-5578.pdf", "S02", "PB-5578", "2026-12-02", "2026-12-17", "PO-1042", "USD",
     [("12 oz valve bags kraft", 5000, "each", 0.18), ("5 lb wholesale bags", 400, "each", 0.95)], 0, 64.00, None, ["duplicate"]),
    (4, "pacbag-PB-5578-copy.pdf", "S02", "PB-5578", "2026-12-02", "2026-12-17", "PO-1042", "USD",
     [("12 oz valve bags kraft", 5000, "each", 0.18), ("5 lb wholesale bags", 400, "each", 0.95)], 0, 64.00, None, ["duplicate"]),
    (5, "cascade-CF-88231.pdf", "S03", "CF-88231", "2026-12-05", "2027-01-04", None, "USD",
     [("LTL freight Oakland CA to Portland OR, 4 pallets", 1, "shipment", 386.00), ("Liftgate delivery", 1, "each", 45.00)], 0, 0, None, []),
    (6, "cascade-CF-88120.pdf", "S03", "CF-88120", "2026-11-20", "2026-12-20", None, "USD",
     [("LTL freight Oakland CA to Portland OR, 3 pallets", 1, "shipment", 367.50), ("Liftgate delivery", 1, "each", 45.00)], 0, 0, None, ["duplicate"]),
    (7, "roastworks-RW-3310.pdf", "S04", "RW-3310", "2026-12-06", "2026-12-06", None, "USD",
     [("Service call: drum roaster burner repair", 1, "visit", 180.00), ("Labor", 3, "hours", 95.00), ("Burner igniter part", 1, "each", 142.00)],
     0.08, 0, 650.00, ["math_error"]),
    (8, "hamilton-HL-0912.pdf", "S05", "HL-0912", "2026-12-03", "2027-01-02", "PO-1044", "CAD",
     [("Round labels 3 in", 10000, "each", 0.042)], 0.05, 38.00, None, []),
    (9, "quickprint-QP-77.pdf", "X", "QP-77", "2026-12-07", "2026-12-14", None, "USD",
     [("Promotional flyers, full color", 2500, "each", 0.12)], 0, 25.00, None, ["unknown_supplier"]),
    (10, "andes-A-2317.pdf", "S01", "A-2317", "2026-12-08", "2027-01-07", "PO-1045", "USD",
     [("Guatemala Antigua green coffee", 660, "lb", 8.40)], 0, 95.00, None, ["price_over_po"]),
    (11, "pacbag-PB-5601-photo.jpg", "S02", "PB-5601", "2026-12-09", "2026-12-24", "PO-1046", "USD",
     [("12 oz valve bags kraft", 3000, "each", 0.18)], 0, 48.00, None, []),
    (12, "hamilton-HL-0920.pdf", "S05", "HL-0920", "2026-12-10", "2027-01-09", "PO-1099", "CAD",
     [("Square labels 2 in", 5000, "each", 0.038)], 0.05, 30.00, None, ["po_not_found"]),
]


def money(x: float, cur: str) -> str:
    return f"{'C$' if cur == 'CAD' else '$'}{x:,.2f}"


def totals(inv):
    lines, tax_rate, ship = inv[8], inv[9], inv[10]
    sub = round(sum(round(q * p, 2) for _, q, _, p in lines), 2)
    tax = round(sub * tax_rate, 2)
    total = round(sub + tax + ship, 2) if inv[11] is None else inv[11]
    return sub, tax, ship, total


def draw_pdf(inv, style: int) -> None:
    _, fname, sid, no, date, due, po, cur, lines, tax_rate, _, _, _ = inv
    name, addr, email = SUPPLIERS[sid]
    sub, tax, ship, total = totals(inv)
    c = canvas.Canvas(str(OUT / fname), pagesize=letter)
    W, H = letter
    accent = [colors.HexColor("#1f4e79"), colors.HexColor("#7a3e00"), colors.HexColor("#2d6a4f")][style]
    if style == 0:  # banner header
        c.setFillColor(accent); c.rect(0, H - 90, W, 90, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 20); c.drawString(40, H - 50, name)
        c.setFont("Helvetica", 9); c.drawString(40, H - 68, " · ".join(addr + [email]))
        c.setFont("Helvetica-Bold", 26); c.drawRightString(W - 40, H - 55, "INVOICE")
        y = H - 130
    elif style == 1:  # plain letterhead, title left
        c.setFillColor(colors.black); c.setFont("Times-Bold", 18); c.drawString(40, H - 50, name)
        c.setFont("Times-Roman", 10)
        for i, ln in enumerate(addr + [email]):
            c.drawString(40, H - 66 - 12 * i, ln)
        c.setFont("Times-Bold", 14); c.drawRightString(W - 40, H - 50, f"Tax Invoice {no}")
        y = H - 150
    else:  # boxed meta block
        c.setFont("Helvetica-Bold", 16); c.setFillColor(accent); c.drawString(40, H - 50, name.upper())
        c.setFillColor(colors.black); c.setFont("Helvetica", 9)
        c.drawString(40, H - 64, ", ".join(addr)); c.drawString(40, H - 76, email)
        y = H - 120
    c.setFillColor(colors.black)
    meta = [("Invoice No.", no), ("Invoice Date", date), ("Due Date", due), ("PO Number", po or "-"), ("Currency", cur)]
    if style == 2:
        c.rect(W - 250, y - 70, 210, 82, stroke=1, fill=0)
    c.setFont("Helvetica", 9)
    for i, (k, v) in enumerate(meta):
        c.drawString(W - 240, y - 12 * i, f"{k}:"); c.drawRightString(W - 50, y - 12 * i, str(v))
    c.setFont("Helvetica-Bold", 9); c.drawString(40, y, "Bill To")
    c.setFont("Helvetica", 9)
    for i, ln in enumerate(BILL_TO):
        c.drawString(40, y - 12 * (i + 1), ln)
    y -= 100
    cols = [40, 330, 400, 460, W - 40]
    c.setFillColor(accent if style != 1 else colors.lightgrey); c.rect(40, y - 4, W - 80, 16, fill=1, stroke=0)
    c.setFillColor(colors.white if style != 1 else colors.black); c.setFont("Helvetica-Bold", 9)
    c.drawString(cols[0] + 4, y, "Description"); c.drawRightString(cols[2] - 6, y, "Qty"); c.drawString(cols[2], y, "Unit")
    c.drawRightString(cols[3] + 50, y, "Unit Price"); c.drawRightString(cols[4] - 4, y, "Amount")
    c.setFillColor(colors.black); c.setFont("Helvetica", 9)
    for desc, q, u, p in lines:
        y -= 18
        c.drawString(cols[0] + 4, y, desc); c.drawRightString(cols[2] - 6, y, f"{q:,}"); c.drawString(cols[2], y, u)
        c.drawRightString(cols[3] + 50, y, money(p, cur) if p >= 0.1 else f"{p:.3f}"); c.drawRightString(cols[4] - 4, y, money(round(q * p, 2), cur))
    y -= 14; c.line(330, y, W - 40, y)
    rows = [("Subtotal", sub)]
    if tax:
        rows.append((("GST 5%" if cur == "CAD" else f"Sales tax {tax_rate:.0%}"), tax))
    if ship:
        rows.append(("Shipping", ship))
    rows.append((f"TOTAL DUE ({cur})", total))
    for k, v in rows:
        y -= 16
        c.setFont("Helvetica-Bold" if k.startswith("TOTAL") else "Helvetica", 10)
        c.drawString(360, y, k); c.drawRightString(W - 44, y, money(v, cur))
    c.setFont("Helvetica", 8)
    c.drawString(40, 60, f"Payment terms: due {due}. Please quote invoice {no} with your payment. Thank you for your business!")
    if inv[0] == 4:
        c.setFont("Helvetica-Bold", 10); c.setFillColor(colors.red); c.drawString(40, 80, "COPY - RESENT FOR YOUR RECORDS")
    c.save()


def draw_photo(inv) -> None:
    """A phone photo of a printed invoice: off-white paper, slight tilt, blur and noise."""
    _, fname, sid, no, date, due, po, cur, lines, _, _, _, _ = inv
    name, addr, email = SUPPLIERS[sid]
    sub, tax, ship, total = totals(inv)
    img = Image.new("RGB", (1240, 1600), (246, 242, 232))
    d = ImageDraw.Draw(img)
    try:
        f = lambda s: ImageFont.truetype("DejaVuSans.ttf", s)  # noqa: E731
        fb = lambda s: ImageFont.truetype("DejaVuSans-Bold.ttf", s)  # noqa: E731
    except OSError:
        f = fb = lambda s: ImageFont.load_default()  # noqa: E731
    d.text((80, 80), name, font=fb(44), fill=(30, 30, 30))
    for i, ln in enumerate(addr + [email]):
        d.text((80, 140 + 34 * i), ln, font=f(26), fill=(60, 60, 60))
    d.text((820, 80), "INVOICE", font=fb(48), fill=(30, 30, 30))
    for i, (k, v) in enumerate([("Invoice #", no), ("Date", date), ("Due", due), ("PO #", po), ("Currency", cur)]):
        d.text((800, 160 + 36 * i), f"{k}: {v}", font=f(26), fill=(40, 40, 40))
    d.text((80, 360), "Bill to: " + ", ".join(BILL_TO[:3]), font=f(26), fill=(40, 40, 40))
    y = 470
    d.line((80, y, 1160, y), fill=(0, 0, 0), width=3)
    d.text((90, y + 10), "Description", font=fb(26), fill=0); d.text((640, y + 10), "Qty", font=fb(26), fill=0)
    d.text((800, y + 10), "Price", font=fb(26), fill=0); d.text((980, y + 10), "Amount", font=fb(26), fill=0)
    for desc, q, u, p in lines:
        y += 60
        d.text((90, y), desc, font=f(26), fill=0); d.text((640, y), f"{q:,} {u}", font=f(26), fill=0)
        d.text((800, y), f"${p:.2f}", font=f(26), fill=0); d.text((980, y), f"${q * p:,.2f}", font=f(26), fill=0)
    y += 80
    for k, v in [("Subtotal", sub), ("Shipping", ship), ("TOTAL", total)]:
        d.text((760, y), k, font=fb(28) if k == "TOTAL" else f(28), fill=0); d.text((980, y), f"${v:,.2f}", font=fb(28) if k == "TOTAL" else f(28), fill=0)
        y += 44
    d.text((80, 1450), "Thank you! Net 15.", font=f(24), fill=(60, 60, 60))
    img = img.rotate(-2.2, expand=True, fillcolor=(90, 85, 80)).filter(ImageFilter.GaussianBlur(1.1))
    rnd = random.Random(7)
    px = img.load()
    for _ in range(60000):
        x, yy = rnd.randrange(img.width), rnd.randrange(img.height)
        r, g, b = px[x, yy]
        n = rnd.randint(-25, 25)
        px[x, yy] = (max(0, min(255, r + n)), max(0, min(255, g + n)), max(0, min(255, b + n)))
    img = img.resize((img.width * 3 // 4, img.height * 3 // 4))
    img.save(OUT / fname, quality=72)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    answers = []
    for inv in INVOICES:
        if inv[1].endswith(".jpg"):
            draw_photo(inv)
        else:
            draw_pdf(inv, style={"S01": 0, "S02": 2, "S03": 1, "S04": 1, "S05": 0, "X": 2}[inv[2]])
        sub, tax, ship, total = totals(inv)
        answers.append({
            "id": inv[0], "file": inv[1], "supplier_id": inv[2] if inv[2] != "X" else None,
            "supplier_name": SUPPLIERS[inv[2]][0], "invoice_number": inv[3], "invoice_date": inv[4], "due_date": inv[5],
            "po_number": inv[6], "currency": inv[7], "subtotal": sub, "tax": tax, "shipping": ship, "total": total,
            "line_count": len(inv[8]), "expected_flags": inv[12],
        })
    (ROOT / "data" / "answer_key.json").write_text(json.dumps(answers, indent=2))
    print(f"made {len(answers)} invoices in {OUT}")


if __name__ == "__main__":
    main()
