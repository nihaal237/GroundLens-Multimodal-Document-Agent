"""
FastAPI backend.

POST /upload accepts and indexes a PDF.
POST /ask returns the grounded answer and its source page and region.
GET /page-image/{pdf_id}/{page_num} renders a source page.
GET /health checks that the API is running.

Run locally:
    uvicorn main:app --reload --port 8000
"""
import io
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from dotenv import load_dotenv
load_dotenv()

import fitz
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from retrieval.vector_store import DocumentStore
from agent.graph import ingest_document, ask

PAGE_RENDER_DPI = 150

app = FastAPI(title="Document Understanding Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("./uploaded_pdfs")
CHROMA_DIR = "./chroma_db"
UPLOAD_DIR.mkdir(exist_ok=True)

_stores: dict[str, DocumentStore] = {}


def _open_document(pdf_id: str) -> tuple[Path, DocumentStore]:
    try:
        canonical_id = str(UUID(pdf_id))
    except ValueError:
        raise HTTPException(404, "Document not found") from None

    path = UPLOAD_DIR / f"{canonical_id}.pdf"
    if canonical_id != pdf_id or not path.is_file():
        raise HTTPException(404, "Document not found")

    store = _stores.get(pdf_id)
    if store is None:
        try:
            store = DocumentStore(collection_name=pdf_id, persist_dir=CHROMA_DIR, create=False)
        except ValueError:
            raise HTTPException(404, "Document index not found") from None
        _stores[pdf_id] = store
    return path, store


class AskRequest(BaseModel):
    pdf_id: str
    question: str


class AskResponse(BaseModel):
    answer: str
    grounding: str
    confidence: str
    page_num: int | None
    bbox: list[float] | None
    page_width_pt: float | None
    page_height_pt: float | None


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    pdf_id = str(uuid4())
    save_path = UPLOAD_DIR / f"{pdf_id}.pdf"
    with TemporaryDirectory(dir=UPLOAD_DIR) as staging_dir:
        staged_path = Path(staging_dir) / save_path.name
        with staged_path.open("wb") as f:
            shutil.copyfileobj(file.file, f)
        store = DocumentStore(collection_name=pdf_id, persist_dir=CHROMA_DIR)
        try:
            num_chunks = ingest_document(str(staged_path), store, source_pdf=str(save_path))
            os.replace(staged_path, save_path)
        except Exception:
            store.delete()
            raise

    _stores[pdf_id] = store

    return {"pdf_id": pdf_id, "num_chunks": num_chunks, "filename": file.filename}


@app.post("/ask", response_model=AskResponse)
async def ask_question(req: AskRequest):
    path, store = _open_document(req.pdf_id)
    result = ask(str(path), req.question, store)

    bbox = None
    page_w = page_h = None
    target_page = result["target_page"]
    if target_page is not None:
        for hit in result["retrieved_chunks"]:
            metadata = hit["metadata"]
            if metadata["page_num"] == target_page:
                bbox = [
                    metadata["bbox_x0"], metadata["bbox_y0"],
                    metadata["bbox_x1"], metadata["bbox_y1"],
                ]
                break

        with fitz.open(path) as doc:
            rect = doc[target_page].rect
            page_w, page_h = rect.width, rect.height

    return AskResponse(
        answer=result["answer"] or "",
        grounding=result["grounding"] or "",
        confidence=result["confidence"] or "unknown",
        page_num=target_page,
        bbox=bbox,
        page_width_pt=page_w,
        page_height_pt=page_h,
    )


@app.get("/page-image/{pdf_id}/{page_num}")
async def get_page_image(pdf_id: str, page_num: int):
    path, _ = _open_document(pdf_id)
    with fitz.open(path) as doc:
        if page_num < 0 or page_num >= len(doc):
            raise HTTPException(404, "page_num out of range")

        zoom = PAGE_RENDER_DPI / 72
        pix = doc[page_num].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        png_bytes = pix.tobytes("png")

    return StreamingResponse(io.BytesIO(png_bytes), media_type="image/png")


@app.get("/health")
async def health():
    return {"status": "ok"}
