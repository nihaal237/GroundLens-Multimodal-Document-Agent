"""
Region detector — the fix for mixed-content pages.

Instead of classifying an entire PAGE as one type (the old approach in
page_classifier.py), this builds a map of REGIONS on the page first:
  - table regions (via pdfplumber's table detector)
  - image regions (via PyMuPDF's embedded image detection)
  - text regions (whatever native text blocks are LEFT OVER after excluding
    anything that overlaps a table or image region)

Because text regions are computed by SUBTRACTING table/image areas first,
regions are non-overlapping by construction — no region's content can be
double-counted or silently dropped, unlike the old whole-page classifier
where only ONE extractor ever ran per page.
"""
from dataclasses import dataclass
from enum import Enum
import fitz
import pdfplumber


class RegionType(str, Enum):
    TABLE = "table"
    IMAGE = "image"
    TEXT = "text"


@dataclass
class Region:
    page_num: int
    region_type: RegionType
    bbox: tuple[float, float, float, float]  # (x0, y0, x1, y1) in PDF points
    table_rows: list[list[str]] | None = None


def _boxes_overlap(a: tuple, b: tuple, threshold: float = 0.3) -> bool:
    """True if box `a` overlaps box `b` by more than `threshold` fraction of a's area."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b

    ix0, iy0 = max(ax0, bx0), max(ay0, by0)
    ix1, iy1 = min(ax1, bx1), min(ay1, by1)
    if ix0 >= ix1 or iy0 >= iy1:
        return False

    intersection_area = (ix1 - ix0) * (iy1 - iy0)
    a_area = max((ax1 - ax0) * (ay1 - ay0), 1e-6)
    return (intersection_area / a_area) > threshold


def _detect_table_regions(pdf_path: str, page_num: int) -> list[Region]:
    regions = []
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_num]
        for t in page.find_tables():
            rows = t.extract()
            if rows:
                regions.append(Region(
                    page_num=page_num,
                    region_type=RegionType.TABLE,
                    bbox=t.bbox,
                    table_rows=rows,
                ))
    return regions


def _detect_image_regions(doc: fitz.Document, page_num: int) -> list[Region]:
    """Finds embedded raster images (scans, photos, signature blocks) on a
    page and returns their ON-PAGE bounding boxes."""
    page = doc[page_num]
    regions = []
    for img in page.get_images(full=True):
        xref = img[0]
        rects = page.get_image_rects(xref)
        for rect in rects:
            regions.append(Region(
                page_num=page_num,
                region_type=RegionType.IMAGE,
                bbox=(rect.x0, rect.y0, rect.x1, rect.y1),
            ))
    return regions


def _detect_text_regions(doc: fitz.Document, page_num: int,
                          exclude_boxes: list[tuple]) -> list[Region]:
    """Native text blocks that DON'T significantly overlap a table or image region."""
    page = doc[page_num]
    blocks = page.get_text("blocks")
    regions = []
    for b in blocks:
        x0, y0, x1, y1, text, *_ = b
        text = text.strip()
        if not text:
            continue
        bbox = (x0, y0, x1, y1)
        if any(_boxes_overlap(bbox, ex) for ex in exclude_boxes):
            continue
        regions.append(Region(page_num=page_num, region_type=RegionType.TEXT, bbox=bbox))
    return regions


def detect_regions(pdf_path: str, page_num: int) -> list[Region]:
    """
    Builds the full non-overlapping region map for one page:
      1. Find all table regions
      2. Find all image regions
      3. Find text regions, excluding anything overlapping (1) or (2)
    Returns regions sorted top-to-bottom (reading order).
    """
    table_regions = _detect_table_regions(pdf_path, page_num)
    with fitz.open(pdf_path) as doc:
        image_regions = _detect_image_regions(doc, page_num)
        exclude = [r.bbox for r in table_regions] + [r.bbox for r in image_regions]
        text_regions = _detect_text_regions(doc, page_num, exclude)

    all_regions = table_regions + image_regions + text_regions
    all_regions.sort(key=lambda r: r.bbox[1])
    return all_regions


def detect_regions_for_document(pdf_path: str) -> list[Region]:
    doc = fitz.open(pdf_path)
    num_pages = len(doc)
    doc.close()

    all_regions = []
    for page_num in range(num_pages):
        all_regions.extend(detect_regions(pdf_path, page_num))
    return all_regions


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "test_data/sample_mixed_page.pdf"
    regions = detect_regions_for_document(path)
    for r in regions:
        bbox_str = tuple(round(v, 1) for v in r.bbox)
        print(f"Page {r.page_num}: [{r.region_type.value:6s}] bbox={bbox_str}")
        if r.region_type == RegionType.TABLE:
            print(f"    {len(r.table_rows)} rows detected")
