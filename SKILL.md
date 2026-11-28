---
name: groundlens
description: Answer questions about a PDF with page citations and visual evidence using GroundLens. Use for PDFs containing native text, tables, scanned images, or a mixture of these, and when a user asks to verify an answer against its source page.
---

# GroundLens

Use the bundled app to index the user's PDF and ask focused questions against
the original page images. Read [runtime.md](references/runtime.md) to start the
local backend, configure OCR and the vision model, and interpret the API output.
Before using a hosted model with a sensitive PDF, confirm the user permits
sending full rendered pages and the question to that provider.

1. Run `python scripts/groundlens.py upload "path/to/document.pdf"` and retain
   the returned `pdf_id` for follow-up questions. A document with zero indexed
   chunks may need a readable text layer or working OCR.
2. Run `python scripts/groundlens.py ask PDF_ID "Your question"`. Use the
   returned answer, grounding, and confidence together. When confidence is
   low or the evidence is missing, tell the user what remains uncertain.
3. Cite the source page as `page_num + 1`. The bounding box marks a retrieved
   region on that page. For visual verification, use the returned
   `page_image_url` through the local API or open the web UI.
