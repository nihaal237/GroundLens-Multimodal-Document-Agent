# GroundLens - Multimodal Document Agent

A document Q&A agent that reasons over the actual **visual layout** of PDFs —
tables, scanned pages, and mixed text — instead of treating every page as
flat text. It routes each page through the right extraction path, chunks by
real page structure, and uses a vision-language model to answer questions
*grounded* in the page image itself, citing exactly where the answer came from.

---

## Features

### 🧭 Automatic page routing
Every page is classified before extraction even starts — `native_text`,
`scanned`, or `table_heavy` — based on whether it has a real text layer and
whether its line structure looks tabular. This matters because running OCR
on a page that already has perfect text *loses* accuracy (OCR always
introduces some error native extraction doesn't have), and running plain
text extraction on a table destroys row/column structure. Getting this
routing right before anything else happens is what makes the rest of the
pipeline actually reliable.

### 📄 Three extraction paths, one uniform output
- **Native text** (PyMuPDF) — reads text directly from the PDF's internal
  data structures, with exact bounding boxes, no recognition error possible.
- **OCR** (Tesseract) — for scanned pages with no text layer at all. Renders
  the page at 300 DPI, extracts per-word confidence scores, and reconstructs
  full lines from individual OCR'd words.
- **Table extraction** (pdfplumber) — detects real grid structure (ruling
  lines or aligned whitespace) and preserves actual row/column relationships
  as Markdown, instead of flattening a table into meaningless space-joined text.

All three feed into the same `Chunk` interface downstream, so nothing else
in the pipeline needs to know which extractor produced a given piece of text.

### 🧩 Layout-aware chunking (not naive length-based splitting)
Most RAG pipelines chunk by character/token count and ignore document
structure entirely — which means a table can get split mid-row, destroying
the exact data you're trying to retrieve. Here, a chunk always maps to one
real semantic unit on the page:
- one paragraph block (native pages)
- one merged OCR text block (scanned pages)
- one **entire table**, never split, ever

If a page is classified as table-heavy but table detection comes up empty
(heuristic misfire), the chunker falls back to native text extraction rather
than silently dropping content.

### 🔎 Semantic retrieval with full spatial metadata
Every chunk is embedded and stored in a local Chroma vector index — but
unlike typical RAG, each stored chunk also carries its `page_num` and exact
`bbox` (bounding box) as metadata. A retrieval hit isn't just "here's
relevant text," it's "here's relevant text, and here's exactly where it
lives on the page" — which is what makes visual grounding possible later.

### 🖼️ Grounded answering via vision-language model
Instead of answering from retrieved text alone, the agent renders the
*actual source page as an image* and hands it to a VLM (Qwen2-VL, or any
OpenAI-compatible vision model — currently wired to Gemini's free tier). The
model is prompted to answer using only what's visible in the image, and must
return a structured `ANSWER` / `GROUNDING` / `CONFIDENCE` response — so every
answer is traceable to specific visual evidence, not just plausible-sounding
text.

### 🔁 Multi-page retry with failure detection
Retrieval doesn't always rank the right page first — a paragraph that shares
literal wording with a question can outrank the table that actually has the
answer. The agent handles this with two layers of self-correction:
1. Retries automatically when the VLM reports low confidence
2. Detects "not found on this page"-style answers (even *confident* ones)
   and tries the next-ranked candidate page instead of accepting a
   wrong-page non-answer

This is a real, diagnosed failure mode from development (not a hypothetical)
— see `_seems_not_found()` in `agent/graph.py`.

### 🎯 Visual grounding in the UI
The frontend doesn't just show a text answer — it renders the actual source
page image with a highlighted, pulsing box positioned exactly over the
region the answer came from, converted from the stored PDF-point bounding
box into on-screen percentage coordinates. This is the single most
convincing part of the demo: you can visually verify the agent isn't
hallucinating.

### 🕸️ LangGraph orchestration with real control flow
The whole pipeline (`retrieve → ground_answer → verify → retry-or-end`) is
built as a LangGraph state machine, not a linear script — meaning the retry
loop, confidence-based branching, and multi-page fallback are genuine graph
edges/conditions, not ad-hoc if-statements bolted onto a single function.

### 📊 ANLS-based evaluation
Includes an eval harness using **ANLS** (Average Normalized Levenshtein
Similarity) — the standard metric from the DocVQA paper — instead of brittle
exact-string matching. This gives fair partial credit ("12.7%" vs "12.7
percent" isn't scored as completely wrong) while still zeroing out genuinely
incorrect answers, and produces a real, comparable accuracy number rather
than anecdotal "it worked on my demo" claims.

### 🔌 Swappable VLM backend
`vlm/qwen_client.py` exposes one function — `get_grounded_answer()` — behind
which the actual backend (hosted API vs. self-hosted Qwen2-VL via
`transformers` on a GPU) can be swapped with a single environment variable,
with zero changes anywhere else in the codebase.

---

## Tech stack

| Layer | Tools |
|---|---|
| Extraction | PyMuPDF, pdfplumber, Tesseract/pytesseract |
| Chunking & retrieval | Custom layout chunker, ChromaDB, sentence-transformers |
| Orchestration | LangGraph, LangChain |
| Vision-language model | Qwen2-VL (self-hosted or via OpenAI-compatible API — currently Gemini free tier) |
| Backend | FastAPI |
| Frontend | React + Vite |
| Evaluation | ANLS (Levenshtein-based), DocVQA-compatible format |

---

## Setup

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

Install the Tesseract OCR binary separately (it's a real program, not just a
Python package — `pytesseract` is only a wrapper around it):
- Mac: `brew install tesseract`
- Ubuntu/WSL: `sudo apt install tesseract-ocr`
- Windows: https://github.com/UB-Mannheim/tesseract/wiki — if PATH detection
  fails after install (common on Windows), hardcode the binary path directly
  in `extraction/ocr_extractor.py` via `pytesseract.pytesseract.tesseract_cmd`.

## Configure the VLM

```bash
cp .env.example .env
```
