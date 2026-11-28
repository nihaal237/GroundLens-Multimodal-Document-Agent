"""
FastAPI backend.

Two endpoints:
  POST /upload    - accepts a PDF, ingests it (classify -> extract -> chunk -> embed)
  POST /ask       - accepts {pdf_id, question}, runs the LangGraph agent, returns
                    the grounded answer + which page/region it came from

Run locally:
    uvicorn main:app --reload --port 8000
"""
import os
import shutil
import uuid
import io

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

UPLOAD_DIR = "./uploaded_pdfs"
os.makedirs(UPLOAD_DIR, exist_ok=True)

_stores: dict[str, DocumentStore] = {}
_pdf_paths: dict[str, str] = {}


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
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    pdf_id = str(uuid.uuid4())
    save_path = os.path.join(UPLOAD_DIR, f"{pdf_id}.pdf")
    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    store = DocumentStore(collection_name=pdf_id, persist_dir="./chroma_db")
    num_chunks = ingest_document(save_path, store)

    _stores[pdf_id] = store
    _pdf_paths[pdf_id] = save_path

    return {"pdf_id": pdf_id, "num_chunks": num_chunks, "filename": file.filename}


@app.post("/ask", response_model=AskResponse)
async def ask_question(req: AskRequest):
    if req.pdf_id not in _stores:
        raise HTTPException(404, "pdf_id not found — upload the document first")

    result = ask(_pdf_paths[req.pdf_id], req.question, _stores[req.pdf_id])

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

        with fitz.open(_pdf_paths[req.pdf_id]) as doc:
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
    if pdf_id not in _pdf_paths:
        raise HTTPException(404, "pdf_id not found")

    doc = fitz.open(_pdf_paths[pdf_id])
    if page_num < 0 or page_num >= len(doc):
        doc.close()
        raise HTTPException(404, "page_num out of range")

    zoom = PAGE_RENDER_DPI / 72
    pix = doc[page_num].get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    png_bytes = pix.tobytes("png")
    doc.close()

    return StreamingResponse(io.BytesIO(png_bytes), media_type="image/png")


@app.get("/health")
async def health():
    return {"status": "ok"}
