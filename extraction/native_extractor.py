"""
Native text extractor.

For pages with a real text layer, PyMuPDF gives us block-level text WITH
bounding boxes for free. We keep the bbox because it's what lets us later
highlight "here's exactly where the answer came from" on the rendered page image.
"""
from dataclasses import dataclass
import fitz


@dataclass
class TextBlock:
    page_num: int
    text: str
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1) in PDF point coords
    block_type: str = "text"


def extract_native_page(doc: fitz.Document, page_num: int) -> list[TextBlock]:
    page = doc[page_num]
    blocks = page.get_text("blocks")  # (x0, y0, x1, y1, text, block_no, block_type)
    results = []
    for b in blocks:
        x0, y0, x1, y1, text, *_ = b
        text = text.strip()
        if not text:
            continue
        results.append(TextBlock(page_num=page_num, text=text, bbox=(x0, y0, x1, y1)))
    return results


def extract_native_pdf(pdf_path: str, page_nums: list[int]) -> list[TextBlock]:
    doc = fitz.open(pdf_path)
    out = []
    for pn in page_nums:
        out.extend(extract_native_page(doc, pn))
    doc.close()
    return out


if __name__ == "__main__":
    blocks = extract_native_pdf("test_data/sample_doc.pdf", [0])
    for b in blocks:
        print(f"[page {b.page_num}] bbox={tuple(round(v, 1) for v in b.bbox)}")
        print(f"  {b.text[:80]}")