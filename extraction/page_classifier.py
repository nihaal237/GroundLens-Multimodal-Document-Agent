"""
Page classifier — the first node in the pipeline.

Decides, per page, which extraction path to use:
  - "native_text": page has a real text layer (fast, accurate PyMuPDF extraction)
  - "scanned":      page has little/no text layer -> needs OCR
  - "table_heavy":  page has a text layer but is dominated by tabular structure
                    (lots of short lines, grid-like whitespace) -> route to table extractor
"""
from dataclasses import dataclass
from enum import Enum
import fitz  # PyMuPDF


class PageType(str, Enum):
    NATIVE_TEXT = "native_text"
    SCANNED = "scanned"
    TABLE_HEAVY = "table_heavy"


@dataclass
class PageClassification:
    page_num: int  # 0-indexed
    page_type: PageType
    text_char_count: int
    reason: str


def _looks_table_heavy(page: fitz.Page, text: str) -> bool:
    """
    Heuristic: tables tend to produce many short lines with consistent
    whitespace gaps (columns), vs. paragraphs which have long wrapped lines.
    """
    lines = [l for l in text.split("\n") if l.strip()]
    if len(lines) < 3:
        return False
    avg_len = sum(len(l) for l in lines) / len(lines)
    short_line_ratio = sum(1 for l in lines if len(l) < 60) / len(lines)
    return avg_len < 50 and short_line_ratio > 0.6


def classify_page(doc: fitz.Document, page_num: int, min_chars_for_native: int = 40) -> PageClassification:
    page = doc[page_num]
    text = page.get_text("text")
    char_count = len(text.strip())

    if char_count < min_chars_for_native:
        return PageClassification(
            page_num=page_num,
            page_type=PageType.SCANNED,
            text_char_count=char_count,
            reason=f"only {char_count} extractable chars -> likely image-only/scanned page",
        )

    if _looks_table_heavy(page, text):
        return PageClassification(
            page_num=page_num,
            page_type=PageType.TABLE_HEAVY,
            text_char_count=char_count,
            reason="line pattern matches tabular structure (short lines, low avg length)",
        )

    return PageClassification(
        page_num=page_num,
        page_type=PageType.NATIVE_TEXT,
        text_char_count=char_count,
        reason=f"{char_count} extractable chars, paragraph-like structure",
    )


def classify_document(pdf_path: str) -> list[PageClassification]:
    doc = fitz.open(pdf_path)
    results = [classify_page(doc, i) for i in range(len(doc))]
    doc.close()
    return results


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else "test_data/sample_doc.pdf"
    for c in classify_document(path):
        print(f"Page {c.page_num}: {c.page_type.value:12s} | {c.reason}")