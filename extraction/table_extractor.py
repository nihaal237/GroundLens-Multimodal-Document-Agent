"""
Table extractor.

Plain text extraction reads a table left-to-right, top-to-bottom as flat text,
which loses which cell belongs to which row/column. pdfplumber detects the
actual grid and gives back a proper list-of-rows structure.
"""
from dataclasses import dataclass
import pdfplumber


@dataclass
class ExtractedTable:
    page_num: int  # 0-indexed
    rows: list[list[str]]
    bbox: tuple[float, float, float, float]

    def to_markdown(self) -> str:
        """Markdown table repr — kept format for both embedding and VLM reading,
        since it preserves row/column alignment reliably."""
        if not self.rows:
            return ""
        header, *body = self.rows
        md = "| " + " | ".join(str(c or "") for c in header) + " |\n"
        md += "| " + " | ".join("---" for _ in header) + " |\n"
        for row in body:
            md += "| " + " | ".join(str(c or "") for c in row) + " |\n"
        return md


def extract_tables_from_page(pdf_path: str, page_num: int) -> list[ExtractedTable]:
    results = []
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[page_num]
        found = page.find_tables()
        for t in found:
            rows = t.extract()
            if rows:
                results.append(ExtractedTable(page_num=page_num, rows=rows, bbox=t.bbox))
    return results


def extract_tables_from_pdf(pdf_path: str, page_nums: list[int]) -> list[ExtractedTable]:
    out = []
    for pn in page_nums:
        out.extend(extract_tables_from_page(pdf_path, pn))
    return out


if __name__ == "__main__":
    tables = extract_tables_from_pdf("test_data/sample_doc.pdf", [1])
    for t in tables:
        print(f"[page {t.page_num}] bbox={tuple(round(v, 1) for v in t.bbox)}")
        print(t.to_markdown())