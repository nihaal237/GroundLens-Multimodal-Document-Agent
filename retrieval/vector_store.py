"""
Vector store wrapper around Chroma.

Every chunk keeps its page_num + bbox + region_type as metadata, so a
retrieval result isn't just "here's the relevant text" — it's "here's the
relevant text, and here's exactly where it lives on the page."
"""
from functools import cached_property

import chromadb
from sentence_transformers import SentenceTransformer

from chunking.layout_chunker import Chunk

EMBED_MODEL_NAME = "all-MiniLM-L6-v2"  # small, fast, good enough for a first pass


class DocumentStore:
    def __init__(
        self,
        collection_name: str = "doc_agent",
        persist_dir: str = "./chroma_db",
        *,
        create: bool = True,
    ):
        self.client = chromadb.PersistentClient(path=persist_dir)
        if create:
            self.collection = self.client.get_or_create_collection(collection_name)
        else:
            self.collection = self.client.get_collection(collection_name)

    @cached_property
    def embedder(self) -> SentenceTransformer:
        return SentenceTransformer(EMBED_MODEL_NAME)

    def add_chunks(self, chunks: list[Chunk]) -> None:
        if not chunks:
            return
        texts = [c.text for c in chunks]
        embeddings = self.embedder.encode(texts).tolist()
        self.collection.add(
            ids=[c.chunk_id for c in chunks],
            embeddings=embeddings,
            documents=texts,
            metadatas=[c.to_metadata() for c in chunks],
        )

    def query(self, question: str, top_k: int = 4) -> list[dict]:
        q_embedding = self.embedder.encode([question]).tolist()
        results = self.collection.query(query_embeddings=q_embedding, n_results=top_k)

        hits = []
        for i in range(len(results["ids"][0])):
            hits.append({
                "chunk_id": results["ids"][0][i],
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            })
        return hits

    def reset(self) -> None:
        name = self.collection.name
        self.delete()
        self.collection = self.client.get_or_create_collection(name)

    def delete(self) -> None:
        self.client.delete_collection(self.collection.name)


if __name__ == "__main__":
    from chunking.layout_chunker import chunk_document

    store = DocumentStore(persist_dir="./chroma_db_test")
    store.reset()
    chunks = chunk_document("test_data/sample_doc.pdf")
    store.add_chunks(chunks)

    for q in ["What was the dropout rate at Site C?", "What medication was prescribed?"]:
        print(f"\nQuery: {q}")
        for hit in store.query(q, top_k=2):
            print(f"  [{hit['metadata']['region_type']}] page={hit['metadata']['page_num']} "
                  f"dist={hit['distance']:.3f}  {hit['text'][:80]!r}")
