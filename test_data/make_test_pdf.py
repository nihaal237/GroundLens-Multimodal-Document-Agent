"""
Generates a synthetic multi-page PDF that mimics real messy documents:
  Page 1: native text (paragraph) - simulates a normal report page
  Page 2: a table - simulates financial/data tables
  Page 3: text rendered as an IMAGE (no text layer) - simulates a scanned page
This gives us one PDF that forces the pipeline to handle all three extraction paths.
"""
import os
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from PIL import Image, ImageDraw, ImageFont

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_PDF = os.path.join(_THIS_DIR, "sample_doc.pdf")
SCANNED_IMG = os.path.join(_THIS_DIR, "scanned_page.png")

# ---------- Page 3 content: render text into an IMAGE (simulates scanned doc) ----------
img = Image.new("RGB", (1700, 2200), "white")
draw = ImageDraw.Draw(img)
try:
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 34)
    font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 44)
except Exception:
    font = ImageFont.load_default()
    font_title = font

lines = [
    ("Patient Discharge Summary", font_title),
    ("", font),
    ("Patient: J. Doe   |   Age: 54   |   Date: 2026-07-15", font),
    ("", font),
    ("Diagnosis: Type 2 Diabetes Mellitus with mild", font),
    ("peripheral neuropathy. Blood glucose levels", font),
    ("were elevated on admission (HbA1c: 9.2%).", font),
    ("", font),
    ("Treatment: Patient was started on Metformin", font),
    ("500mg twice daily, with dosage to be reviewed", font),
    ("at the 2-week follow-up appointment.", font),
    ("", font),
    ("Follow-up required within 14 days.", font),
]
y = 100
for text, f in lines:
    draw.text((100, y), text, fill="black", font=f)
    y += 70
img.save(SCANNED_IMG)

# ---------- Build the actual PDF ----------
c = canvas.Canvas(OUT_PDF, pagesize=letter)
width, height = letter

# Page 1: native text paragraph
c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 80, "Quarterly Research Report - Section 1")
c.setFont("Helvetica", 11)
paragraph = [
    "This report summarizes findings from the Q2 clinical research review.",
    "Overall enrollment across the three trial sites increased by 18% compared",
    "to the previous quarter. Adverse event rates remained stable at 2.3%,",
    "consistent with historical baselines. The research team recommends",
    "continuing the current protocol without modification through Q3, with a",
    "planned interim safety review scheduled for September 2026.",
]
y = height - 120
for line in paragraph:
    c.drawString(72, y, line)
    y -= 18
c.showPage()

# Page 2: a table
c.setFont("Helvetica-Bold", 16)
c.drawString(72, height - 80, "Table 1: Site Enrollment Summary")
data = [
    ["Site", "Enrolled", "Completed", "Dropout Rate"],
    ["Site A - Karachi", "142", "128", "9.9%"],
    ["Site B - Lahore", "97", "91", "6.2%"],
    ["Site C - Islamabad", "63", "55", "12.7%"],
]
table_x, table_y = 72, height - 140
row_h = 28
col_w = [160, 90, 90, 110]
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

# Page 3: insert the scanned-style image (no text layer at all)
c.drawImage(SCANNED_IMG, 72, 72, width=width - 144, height=height - 144, preserveAspectRatio=True)
c.showPage()

c.save()
print(f"Created {OUT_PDF}")