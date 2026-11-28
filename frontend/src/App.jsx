import { useEffect, useRef, useState } from "react";
import "./App.css";

const API_BASE = "http://localhost:8000";
const DOCUMENT_STORAGE_KEY = "groundlens.document";

function readSavedDocument() {
  try {
    const saved = JSON.parse(localStorage.getItem(DOCUMENT_STORAGE_KEY));
    return typeof saved?.pdf_id === "string" ? saved : null;
  } catch {
    return null;
  }
}

async function responseError(response) {
  const body = await response.text();
  try {
    const { detail } = JSON.parse(body);
    if (typeof detail === "string") return detail;
  } catch {
    // Unexpected server errors can be plain text.
  }
  return body || `Request failed (${response.status}).`;
}

export default function App() {
  const [selectedDocument, setSelectedDocument] = useState(readSavedDocument);
  const { pdf_id: pdfId, filename: fileName, num_chunks: numChunks } = selectedDocument ?? {};
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState("");
  const fileInputRef = useRef(null);
  const questionRef = useRef(null);
  const busy = loading || uploading;

  useEffect(() => {
    try {
      if (selectedDocument) {
        localStorage.setItem(DOCUMENT_STORAGE_KEY, JSON.stringify(selectedDocument));
      } else {
        localStorage.removeItem(DOCUMENT_STORAGE_KEY);
      }
    } catch {
      // Keep the selection in memory when browser storage is blocked.
    }
  }, [selectedDocument]);

  async function uploadFile(file) {
    if (!file || busy) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setError("Choose a PDF file.");
      return;
    }

    setError("");
    setUploading(true);
    const form = new FormData();
    form.append("file", file);
    try {
      const response = await fetch(`${API_BASE}/upload`, { method: "POST", body: form });
      if (!response.ok) throw new Error(await responseError(response));
      setSelectedDocument(await response.json());
      setResult(null);
      setHistory([]);
    } catch (err) {
      setError(`Upload failed. ${err.message}`);
    } finally {
      setUploading(false);
    }
  }

  async function handleAsk(event) {
    event.preventDefault();
    const submittedQuestion = question.trim();
    if (!pdfId || busy || !submittedQuestion) return;
    setError("");
    setLoading(true);
    setResult(null);

    try {
      const response = await fetch(`${API_BASE}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pdf_id: pdfId, question: submittedQuestion }),
      });
      if (response.status === 404) {
        setSelectedDocument(null);
        setHistory([]);
        throw new Error("This document is no longer available. Upload it again.");
      }
      if (!response.ok) throw new Error(await responseError(response));
      const data = { ...await response.json(), question: submittedQuestion };
      setResult(data);
      setHistory((previous) => [data, ...previous].slice(0, 5));
    } catch (err) {
      setError(`Question failed. ${err.message}`);
    } finally {
      setLoading(false);
    }
  }

  function handleDrop(event) {
    event.preventDefault();
    setIsDragging(false);
    uploadFile(event.dataTransfer.files?.[0]);
  }

  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <div className="brand">
            <img src="/groundlens-logo.png" alt="" width="40" height="40" />
            <span>GroundLens</span>
          </div>
        </div>
      </header>

      <main className="workspace">
        <header className="intro">
          <h1>Ask your PDF.<br /> <span>See the evidence.</span></h1>
          <p>Find answers in text, tables, and scanned pages, then check them against the original document.</p>
        </header>

        <div className="workspace-grid">
          <div className="controls">
            <section className="panel control-panel" aria-labelledby="document-title">
              <h2 id="document-title">Document</h2>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                hidden
                onChange={(event) => {
                  uploadFile(event.target.files?.[0]);
                  event.target.value = "";
                }}
              />
              <button
                type="button"
                className={`drop-zone${isDragging ? " is-dragging" : ""}${pdfId ? " has-file" : ""}`}
                onClick={() => fileInputRef.current?.click()}
                onDragOver={(event) => {
                  event.preventDefault();
                  if (!busy) setIsDragging(true);
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={handleDrop}
                disabled={busy}
              >
                <span className="upload-mark" aria-hidden="true">
                  {uploading ? <Spinner /> : pdfId ? "✓" : "↑"}
                </span>
                <span className="upload-copy">
                  <strong>{uploading ? "Indexing PDF…" : pdfId ? fileName : "Choose a PDF"}</strong>
                  {!uploading && <span>{pdfId ? `${numChunks} chunks indexed · Replace PDF` : "or drop a file here"}</span>}
                </span>
              </button>
            </section>

            <section className="panel control-panel" aria-labelledby="question-title">
              <h2 id="question-title">Question</h2>
              <form onSubmit={handleAsk}>
                <label className="sr-only" htmlFor="question">Question about your PDF</label>
                <input
                  id="question"
                  ref={questionRef}
                  className="question-input"
                  placeholder={pdfId ? "What does the document say?" : "Upload a PDF to get started"}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  disabled={!pdfId || busy}
                />
                <button className="ask-button" type="submit" disabled={!pdfId || busy || !question.trim()}>
                  {loading ? <><Spinner /> Asking…</> : <>Ask GroundLens <span aria-hidden="true">→</span></>}
                </button>
              </form>
              {error && <p className="error" role="alert">{error}</p>}
            </section>

            {history.length > 1 && (
              <section className="panel control-panel" aria-labelledby="history-title">
                <h2 id="history-title">Previous questions</h2>
                <ul className="history">
                  {history.slice(1).map((item, index) => (
                    <li key={`${item.question}-${index}`}>
                      <button type="button" disabled={busy} onClick={() => {
                        setQuestion(item.question);
                        questionRef.current?.focus();
                      }}>
                        {item.question} <span aria-hidden="true">↗</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          <section className="panel evidence-panel" aria-labelledby="evidence-title" aria-busy={busy} aria-live="polite">
            <div className="evidence-header">
              <h2 id="evidence-title">Answer &amp; evidence</h2>
              {result && <ConfidenceBadge level={result.confidence} />}
            </div>
            {result ? <Evidence result={result} pdfId={pdfId} /> : (
              <div className="empty-evidence">
                {busy ? <Spinner /> : <DocumentIllustration />}
                <h3>{loading ? "Looking through your PDF…" : uploading ? "Preparing your document…" : "Your answers will appear here"}</h3>
                {!busy && <p>Ask a question to see the answer and inspect its source page.</p>}
              </div>
            )}
          </section>
        </div>
      </main>
    </>
  );
}

function Evidence({ result, pdfId }) {
  const pageNumber = result.page_num == null ? null : result.page_num + 1;
  const imageUrl = pageNumber == null ? null : `${API_BASE}/page-image/${pdfId}/${result.page_num}`;

  return (
    <div className="evidence-body">
      <p className="answered-question">{result.question}</p>
      <p className="answer-text">{result.answer}</p>
      {(result.grounding || imageUrl) && (
        <div className="source">
          <div className="source-header">
            <h3>{pageNumber == null ? "Grounding" : `Source · Page ${pageNumber}`}</h3>
            {imageUrl && <a href={imageUrl} target="_blank" rel="noreferrer">Open page ↗</a>}
          </div>
          {result.grounding && <blockquote>{result.grounding}</blockquote>}
          {imageUrl && <PageWithHighlight imageUrl={imageUrl} pageNumber={pageNumber} result={result} />}
        </div>
      )}
    </div>
  );
}

function PageWithHighlight({ imageUrl, pageNumber, result }) {
  const { bbox, page_width_pt: width, page_height_pt: height } = result;
  const previewRef = useRef(null);
  const highlightRef = useRef(null);
  let boxStyle;
  if (bbox && width > 0 && height > 0) {
    const [x0, y0, x1, y1] = bbox;
    boxStyle = {
      left: `${(x0 / width) * 100}%`,
      top: `${(y0 / height) * 100}%`,
      width: `${((x1 - x0) / width) * 100}%`,
      height: `${((y1 - y0) / height) * 100}%`,
    };
  }

  function revealHighlight() {
    const preview = previewRef.current;
    const highlight = highlightRef.current;
    if (!preview || !highlight) return;
    const viewport = preview.getBoundingClientRect();
    const region = highlight.getBoundingClientRect();
    if (region.bottom > viewport.bottom || region.top < viewport.top) {
      preview.scrollTop += region.top - viewport.top - 12;
    }
  }

  return (
    <div className="page-preview" ref={previewRef} tabIndex={0} role="region" aria-label="Source PDF preview">
      <div className="page-sheet">
        <img src={imageUrl} alt={`Source PDF page ${pageNumber}`} onLoad={revealHighlight} />
        {boxStyle && <div ref={highlightRef} className="page-highlight" style={boxStyle} aria-hidden="true" />}
      </div>
    </div>
  );
}

function ConfidenceBadge({ level }) {
  const tone = ["high", "medium", "low"].includes(level) ? level : "unknown";
  return <span className={`confidence confidence-${tone}`}>{tone} confidence</span>;
}

function Spinner() {
  return <span className="spinner" aria-hidden="true" />;
}

function DocumentIllustration() {
  return (
    <div className="document-illustration" aria-hidden="true">
      <div className="illustration-sheet"><i /><i /><i /></div>
      <div className="illustration-lens" />
    </div>
  );
}
