"""
OCR extractor for scanned pages.

Renders the PDF page to a high-DPI image (higher DPI = better OCR accuracy,
at the cost of speed), then runs Tesseract, which gives us per-word bounding
boxes via image_to_data. We group words back into lines so downstream chunking
gets readable text blocks with an aggregate bbox per line.
"""
from dataclasses import dataclass
import fitz
import pytesseract
from PIL import Image
import io

pytesseract.pytesseract.tesseract_cmd = r"C:\Users\HF\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"

from extraction.native_extractor import TextBlock

RENDER_DPI = 300  # 300 is the sweet spot for OCR accuracy vs speed; going higher rarely helps


def render_page_to_image(doc: fitz.Document, page_num: int, dpi: int = RENDER_DPI) -> Image.Image:
    page = doc[page_num]
    zoom = dpi / 72  # PDF points are 72 per inch
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    return Image.open(io.BytesIO(pix.tobytes("png")))


def _px_bbox_to_pdf_points(bbox_px, dpi: int) -> tuple[float, float, float, float]:
    """Tesseract gives pixel coords at the render DPI; convert back to PDF point space
    so bboxes are comparable/overlay-able with native-text bboxes later."""
    scale = 72 / dpi
    x, y, w, h = bbox_px
    return (x * scale, y * scale, (x + w) * scale, (y + h) * scale)


def extract_ocr_page(doc: fitz.Document, page_num: int, dpi: int = RENDER_DPI,
                      min_confidence: int = 40) -> list[TextBlock]:
    img = render_page_to_image(doc, page_num, dpi)
    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

    # Group words by (block_num, par_num, line_num) to reconstruct lines
    lines: dict[tuple, dict] = {}
    n = len(data["text"])
    for i in range(n):
        text = data["text"][i].strip()
        conf = int(data["conf"][i]) if data["conf"][i] != "-1" else -1
        if not text or conf < min_confidence:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        if key not in lines:
            lines[key] = {"words": [], "x0": x, "y0": y, "x1": x + w, "y1": y + h}
        entry = lines[key]
        entry["words"].append(text)
        entry["x0"] = min(entry["x0"], x)
        entry["y0"] = min(entry["y0"], y)
        entry["x1"] = max(entry["x1"], x + w)
        entry["y1"] = max(entry["y1"], y + h)

    blocks = []
    for entry in lines.values():
        text = " ".join(entry["words"])
        bbox_px = (entry["x0"], entry["y0"], entry["x1"] - entry["x0"], entry["y1"] - entry["y0"])
        bbox_pt = _px_bbox_to_pdf_points(bbox_px, dpi)
        blocks.append(TextBlock(page_num=page_num, text=text, bbox=bbox_pt, block_type="ocr_line"))
    return blocks

def extract_ocr_region(doc: fitz.Document, page_num: int, bbox: tuple,
                        dpi: int = RENDER_DPI, min_confidence: int = 40) -> list[TextBlock]:
    """
    Same as extract_ocr_page, but OCRs only a cropped region of the page
    (e.g. just an embedded image's bounding box) instead of the whole page.
    This is what lets region-based extraction OCR just the scanned image on
    a mixed-content page, without re-OCRing text that's already been
    correctly extracted natively elsewhere on the same page.
    """
    page = doc[page_num]
    zoom = dpi / 72
    clip_rect = fitz.Rect(*bbox)
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), clip=clip_rect)
    img = Image.open(io.BytesIO(pix.tobytes("png")))

    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)

    lines: dict[tuple, dict] = {}
    n = len(data["text"])
    for i in range(n):
        text = data["text"][i].strip()
        conf = int(data["conf"][i]) if data["conf"][i] != "-1" else -1
        if not text or conf < min_confidence:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        if key not in lines:
            lines[key] = {"words": [], "x0": x, "y0": y, "x1": x + w, "y1": y + h}
        entry = lines[key]
        entry["words"].append(text)
        entry["x0"] = min(entry["x0"], x)
        entry["y0"] = min(entry["y0"], y)
        entry["x1"] = max(entry["x1"], x + w)
        entry["y1"] = max(entry["y1"], y + h)

    blocks = []
    for entry in lines.values():
        text = " ".join(entry["words"])
        bbox_px = (entry["x0"], entry["y0"], entry["x1"] - entry["x0"], entry["y1"] - entry["y0"])
        bbox_pt_local = _px_bbox_to_pdf_points(bbox_px, dpi)
        # offset by the crop's own top-left, since bbox_pt_local is relative
        # to the cropped image, not the full page
        bbox_pt_absolute = (
            bbox_pt_local[0] + bbox[0], bbox_pt_local[1] + bbox[1],
            bbox_pt_local[2] + bbox[0], bbox_pt_local[3] + bbox[1],
        )
        blocks.append(TextBlock(page_num=page_num, text=text, bbox=bbox_pt_absolute, block_type="ocr_line"))
    return blocks


def extract_ocr_pdf(pdf_path: str, page_nums: list[int]) -> list[TextBlock]:
    doc = fitz.open(pdf_path)
    out = []
    for pn in page_nums:
        out.extend(extract_ocr_page(doc, pn))
    doc.close()
    return out


if __name__ == "__main__":
    blocks = extract_ocr_pdf("test_data/sample_doc.pdf", [2])
    for b in blocks:
        print(f"[page {b.page_num}] bbox={tuple(round(v, 1) for v in b.bbox)}  {b.text}")