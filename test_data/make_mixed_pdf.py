"""
Generates a PDF with a page that mixes a real table AND an embedded scanned
image on the SAME page - the exact case that breaks whole-page classification.
"""
import os
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(_THIS_DIR, "sample_mixed_page.pdf")
SIGNATURE_IMG = os.path.join(_THIS_DIR, "signature_scan.png")

img = Image.new("RGB", (900, 400), "white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
except Exception:
    font = ImageFont.load_default()

draw.text((30, 30), "Approved by: Dr. Sana Malik", fill="black", font=font)
draw.text((30, 90), "Signature: [scanned handwritten mark]", fill="black", font=font)
draw.text((30, 150), "Date: 2026-07-20", fill="black", font=font)
draw.line((30, 250, 500, 300), fill="black", width=3)
draw.line((100, 280, 350, 230), fill="black", width=3)
img.save(SIGNATURE_IMG)

c = canvas.Canvas(OUT_PDF, pagesize=letter)
width, height = letter

c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 70, "Site Inspection Report")

data = [
    ["Site", "Inspector", "Result"],
    ["Warehouse A", "T. Ahmed", "Pass"],
    ["Warehouse B", "R. Sheikh", "Fail"],
    ["Warehouse C", "T. Ahmed", "Pass"],
]
table_x, table_y = 72, height - 110
row_h = 26
col_w = [160, 140, 100]
c.setFont("Helvetica-Bold", 10)
for row_idx, row in enumerate(data):
    x = table_x
    yy = table_y - row_idx * row_h
    for col_idx, cell in enumerate(row):
        c.rect(x, yy - row_h, col_w[col_idx], row_h, stroke=1, fill=0)
        c.drawString(x + 5, yy - row_h + 8, str(cell))
        x += col_w[col_idx]
    c.setFont("Helvetica", 10)

c.drawImage(SIGNATURE_IMG, 72, 100, width=350, height=155, preserveAspectRatio=True)

c.showPage()
c.save()
print(f"Created {OUT_PDF}")