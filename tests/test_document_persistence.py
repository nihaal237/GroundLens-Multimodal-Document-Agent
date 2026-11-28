import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import fitz
import numpy as np
from chromadb.api.shared_system_client import SharedSystemClient
from fastapi.testclient import TestClient

import main
from retrieval.vector_store import DocumentStore


class DocumentPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.uploads = self.root / "uploads"
        self.uploads.mkdir()
        self.chroma_dir = str(self.root / "index")
        self.addCleanup(self.close_index)
        self.enterContext(patch.multiple(
            main, UPLOAD_DIR=self.uploads, CHROMA_DIR=self.chroma_dir, _stores={}
        ))
        embedder = self.enterContext(patch("retrieval.vector_store.SentenceTransformer"))
        embedder.return_value.encode.side_effect = lambda texts: np.ones((len(texts), 2))
        self.client = self.enterContext(TestClient(main.app))

    def close_index(self):
        system = SharedSystemClient._identifier_to_system.pop(self.chroma_dir, None)
        if system is not None:
            system.stop()

    def test_document_can_be_queried_and_rendered_after_reopening_storage(self):
        with fitz.open() as doc:
            page = doc.new_page()
            page.insert_text((40, 40), "The total is 42.")
            pdf = doc.tobytes()

        uploaded = self.client.post("/upload", files={"file": ("sample.pdf", pdf, "application/pdf")})
        self.assertEqual(uploaded.status_code, 200, uploaded.text)
        self.assertEqual(uploaded.json()["num_chunks"], 1)
        pdf_id = uploaded.json()["pdf_id"]
        main._stores.clear()
        self.close_index()

        image = self.client.get(f"/page-image/{pdf_id}/0")
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.headers["content-type"], "image/png")
        self.assertTrue(image.content.startswith(b"\x89PNG"))
        main._stores.clear()

        with patch("agent.graph.get_grounded_answer", return_value=(
            "ANSWER: 42\nGROUNDING: The total is 42.\nCONFIDENCE: high"
        )):
            answer = self.client.post("/ask", json={"pdf_id": pdf_id, "question": "What is the total?"})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertEqual(answer.json()["answer"], "42")
        self.assertEqual(answer.json()["page_num"], 0)
        self.assertEqual(len(answer.json()["bbox"]), 4)

    def test_missing_index_is_not_created_on_read(self):
        pdf_id = str(uuid4())
        (self.uploads / f"{pdf_id}.pdf").touch()
        response = self.client.get(f"/page-image/{pdf_id}/0")
        self.assertEqual(response.status_code, 404)
        with self.assertRaises(ValueError):
            DocumentStore(pdf_id, persist_dir=self.chroma_dir, create=False)

    def test_failed_ingestion_does_not_publish_the_pdf_or_index(self):
        pdf_id = uuid4()
        with (
            patch("main.uuid4", return_value=pdf_id),
            patch("main.ingest_document", side_effect=RuntimeError("Ingestion failed")),
            self.assertRaisesRegex(RuntimeError, "Ingestion failed"),
        ):
            self.client.post("/upload", files={"file": ("sample.pdf", b"sample", "application/pdf")})

        self.assertEqual(list(self.uploads.iterdir()), [])
        with self.assertRaises(ValueError):
            DocumentStore(str(pdf_id), persist_dir=self.chroma_dir, create=False)
