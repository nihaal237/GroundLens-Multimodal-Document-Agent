"""
LangGraph orchestration.

State machine:
  retrieve -> ground_answer -> verify -> (try next candidate page, or end)
"""
from __future__ import annotations
from typing import TypedDict, Optional
import fitz
from PIL import Image
import io

from langgraph.graph import StateGraph, END

from chunking.layout_chunker import chunk_document
from retrieval.vector_store import DocumentStore
from vlm.qwen_client import get_grounded_answer

NOT_FOUND_PHRASES = [
    "not on this page", "not mentioned", "isn't on this page",
    "no relevant", "not visible", "not present", "does not provide",
    "not available on this page",
]
MAX_RETRIES = 3  # cap how many candidate pages we'll try before giving up


class AgentState(TypedDict):
    pdf_path: str
    question: str
    retrieved_chunks: list[dict]
    candidate_pages: list[int]   # unique pages from retrieval, ranked by relevance
    page_attempt: int            # index into candidate_pages we're currently trying
    target_page: Optional[int]
    raw_vlm_response: Optional[str]
    answer: Optional[str]
    grounding: Optional[str]
    confidence: Optional[str]
    needs_retry: bool
    retry_count: int


def _render_page_image(pdf_path: str, page_num: int, dpi: int = 200) -> Image.Image:
    doc = fitz.open(pdf_path)
    page = doc[page_num]
    zoom = dpi / 72
    pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
    img = Image.open(io.BytesIO(pix.tobytes("png")))
    doc.close()
    return img


def _parse_vlm_response(raw: str) -> dict:
    result = {"answer": raw.strip(), "grounding": "", "confidence": "medium"}
    for line in raw.split("\n"):
        if line.upper().startswith("ANSWER:"):
            result["answer"] = line.split(":", 1)[1].strip()
        elif line.upper().startswith("GROUNDING:"):
            result["grounding"] = line.split(":", 1)[1].strip()
        elif line.upper().startswith("CONFIDENCE:"):
            result["confidence"] = line.split(":", 1)[1].strip().lower()
    return result


def _seems_not_found(answer: str) -> bool:
    answer_lower = (answer or "").lower()
    return any(phrase in answer_lower for phrase in NOT_FOUND_PHRASES)


def build_graph(store: DocumentStore, top_k: int = 4):

    def node_retrieve(state: AgentState) -> AgentState:
        hits = store.query(state["question"], top_k=top_k)

        # dedupe pages while preserving rank order — a page can appear
        # multiple times if it produced several chunks
        seen = set()
        candidate_pages = []
        for h in hits:
            pn = h["metadata"]["page_num"]
            if pn not in seen:
                seen.add(pn)
                candidate_pages.append(pn)

        target_page = candidate_pages[0] if candidate_pages else None
        return {
            **state,
            "retrieved_chunks": hits,
            "candidate_pages": candidate_pages,
            "page_attempt": 0,
            "target_page": target_page,
        }

    def node_ground_answer(state: AgentState) -> AgentState:
        if state["target_page"] is None:
            return {**state, "answer": "No relevant content found in the document.",
                     "confidence": "low", "needs_retry": False}

        image = _render_page_image(state["pdf_path"], state["target_page"])
        raw = get_grounded_answer(image, state["question"])
        parsed = _parse_vlm_response(raw)
        return {
            **state,
            "raw_vlm_response": raw,
            "answer": parsed["answer"],
            "grounding": parsed["grounding"],
            "confidence": parsed["confidence"],
        }

    def node_verify(state: AgentState) -> AgentState:
        # Retry if the model was unconfident OR its answer looks like a
        # "not found on this page" response — the second case is what the
        # old version missed, since a wrong-page answer can still be a
        # perfectly *confident* "not here."
        looks_wrong = state["confidence"] == "low" or _seems_not_found(state["answer"])
        more_candidates = state["page_attempt"] + 1 < len(state["candidate_pages"])
        under_retry_cap = state["retry_count"] < MAX_RETRIES

        needs_retry = looks_wrong and more_candidates and under_retry_cap

        if needs_retry:
            next_attempt = state["page_attempt"] + 1
            next_page = state["candidate_pages"][next_attempt]
            return {
                **state,
                "needs_retry": True,
                "retry_count": state["retry_count"] + 1,
                "page_attempt": next_attempt,
                "target_page": next_page,
            }

        return {**state, "needs_retry": False, "retry_count": state["retry_count"] + 1}

    def route_after_verify(state: AgentState) -> str:
        return "ground_answer" if state["needs_retry"] else END

    graph = StateGraph(AgentState)
    graph.add_node("retrieve", node_retrieve)
    graph.add_node("ground_answer", node_ground_answer)
    graph.add_node("verify", node_verify)

    graph.set_entry_point("retrieve")
    graph.add_edge("retrieve", "ground_answer")
    graph.add_edge("ground_answer", "verify")
    graph.add_conditional_edges("verify", route_after_verify, {"ground_answer": "ground_answer", END: END})

    return graph.compile()


def ingest_document(pdf_path: str, store: DocumentStore, *, source_pdf: str | None = None) -> int:
    chunks = chunk_document(pdf_path)
    if source_pdf is not None:
        for chunk in chunks:
            chunk.source_pdf = source_pdf
    store.add_chunks(chunks)
    return len(chunks)


def ask(pdf_path: str, question: str, store: DocumentStore) -> AgentState:
    app = build_graph(store)
    initial_state: AgentState = {
        "pdf_path": pdf_path,
        "question": question,
        "retrieved_chunks": [],
        "candidate_pages": [],
        "page_attempt": 0,
        "target_page": None,
        "raw_vlm_response": None,
        "answer": None,
        "grounding": None,
        "confidence": None,
        "needs_retry": False,
        "retry_count": 0,
    }
    return app.invoke(initial_state)


if __name__ == "__main__":
    store = DocumentStore(persist_dir="./chroma_db")
    store.reset()  # avoids re-inserting duplicate embeddings on repeated test runs
    n = ingest_document("test_data/sample_doc.pdf", store)
    print(f"Ingested {n} chunks")
    result = ask("test_data/sample_doc.pdf", "How many patients enrolled at Site A?", store)
    print("Answer:", result["answer"])
    print("Grounding:", result["grounding"])
    print("Confidence:", result["confidence"])
    print("Page tried:", result["target_page"])
    print("Attempts:", result["retry_count"])
