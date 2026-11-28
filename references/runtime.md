# Running GroundLens

Run commands from the extracted skill directory. Use Python 3.11 in a virtual
environment and install the bundled requirements with
`python -m pip install -r requirements.txt`. Install Tesseract separately and
make it available on PATH for OCR of embedded scans. The embedding model may
download on first use.

For hosted vision, set these variables in the shell or in a local `.env` file.

```dotenv
QWEN_BACKEND=api
VLM_API_KEY=your-provider-key
VLM_API_BASE=your-provider-openai-compatible-base-url
VLM_MODEL_NAME=your-provider-vision-model
```

Hosted requests include the question and a full rendered page for each page
attempt. The alternative `QWEN_BACKEND=local` uses Qwen2-VL and requires
compatible model weights, dependencies, and hardware.

Start the backend with `python -m uvicorn main:app --host 127.0.0.1 --port 8000`.
The helper uses that loopback address. For the optional UI, run
`npm ci` and `npm run dev` from `frontend/`, then open
`http://localhost:5173`.

Keep the locally generated `uploaded_pdfs/` and `chroma_db/` directories
together to reuse document IDs after restarting. The API reports zero-based
page numbers and stores bounding boxes in PDF points. A missing page number
means there is no source image for the response.
