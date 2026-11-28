"""
Layout-aware chunker — REGION-BASED VERSION.

Detects non-overlapping REGIONS on each page first (via region_detector.py),
then extracts each region with its own matching method. A single page can
now legitimately produce a table chunk, a text chunk, AND an OCR chunk,
because each region is handled independently — fixing the old bug where a
page with both a table and a scanned image would only ever get one of them
extracted.
"""
from dataclasses import dataclass, asdict
import fitz

from extraction.region_detector import detect_regions, RegionType
from extraction.ocr_extractor import extract_ocr_region
from extraction.table_extractor import ExtractedTable


@dataclass
class Chunk:
    chunk_id: str
    page_num: int
    text: str
    bbox: tuple[float, float, float, float]
    region_type: str
    source_pdf: str

    def to_metadata(self) -> dict:
        d = asdict(self)
        d["bbox_x0"], d["bbox_y0"], d["bbox_x1"], d["bbox_y1"] = self.bbox
        del d["bbox"]
        return d


def chunk_document(pdf_path: str) -> list[Chunk]:
    chunks: list[Chunk] = []
    chunk_counter = 0

    with fitz.open(pdf_path) as doc:
        for page_num in range(len(doc)):
            regions = detect_regions(pdf_path, page_num)

            for region in regions:
                if region.region_type == RegionType.TABLE:
                    table = ExtractedTable(page_num=page_num, rows=region.table_rows, bbox=region.bbox)
                    chunks.append(Chunk(
                        chunk_id=f"{page_num}_{chunk_counter}",
                        page_num=page_num,
                        text=table.to_markdown(),
                        bbox=region.bbox,
                        region_type="table",
                        source_pdf=pdf_path,
                    ))
                    chunk_counter += 1

                elif region.region_type == RegionType.IMAGE:
                    ocr_blocks = extract_ocr_region(doc, page_num, region.bbox)
                    if ocr_blocks:
                        merged_text = "\n".join(b.text for b in ocr_blocks)
                        chunks.append(Chunk(
                            chunk_id=f"{page_num}_{chunk_counter}",
                            page_num=page_num,
                            text=merged_text,
                            bbox=region.bbox,
                            region_type="ocr_text",
                            source_pdf=pdf_path,
                        ))
                        chunk_counter += 1

                elif region.region_type == RegionType.TEXT:
                    page = doc[page_num]
                    text = page.get_textbox(fitz.Rect(*region.bbox)).strip()
                    if text:
                        chunks.append(Chunk(
                            chunk_id=f"{page_num}_{chunk_counter}",
                            page_num=page_num,
                            text=text,
                            bbox=region.bbox,
                            region_type="paragraph",
                            source_pdf=pdf_path,
                        ))
                        chunk_counter += 1

    return chunks


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "test_data/sample_doc.pdf"
    chunks = chunk_document(path)
    for ch in chunks:
        print(f"[{ch.chunk_id}] page={ch.page_num} type={ch.region_type}")
        print(f"  {ch.text[:100]!r}")