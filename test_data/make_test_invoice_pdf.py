"""
Second synthetic test PDF - an invoice/procurement document.
Different domain and structure from sample_doc.pdf, to confirm the pipeline
generalizes rather than being tuned to one document's quirks.

  Page 1: native text - vendor agreement summary paragraph
  Page 2: table - invoice line items (different column count/labels than doc 1)
  Page 3: table - approval sign-off log (a SECOND table, to test multi-table handling)
  Page 4: scanned - a "signed approval" page (image, no text layer)
"""
import os
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(_THIS_DIR, "sample_invoice.pdf")
SCANNED_IMG = os.path.join(_THIS_DIR, "scanned_approval.png")

# ---------- Page 4 content: scanned-style signed approval ----------
img = Image.new("RGB", (1700, 2200), "white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
except Exception:
    font = ImageFont.load_default()
    font_title = font

lines = [
    ("Purchase Order Approval", font_title),
    ("", font),
    ("PO Number: PO-2026-0091", font),
    ("Vendor: Crescent Hardware Supplies", font),
    ("", font),
    ("Total Approved Amount: $18,450.00", font),
    ("", font),
    ("Approved By: Ayesha Raza, Procurement Lead", font),
    ("Date: 2026-07-18", font),
    ("", font),
    ("Status: APPROVED - No exceptions noted.", font),
    ("Funds released from Capital Equipment budget line.", font),
]
y = 100
for text, f in lines:
    draw.text((100, y), text, fill="black", font=f)
    y += 70
img.save(SCANNED_IMG)

# ---------- Build the PDF ----------
c = canvas.Canvas(OUT_PDF, pagesize=letter)
width, height = letter

# Page 1: native text
c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 80, "Vendor Agreement Summary")
c.setFont("Helvetica", 11)
paragraph = [
    "This agreement covers the supply of hardware components between the",
    "organization and Crescent Hardware Supplies for the 2026 fiscal year.",
    "Payment terms are net-30 from invoice date. The vendor guarantees a",
    "replacement warranty of 12 months on all delivered units. Late delivery",
    "beyond 10 business days incurs a 2% penalty per week, capped at 15%",
    "of the total order value.",
]
y = height - 120
for line in paragraph:
    c.drawString(72, y, line)
    y -= 18
c.showPage()

# Page 2: invoice line items table (different columns than sample_doc.pdf)
c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 80, "Invoice #INV-30456 - Line Items")
data = [
    ["Item", "Qty", "Unit Price", "Line Total"],
    ["Steel Brackets (50pk)", "12", "$85.00", "$1,020.00"],
    ["Cable Trays 2m", "30", "$42.50", "$1,275.00"],
    ["Industrial Fasteners Kit", "8", "$120.00", "$960.00"],
    ["Safety Enclosures", "5", "$610.00", "$3,050.00"],
]
table_x, table_y = 72, height - 140
row_h = 28
col_w = [190, 60, 100, 110]
c.setFont("Helvetica-Bold", 10)
for row_idx, row in enumerate(data):
    x = table_x
    yy = table_y - row_idx * row_h
    for col_idx, cell in enumerate(row):
        c.rect(x, yy - row_h, col_w[col_idx], row_h, stroke=1, fill=0)
        c.drawString(x + 5, yy - row_h + 8, str(cell))
        x += col_w[col_idx]
    c.setFont("Helvetica", 10)
c.showPage()

# Page 3: a SECOND table - approval sign-off log
c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 80, "Approval Sign-Off Log")
data2 = [
    ["Stage", "Approver", "Date", "Result"],
    ["Budget Check", "M. Farooq", "2026-07-14", "Passed"],
    ["Vendor Verification", "S. Khalid", "2026-07-16", "Passed"],
    ["Final Sign-off", "Ayesha Raza", "2026-07-18", "Approved"],
]
table_x, table_y = 72, height - 140
col_w2 = [150, 130, 100, 90]
c.setFont("Helvetica-Bold", 10)
for row_idx, row in enumerate(data2):
    x = table_x
    yy = table_y - row_idx * row_h
    for col_idx, cell in enumerate(row):
        c.rect(x, yy - row_h, col_w2[col_idx], row_h, stroke=1, fill=0)
        c.drawString(x + 5, yy - row_h + 8, str(cell))
        x += col_w2[col_idx]
    c.setFont("Helvetica", 10)
c.showPage()

# Page 4: scanned approval page
c.drawImage(SCANNED_IMG, 72, 72, width=width - 144, height=height - 144, preserveAspectRatio=True)
c.showPage()

c.save()
print(f"Created {OUT_PDF}")