"""
Layout-aware chunker — makes this different from plain-length-based RAG chunking.

Instead of "split text every N tokens," each chunk here corresponds to one
semantic unit as it actually exists on the page:
  - one paragraph/text block (native pages)
  - one OCR'd line group (scanned pages)
  - one ENTIRE table, kept intact as markdown (never split mid-table)
"""
from dataclasses import dataclass, asdict
import fitz

from extraction.page_classifier import classify_document, PageType
from extraction.native_extractor import extract_native_page
from extraction.ocr_extractor import extract_ocr_page
from extraction.table_extractor import extract_tables_from_page


@dataclass
class Chunk:
    chunk_id: str
    page_num: int
    text: str                 # what gets embedded
    bbox: tuple[float, float, float, float]
    region_type: str           # "paragraph" | "ocr_text" | "table"
    source_pdf: str

    def to_metadata(self) -> dict:
        """Flat dict for storing alongside the embedding (Chroma requires
        primitive types in metadata, so bbox gets flattened)."""
        d = asdict(self)
        d["bbox_x0"], d["bbox_y0"], d["bbox_x1"], d["bbox_y1"] = self.bbox
        del d["bbox"]
        return d


def chunk_document(pdf_path: str) -> list[Chunk]:
    doc = fitz.open(pdf_path)
    classifications = classify_document(pdf_path)
    chunks: list[Chunk] = []
    chunk_counter = 0

    for c in classifications:
        page_num = c.page_num

        if c.page_type == PageType.NATIVE_TEXT:
            blocks = extract_native_page(doc, page_num)
            for b in blocks:
                chunks.append(Chunk(
                    chunk_id=f"{page_num}_{chunk_counter}",
                    page_num=page_num,
                    text=b.text,
                    bbox=b.bbox,
                    region_type="paragraph",
                    source_pdf=pdf_path,
                ))
                chunk_counter += 1

        elif c.page_type == PageType.SCANNED:
            blocks = extract_ocr_page(doc, page_num)
            if blocks:
                merged_text = "\n".join(b.text for b in blocks)
                xs0 = min(b.bbox[0] for b in blocks)
                ys0 = min(b.bbox[1] for b in blocks)
                xs1 = max(b.bbox[2] for b in blocks)
                ys1 = max(b.bbox[3] for b in blocks)
                chunks.append(Chunk(
                    chunk_id=f"{page_num}_{chunk_counter}",
                    page_num=page_num,
                    text=merged_text,
                    bbox=(xs0, ys0, xs1, ys1),
                    region_type="ocr_text",
                    source_pdf=pdf_path,
                ))
                chunk_counter += 1

        elif c.page_type == PageType.TABLE_HEAVY:
            tables = extract_tables_from_page(pdf_path, page_num)
            for t in tables:
                chunks.append(Chunk(
                    chunk_id=f"{page_num}_{chunk_counter}",
                    page_num=page_num,
                    text=t.to_markdown(),
                    bbox=t.bbox,
                    region_type="table",
                    source_pdf=pdf_path,
                ))
                chunk_counter += 1
            if not tables:
                blocks = extract_native_page(doc, page_num)
                for b in blocks:
                    chunks.append(Chunk(
                        chunk_id=f"{page_num}_{chunk_counter}",
                        page_num=page_num,
                        text=b.text,
                        bbox=b.bbox,
                        region_type="paragraph",
                        source_pdf=pdf_path,
                    ))
                    chunk_counter += 1

    doc.close()
    return chunks


if __name__ == "__main__":
    chunks = chunk_document("test_data/sample_doc.pdf")
    for ch in chunks:
        print(f"[{ch.chunk_id}] page={ch.page_num} type={ch.region_type}")
        print(f"  {ch.text[:100]!r}")